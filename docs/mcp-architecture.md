# Catalog MCP architecture

The MCP runs on the same machine as the MCP host and reads the existing SQLite snapshot. It gives a researcher the provenance and policy notes for a program they already have in mind. It also reports aggregate snapshot coverage. The optional Bugcrowd tools read live data for an explicitly named public engagement.

```mermaid
flowchart LR
    Host["MCP client"] -->|"stdio"| Server["Catalog MCP"]
    Server -->|"fixed parameterized queries"| DB["SQLite snapshot (read-only)"]
    Server -->|"policy review and coverage"| Host
```

| Tool | Input | Result |
| --- | --- | --- |
| `catalog_status` | None | Snapshot timestamp, schema version, record count, and coverage by source |
| `catalog_filter_options` | None | Filter keys, types, and descriptions |
| `catalog_count` | Catalog filters | One aggregate total |
| `review_program_policy` | Exact program name or catalog ID, optional section and offset | One named program's recorded policy, disclosure terms, or test-account guidance, with source references |
| `bugcrowd_connection_status` | None | Optional Hacker API connection status |
| `bugcrowd_review_engagement` | Exact public catalog ID and Bugcrowd engagement UUID | Live status, safe harbor and scope counts beside stored catalog evidence |

## Runtime and data

- The MCP starts from the bundled database or a newer cached snapshot. It expands the active snapshot to a private temporary directory and opens read-only SQLite connections. A background updater verifies a newer published snapshot before activating it.
- Policy lookup uses literal, case-insensitive equality. Ambiguity returns a message asking for the exact catalog ID. Each response contains a fixed set of fields for review. Source and program URLs are reference links.
- Clients start the server directly over MCP stdio. The process accepts fixed catalog operations. The two opt-in Bugcrowd tools make HTTPS reads when called. The database stays read-only. The CLI continues to handle snapshot builds separately.
- The default server checks for updates on startup and on use after an hour has elapsed. Existing requests finish on the snapshot they opened. Use `--offline` to skip fetching, or `--database PATH` to pin a specific snapshot. The program's published policy supplies current terms.

## Verification

A local protocol smoke test starts the server from a different working directory, calls the catalog tools, and checks missing and literal-only lookups. Release checks run against the bundled catalog.

## Optional Bugcrowd reads

The setup wizard stores the token per local user. Existing clients keep their stdio registration. The connection check makes a one-row permission probe and discards the payload. For a named record, the server verifies the canonical public brief anonymously, then matches the supplied UUID and engagement code through the Hacker API. It returns selected metadata and counts alongside the snapshot. The token goes only to the official Hacker API. See the [setup guide](bugcrowd.md).
