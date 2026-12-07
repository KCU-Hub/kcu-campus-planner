# /// script
# requires-python = ">=3.10"
# dependencies = ["mcp>=1.12,<2"]
# ///
"""공식 MCP 클라이언트로 임시 DB를 연결하여 조회와 쓰기를 검증한다."""

import asyncio
import json
import os
import sys
import tempfile
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import planner


async def main():
    with tempfile.TemporaryDirectory() as tmp:
        planner.DATA = Path(tmp)
        planner.merge(
            [
                {
                    "kind": "notice",
                    "key": "test",
                    "title": "가상 공모전",
                    "url": planner.BASE + "/ko/board/official-ann",
                }
            ]
        )
        server = StdioServerParameters(
            command=sys.executable,
            args=[str(ROOT / "assistant_mcp.py")],
            env={**os.environ, "KCU_PLANNER_HOME": tmp},
        )
        async with stdio_client(server) as streams, ClientSession(*streams) as session:
            await session.initialize()
            names = {tool.name for tool in (await session.list_tools()).tools}
            assert names == {
                "list_activities",
                "follow_activity",
                "list_alerts",
                "get_assignment",
                "set_assignment",
                "list_suggestions",
                "resolve_suggestion",
            }
            result = await session.call_tool(
                "list_activities", {"kind": "notice", "followed_only": False}
            )
            record = json.loads(result.content[0].text)
            if isinstance(record, list):
                record = record[0]
            result = await session.call_tool(
                "follow_activity",
                {"activity_id": record["id"], "reminder_date": "2026-12-12"},
            )
            assert not result.isError
            assert planner.agenda()["activities"][0]["calendarDay"] == "2026-12-12"
            assert not (await session.call_tool("list_alerts", {})).isError
            print("MCP 도구 목록 조회 및 개인 캘린더 반영 확인")


if __name__ == "__main__":
    asyncio.run(main())
