"""Verify freshness, publishing and a safe switch between local snapshots."""

from datetime import datetime, timezone
import gzip
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic, sleep
import unittest
from unittest.mock import patch
from xml.etree import ElementTree

from catalog import DEFAULT_DATABASE, build, open_catalog
from catalog_review import metadata, records
from refresh_catalog import collect, stage
from snapshot_sync import SnapshotManager, download_snapshot


class SnapshotTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        baseline = self.root / 'baseline.json'
        with open_catalog(DEFAULT_DATABASE) as conn:
            info = metadata(conn)
            item = next(records(conn))
        self.old = self.root / 'old.sqlite3.gz'
        self.new = self.root / 'new.sqlite3.gz'
        info.update(programs=[item], program_count=1, updated_at='2026-12-05T00:00:00Z')
        baseline.write_text(json.dumps(info), encoding='utf-8')
        build(baseline, self.old)
        item['policy']['safe_harbor'] = 'fixture-change'
        info['updated_at'] = '2026-12-07T00:00:00Z'
        baseline.write_text(json.dumps(info), encoding='utf-8')
        build(baseline, self.new, previous=self.old)

    def test_running_catalog_switches_and_handles_interrupted_download(self):
        work = self.root / 'runtime'
        work.mkdir()
        cache = self.root / 'cache.sqlite3.gz'
        live = SnapshotManager(self.old, work, cache=cache)
        with open_catalog(live.path) as conn:
            self.assertEqual(metadata(conn)['updated_at'], '2026-12-05T00:00:00Z')
        manifest = stage(self.new, self.root / 'site', self.old)
        with (patch('snapshot_sync.read_manifest', return_value=manifest),
              patch('snapshot_sync.download_snapshot', side_effect=OSError('interrupted'))):
            live.refresh()
        self.assertEqual(live.check_state, 'failed')
        self.assertFalse(cache.exists())
        with (patch('snapshot_sync.read_manifest', return_value=manifest),
              patch('snapshot_sync.download_snapshot', return_value=self.new.read_bytes())):
            live.next_check = 0
            live.check_if_due()
            deadline = monotonic() + 3
            while live.updating and monotonic() < deadline:
                sleep(0.01)
        self.assertEqual(live.check_state, 'updated')
        with live.connection() as conn:
            self.assertEqual(metadata(conn)['updated_at'], manifest['snapshot_at'])
            self.assertEqual(next(records(conn))['policy']['safe_harbor'], 'fixture-change')
        offline_work = self.root / 'offline-runtime'
        offline_work.mkdir()
        offline = SnapshotManager(self.old, offline_work, cache=cache, online=False)
        self.assertEqual(offline.origin, 'cache')

    def test_manifest_rejects_bad_checksum(self):
        manifest = stage(self.new, self.root / 'site')
        with patch('snapshot_sync.fetch', return_value=b'broken'):
            with self.assertRaisesRegex(ValueError, 'checksum'):
                download_snapshot(manifest)

    def test_explorer_and_rss_share_a_snapshot(self):
        destination = self.root / 'site'
        manifest = stage(self.new, destination)
        with gzip.open(destination / 'catalog-data' / 'index.json.gz', 'rt') as source:
            index = json.load(source)
        self.assertEqual(manifest['snapshot_at'], index['snapshot_at'])
        self.assertEqual(index['events'][0]['kind'], 'updated')
        item = ElementTree.parse(destination / 'changes.xml').find('./channel/item')
        self.assertEqual(item.findtext('guid'), index['events'][0]['id'])

    def test_source_failure_keeps_previous_rows_and_retries(self):
        output = self.root / 'retained.sqlite3.gz'
        now = datetime(2026, 12, 8, tzinfo=timezone.utc)
        with (patch('refresh_catalog.hackerone', return_value=({}, 0)),
              patch('refresh_catalog.bugcrowd', side_effect=OSError('unavailable')),
              patch('refresh_catalog.independent', return_value=({}, 0))):
            self.assertTrue(collect(self.new, output, now=now))
        with open_catalog(output) as conn:
            info = metadata(conn)
            self.assertEqual(len(list(records(conn))), 1)
            self.assertEqual(info['refresh_sources']['bugcrowd_directory']['status'], 'failed')
            self.assertIsNone(info['refresh_sources']['bugcrowd_directory'].get('last_success_at'))


if __name__ == '__main__':
    unittest.main()
