# Set up the catalog MCP

The MCP supports policy review for a program you name and aggregate information about the local snapshot. Start with the [architecture](mcp-architecture.md) or give your setup assistant the [prompt for your client](../README.md#let-your-ai-agent-set-up-the-mcp).

## 1. Install and check it

Install [Python 3.11 or later](https://www.python.org/downloads/) on the machine that runs your MCP client. Clone the repository, or [download the ZIP](https://github.com/modhack2003/scopefold/archive/refs/heads/main.zip) and open a terminal in the extracted directory.

**Linux and macOS**

```sh
git clone https://github.com/modhack2003/scopefold.git
cd scopefold
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements-mcp.txt
.venv/bin/python scripts/check_mcp.py
```

**Windows PowerShell**

```powershell
git clone https://github.com/modhack2003/scopefold.git
Set-Location scopefold
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-mcp.txt
.\.venv\Scripts\python.exe scripts/check_mcp.py
```

Skip the clone and directory-change commands if you already opened the extracted repository. A successful check prints the bundled snapshot's record count.

## 2. Register the server in your client

Replace `/ABS/REPO` with the absolute path to the repository. Use the absolute path to `.venv\Scripts\python.exe` on Windows. In Windows JSON strings, use forward slashes or escape each backslash.

### Codex

```sh
codex mcp add bounty-catalog -- "/ABS/REPO/.venv/bin/python" "/ABS/REPO/catalog_mcp.py"
codex mcp list
```

Open or restart your Codex session and check `/mcp`. [Codex MCP documentation](https://learn.chatgpt.com/docs/extend/mcp?surface=cli)

### Claude Code

```sh
claude mcp add --transport stdio --scope local bounty-catalog -- "/ABS/REPO/.venv/bin/python" "/ABS/REPO/catalog_mcp.py"
claude mcp list
```

Run the registration from the workspace where you want the local entry. Check `/mcp` in Claude Code. [Claude Code MCP documentation](https://code.claude.com/docs/en/mcp)

### Google Antigravity and Cline

Merge the following entry into the client's existing `mcpServers` object. Keep the other entries.

```json
{
  "mcpServers": {
    "bounty-catalog": {
      "command": "/ABS/REPO/.venv/bin/python",
      "args": ["/ABS/REPO/catalog_mcp.py"]
    }
  }
}
```

- **Antigravity IDE** — In the agent panel, open **MCP Servers → Manage MCP Servers → View raw config**. Antigravity CLI also reads workspace `.agents/mcp_config.json`. [Antigravity MCP documentation](https://antigravity.google/docs/mcp)
- **Cline extension** — Open **MCP Servers → Configure MCP Servers** and merge the entry into the file it opens. [Cline MCP documentation](https://docs.cline.bot/mcp/mcp-overview)

### OpenCode

From the project that uses OpenCode, substitute the absolute interpreter and server paths.

```sh
opencode mcp add bounty-catalog -- "/ABS/REPO/.venv/bin/python" "/ABS/REPO/catalog_mcp.py"
opencode mcp list
```

If your release has an interactive add command, select a local server and use the same executable and argument. [OpenCode MCP documentation](https://opencode.ai/docs/mcp-servers/)

### Agent Zero

Open **Settings → MCP/A2A → External MCP Servers → Open** in a profile used for policy review. Use the `mcpServers` JSON example above and select **Apply now**. If Agent Zero runs in a container, install the server and its Python environment inside that container or in a volume available to it. Use paths as seen by the container. [Agent Zero MCP setup](https://github.com/agent0ai/agent-zero/blob/main/docs/guides/mcp-setup.md)

### OpenClaw

Run the registration on the OpenClaw Gateway host. The paths must be visible to the Gateway process.

```sh
openclaw mcp add bounty-catalog --command "/ABS/REPO/.venv/bin/python" --arg "/ABS/REPO/catalog_mcp.py"
openclaw mcp probe bounty-catalog
```

If you use tool profiles, enable access only for the profile you use for policy review. [OpenClaw MCP documentation](https://docs.openclaw.ai/tools/mcp)

### Other clients and custom agents

[Choose a client-specific prompt](../README.md#let-your-ai-agent-set-up-the-mcp) or [use the custom prompt](mcp-setup-prompt.md). For version-dependent clients, the prompt checks whether the installed build consumes external stdio servers. The command is the virtual environment’s Python executable and its argument is the absolute path to `catalog_mcp.py`.

## 3. Verify from your client

For aggregate counts by policy and scope criteria, use `catalog_filter_options` and `catalog_count`. [Catalog filter reference](catalog-filters.md)

Run `python3 catalog.py doctor --catalog-only` to verify the snapshot. Use the MCP virtual environment's interpreter for `catalog.py doctor` to verify SQLite and a real stdio handshake together.

Ask the client to call `catalog_status` and show its snapshot date and record count. Then try:

> Use `review_program_policy` for `independent:mozilla-client`. Show the official policy link, evidence level, and review date.

For a specific topic, call `review_program_policy` with `section` set to `policy`, `disclosure`, or `test_accounts`. For `policy`, follow `next_offset` to read additional captured excerpts when available.

If discovery fails, rerun `scripts/check_mcp.py` with the same interpreter configured in your client. Check that the interpreter and script paths are absolute and visible to the process starting the MCP. Running the server directly waits on stdin for protocol messages.

To use another local snapshot, append `--database` and the absolute path to a compatible SQLite file or compressed snapshot to the argument list. Restart the server after replacing the snapshot.

## Connect Bugcrowd

[Copy the Bugcrowd setup prompt](agent-prompts/bugcrowd.md) into your agent. If Scopefold is already registered, the [token wizard](bugcrowd.md) activates the connection for that same registration.
