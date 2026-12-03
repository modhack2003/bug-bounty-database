# Cline setup prompt

Copy this block into Cline.

```text
Install the read-only Scopefold catalog MCP for me in Cline. Carry out the setup using
your shell and configuration tools.

Use the host that starts this client’s MCP processes. Clone
https://github.com/modhack2003/scopefold.git into a persistent user directory, or
reuse its existing checkout. Use Python 3.11+ to create or reuse .venv there. From
that checkout, use its Python to run -m pip install -r requirements-mcp.txt and then
scripts/check_mcp.py. Resolve any install error before registering.

Use PY for the absolute venv interpreter (.venv/bin/python or
.venv/Scripts/python.exe), SERVER for the absolute path to catalog_mcp.py, and NAME
for bounty-catalog. Substitute the actual values and quote paths as needed. Reuse a
matching entry. If that name is already used for something else, pick a free name.
Preserve other settings.

Identify whether I am using Cline CLI or the editor extension. For a CLI that
advertises scripted registration, run cline mcp add NAME --yes -- PY SERVER. For the
extension, find its active Configure MCP Servers settings file and merge NAME into
mcpServers with command PY and args [SERVER]. Preserve tool approval preferences and
refresh the Cline MCP panel.

Once registered, discover tools from this client and call catalog_status with {}.
Report the config location or registration, the returned captured_at and
program_count, and any restart or approval I still need to perform. Report a
standalone check and a verified in-client call separately.
```

[Client documentation](https://docs.cline.bot/mcp/mcp-overview)
