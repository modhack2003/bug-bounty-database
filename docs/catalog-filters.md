# Compare programs with catalog filters

The catalog has 36 filters. Use them to compare published policies, scope summaries, and participation requirements. The CLI displays matching program records. The MCP returns the number of records matching a set of filters.

## CLI

List the filter keys, types, and operators. Pass keys as flags with hyphens in place of underscores.

```sh
python3 catalog.py filters
python3 catalog.py search --help
```

Compare Bugcrowd listings with an official reward indication and a documented account-access method.

```sh
python3 catalog.py search --platform bugcrowd --official-reward true --account-documented true --limit 10
```

Review programs by policy publication date and the number of published in-scope rows.

```sh
python3 catalog.py search --platform bugcrowd --policy-published-after 2026-01-01 --min-scope-entries 1 --max-scope-entries 10 --limit 10
```

## Filter reference

| Criteria | New CLI flags |
| --- | --- |
| Program administration | `--industry`, `--reporting-channel`, `--triage-active`, `--min-response-efficiency` |
| Account and disclosure | `--account-documented`, `--disclosure` |
| Policy freshness | `--policy-reviewed-after`, `--policy-reviewed-before`, `--policy-published-after`, `--policy-published-before` |
| Scope evidence | `--scope-summary-status`, `--scope-checked-after`, `--scope-checked-before` |
| Scope size | `--min-scope-entries`, `--max-scope-entries`, `--min-excluded-entries`, `--max-excluded-entries` |
| Payout and recognition | `--official-reward`, `--max-bounty`, `--reward-currency`, `--offers-swag`, `--bounty-splitting` |

The original platform, program type, status, reward, evidence, policy review, account, safe harbor, scope category, policy rule, policy topic, language, publisher country, and minimum bounty filters remain available through `filters`.

- Filters combine with AND. Missing values stay unknown and are excluded when filtering on the field. Boolean filters accept `true` or `false`.
- Dates use `YYYY-MM-DD`. Date bounds are inclusive and use the calendar date in the recorded timestamp. Publication dates refer to the policy, while check dates reflect when a source was reviewed.
- Scope sizes count rows in published scope summaries. The same domain can appear in multiple rows, and some rows describe non-domain assets.
- Bounty bounds apply to the listed maximum payout. The threshold defaults to USD. Use `--reward-currency` for another currency or to filter on currency alone.
- The snapshot has no reliable researcher counts, program launch dates, unique domain totals, or verified technology inventories. Scope categories and policy dates retain their documented meanings.

## MCP

Call `catalog_filter_options` for the accepted keys, then pass a `filters` object to `catalog_count`. Use underscores in keys. An empty object gives the full catalog count.

```json
{
  "filters": {
    "platform": "bugcrowd",
    "official_reward": true,
    "account_documented": true
  }
}
```

For policy details about a program you name, use `review_program_policy`. For installation, see the [MCP setup guide](mcp-setup.md).
