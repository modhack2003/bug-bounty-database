"""Discover and exercise the catalog tools over a real stdio connection."""

import argparse
import asyncio
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory



def payload(result):
    data = result.model_dump(by_alias=True)
    if data["isError"]:
        raise RuntimeError(f"MCP tool call failed: {result.content}")
    if data.get("structuredContent") is not None:
        return data["structuredContent"]
    return json.loads(result.content[0].text)


async def check(server_python: str, database=None) -> None:
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client
    server = Path(__file__).resolve().parents[1] / "catalog_mcp.py"
    args = [str(server), "--offline"]
    database_path = database or server.parent / "data" / "catalog.sqlite3.gz"
    args += ["--database", str(database_path.resolve())]
    with TemporaryDirectory() as working_directory:
        parameters = StdioServerParameters(command=server_python, args=args,
                                           cwd=working_directory)
        async with stdio_client(parameters) as (reader, writer):
            async with ClientSession(reader, writer) as session:
                await session.initialize()
                tools = {tool.name: tool for tool in (await session.list_tools()).tools}
                assert set(tools) == {
                    "catalog_status", "catalog_filter_options", "catalog_count", "review_program_policy",
                    "bugcrowd_connection_status", "bugcrowd_review_engagement",
                }
                assert all(tool.annotations.model_dump(by_alias=True)["readOnlyHint"]
                           for tool in tools.values())
                assert {tool.name for tool in tools.values()
                        if tool.annotations.model_dump(by_alias=True)["openWorldHint"]} == {
                            "bugcrowd_connection_status", "bugcrowd_review_engagement",
                        }

                status = payload(await session.call_tool("catalog_status"))
                assert isinstance(status["program_count"], int) and status["program_count"] > 0
                assert status["captured_at"]

                if database is not None:
                    total = payload(await session.call_tool("catalog_count", {"filters": {}}))
                    assert total["total"] == status["program_count"], "MCP and database counts differ."
                    print(f"MCP stdio check passed. Snapshot contains {total['total']:,} records.")
                    return

                options = payload(await session.call_tool("catalog_filter_options"))
                assert len(options["filters"]) >= 35
                matches = payload(await session.call_tool("catalog_count", {"filters": {
                    "platform": "bugcrowd", "policy_published_after": "2026-01-01",
                    "min_scope_entries": 1, "account_documented": False,
                }}))
                assert set(matches) == {"total"} and matches["total"] > 0
                rejected = await session.call_tool("catalog_count", {"filters": {"name": "mozilla"}})
                assert rejected.model_dump(by_alias=True)["isError"]

                policy = payload(await session.call_tool("review_program_policy", {
                    "program": "independent:mozilla-client",
                }))
                assert policy["status"] == "found"
                assert policy["program_id"] == "independent:mozilla-client"
                assert policy["policy"]["url"].startswith("https://www.mozilla.org/")
                assert policy["sources"]
                assert "scope" not in policy and "test_accounts" not in policy

                account = payload(await session.call_tool("review_program_policy", {
                    "program": "independent:mozilla-client", "section": "test_accounts",
                }))
                assert account["details"]["mode"] == "unknown"
                assert account["details"]["url"].startswith("https://www.mozilla.org/")

                for text in ("  mozilla client security bug bounty  ", "%", "' OR 1=1 --"):
                    result = payload(await session.call_tool("review_program_policy", {"program": text}))
                    assert result["status"] == ("found" if text.startswith(" ") else "not_found")
                invalid = await session.call_tool("review_program_policy", {"program": "x" * 201})
                assert invalid.model_dump(by_alias=True)["isError"]

    print(f"MCP stdio checks passed. Snapshot contains {status['program_count']:,} records.")


def doctor(database, catalog_only=False):
    from catalog import count_matches, open_catalog

    if sys.version_info < (3, 9):
        raise ValueError("Use Python 3.9 or newer for the catalog.")
    print(f"Python {sys.version.split()[0]} · {sys.executable}")
    with open_catalog(database) as conn:
        if conn.execute("PRAGMA quick_check").fetchone()[0] != "ok":
            raise ValueError("SQLite integrity check failed. Replace the local snapshot.")
        total = count_matches(conn, {})
        conn.execute("SELECT json_extract(record, '$.id') FROM program LIMIT 1").fetchone()
    print(f"SQLite integrity and sample query passed · {total:,} records")
    if catalog_only:
        return
    if sys.version_info < (3, 11):
        raise ValueError("Use Python 3.11 or newer for MCP.")
    try:
        asyncio.run(asyncio.wait_for(check(sys.executable, database), timeout=20))
    except ImportError as error:
        raise ValueError(f"Install MCP with {sys.executable} -m pip install -r requirements-mcp.txt") from error
    except Exception as error:
        raise ValueError(f"MCP stdio check failed for {database}. Check the configured interpreter "
                         f"and server paths. {error!r}") from error


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--server-python", default=sys.executable)
    asyncio.run(check(parser.parse_args().server_python))
