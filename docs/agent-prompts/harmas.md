# Harmas Agent setup prompt

Copy this block into Harmas Agent.

```text
Install the read-only Scopefold catalog MCP for me in Harmas Agent. Carry out the
setup using your shell and configuration tools.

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

Identify the installed product from its executable or package metadata. If it is Nous
Research Hermes Agent, use the active Hermes profile config.yaml and merge NAME under
mcp_servers with command PY and args [SERVER]. For a distinct product named Harmas,
inspect its own MCP help or settings for an external stdio server; use the documented
entry and paths on that runtime. Report the exact product and version you identified.
If it lacks a stdio client, report the blocker.

Once registered, discover tools from this client and call catalog_status with {}.
Report the config location or registration, the returned captured_at and
program_count, and any restart or approval I still need to perform. Report a
standalone check and a verified in-client call separately.
```
