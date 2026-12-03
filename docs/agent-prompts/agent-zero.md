# Agent Zero setup prompt

Copy this block into Agent Zero.

```text
Install the read-only Scopefold catalog MCP for me in Agent Zero. Carry out the setup
using your shell and configuration tools.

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

Work in the persistent runtime that starts external MCP processes. If Agent Zero runs
in Docker, create the checkout and interpreter at paths visible inside that container.
Use Settings → MCP/A2A → External MCP Servers for the active profile, or the
documented equivalent in this build. Merge NAME under mcpServers with command PY and
args [SERVER]. Apply the settings and rediscover the tools.

Once registered, discover tools from this client and call catalog_status with {}.
Report the config location or registration, the returned captured_at and
program_count, and any restart or approval I still need to perform. Report a
standalone check and a verified in-client call separately.
```

[Client documentation](https://github.com/agent0ai/agent-zero/blob/main/docs/guides/mcp-setup.md)
