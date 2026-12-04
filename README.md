<h1>
  <a href="https://modhack2003.github.io/scopefold/">
    <picture>
      <source media="(max-width: 640px) and (prefers-reduced-motion: no-preference)" srcset="https://raw.githubusercontent.com/modhack2003/scopefold/main/assets/scopefold-mobile.gif">
      <source media="(max-width: 640px)" srcset="https://raw.githubusercontent.com/modhack2003/scopefold/main/assets/scopefold-mobile.png">
      <source media="(prefers-reduced-motion: no-preference)" srcset="https://raw.githubusercontent.com/modhack2003/scopefold/main/assets/scopefold-wide.gif">
      <img src="assets/scopefold-cover.svg" width="100%" alt="Explore Scopefold, the public bug bounty catalog. 3,886 records from HackerOne, Bugcrowd and independent directories.">
    </picture>
  </a>
</h1>

One dot per record. Browse published policies, compare programs, or take the SQLite catalog offline.

<p>
  <a href="https://modhack2003.github.io/scopefold/"><img src="assets/link-explore.svg" alt="Explore coverage in WebGL" width="198"></a>
  <a href="docs/catalog-filters.md"><img src="assets/link-filters.svg" alt="Read the catalog filter reference" width="157"></a>
  <a href="docs/mcp-setup.md"><img src="assets/link-mcp.svg" alt="Set up your MCP client" width="151"></a>
</p>

| [Browse programs](https://modhack2003.github.io/scopefold/explore.html) | [Source coverage](https://modhack2003.github.io/scopefold/explore.html#report) | [Change feed](https://modhack2003.github.io/scopefold/changes.xml) |
| --- | --- | --- |

Open a program to review its policy, scope evidence and account instructions. Select up to three to compare or export a shortlist. Your watchlist stays in your browser.

## Let your AI agent set up the MCP

Choose the client you are using, copy its prompt, and paste it into that client. The prompt covers download, installation, registration, and a live catalog check.

[Codex](docs/agent-prompts/codex.md) · [Claude Code](docs/agent-prompts/claude-code.md) · [Google Antigravity](docs/agent-prompts/antigravity.md)<br>
[OpenCode](docs/agent-prompts/opencode.md) · [PentestCode](docs/agent-prompts/pentestcode.md) · [Agent Zero](docs/agent-prompts/agent-zero.md)<br>
[Decepticon](docs/agent-prompts/decepticon.md) · [ARTEX](docs/agent-prompts/artex.md) · [Cline](docs/agent-prompts/cline.md)<br>
[Harmas Agent](docs/agent-prompts/harmas.md) · [Hermes Agent](docs/agent-prompts/hermes.md) · [OpenClaw](docs/agent-prompts/openclaw.md)<br>
[GitHub Copilot in VS Code](docs/agent-prompts/copilot-vscode.md) · [Cursor](docs/agent-prompts/cursor.md) · [Gemini CLI](docs/agent-prompts/gemini-cli.md)<br>

[Custom agent prompt](docs/mcp-setup-prompt.md) · [Manual setup](docs/mcp-setup.md)

## Connect a Bugcrowd token

Use the same Scopefold MCP to check a public Bugcrowd engagement against the catalog snapshot. Copy the setup prompt into your coding agent to install, register, and verify the connection. Enter the token once in your own terminal using the hidden setup prompt.

[Copy the agent setup prompt](docs/agent-prompts/bugcrowd.md) · [Bugcrowd setup guide](docs/bugcrowd.md)

## Catalog updates

Scopefold checks public directory sources every 48 hours. A running MCP checks for a new snapshot in the background and keeps serving its local copy while downloading. Open [source coverage](https://modhack2003.github.io/scopefold/explore.html#report) to see the last successful check by source. [Refresh and recovery guide](docs/snapshot-maintenance.md)

## Run your first query

```sh
git clone https://github.com/modhack2003/scopefold.git
cd scopefold
python3 catalog.py search --name Mozilla --evidence official_policy_available --limit 1
```

Requires [Python 3.9+](https://www.python.org/downloads/). On Windows, use `py -3`. You can also [download the ZIP](https://github.com/modhack2003/scopefold/archive/refs/heads/main.zip), extract it, and run the query from the folder containing `catalog.py`.

## How an agent reads the catalog

On startup, your MCP client launches `catalog_mcp.py` over stdio. The server unpacks the bundled snapshot once and opens SQLite read-only. The client discovers the tools, then uses one to answer your question.

<picture>
  <source media="(max-width: 640px) and (prefers-reduced-motion: no-preference)" srcset="https://raw.githubusercontent.com/modhack2003/scopefold/main/assets/workflow-mobile.gif">
  <source media="(max-width: 640px)" srcset="https://raw.githubusercontent.com/modhack2003/scopefold/main/assets/workflow-mobile.png">
  <source media="(prefers-reduced-motion: no-preference)" srcset="https://raw.githubusercontent.com/modhack2003/scopefold/main/assets/workflow.gif">
  <img src="assets/workflow.png" width="100%" alt="A researcher asks how many Bugcrowd listings there are. The agent calls catalog_count with the Bugcrowd filter. Scopefold queries SQLite read-only and returns a total of 519. The agent reports that count.">
</picture>

<details>
<summary><strong>Follow a different request</strong></summary>

| Ask the agent | MCP tool | Where the answer comes from |
| --- | --- | --- |
| When was this snapshot taken? | `catalog_status` | SQLite snapshot metadata |
| Which filters can I use? | `catalog_filter_options` | Filter definitions built into the catalog |
| How many listings match these filters? | `catalog_count` | A filtered count in SQLite |
| What policy is recorded for this program? | `review_program_policy` | The record for that exact name or ID, with source references when available |

</details>

<details>
<summary><strong>See the data sources and CLI path</strong></summary>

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

</details>

| What you need | Where to go |
| --- | --- |
| Read a complete record | `python3 catalog.py show independent:mozilla-client` |
| Check snapshot coverage and provenance | `python3 catalog.py stats` · `python3 catalog.py sources` |
| Connect an assistant | [Client setup](docs/mcp-setup.md) · [Choose an agent prompt](#let-your-ai-agent-set-up-the-mcp) · [Server design](docs/mcp-architecture.md) |
| Open the database in a SQL editor | [Download SQLite](https://github.com/modhack2003/scopefold/raw/refs/heads/main/data/catalog.sqlite3.gz) and decompress it |

<details>
<summary><strong>How to read the records</strong></summary>

A community listing can lack an owner-reviewed policy. Check the linked policy and scope for current terms. Scope counts measure published rows. Reward bounds use the listed maximum and currency. A missing account method is recorded as `unknown`.

Search results include `total`, `programs`, and `next_offset`. Pass the returned offset with `--offset` for the next page.

</details>

<details>
<summary><strong>Build from a newer JSON snapshot</strong></summary>

```sh
python3 catalog.py --database updated.sqlite3.gz build New_Snapshot.json --previous data/catalog.sqlite3.gz
python3 catalog.py --database updated.sqlite3.gz stats
python3 publish_catalog.py --database updated.sqlite3.gz
```

</details>

[Snapshot maintenance and evidence format](docs/snapshot-maintenance.md)
