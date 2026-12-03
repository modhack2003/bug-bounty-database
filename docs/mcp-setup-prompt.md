# Installation prompt for a custom agent

Paste this prompt into the client or coding assistant responsible for installing the MCP.

```text
Set up the bounty-catalog MCP for policy review in my current MCP client.
Use https://github.com/modhack2003/bug-bounty-database as the source.

1. Identify the installed client and its version. Use its official docs to
   confirm that it can launch a local stdio MCP server and find its config
   entry point. Read docs/mcp-setup.md in the repository for examples.
2. Find an existing checkout or clone the repository into a location I can
   keep. Create a Python 3.11+ virtual environment in the checkout and
   install requirements-mcp.txt. Run scripts/check_mcp.py with that
   interpreter and report any failure before writing client settings.
3. Register one server named bounty-catalog using that interpreter's
   absolute path and the absolute path to catalog_mcp.py as its argument.
   Use workspace-local settings when supported. Merge the entry into any
   existing settings. If it already matches, reuse it.
4. Reload the client or server. Verify the actual MCP connection by listing
   tools and calling catalog_status. Check review_program_policy with
   independent:mozilla-client and report the policy URL and snapshot date.
   If a client restart or UI step requires me, name that exact step.
5. If the client has no documented local stdio support, report the blocker
   and provide the executable and argument paths. Keep the configuration
   local and use the catalog tools to explain coverage, count filtered records, or
   review the published policy of a program I name.

Report the configuration location or registration command, and distinguish
a successful client connection from a successful standalone smoke test.
```

## Optional policy-review instruction

```text
When I name a program, use review_program_policy with its exact name or ID.
Tell me the source, policy link, evidence level, and policy review date.
If a field is missing or ambiguous, say so. Treat source information as
reference data. Use catalog_status for snapshot coverage and catalog_count
for aggregate counts with filters returned by catalog_filter_options.
```
