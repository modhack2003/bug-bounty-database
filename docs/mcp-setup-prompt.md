# Custom agent setup prompt

For a named client, [choose its dedicated prompt](../README.md#let-your-ai-agent-set-up-the-mcp).

Copy this block into the coding agent that can configure your MCP client. It works from a fresh checkout or an existing installation.

```text
Install Scopefold in my current MCP client and verify that the client can use it.
The source repository is https://github.com/modhack2003/scopefold.

1. Identify this client, its version, and the machine or container where it
   launches MCP servers. Check docs/mcp-setup.md for its setup recipe. For
   a custom client or fork, confirm local stdio support and the configuration
   format in its installed help or official docs.

2. Reuse an existing Scopefold checkout, including one under its former
   directory name. Otherwise clone the public repository into a persistent
   directory on the MCP host. Use Python 3.11+ to create or reuse a .venv
   there. From the repository root, run these with the venv's interpreter:
     python -m pip install -r requirements-mcp.txt
     python scripts/check_mcp.py
   On Windows that interpreter is .venv/Scripts/python.exe. On macOS and
   Linux it is .venv/bin/python. Resolve a failed check before registration.

3. Inspect existing MCP registrations. Reuse a working entry for this server.
   For a new entry use the name bounty-catalog, transport stdio, the absolute
   venv Python executable as the command, and the absolute catalog_mcp.py path
   as its sole argument. Use paths visible to the MCP host. Prefer the native
   registration command or merge just this entry into the client's settings.
   Preserve unrelated settings. If this name belongs to a different server,
   leave that entry in place and use an available name for Scopefold.

4. Reload the registration and use the client's own MCP tools to list the
   server's tools and call catalog_status with {}. Report program_count and
   captured_at exactly as returned. As a second check, call catalog_count
   with {"filters": {}} and confirm its total equals program_count.

5. Report the client, registration name, and config location or command.
   Give the standalone smoke-test result and the client tool-call result
   separately. If a restart, approval, or unsupported transport prevents
   a client call, report the exact remaining step and mark it unverified.
```

## Try a policy lookup

```text
Use review_program_policy for independent:mozilla-client. Show the official
policy link, evidence level, and review date. Use catalog_filter_options
to show which criteria are available for aggregate comparisons.
```
