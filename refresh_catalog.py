"""Refresh public directory metadata and build one deployable Scopefold snapshot."""

import argparse
from copy import deepcopy
from datetime import datetime, timedelta, timezone
from hashlib import sha256
import json
from pathlib import Path
import re
import shutil
import sqlite3
from tempfile import TemporaryDirectory
from urllib.parse import urlencode, urlsplit, urlunsplit

from catalog import DEFAULT_DATABASE, build, compact, open_catalog
from catalog_review import metadata, records
from publish_catalog import publish
from snapshot_sync import PACKED_LIMIT, download_snapshot, fetch, inspect, read_manifest, utc_stamp

ROOT = Path(__file__).resolve().parent
BC = 'https://bugcrowd.com/engagements'
H1_FEED = 'https://raw.githubusercontent.com/arkadiyt/bounty-targets-data/main/data/hackerone_data.json'
DIO_FEED = 'https://raw.githubusercontent.com/disclose/diodb/master/program-list.json'
WINDOW = timedelta(hours=48)
HANDLE = re.compile(r'[a-zA-Z0-9_-]{1,180}')
POLICY_PATH = re.compile(r'secur|vuln|bounty|disclos|white.?hat|vdp', re.I)
PAYOUT = re.compile(r'\$\s*([0-9][0-9,]*)')


def read_json(url):
    return json.loads(fetch(url, PACKED_LIMIT))


def name(row, key):
    value = row.get(key)
    return ' '.join(value.split())[:240] if isinstance(value, str) else ''


def listing(ident, label, platform, url, kind, source):
    return {
        'id': ident, 'name': label, 'platform': platform, 'program_type': kind,
        'status': 'unverified', 'reward': {'type': 'unknown', 'currency': None,
                                          'min_amount': None, 'max_amount': None},
        'policy': {'url': url, 'safe_harbor': None, 'disclosure': None,
                   'review': {'status': 'not_reviewed', 'checked_at': None}},
        'scope': {'url': url, 'categories': [], 'in_scope_count': None,
                  'out_of_scope_count': None, 'summary_status': 'policy_link_only'},
        'test_accounts': {'mode': 'unknown', 'instructions_url': url},
        'reporting': {'url': url, 'channel': platform},
        'selection': {'evidence_level': 'community_listing', 'requires_human_review': True},
        'sources': [source],
    }


def hackerone():
    payload = read_json(H1_FEED)
    if not isinstance(payload, list):
        raise ValueError('HackerOne feed returned the wrong format')
    result = {}
    for row in payload:
        handle = row.get('handle') or ''
        label = name(row, 'name')
        if not HANDLE.fullmatch(handle) or row.get('url') != f'https://hackerone.com/{handle}' or not label:
            continue
        paid = row.get('offers_bounties')
        kind = 'bug_bounty' if paid is True else 'vulnerability_disclosure'
        record = listing(f'hackerone:{handle.lower()}', label, 'hackerone', row['url'], kind, 'arkadiyt_hackerone')
        record['scope']['url'] += '/policy_scopes'
        if type(paid) is bool:
            record['reward']['type'] = 'monetary' if paid else 'none'
        if row.get('submission_state') in ('open', 'closed', 'paused'):
            record['status'] = row['submission_state']
        result[record['id']] = record
    return result, len(payload)


def dollars(value):
    match = PAYOUT.fullmatch(value.strip()) if isinstance(value, str) else None
    if match and len(match[1]) <= 14:
        return int(match[1].replace(',', ''))
    return None


def bugcrowd():
    result = {}
    input_count = 0
    for category in ('bug_bounty', 'vdp'):
        expected = None
        seen = set()
        for page in range(1, 81):
            query = urlencode({'category': category, 'page': page})
            data = read_json(f'{BC}.json?{query}')
            items = data['engagements']
            total = data['paginationMeta']['totalCount']
            if type(total) is not int or (expected is not None and total != expected):
                raise ValueError('Bugcrowd directory changed during paging')
            expected = total
            for row in items:
                link = row.get('briefUrl') or ''
                prefix = '/engagements/'
                if not link.startswith(prefix) or not HANDLE.fullmatch(link[len(prefix):]):
                    raise ValueError('Unexpected Bugcrowd directory link')
                ident = 'bugcrowd:' + link[len(prefix):].lower()
                if ident in seen:
                    raise ValueError('Duplicate Bugcrowd directory page entry')
                seen.add(ident)
                label = name(row, 'name')
                if row.get('isPrivate') is not False or row.get('isDemo') is not False or not label:
                    continue
                url = 'https://bugcrowd.com' + link
                kind = 'bug_bounty' if category == 'bug_bounty' else 'vulnerability_disclosure'
                item = listing(ident, label, 'bugcrowd', url, kind, 'bugcrowd_directory')
                item['selection']['evidence_level'] = 'official_directory'
                if row.get('accessStatus') in ('open', 'closed', 'paused'):
                    item['status'] = row['accessStatus']
                reward = row.get('rewardSummary') or {}
                bounds = (dollars(reward.get('minReward')), dollars(reward.get('maxReward')))
                if all(value is not None for value in bounds) and bounds[0] <= bounds[1]:
                    item['reward'].update(type='monetary', currency='USD', min_amount=bounds[0], max_amount=bounds[1])
                elif category == 'vdp':
                    item['reward']['type'] = 'none'
                result.setdefault(ident, item)
            if len(seen) == expected:
                break
            if not items or len(seen) > expected:
                raise ValueError('Incomplete Bugcrowd directory')
        else:
            raise ValueError('Bugcrowd pagination limit exceeded')
        input_count += expected
    return result, input_count


def policy_key(url):
    parts = urlsplit(url)
    return (parts.netloc.lower().removeprefix('www.'), parts.path.rstrip('/'), parts.fragment)


def independent():
    payload = read_json(DIO_FEED)
    if not isinstance(payload, list):
        raise ValueError('Independent feed returned the wrong format')
    result = {}
    for row in payload:
        url = row.get('policy_url') or ''
        label = name(row, 'program_name')
        if not label or row.get('policy_url_status') != 'alive' or not isinstance(url, str):
            continue
        parts = urlsplit(url)
        host = parts.hostname or ''
        if (parts.scheme != 'https' or not host or parts.netloc != host or parts.query
                or any(char.isspace() for char in url) or not POLICY_PATH.search(parts.path)):
            continue
        # Independent entries are community-reported policy links, not verified owner terms.
        cleaned = urlunsplit(parts)
        key = policy_key(cleaned)
        ident = 'independent:disclose-' + sha256(repr(key).encode()).hexdigest()[:20]
        item = listing(ident, label, 'independent', cleaned, 'vulnerability_disclosure', 'disclose_io')
        offer = {'yes': 'monetary', 'no': 'none', 'partial': 'conditional'}.get(row.get('offers_bounty'))
        if offer:
            item['reward']['type'] = offer
        if row.get('safe_harbor') in ('full', 'partial', 'none'):
            item['policy']['safe_harbor'] = row['safe_harbor']
        result.setdefault(ident, item)
    return result, len(payload)


def merge(rows, fetched, source, checked_at):
    by_alias = {alias: row['id'] for row in rows.values() for alias in row.get('history', {}).get('aliases', [])}
    by_url = {policy_key(row['policy']['url']): row['id'] for row in rows.values()}
    for ident, item in fetched.items():
        match = rows.get(ident) or rows.get(by_alias.get(ident))
        if source == 'disclose_io':
            match = match or rows.get(by_url.get(policy_key(item['policy']['url'])))
            if match is not None and match['platform'] != 'independent':
                continue
            domain = policy_key(item['policy']['url'])[0]
            if any(domain == platform or domain.endswith('.' + platform)
                   for platform in ('bugcrowd.com', 'hackerone.com', 'intigriti.com', 'yeswehack.com')):
                continue
        if match is None:
            match = deepcopy(item)
            rows[ident] = match
        else:
            if source != 'disclose_io':
                match['name'] = item['name']
                if item['status'] != 'unverified':
                    match['status'] = item['status']
                if item['reward']['type'] != 'unknown':
                    old_reward = match['reward']
                    if item['reward']['currency'] or item['reward']['type'] != old_reward['type']:
                        match['reward'] = item['reward']
            if source == 'disclose_io' and match['policy']['review'].get('status') == 'not_reviewed':
                match['policy']['safe_harbor'] = item['policy']['safe_harbor']
                if item['reward']['type'] != 'unknown':
                    match['reward'] = item['reward']
        if source not in match['sources']:
            match['sources'].append(source)
        match.setdefault('directory_checks', {})[source] = checked_at


def collect(previous, output, force=False, now=None):
    now = now or datetime.now(timezone.utc)
    stamp = now.isoformat()
    with open_catalog(previous) as conn:
        info = metadata(conn)
        rows = {row['id']: row for row in records(conn)}
    states = info.get('refresh_sources', {})
    fetched_any = False
    attempted = False
    for key, collector, minimum in (
        ('arkadiyt_hackerone', hackerone, 200),
        ('bugcrowd_directory', bugcrowd, 300),
        ('disclose_io', independent, 400),
    ):
        state = states.setdefault(key, {})
        last = state.get('last_success_at')
        if not force and last and now - utc_stamp(last) < WINDOW:
            continue
        attempted = True
        state['last_attempt_at'] = stamp
        try:
            result, source_count = collector()
            threshold = max(minimum, state.get('accepted_rows', 0) * 0.75)
            if len(result) < threshold:
                raise ValueError('Source count below the validation threshold')
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            state['status'] = 'failed'
            print(f'{key}: source check failed, preserving prior rows.', flush=True)
            continue
        merge(rows, result, key, stamp)
        state.update(status='ok', last_success_at=stamp, accepted_rows=len(result), input_rows=source_count)
        fetched_any = True
        print(f'{key}: accepted {len(result):,} public listings.', flush=True)

    if not attempted:
        return False
    if not fetched_any and all(state.get('last_success_at') is None for state in states.values()):
        # Bootstrap can publish the bundled database with failed sources labeled.
        print('No source refreshed. Carrying forward the bundled baseline.', flush=True)
    info.update(programs=list(rows.values()), program_count=len(rows), updated_at=stamp, refresh_sources=states)
    with TemporaryDirectory() as work:
        source_json = Path(work) / 'catalog.json'
        source_json.write_text(compact(info), encoding='utf-8')
        build(source_json, output, previous=previous)
    return True


def stage(database, destination, previous=None):
    info = inspect(database)
    snapshot_at = info.get('updated_at') or info['captured_at']
    shutil.copytree(ROOT / 'docs', destination, dirs_exist_ok=True)
    publish(database, destination)
    snapshots = destination / 'snapshots'
    snapshots.mkdir(exist_ok=True)
    for packed in (previous, database):
        if packed is None:
            continue
        digest = sha256(packed.read_bytes()).hexdigest()
        shutil.copyfile(packed, snapshots / (digest + '.sqlite3.gz'))
    manifest = {'format': 1, 'snapshot_at': snapshot_at, 'sha256': digest,
                'bytes': database.stat().st_size, 'schema_version': info['schema_version'],
                'program_count': info['program_count'], 'sources': info.get('refresh_sources', {})}
    (destination / 'catalog-snapshot.json').write_text(compact(manifest) + '\n', encoding='utf-8')
    return manifest


def run(destination, force=False, previous=None, stage_only=False):
    with TemporaryDirectory() as work:
        directory = Path(work)
        if previous is None and not stage_only:
            from urllib.error import HTTPError
            try:
                manifest = read_manifest()
            except HTTPError as error:
                if error.code != 404:
                    raise
            else:
                previous = directory / 'prior.sqlite3.gz'
                previous.write_bytes(download_snapshot(manifest))
        previous = previous or DEFAULT_DATABASE
        candidate = directory / 'next.sqlite3.gz'
        did_refresh = False if stage_only else collect(previous, candidate, force=force)
        return stage(candidate if did_refresh else previous, destination, previous if did_refresh else None)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--destination', type=Path, required=True)
    parser.add_argument('--previous', type=Path)
    parser.add_argument('--force', action='store_true')
    parser.add_argument('--stage-only', action='store_true', help='Publish a trusted local snapshot without network access')
    args = parser.parse_args()
    try:
        run(args.destination, args.force, args.previous, args.stage_only)
    except (OSError, ValueError, KeyError, sqlite3.Error) as error:
        parser.exit(1, f'Catalog refresh failed: {error}\n')
