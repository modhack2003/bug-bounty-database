# Hermes Agent setup prompt

Copy this block into Hermes Agent.

```text
Install the read-only Scopefold catalog MCP for me in Hermes Agent. Carry out the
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

Identify the active Nous Research Hermes profile. In its config.yaml, merge NAME under
mcp_servers with command PY and args [SERVER]. The default profile normally uses
~/.hermes/config.yaml. Preserve existing tool selections. Use a new or reloaded Hermes
chat to discover the catalog tools.

Once registered, discover tools from this client and call catalog_status with {}.
Report the config location or registration, the returned captured_at and
program_count, and any restart or approval I still need to perform. Report a
standalone check and a verified in-client call separately.
```

[Client documentation](https://hermes-agent.nousresearch.com/docs/user-guide/features/mcp)
