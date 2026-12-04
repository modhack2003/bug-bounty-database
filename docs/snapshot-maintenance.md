# Refresh the catalog and change feed

Build a new snapshot from normalized program JSON, pointing to the previously published SQLite file. The UTC offset in the new capture or update timestamp must be present. The timestamp must be later than the previous snapshot's.

```sh
python3 catalog.py --database next.sqlite3.gz build New_Snapshot.json --previous data/catalog.sqlite3.gz
python3 catalog.py --database next.sqlite3.gz doctor --catalog-only
python3 publish_catalog.py --database next.sqlite3.gz
```

Review the changes in `docs/catalog-data/` and `docs/changes.xml`. Publish them together with the new `data/catalog.sqlite3.gz`. If the new capture revisits the same program IDs, those IDs and their history carry forward. When a program's source ID changes, supply `previous_id` in the incoming record. Scopefold retains the canonical ID and indexes the incoming ID as an alias. Profiles link any other records with the same policy URL. Missing programs are recorded as absent from the new capture.

## Add evidence

The initial snapshot preserves its original capture date. Reviewed supplemental evidence carries a separate review date. The [Mozilla example](../data/policy-evidence.json) is a reviewed policy summary with its source link.

Pass `--evidence data/policy-evidence.json` when building with curated additions. The file is keyed by incoming catalog ID.

| Field | Accepted evidence |
| --- | --- |
| `policy.sections` | List of reviewed excerpts or summaries, each with `title`, `text`, `url`, and `checked_at`. Include text you have permission to redistribute. |
| `scope.published_entries` | List of published rows with `value`, `status` (`in_scope` or `out_of_scope`), and `type`. A hostname count uses entries typed `domain`, `url`, or `wildcard`. Set `scope.published_entries_status` to `complete` when the captured list is complete. |
| `test_accounts.summary` | Published instructions for requesting or creating a test account. Link to the owner instructions. |
| `published.technologies` and `published.launch_date` | Owner-published labels and an ISO launch date. Supply `published.source_url` and `published.checked_at`. |
| `published.participation` | Owner-published `count` and `period`. Supply the corresponding `published.source_url` and `published.checked_at`. |

The bundled snapshot is the comparison baseline. It has no historical changes yet. Import a genuinely newer capture with `--previous` to populate the change feed. Source report totals describe the source-reported input rows, linked catalog records, and documented collection outcomes. Unknown outcomes are left blank in exports.

## Preview locally

```sh
python3 -m http.server 8000 --directory docs
```

Open [the explorer](http://localhost:8000/explore.html). It uses the browser's gzip decompressor to load the search index and downloads policy records in small batches when opened.
