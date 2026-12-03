# Public Bug Bounty Database

A portable SQLite snapshot of **3,886** public bug bounty and vulnerability disclosure records from HackerOne, Bugcrowd, and independent program directories. The compressed snapshot is roughly **750 KiB** and queries return small pages of JSON.

## Query the catalog

Use Python 3.9 or later. The tool uses the standard library and reads the bundled snapshot locally.

```sh
python3 catalog.py stats
python3 catalog.py search --reward monetary --evidence official_policy_available --limit 10
python3 catalog.py search --platform bugcrowd --reward monetary --scope mobile --min-bounty 1000 --limit 10
python3 catalog.py search --help
```

Use `next_offset` from the response with `--offset` for the next page. To inspect one record, pass its returned `id` to `python3 catalog.py show`. The full record includes policy markers, scope breakdowns, rewards, account requirements, and source references. The `sources` command lists the catalog's source references and provenance.

## Review a shortlist

Official links provide the current program policy, exact assets and exclusions, and any applicable account access instructions. Scope counts describe published rows. The `evidence_level` field distinguishes owner or platform evidence from community-directory candidates. Review policies before deciding whether and how to participate.

## Refresh the snapshot

Rebuild the indexed database from a newer compatible catalog JSON.

```sh
python3 catalog.py build /path/to/Public_Bug_Bounty_Database.json
python3 catalog.py stats
```

The snapshot records the original capture and update dates. For direct SQL access, decompress `data/catalog.sqlite3.gz` and open the SQLite file.
