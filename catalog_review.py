"""Policy evidence, provenance and history shared by the catalog interfaces."""

from collections import Counter, defaultdict
from datetime import date, datetime
from hashlib import sha256
import json
import re
from urllib.parse import urlsplit


SECTIONS = {
    'policy': ('summary', 'disclosure', 'safe_harbor', 'rule_summary', 'restrictions',
               'scope_specific_restrictions', 'sections'),
    'scope': ('summary', 'categories', 'in_scope_count', 'out_of_scope_count',
              'in_scope_by_category', 'out_of_scope_by_category', 'published_entries'),
    'test_accounts': ('mode', 'summary', 'observed_modes', 'instructions_url'),
}

TRACKED = {'name': (), 'platform': (), 'status': (), 'reward': (), **SECTIONS}

HOSTNAME = re.compile(r'(?=.{1,253}\Z)(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z](?:[a-z0-9-]{0,61}[a-z0-9])?\Z')


def metadata(conn):
    return {key: json.loads(value) for key, value in conn.execute('SELECT key, value FROM metadata')}


def records(conn):
    return (json.loads(row[0]) for row in conn.execute('SELECT record FROM program ORDER BY id'))


def apply_evidence(programs, evidence):
    """Apply reviewed additions without replacing a program's source metadata."""
    by_id = {record['id']: record for record in programs}
    for program_id, additions in evidence.items():
        if program_id not in by_id:
            raise ValueError(f'Reviewed evidence references unknown program {program_id!r}')
        record = by_id[program_id]
        for section, fields in additions.items():
            if section not in {'policy', 'scope', 'test_accounts', 'published'}:
                raise ValueError(f'Unsupported evidence section {section!r}')
            permitted = {
                'policy': {'sections'},
                'scope': {'published_entries', 'published_entries_status'},
                'test_accounts': {'summary', 'evidence'},
                'published': {'technologies', 'launch_date', 'participation', 'source_url', 'checked_at'},
            }[section]
            if fields.keys() - permitted:
                raise ValueError(f'Unsupported evidence fields for {section!r}')
            if 'sections' in fields:
                for excerpt in fields['sections']:
                    if (not excerpt.get('title') or not excerpt.get('text') or len(excerpt['text']) > 2000
                            or not excerpt.get('url') or not excerpt.get('checked_at')):
                        raise ValueError(f'Invalid or unsourced policy section for {program_id!r}')
            if section == 'published' and fields:
                if not fields.get('source_url', '').startswith(('https://', 'http://')) or not fields.get('checked_at'):
                    raise ValueError(f'Missing publication provenance for {program_id!r}')
                if 'launch_date' in fields:
                    date.fromisoformat(fields['launch_date'])
                if 'technologies' in fields and (not isinstance(fields['technologies'], list)
                                                 or not all(isinstance(value, str) and value.strip()
                                                            for value in fields['technologies'])):
                    raise ValueError(f'Expected a list of technology labels for {program_id!r}')
                if 'participation' in fields:
                    metric = fields['participation']
                    if (type(metric.get('count')) is not int or metric['count'] < 0
                            or not isinstance(metric.get('period'), str) or not metric['period'].strip()):
                        raise ValueError(f'Invalid participation metric for {program_id!r}')
            record.setdefault(section, {}).update(fields)


def domain_counts(scope):
    """Count literal published hostname entries and wildcards separately."""
    if scope.get('published_entries_status') != 'complete':
        return None, None
    domains, wildcards = set(), set()
    for entry in scope.get('published_entries', []):
        if entry.get('status') != 'in_scope' or entry.get('type') not in {'domain', 'wildcard', 'url'}:
            continue
        value = entry['value'].strip().lower()
        try:
            host = (urlsplit(value).hostname if '://' in value else value) or ''
            host = host.rstrip('.').encode('idna').decode()
        except (UnicodeError, ValueError):
            continue
        if host.startswith('*.') and HOSTNAME.fullmatch(host[2:]):
            wildcards.add(host)
        elif HOSTNAME.fullmatch(host):
            domains.add(host)
    return len(domains), len(wildcards)


def coverage(programs, sources):
    linked = Counter(key for record in programs for key in set(record.get('sources', [])))
    result = {}
    for key, source in sorted(sources.items()):
        outcomes = source.get('collection_outcomes', {})
        result[key] = {
            'url': source.get('url'),
            'source_type': source.get('type'),
            'source_date': source.get('source_updated_at') or source.get('checked_at'),
            'input_rows': source.get('enumerated_programs', source.get('input_rows')),
            'linked_programs': linked[key],
            'skipped': outcomes.get('skipped'),
            'unavailable': outcomes.get('no_public_brief', outcomes.get('unavailable')),
            'collection_outcomes': outcomes,
            'coverage_note': source.get('coverage', source.get('used_for')),
        }
    return result


def changed_fields(old, new):
    changes = []
    for section, fields in TRACKED.items():
        before, after = old.get(section), new.get(section)
        if not fields:
            if before != after:
                changes.append({'field': section, 'before': before, 'after': after})
            continue
        for field in (*fields, 'url'):
            left, right = (before or {}).get(field), (after or {}).get(field)
            if comparable(field, left) != comparable(field, right):
                changes.append({'field': f'{section}.{field}', 'before': left, 'after': right})
    return changes


def comparable(field, value):
    if field in {'sections', 'published_entries'} and isinstance(value, list):
        return sorted(json.dumps({k: v for k, v in entry.items() if k != 'checked_at'}, sort_keys=True)
                      for entry in value)
    if field == 'categories' and isinstance(value, list):
        return sorted(value)
    return value


def compare_snapshots(current, previous, snapshot_at, previous_at=None):
    """Preserve explicitly reconciled identities across successive imports."""
    previous_by_id = {row['id']: row for row in previous}
    previous_aliases = {alias: row['id'] for row in previous
                        for alias in row.get('history', {}).get('aliases', [])}
    claimed = set()
    canonical = set()
    aliases = set()
    events = []
    for record in current:
        incoming = record['id']
        previous_id = record.pop('previous_id', previous_aliases.get(incoming, incoming))
        old = previous_by_id.get(previous_id)
        if old is None and previous_id != incoming:
            raise ValueError(f'Unknown previous ID {previous_id!r} for {incoming!r}')
        if old and previous_id in claimed:
            raise ValueError(f'Previous ID {previous_id!r} claimed by multiple records')
        history = record['history'] = {}
        if old:
            claimed.add(previous_id)
            history.update(old.get('history', {'first_seen': previous_at, 'initial_baseline': True}))
            record['id'] = old['id']
            history['aliases'] = sorted(set(history.get('aliases', [])) | ({incoming} - {old['id']}))
        else:
            history.update(first_seen=snapshot_at, initial_baseline=previous_at is None)
        if record['id'] in canonical or record['id'] in aliases:
            raise ValueError(f'Duplicate program identity {record["id"]!r}')
        canonical.add(record['id'])
        for alias in history.get('aliases', []):
            if alias in canonical or alias in aliases:
                raise ValueError(f'Duplicate program alias {alias!r}')
            aliases.add(alias)
        diffs = changed_fields(old, record) if old else []
        if diffs or (not old and previous_at is not None):
            events.append(make_event(record, snapshot_at, 'updated' if old else 'added', diffs))
    for old_id, old in previous_by_id.items():
        if old_id not in claimed:
            events.append(make_event(old, snapshot_at, 'missing', []))
    return events


def make_event(record, snapshot_at, kind, changes):
    identity = ':'.join((snapshot_at, kind, record['id']))
    return {'id': sha256(identity.encode()).hexdigest(), 'program_id': record['id'],
            'name': record['name'], 'at': snapshot_at, 'kind': kind, 'changes': changes}


def snapshot_order(current, previous):
    current = datetime.fromisoformat(current.replace('Z', '+00:00'))
    previous = datetime.fromisoformat(previous.replace('Z', '+00:00'))
    if current.tzinfo is None or previous.tzinfo is None or current <= previous:
        raise ValueError('The new snapshot needs a timestamp later than the previous snapshot.')


def project_section(record, section):
    data = record.get(section, {})
    result = {key: data[key] for key in SECTIONS[section] if key in data}
    if section == 'policy':
        result.update(url=data.get('url'), review=data.get('review'))
    elif section == 'scope':
        result.update(url=data.get('url'), checked_at=data.get('source_checked_at'),
                      evidence=data.get('summary_status'), entries_status=data.get('published_entries_status'),
                      unique_domains=data.get('unique_domains'), wildcard_entries=data.get('wildcard_entries'))
    else:
        result.update(url=data.get('instructions_url'), source=data.get('evidence'),
                      checked_at=record.get('policy', {}).get('review', {}).get('checked_at'))
    return result


def related_listings(programs):
    """Link records with identical policy URLs without conflating their identities."""
    by_url = defaultdict(list)
    for record in programs:
        url = record.get('policy', {}).get('url')
        if url:
            by_url[url].append(record['id'])
    return {record['id']: [item for item in by_url[record['policy']['url']] if item != record['id']]
            for record in programs if record.get('policy', {}).get('url')
            and len(by_url[record['policy']['url']]) > 1}
