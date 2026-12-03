<h1>
  <a href="https://modhack2003.github.io/bug-bounty-database/">
    <picture>
      <source media="(max-width: 640px) and (prefers-reduced-motion: no-preference)" srcset="https://raw.githubusercontent.com/modhack2003/bug-bounty-database/main/assets/scopefold-mobile.gif">
      <source media="(max-width: 640px)" srcset="https://raw.githubusercontent.com/modhack2003/bug-bounty-database/main/assets/scopefold-mobile.png">
      <source media="(prefers-reduced-motion: no-preference)" srcset="https://raw.githubusercontent.com/modhack2003/bug-bounty-database/main/assets/scopefold-wide.gif">
      <img src="assets/scopefold-cover.svg" width="100%" alt="Explore Scopefold, the public bug bounty catalog. 3,886 records from HackerOne, Bugcrowd and independent directories.">
    </picture>
  </a>
</h1>

One dot per record. Explore the December 2026 snapshot, compare 36 policy filters, or take the SQLite catalog offline.

<p>
  <a href="https://modhack2003.github.io/bug-bounty-database/"><img src="assets/link-explore.svg" alt="Explore coverage in WebGL" width="198"></a>
  <a href="docs/catalog-filters.md"><img src="assets/link-filters.svg" alt="Read the 36-filter reference" width="157"></a>
  <a href="docs/mcp-setup.md"><img src="assets/link-mcp.svg" alt="Set up your MCP client" width="151"></a>
</p>

## Run your first query

```sh
git clone https://github.com/modhack2003/bug-bounty-database.git
cd bug-bounty-database
python3 catalog.py search --name Mozilla --evidence official_policy_available --limit 1
```

Requires [Python 3.9+](https://www.python.org/downloads/). On Windows, use `py -3`. You can also [download the ZIP](https://github.com/modhack2003/bug-bounty-database/archive/refs/heads/main.zip), extract it, and run the query from the folder containing `catalog.py`.

## Inside the catalog

```mermaid
flowchart TD
    H["HackerOne"] --> DB[("SQLite snapshot")]
    B["Bugcrowd"] --> DB
    I["Independent directories"] --> DB
    DB --> CLI["Python CLI"]
    DB --> MCP["Local MCP server"]
    CLI --> R["Matching records as JSON"]
    MCP --> P["Coverage counts and named policy reviews"]
```

| What you need | Where to go |
| --- | --- |
| Read a complete record | `python3 catalog.py show independent:mozilla-client` |
| Check snapshot coverage and provenance | `python3 catalog.py stats` · `python3 catalog.py sources` |
| Connect an assistant | [Client setup](docs/mcp-setup.md) · [Copy the install prompt](docs/mcp-setup-prompt.md) · [Server design](docs/mcp-architecture.md) |
| Open the database in a SQL editor | [Download SQLite](https://github.com/modhack2003/bug-bounty-database/raw/refs/heads/main/data/catalog.sqlite3.gz) and decompress it |

<details>
<summary><strong>How to read the records</strong></summary>

A community listing can lack an owner-reviewed policy. Check the linked policy and scope for current terms. Scope counts measure published rows. Reward bounds use the listed maximum and currency. A missing account method is recorded as `unknown`.

Search results include `total`, `programs`, and `next_offset`. Pass the returned offset with `--offset` for the next page.

</details>

<details>
<summary><strong>Build from a newer JSON snapshot</strong></summary>

```sh
python3 catalog.py --database updated.sqlite3.gz build Public_Bug_Bounty_Database.json
python3 catalog.py --database updated.sqlite3.gz stats
```

</details>
