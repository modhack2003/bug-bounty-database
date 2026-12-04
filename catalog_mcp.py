"""Serve policy-review information from a local catalog over MCP stdio."""

import argparse
import gzip
import json
from pathlib import Path
import shutil
import sqlite3
from tempfile import TemporaryDirectory
from typing import Annotated, Literal

from mcp.server import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations
from pydantic import Field, StrictBool, StrictInt, StrictStr

from bugcrowd_api import BugcrowdError, review_engagement, verify_connection
from catalog import DEFAULT_DATABASE, count_matches, filter_options, open_catalog
from catalog_review import project_section


def create_server(database: Path, snapshots=None) -> MCPServer:
    def connection():
        return snapshots.connection() if snapshots is not None else open_catalog(database)

    server = MCPServer("bounty-catalog")
    read_only = ToolAnnotations(readOnlyHint=True, destructiveHint=False,
                                idempotentHint=True, openWorldHint=False)

    live_read = ToolAnnotations(readOnlyHint=True, destructiveHint=False,
                                idempotentHint=True, openWorldHint=True)

    @server.tool(annotations=live_read)
    def bugcrowd_connection_status() -> dict:
        """Check the optional Bugcrowd connection. Returns connection status only."""
        try:
            return verify_connection()
        except BugcrowdError as error:
            return {"status": error.code, "message": str(error)}

    @server.tool(annotations=live_read)
    def bugcrowd_review_engagement(
        program: Annotated[str, Field(min_length=1, max_length=200)],
        engagement_id: Annotated[str, Field(min_length=36, max_length=36)],
    ) -> dict:
        """Review a researcher-named public Bugcrowd program by catalog ID and engagement UUID."""
        with connection() as conn:
            row = conn.execute("""
                SELECT record FROM program WHERE id = ? COLLATE NOCASE AND platform = 'bugcrowd'
            """, (program.strip(),)).fetchone()
        if row is None:
            return {"status": "not_found", "message": "Provide an exact Bugcrowd catalog ID."}
        try:
            return review_engagement(json.loads(row["record"]), engagement_id)
        except BugcrowdError as error:
            return {"status": error.code, "message": str(error)}

    @server.tool(annotations=read_only)
    def catalog_status() -> dict:
        """Read the date and aggregate coverage of the local catalog snapshot."""
        with connection() as conn:
            rows = conn.execute("""
                SELECT key, value FROM metadata
                WHERE key IN ('schema_version', 'captured_at', 'updated_at',
                              'program_count', 'upgrade_coverage', 'previous_snapshot_at',
                              'source_coverage', 'refresh_sources')
            """)
            result = {row["key"]: json.loads(row["value"]) for row in rows}
            if snapshots is not None:
                result["snapshot_sync"] = snapshots.status(result)
            return result

    @server.tool(annotations=read_only)
    def catalog_filter_options() -> dict:
        """List the names, types, and meanings of available catalog filters."""
        return {"filters": filter_options()}

    @server.tool(annotations=read_only)
    def catalog_count(
        filters: Annotated[dict[str, StrictStr | StrictInt | StrictBool], Field(max_length=len(filter_options()))],
    ) -> dict:
        """Count matching records for planning. Returns a total without individual program records."""
        with connection() as conn:
            try:
                return {"total": count_matches(conn, filters)}
            except ValueError as error:
                raise ToolError(str(error)) from error

    @server.tool(annotations=read_only)
    def review_program_policy(
        program: Annotated[str, Field(min_length=1, max_length=200)],
        section: Literal['policy', 'disclosure', 'test_accounts'] | None = None,
        offset: Annotated[int, Field(ge=0)] = 0,
    ) -> dict:
        """Review a named program, optionally requesting one policy section at a time."""
        name_or_id = program.strip()
        if not name_or_id:
            return {"status": "missing_input", "message": "Provide an exact program name or catalog ID."}
        with connection() as conn:
            rows = conn.execute("""
                SELECT record FROM program
                WHERE id = ? COLLATE NOCASE OR name = ? COLLATE NOCASE
                    OR EXISTS (SELECT 1 FROM json_each(program.record, '$.history.aliases')
                               WHERE value = ? COLLATE NOCASE)
                ORDER BY id = ? COLLATE NOCASE DESC
                LIMIT 2
            """, (name_or_id, name_or_id, name_or_id, name_or_id)).fetchall()
            if not rows:
                return {"status": "not_found"}
            if len(rows) > 1 and json.loads(rows[0]["record"])["id"].lower() != name_or_id.lower():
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

        if section is not None:
            details = project_section(record, 'test_accounts' if section == 'test_accounts' else 'policy')
            if section == 'disclosure':
                details = {key: details.get(key) for key in ('url', 'review', 'disclosure', 'safe_harbor')}
            if section == 'policy':
                entries = details.pop('sections', [])
                details['section_count'] = len(entries)
                details['excerpt'] = entries[offset] if offset < len(entries) else None
                details['next_offset'] = offset + 1 if offset + 1 < len(entries) else None
            return {'status': 'found', 'program_id': record['id'], 'section': section,
                    'details': details, 'sources': sources}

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


def serve(database: Path, snapshots=None) -> None:
    connection = snapshots.connection() if snapshots is not None else open_catalog(database)
    with connection as conn:
        conn.execute("SELECT id, name, record FROM program LIMIT 1").fetchone()
        conn.execute("SELECT key, value FROM metadata LIMIT 1").fetchone()
    create_server(database, snapshots).run(transport="stdio")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database", type=Path)
    parser.add_argument("--offline", action="store_true", help="Skip network checks and use the cached or bundled snapshot")
    args = parser.parse_args()
    database = args.database or DEFAULT_DATABASE
    try:
        if args.database is None:
            from snapshot_sync import SnapshotManager
            with TemporaryDirectory(prefix="scopefold-snapshot-") as work:
                snapshots = SnapshotManager(database, Path(work), online=not args.offline)
                snapshots.check_if_due()
                serve(database, snapshots)
        elif database.suffix == ".gz":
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
