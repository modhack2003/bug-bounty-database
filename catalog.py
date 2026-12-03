#!/usr/bin/env python3
"""Build and query the public bug bounty program catalog."""

import argparse
from contextlib import closing, contextmanager
import gzip
import json
import shutil
import sqlite3
from pathlib import Path
from tempfile import TemporaryDirectory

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
    'policy_rule': ('policy', 'rule_signals'),
    'policy_topic': ('policy', 'topics_to_review'),
    'language': ('policy', 'languages'),
    'publisher_country': ('publisher_country_hints',),
}


def compact(value):
    return json.dumps(value, ensure_ascii=False, separators=(',', ':'), allow_nan=False)


def field(record, path):
    for part in path:
        record = record.get(part, {})
    return record


def build(source, output):
    catalog = json.loads(source.read_text(encoding='utf-8'))
    records = catalog.pop('programs')
    if len(records) != catalog['program_count']:
        raise ValueError('Program count does not match the input records.')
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


def search(conn, options):
    conditions = []
    params = []
    if options.name:
        conditions.append('instr(lower(p.name), lower(?)) > 0')
        params.append(options.name)
    for option, column in FACETS.items():
        value = getattr(options, option)
        if value is not None:
            conditions.append(f'p.{column} = ?')
            params.append(value)
    if options.min_bounty is not None:
        conditions.append('p.reward_max >= ? AND p.reward_currency = ?')
        params.extend((options.min_bounty, options.currency.upper()))
    for facet in TAGS:
        value = getattr(options, facet)
        if value is not None:
            conditions.append(
                'EXISTS (SELECT 1 FROM tag AS t WHERE t.program_id = p.id AND t.facet = ? AND t.value = ?)'
            )
            params.extend((facet, value.upper() if facet == 'publisher_country' else value))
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
    commands.add_parser('stats', help='Show snapshot dates, counts and coverage')
    commands.add_parser('sources', help='Show source URLs and provenance')
    show = commands.add_parser('show', help='Read the full catalog record by ID')
    show.add_argument('id')
    filters = commands.add_parser('search', help='Return a page of matching program summaries')
    for facet in (*FACETS, *TAGS):
        filters.add_argument('--' + facet.replace('_', '-'))
    filters.add_argument('--name')
    filters.add_argument('--min-bounty', type=nonnegative)
    filters.add_argument('--currency', default='USD')
    filters.add_argument('--limit', type=bounded, default=20)
    filters.add_argument('--offset', type=nonnegative, default=0)
    args = parser.parse_args()

    try:
        if args.command == 'build':
            build(args.source, args.database)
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
                           ('schema_version', 'captured_at', 'updated_at', 'program_count', 'upgrade_coverage', 'facet_counts')"""
                    )
                }
        print(json.dumps(result, ensure_ascii=False, indent=2))
    except (OSError, ValueError, sqlite3.Error) as error:
        parser.exit(1, f'{error}\n')


if __name__ == '__main__':
    main()
