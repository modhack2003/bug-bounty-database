"""Serve policy-review information from a local catalog over MCP stdio."""

import argparse
import gzip
import json
from pathlib import Path
import shutil
import sqlite3
from tempfile import TemporaryDirectory
from typing import Annotated

from mcp.server import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations
from pydantic import Field, StrictBool, StrictInt, StrictStr

from catalog import DEFAULT_DATABASE, count_matches, filter_options, open_catalog


def create_server(database: Path) -> MCPServer:
    server = MCPServer("bounty-catalog")
    read_only = ToolAnnotations(readOnlyHint=True, destructiveHint=False,
                                idempotentHint=True, openWorldHint=False)

    @server.tool(annotations=read_only)
    def catalog_status() -> dict:
        """Read the date and aggregate coverage of the local catalog snapshot."""
        with open_catalog(database) as conn:
            rows = conn.execute("""
                SELECT key, value FROM metadata
                WHERE key IN ('schema_version', 'captured_at', 'updated_at',
                              'program_count', 'upgrade_coverage')
            """)
            return {row["key"]: json.loads(row["value"]) for row in rows}

    @server.tool(annotations=read_only)
    def catalog_filter_options() -> dict:
        """List the names, types, and meanings of available catalog filters."""
        return {"filters": filter_options()}

    @server.tool(annotations=read_only)
    def catalog_count(
        filters: Annotated[dict[str, StrictStr | StrictInt | StrictBool], Field(max_length=40)],
    ) -> dict:
        """Count matching records for planning. Returns a total without individual program records."""
        with open_catalog(database) as conn:
            try:
                return {"total": count_matches(conn, filters)}
            except ValueError as error:
                raise ToolError(str(error)) from error

    @server.tool(annotations=read_only)
    def review_program_policy(
        program: Annotated[str, Field(min_length=1, max_length=200)],
    ) -> dict:
        """Review the policy for one program the researcher names by exact name or catalog ID."""
        name_or_id = program.strip()
        if not name_or_id:
            return {"status": "missing_input", "message": "Provide an exact program name or catalog ID."}
        with open_catalog(database) as conn:
            rows = conn.execute("""
                SELECT record FROM program
                WHERE id = ? COLLATE NOCASE OR name = ? COLLATE NOCASE
                LIMIT 2
            """, (name_or_id, name_or_id)).fetchall()
            if not rows:
                return {"status": "not_found"}
            if len(rows) > 1:
                return {"status": "ambiguous", "message": "Provide the exact catalog ID."}

            record = json.loads(rows[0]["record"])
            source_row = conn.execute("SELECT value FROM metadata WHERE key = 'sources'").fetchone()
            source_index = json.loads(source_row["value"]) if source_row else {}

        policy = record["policy"]
        sources = {}
        for key in record.get("sources", []):
            if key in source_index:
                entry = source_index[key]
                sources[key] = {field: entry[field] for field in ("url", "type", "source_updated_at")
                                if field in entry}

        return {
            "status": "found",
            "program_id": record["id"],
            "program_name": record["name"],
            "platform": record["platform"],
            "listing_status": record["status"],
            "evidence_level": record["selection"].get("evidence_level"),
            "policy": {
                field: policy.get(field)
                for field in ("url", "review", "summary", "disclosure", "safe_harbor",
                              "rule_signals", "rule_summary", "topics_to_review")
            },
            "sources": sources,
        }

    return server


def serve(database: Path) -> None:
    with open_catalog(database) as conn:
        conn.execute("SELECT id, name, record FROM program LIMIT 1").fetchone()
        conn.execute("SELECT key, value FROM metadata LIMIT 1").fetchone()
    create_server(database).run(transport="stdio")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database", type=Path, default=DEFAULT_DATABASE)
    database = parser.parse_args().database
    try:
        if database.suffix == ".gz":
            with TemporaryDirectory(prefix="bounty-catalog-") as work:
                unpacked = Path(work) / "catalog.sqlite3"
                with gzip.open(database, "rb") as source, unpacked.open("wb") as copy:
                    shutil.copyfileobj(source, copy)
                serve(unpacked)
        else:
            serve(database)
    except (OSError, sqlite3.Error) as error:
        parser.exit(1, f"Cannot open catalog {database}: {error}\n")


if __name__ == "__main__":
    main()
