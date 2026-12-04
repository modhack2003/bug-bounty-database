#!/usr/bin/env python3
"""Build and query the public bug bounty program catalog."""

import argparse
from contextlib import closing, contextmanager
from datetime import date
import gzip
import json
import shutil
import sqlite3
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import NamedTuple

from catalog_review import (apply_evidence, compare_snapshots, coverage, domain_counts, metadata,
                            records as read_records, snapshot_order)

DEFAULT_DATABASE = Path(__file__).resolve().parent / 'data' / 'catalog.sqlite3.gz'
SCHEMA = """
CREATE TABLE metadata (key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE program (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    platform TEXT NOT NULL,
    program_type TEXT NOT NULL,
    status TEXT NOT NULL,
    reward_type TEXT NOT NULL,
    reward_currency TEXT,
    reward_max INTEGER,
    evidence_level TEXT NOT NULL,
    policy_review_status TEXT NOT NULL,
    account_mode TEXT NOT NULL,
    safe_harbor TEXT,
    policy_url TEXT NOT NULL,
    scope_url TEXT NOT NULL,
    record TEXT NOT NULL
);
CREATE INDEX program_filter ON program (platform, reward_type, status);
CREATE INDEX program_reward ON program (reward_currency, reward_max);
CREATE TABLE tag (
    facet TEXT NOT NULL,
    value TEXT NOT NULL,
    program_id TEXT NOT NULL REFERENCES program(id),
    PRIMARY KEY (facet, value, program_id)
) WITHOUT ROWID;
"""

FACETS = {
    'platform': 'platform',
    'program_type': 'program_type',
    'status': 'status',
    'reward': 'reward_type',
    'evidence': 'evidence_level',
    'policy_review': 'policy_review_status',
    'account': 'account_mode',
    'safe_harbor': 'safe_harbor',
}
TAGS = {
    'scope': ('scope', 'categories'),
    'technology': ('published', 'technologies'),
    'policy_rule': ('policy', 'rule_signals'),
    'policy_topic': ('policy', 'topics_to_review'),
    'language': ('policy', 'languages'),
    'publisher_country': ('publisher_country_hints',),
}


class Filter(NamedTuple):
    expression: str
    operator: str
    kind: str
    help: str


def record_field(path):
    return f"json_extract(p.record, '$.{path}')"


def date_field(path):
    return f"substr({record_field(path)}, 1, 10)"


FILTERS = {
    **{key: Filter(f'p.{column}', '=', 'text', f'Match the catalog {key.replace("_", " ")}')
       for key, column in FACETS.items()},
    'listed_after': Filter("CASE WHEN json_extract(p.record, '$.history.initial_baseline') = 0 "
                           f"THEN {date_field('history.first_seen')} END", '>=', 'date',
                           'First observed after the initial baseline, on or after this date'),
    'launch_after': Filter(date_field('published.launch_date'), '>=', 'date', 'Owner-reported launch date'),
    'min_domains': Filter(record_field('scope.unique_domains'), '>=', 'integer', 'Minimum explicit in-scope hostnames'),
    'max_domains': Filter(record_field('scope.unique_domains'), '<=', 'integer', 'Maximum explicit in-scope hostnames'),
    'min_wildcards': Filter(record_field('scope.wildcard_entries'), '>=', 'integer', 'Minimum explicit wildcard entries'),
    'max_wildcards': Filter(record_field('scope.wildcard_entries'), '<=', 'integer', 'Maximum explicit wildcard entries'),
    'max_participants': Filter(record_field('published.participation.count'), '<=', 'integer', 'Maximum published participant count in the selected period'),
    'participation_period': Filter(record_field('published.participation.period'), '=', 'text', 'Published measurement period'),
    'industry': Filter(record_field('industry'), '=', 'text', 'Published industry label'),
    'disclosure': Filter(record_field('policy.disclosure'), '=', 'text', 'Disclosure policy label'),
    'reporting_channel': Filter(record_field('reporting.channel'), '=', 'text', 'Reporting channel label'),
    'scope_summary_status': Filter(record_field('scope.summary_status'), '=', 'text', 'Scope summary evidence status'),
    'account_documented': Filter(record_field('selection.account_access_documented'), '=', 'bool', 'Documented account access method'),
    'official_reward': Filter(record_field('selection.reward_confirmed_by_official_listing_or_policy'), '=', 'bool', 'Monetary reward indicated by an official source'),
    'offers_swag': Filter(record_field('platform_metadata.offers_swag'), '=', 'bool', 'Published swag indicator'),
    'bounty_splitting': Filter(record_field('platform_metadata.allows_bounty_splitting'), '=', 'bool', 'Published bounty splitting indicator'),
    'triage_active': Filter(record_field('platform_metadata.triage_active'), '=', 'bool', 'Published active triage indicator'),
    'policy_reviewed_after': Filter(date_field('policy.review.checked_at'), '>=', 'date', 'Policy checked on or after this date'),
    'policy_reviewed_before': Filter(date_field('policy.review.checked_at'), '<=', 'date', 'Policy checked on or before this date'),
    'policy_published_after': Filter(date_field('policy.review.published_at'), '>=', 'date', 'Policy published on or after this date'),
    'policy_published_before': Filter(date_field('policy.review.published_at'), '<=', 'date', 'Policy published on or before this date'),
    'scope_checked_after': Filter(date_field('scope.source_checked_at'), '>=', 'date', 'Scope source checked on or after this date'),
    'scope_checked_before': Filter(date_field('scope.source_checked_at'), '<=', 'date', 'Scope source checked on or before this date'),
    'min_scope_entries': Filter(record_field('scope.in_scope_count'), '>=', 'integer', 'Minimum number of published in-scope rows'),
    'max_scope_entries': Filter(record_field('scope.in_scope_count'), '<=', 'integer', 'Maximum number of published in-scope rows'),
    'min_excluded_entries': Filter(record_field('scope.out_of_scope_count'), '>=', 'integer', 'Minimum number of published out-of-scope rows'),
    'max_excluded_entries': Filter(record_field('scope.out_of_scope_count'), '<=', 'integer', 'Maximum number of published out-of-scope rows'),
    'min_response_efficiency': Filter(record_field('platform_metadata.response_efficiency_percent'), '>=', 'percent', 'Minimum published response efficiency percentage'),
    'min_bounty': Filter('p.reward_max', '>=', 'integer', 'Minimum listed maximum payout in the selected currency'),
    'max_bounty': Filter('p.reward_max', '<=', 'integer', 'Maximum listed maximum payout in the selected currency'),
    'reward_currency': Filter('p.reward_currency', '=', 'currency', 'Listed three-letter payout currency'),
}


def filter_value(value, kind):
    if kind == 'bool':
        if isinstance(value, bool):
            return value
        if isinstance(value, str) and value.lower() in {'true', 'false'}:
            return value.lower() == 'true'
        raise ValueError('Expected true or false')
    if kind in {'integer', 'percent'}:
        if type(value) is int or isinstance(value, str) and value.isascii() and value.isdecimal():
            value = int(value)
            limit = 100 if kind == 'percent' else 2**63 - 1
            if 0 <= value <= limit:
                return value
        raise ValueError(f'Expected an integer from 0 to {100 if kind == "percent" else 2**63 - 1}')
    if not isinstance(value, str) or not value.strip() or len(value) > 200:
        raise ValueError('Expected text up to 200 characters')
    value = value.strip()
    if kind == 'date':
        if len(value) != 10 or date.fromisoformat(value).isoformat() != value:
            raise ValueError('Expected YYYY-MM-DD')
    if kind == 'currency':
        if len(value) != 3 or not value.isascii() or not value.isalpha():
            raise ValueError('Expected a three-letter currency code')
        value = value.upper()
    return value


def filter_options():
    options = {
        key: {'type': spec.kind, 'operator': spec.operator, 'description': spec.help}
        for key, spec in FILTERS.items()
    }
    options.update({
        key: {'type': 'text', 'operator': 'contains', 'description': f'Catalog {key.replace("_", " ")} tag'}
        for key in TAGS
    })
    return options


def compact(value):
    return json.dumps(value, ensure_ascii=False, separators=(',', ':'), allow_nan=False)


def field(record, path):
    for part in path:
        record = (record or {}).get(part)
    return record


def build(source, output, previous=None, evidence=None):
    catalog = json.loads(source.read_text(encoding='utf-8'))
    records = catalog.pop('programs')
    if len(records) != catalog['program_count']:
        raise ValueError('Program count does not match the input records.')
    if evidence is not None:
        apply_evidence(records, json.loads(evidence.read_text(encoding='utf-8')))
    when = catalog.get('updated_at') or catalog.get('captured_at')
    old_records = []
    previous_at = None
    history = []
    if previous is not None:
        with open_catalog(previous) as conn:
            old_metadata = metadata(conn)
            old_records = list(read_records(conn))
        previous_at = old_metadata.get('updated_at') or old_metadata.get('captured_at')
        if not when or not previous_at:
            raise ValueError('Both snapshots need a capture timestamp.')
        snapshot_order(when, previous_at)
        history = old_metadata.get('change_history', [])
    events = compare_snapshots(records, old_records, when, previous_at)
    catalog['change_history'] = events + history
    catalog['previous_snapshot_at'] = previous_at
    catalog['source_coverage'] = coverage(records, catalog.get('sources', {}))
    for record in records:
        scope = record['scope']
        scope['unique_domains'], scope['wildcard_entries'] = domain_counts(scope)
        if not record.get('published', {}).get('participation', {}).get('period'):
            record.get('published', {}).pop('participation', None)
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output.parent) as work:
        database = Path(work) / 'catalog.sqlite3'
        packed = Path(work) / 'catalog.sqlite3.gz'
        with closing(sqlite3.connect(database)) as conn:
            conn.execute('PRAGMA foreign_keys = ON')
            conn.executescript(SCHEMA)
            with conn:
                conn.executemany('INSERT INTO metadata VALUES (?, ?)',
                                 ((key, compact(value)) for key, value in catalog.items()))
                for record in records:
                    reward = record['reward']
                    policy = record['policy']
                    conn.execute('INSERT INTO program VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)', (
                        record['id'], record['name'], record['platform'], record['program_type'],
                        record['status'], reward['type'], reward['currency'], reward['max_amount'],
                        record['selection']['evidence_level'], policy['review']['status'],
                        record['test_accounts']['mode'], policy['safe_harbor'],
                        policy['url'], record['scope']['url'], compact(record),
                    ))
                    conn.executemany('INSERT INTO tag VALUES (?, ?, ?)', (
                        (facet, value, record['id'])
                        for facet, path in TAGS.items()
                        for value in sorted(set(field(record, path) or ()))
                    ))
            if conn.execute('PRAGMA integrity_check').fetchone() != ('ok',):
                raise ValueError('SQLite catalog failed its integrity check.')
            conn.execute('VACUUM')
        with database.open('rb') as raw, packed.open('wb') as dest:
            with gzip.GzipFile(filename='', mode='wb', fileobj=dest, mtime=0) as compressed:
                shutil.copyfileobj(raw, compressed)
        packed.replace(output)
    print(compact({'programs': len(records), 'compressed_bytes': output.stat().st_size,
                   'file': str(output)}))


@contextmanager
def open_catalog(path):
    if path.suffix == '.gz':
        with TemporaryDirectory() as temp:
            unpacked = Path(temp) / 'catalog.sqlite3'
            with gzip.open(path, 'rb') as raw, unpacked.open('wb') as dest:
                shutil.copyfileobj(raw, dest)
            with open_catalog(unpacked) as conn:
                yield conn
        return
    with closing(sqlite3.connect(path.resolve().as_uri() + '?mode=ro', uri=True)) as conn:
        conn.row_factory = sqlite3.Row
        yield conn


def filter_query(filters):
    conditions = []
    params = []
    for key, value in filters.items():
        spec = FILTERS.get(key)
        if spec:
            value = filter_value(value, spec.kind)
            conditions.append(f'{spec.expression} {spec.operator} ?')
            params.append(value)
        elif key in TAGS:
            value = filter_value(value, 'text')
            conditions.append(
                'EXISTS (SELECT 1 FROM tag AS t WHERE t.program_id = p.id AND t.facet = ? AND t.value = ?)'
            )
            params.extend((key, value.upper() if key == 'publisher_country' else value))
        else:
            raise ValueError(f'Unknown catalog filter {key!r}')
    if 'max_participants' in filters and 'participation_period' not in filters:
        raise ValueError('A max_participants filter requires participation_period.')
    if {'min_bounty', 'max_bounty'} & filters.keys() and 'reward_currency' not in filters:
        conditions.append('p.reward_currency = ?')
        params.append('USD')
    return conditions, params


def count_matches(conn, filters):
    conditions, params = filter_query(filters)
    where = ' AND '.join(conditions) if conditions else '1'
    return conn.execute(f'SELECT count(*) FROM program AS p WHERE {where}', params).fetchone()[0]


def search(conn, options):
    filters = {key: getattr(options, key, None) for key in (*FILTERS, *TAGS)}
    filters = {key: value for key, value in filters.items() if value is not None}
    if {'min_bounty', 'max_bounty'} & filters.keys():
        filters.setdefault('reward_currency', options.currency)
    conditions, params = filter_query(filters)
    if options.name:
        conditions.append('instr(lower(p.name), lower(?)) > 0')
        params.append(options.name)
    where = ' AND '.join(conditions) if conditions else '1'
    total = conn.execute(f'SELECT count(*) FROM program AS p WHERE {where}', params).fetchone()[0]
    rows = conn.execute(
        f'''SELECT id, name, platform, program_type, status, reward_type, reward_currency,
                   reward_max, evidence_level, account_mode, safe_harbor, policy_url, scope_url
            FROM program AS p WHERE {where}
            ORDER BY name COLLATE NOCASE, id LIMIT ? OFFSET ?''',
        [*params, options.limit, options.offset],
    )
    next_offset = options.offset + options.limit
    return {'total': total, 'next_offset': next_offset if next_offset < total else None,
            'programs': [dict(row) for row in rows]}


def bounded(value):
    number = int(value)
    if not 1 <= number <= 100:
        raise argparse.ArgumentTypeError('Choose a limit between 1 and 100.')
    return number


def nonnegative(value):
    number = int(value)
    if number < 0:
        raise argparse.ArgumentTypeError('Choose a non-negative integer.')
    return number


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--database', type=Path, default=DEFAULT_DATABASE,
                        help='Path to the compressed or unpacked catalog')
    commands = parser.add_subparsers(dest='command', required=True)
    importer = commands.add_parser('build', help='Import an existing program JSON snapshot')
    importer.add_argument('source', type=Path)
    importer.add_argument('--evidence', type=Path, help='Optional reviewed evidence keyed by program ID')
    importer.add_argument('--previous', type=Path, help='Earlier SQLite snapshot for history and identity continuity')
    doctor = commands.add_parser('doctor', help='Check the local catalog and the MCP stdio connection')
    doctor.add_argument('--catalog-only', action='store_true', help='Check SQLite and a sample query')
    doctor.add_argument('--bugcrowd', action='store_true', help='Also verify the optional Bugcrowd connection')
    bugcrowd = commands.add_parser('bugcrowd', help='Manage the optional Bugcrowd connection')
    bugcrowd.add_argument('action', choices=('setup', 'check', 'forget'))
    commands.add_parser('stats', help='Show snapshot dates, counts and coverage')
    commands.add_parser('sources', help='Show source URLs and provenance')
    commands.add_parser('filters', help='Show the available catalog filters')
    show = commands.add_parser('show', help='Read the full catalog record by ID')
    show.add_argument('id')
    filters = commands.add_parser('search', help='Return a page of matching program summaries')
    for key, spec in filter_options().items():
        filters.add_argument('--' + key.replace('_', '-'), help=spec['description'])
    filters.add_argument('--name')
    filters.add_argument('--currency', default='USD', help='Payout threshold currency (default: USD)')
    filters.add_argument('--limit', type=bounded, default=20)
    filters.add_argument('--offset', type=nonnegative, default=0)
    args = parser.parse_args()

    try:
        if args.command == 'filters':
            print(json.dumps(filter_options(), ensure_ascii=False, indent=2))
            return
        if args.command == 'build':
            build(args.source, args.database, args.previous, args.evidence)
            return
        if args.command == 'bugcrowd':
            from bugcrowd_api import ENV, forget_token, setup, verify_connection
            if args.action == 'setup':
                setup()
            elif args.action == 'check':
                verify_connection()
                print('Bugcrowd connection verified.')
            else:
                forget_token()
                print(f'Saved Bugcrowd token removed. Clear {ENV} if you supplied it separately.')
            return
        if args.command == 'doctor':
            from scripts.check_mcp import doctor
            doctor(args.database, args.catalog_only)
            if args.bugcrowd:
                from bugcrowd_api import verify_connection
                verify_connection()
                print('Bugcrowd connection verified.')
            return
        with open_catalog(args.database) as conn:
            if args.command == 'search':
                result = search(conn, args)
            elif args.command == 'show':
                row = conn.execute('SELECT record FROM program WHERE id = ?', (args.id,)).fetchone()
                if row is None:
                    parser.exit(1, f'Unknown program ID: {args.id}\n')
                result = json.loads(row['record'])
            elif args.command == 'sources':
                result = json.loads(conn.execute("SELECT value FROM metadata WHERE key = 'sources'").fetchone()[0])
            else:
                result = {
                    row['key']: json.loads(row['value'])
                    for row in conn.execute(
                        """SELECT key, value FROM metadata WHERE key IN
                           ('schema_version', 'captured_at', 'updated_at', 'program_count', 'upgrade_coverage', 'facet_counts',
                            'previous_snapshot_at', 'source_coverage')"""
                    )
                }
        print(json.dumps(result, ensure_ascii=False, indent=2))
    except (OSError, ValueError, sqlite3.Error) as error:
        parser.exit(1, f'{error}\n')


if __name__ == '__main__':
    main()
