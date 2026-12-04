"""Publish the static catalog explorer data and policy change feed."""

import argparse
from collections import defaultdict
from datetime import datetime
from email.utils import format_datetime
import gzip
from pathlib import Path
import re
from urllib.parse import urlencode
from xml.etree import ElementTree as XML

from catalog import DEFAULT_DATABASE, FILTERS, TAGS, compact, field, filter_options, open_catalog
from catalog_review import SECTIONS, coverage, metadata, records, related_listings, project_section

SITE = 'https://modhack2003.github.io/scopefold/'
PAGE_SIZE = 250


def feed(events, output):
    rss = XML.Element('rss', version='2.0')
    channel = XML.SubElement(rss, 'channel')
    XML.SubElement(channel, 'title').text = 'Scopefold catalog changes'
    XML.SubElement(channel, 'link').text = SITE + 'explore.html'
    XML.SubElement(channel, 'description').text = 'Recorded changes between published Scopefold snapshots.'
    for event in events[:100]:
        item = XML.SubElement(channel, 'item')
        XML.SubElement(item, 'title').text = f'{event["name"]} · {event["kind"]}'
        XML.SubElement(item, 'guid', isPermaLink='false').text = event['id']
        XML.SubElement(item, 'link').text = SITE + 'explore.html?' + urlencode({'program': event['program_id']})
        XML.SubElement(item, 'pubDate').text = format_datetime(datetime.fromisoformat(event['at'].replace('Z', '+00:00')))
        fields = ', '.join(change['field'] for change in event['changes'])
        XML.SubElement(item, 'description').text = f'Changed fields: {fields}' if fields else (
            'First observed in this snapshot.' if event['kind'] == 'added' else 'Absent from this snapshot.')
    XML.ElementTree(rss).write(output, encoding='utf-8', xml_declaration=True)


def write_json(path, data):
    path.write_bytes(gzip.compress(compact(data).encode('utf-8'), mtime=0))


def home_counts(destination, programs, snapshot_at):
    page = destination / 'index.html'
    if not page.is_file():
        return
    html = page.read_text(encoding='utf-8')
    date = datetime.fromisoformat(snapshot_at.replace('Z', '+00:00')).date()
    html = re.sub(r'<time datetime="[^"]+">[^<]+</time>',
                  f'<time datetime="{date.isoformat()}">{date:%d %b %Y}</time>', html, count=1)
    total = f'{len(programs):,}'
    html = re.sub(r'<strong id="total">[^<]+</strong><span>of [^<]+ records</span>',
                  f'<strong id="total">{total}</strong><span>of {total} records</span>', html)
    html = re.sub(r'Explore [0-9,]+ public bug bounty', f'Explore {total} public bug bounty', html)
    for source in ('HackerOne', 'Bugcrowd', 'Independent'):
        group = [record for record in programs if record['platform'] == source.lower()]
        policy = sum(record['selection'].get('evidence_level') == 'official_policy_available' for record in group)
        scope = sum(record['scope'].get('summary_status') == 'summarized_from_structured_rows' for record in group)
        pattern = (rf'(data-source="{source}" )data-all="\d+" data-policy="\d+" data-scope="\d+"'
                   r'(>[^\n]+?<td>)[0-9,]+(</td></tr>)')
        html = re.sub(pattern, lambda m: f'{m[1]}data-all="{len(group)}" data-policy="{policy}" '
                      f'data-scope="{scope}"{m[2]}{len(group):,}{m[3]}', html)
    page.write_text(html, encoding='utf-8')


def publish(database, destination):
    with open_catalog(database) as conn:
        snapshot = metadata(conn)
        programs = sorted(records(conn), key=lambda r: (r['name'].casefold(), r['id']))
        expressions = ', '.join(spec.expression for spec in FILTERS.values())
        values = {row[0]: list(row[1:]) for row in conn.execute(f'SELECT p.id, {expressions} FROM program p')}

    data_dir = destination / 'catalog-data'
    data_dir.mkdir(parents=True, exist_ok=True)
    sources = snapshot.get('sources', {})
    source_coverage = snapshot.get('source_coverage', coverage(programs, sources))
    snapshot_at = snapshot.get('updated_at') or snapshot.get('captured_at')
    events = snapshot.get('change_history', [])
    by_program = defaultdict(list)
    for event in events:
        by_program[event['program_id']].append(event)
    related = related_listings(programs)
    items = []
    shards = set()

    for start in range(0, len(programs), PAGE_SIZE):
        shard = {}
        for record in programs[start:start + PAGE_SIZE]:
            ident = record['id']
            aliases = record.get('history', {}).get('aliases', [])
            items.append([ident, record['name'], aliases, *values[ident],
                          *(field(record, path) or [] for path in TAGS.values())])
            profile = {key: record.get(key) for key in
                       ('id', 'name', 'platform', 'status', 'program_type', 'reward', 'published')}
            profile.update({key: project_section(record, key) for key in SECTIONS})
            profile.update(snapshot_at=snapshot_at, evidence=record.get('selection', {}).get('evidence_level'),
                           history=record.get('history'), changes=by_program[ident],
                           related_listings=related.get(ident, []),
                           source_ids=[key for key in record.get('sources', []) if key in source_coverage])
            shard[ident] = profile
        name = f'programs-{start // PAGE_SIZE}.json.gz'
        shards.add(name)
        write_json(data_dir / name, shard)

    for old in data_dir.glob('programs-*.json.gz'):
        if old.name not in shards:
            old.unlink()

    write_json(data_dir / 'index.json.gz', {
        'snapshot_at': snapshot_at, 'previous_snapshot_at': snapshot.get('previous_snapshot_at'),
        'coverage': source_coverage, 'refresh_sources': snapshot.get('refresh_sources', {}),
        'filters': filter_options(), 'keys': list(filter_options()),
        'page_size': PAGE_SIZE, 'rows': items,
        'events': [{key: event[key] for key in ('id', 'program_id', 'name', 'at', 'kind')}
                   for event in events[:100]],
    })
    if snapshot_at:
        home_counts(destination, programs, snapshot_at)
    feed(events, destination / 'changes.xml')
    print(f'Published {len(items):,} records in {len(shards)} files and {len(events):,} recorded changes.')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--database', type=Path, default=DEFAULT_DATABASE)
    parser.add_argument('--destination', type=Path, default=Path(__file__).resolve().parent / 'docs')
    options = parser.parse_args()
    publish(options.database, options.destination)
