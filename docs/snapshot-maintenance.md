# Refresh the catalog and change feed

## Scheduled publishing

[Refresh Scopefold catalog](https://github.com/modhack2003/scopefold/actions/workflows/catalog-refresh.yml) runs every six hours and fetches a source when its last successful check is at least 48 hours old. For an immediate check, select **Run workflow** and enable **force**. GitHub can delay schedules. The job builds the SQLite snapshot, explorer, and RSS from the same input and deploys them together to GitHub Pages. The GitHub Pages publishing branch is `main`. When selecting a custom publishing source in repository settings, choose **GitHub Actions**.

| Source | What the refresh updates |
| --- | --- |
| HackerOne | Program names, listing state, and reward indicators from the public community directory feed |
| Bugcrowd | Program names, listing state, and listed payout ranges from the public directory |
| Independent | Disclose.io policy links, reported reward and safe-harbor metadata where applicable |

A check records its own timestamp. Policy review dates retain their original meaning. Collectors carry forward existing records when rows are absent or a source check fails. Refreshes preserve owner-reviewed policy text and existing scope evidence. The public pipeline uses anonymous sources. The optional Bugcrowd token stays on the MCP host.

## Client refresh and rollback

The default MCP downloads `catalog-snapshot.json` from the Scopefold Pages site, validates the checksum, schema, row count, and SQLite integrity, then activates the database. The last verified compressed copy is cached outside the checkout and works across restarts. `catalog_status` shows the active snapshot, its age, and the last update check. Use `--offline` to skip network checks or `--database PATH` to use an explicitly selected file. An interrupted download leaves the active snapshot available.

For local checks, run `python3 -m unittest scripts.test_snapshot_sync`. To preview a deployment without collecting data, run `python3 refresh_catalog.py --destination _site --stage-only` and serve `_site` over HTTP.

## Manual snapshot build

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
