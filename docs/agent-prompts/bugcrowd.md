# Bugcrowd setup prompt for your AI agent

Copy the block below into your coding agent. Use the same computer, container, and OS user that launches the Scopefold MCP.

```text
Install or update Scopefold and connect the optional Bugcrowd Hacker API in my
current MCP client. Do the installation and MCP registration yourself. Put no
token in the conversation, MCP config, shell arguments, or command history.

1. Identify this MCP client and the user and machine or container that start its
   stdio servers. Find the Scopefold installation it already uses, if any. Use
   the official repository https://github.com/modhack2003/scopefold. If the
   checkout is clean, update only with a fast-forward. If it contains local
   work, preserve it and use a separate persistent checkout. Ensure
   docs/bugcrowd.md and bugcrowd_api.py exist after updating.

2. Create or reuse the checkout's Python 3.11+ virtual environment. With its
   absolute Python executable, install requirements-mcp.txt and run
   scripts/check_mcp.py. Resolve setup errors before continuing.

3. Inspect the existing MCP registration. Keep it when it points to the working
   checkout. Otherwise register the absolute venv Python executable and the
   absolute catalog_mcp.py argument through the client's CLI or supported
   configuration tool. For Codex use the recipe in docs/agent-prompts/codex.md.
   For Claude Code or another client use its dedicated prompt linked in README,
   or the documented local stdio recipe for the installed version. If a client
   supports configuration only via a settings file, merge the Scopefold entry
   programmatically and verify it. Preserve unrelated entries. Never ask me
   to edit a config file. Refresh MCP discovery and call catalog_status.

4. Run catalog.py bugcrowd check with the venv interpreter. If it succeeds,
   continue. If a token is missing or rejected, give me the exact wizard
   command with the resolved Python and catalog.py paths and the credentials
   URL https://bugcrowd.com/settings/api_credentials. Ask me to create a token
   with only read:engagement_list and an expiry, then paste its full value into
   the hidden wizard prompt in my own local terminal. The wizard command ends
   in "catalog.py bugcrowd setup". Do not run it in a tool terminal, inspect the
   stored token, or ask me for the token. Wait for my confirmation only.

5. Run catalog.py doctor --bugcrowd and call bugcrowd_connection_status with {}
   from this client's MCP tools. Report the CLI and the in-client results
   separately. If the process needs a restart or Bugcrowd denies account
   access, tell me the exact remaining step. Leave the offline catalog usable
   if I skip Bugcrowd. Finish by explaining that an explicitly named public
   program can be reviewed with bugcrowd_review_engagement and its exact IDs.
```

[Configuration and troubleshooting guide](../bugcrowd.md)
