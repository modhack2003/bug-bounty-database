# Public Bug Bounty Database

Search public bug bounty and vulnerability disclosure programs from your terminal. The catalog runs offline and returns JSON. Each result links to the program policy and scope so you can check the current terms.

[Quick start](#quick-start) · [Search examples](#search-examples) · [Download the database](https://raw.githubusercontent.com/modhack2003/bug-bounty-database/main/data/catalog.sqlite3.gz) · [View the Python CLI](catalog.py)

![Snapshot from 3 December 2026. Of 3,886 records, 450 are from HackerOne, 519 from Bugcrowd, and 2,917 from independent directories.](assets/catalog-coverage.svg)

## Quick start

You need [Python 3.9 or later](https://www.python.org/downloads/). The repository includes the compressed SQLite database and the query tool. Python’s standard library handles the rest.

**With Git**, clone the repository and run your first search.

```sh
git clone https://github.com/modhack2003/bug-bounty-database.git
cd bug-bounty-database
python3 catalog.py search --name Mozilla --evidence official_policy_available --limit 1
```

**With a ZIP**, [download the repository](https://github.com/modhack2003/bug-bounty-database/archive/refs/heads/main.zip), extract it, and open a terminal in the folder containing `catalog.py`. Run the same search there. On Windows, use `py -3` in place of `python3`.

The example returns `independent:mozilla-client` in this snapshot. Use that ID to open the full record, including reward information, policy notes, account requirements, and sources.

```sh
python3 catalog.py show independent:mozilla-client
```

## Search examples

| To find | Run |
| --- | --- |
| Paid programs with an official policy available | `python3 catalog.py search --reward monetary --evidence official_policy_available --limit 10` |
| Bugcrowd mobile programs with a listed maximum of at least USD 1,000 | `python3 catalog.py search --platform bugcrowd --scope mobile --min-bounty 1000 --currency USD` |
| Programs on HackerOne with documented self-registration | `python3 catalog.py search --platform hackerone --account self_registration` |
| Snapshot date and field coverage | `python3 catalog.py stats` |
| Directory and policy sources | `python3 catalog.py sources` |

Filters combine. Use the [36-filter reference](docs/catalog-filters.md) or run `python3 catalog.py filters`. Each search returns `total`, `programs`, and `next_offset`. Pass the returned offset with `--offset` to read the next page. A value of `null` marks the end.

## Use the catalog from an MCP client

The local MCP server provides snapshot coverage and policy review for a named program. It uses the bundled SQLite database over stdio.

[Setup by client](docs/mcp-setup.md) · [Architecture](docs/mcp-architecture.md) · [Installation prompt](docs/mcp-setup-prompt.md)

## Reading a result

- **Rewards** — `reward_max` is the listed maximum in `reward_currency`. An individual finding’s payout depends on the program and its rules.
- **Evidence** — `official_policy_available` means an official brief or owner overview was reviewed. A `community_candidate` still needs confirmation from the owner.
- **Scope and accounts** — Scope counts describe published entries. Check `scope_url` for the exact assets and exclusions. An `unknown` account mode means the catalog has no documented access method.

<details>
<summary><strong>Open the database in SQLite</strong></summary>

The bundled [SQLite snapshot](data/catalog.sqlite3.gz) is about 750 KiB compressed. The Python CLI opens it automatically. For a SQL editor, extract `catalog.sqlite3.gz` with a gzip-compatible utility, then open `catalog.sqlite3`. The `program` table contains the searchable fields and full JSON records, `tag` stores filters, and `metadata` holds the snapshot details.

</details>

<details>
<summary><strong>Build from a newer JSON snapshot</strong></summary>

Given a compatible catalog JSON, build a separate copy and inspect its coverage before replacing your working snapshot.

```sh
python3 catalog.py --database updated.sqlite3.gz build Public_Bug_Bounty_Database.json
python3 catalog.py --database updated.sqlite3.gz stats
```

</details>
