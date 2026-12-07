# /// script
# requires-python = ">=3.10"
# dependencies = ["mcp>=1.12,<2"]
# ///
"""임시 데이터로 실제 Ollama 모델 판단과 MCP 후속 응답을 확인한다."""

import asyncio
import json
import os
import sys
import tempfile
from datetime import datetime, timedelta
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import campus_agent as agent
import planner


async def main():
    with tempfile.TemporaryDirectory() as tmp:
        planner.DATA = Path(tmp)
        params = StdioServerParameters(
            command=sys.executable,
            args=[str(ROOT / "assistant_mcp.py")],
            env={**os.environ, "KCU_PLANNER_HOME": tmp},
        )
        async with stdio_client(params) as streams, ClientSession(*streams) as chat:
            await chat.initialize()

            async def call(name, **args):
                reply = await chat.call_tool(name, args)
                assert not reply.isError, name
                return reply

            await call(
                "set_assignment",
                instruction="공공데이터 분석 공모전만 찾아서 먼저 알려줘. 내가 답하면 캘린더에 담아줘.",
            )
            day = str((datetime.now(planner.KST) + timedelta(days=6)).date())
            records = [
                {
                    "kind": "notice",
                    "key": str(i),
                    "title": title,
                    "day": day,
                    "group": "학교 공지",
                    "url": planner.BASE + "/ko/board/official-ann",
                }
                for i, title in enumerate(
                    [
                        "공공데이터로 도시 교통 문제 해결 아이디어 공모전",
                        "교내 합창단 정기공연 관람객 모집",
                    ]
                )
            ]
            planner.merge(records)
            sent = []
            model = os.environ.get("KCU_AGENT_MODEL", agent.DEFAULT_MODEL)
            await asyncio.to_thread(agent.tick, model, lambda n, m: sent.append((n, m)))
            proposals = await call("list_suggestions")
            assert len(sent) == 1 and len(proposals.content) == 1, sent
            result = json.loads(proposals.content[0].text)
            if isinstance(result, list):
                result = result[0]
            assert result["title"] == records[0]["title"] and not result["followed"], (
                result
            )
            print("AI 제안:", sent[0][1], flush=True)
            await call("resolve_suggestion", proposal_id=result["id"], accept=True)
            assert [
                r["title"] for r in planner.agenda()["activities"] if r["followed"]
            ] == [records[0]["title"]]
            await asyncio.to_thread(agent.tick, model, lambda n, m: sent.append((n, m)))
            assert len(sent) == 1
            print("선별 1/2, 사용자 수락 후 등록 1건, 재실행 시 중복 제안 0건")


if __name__ == "__main__":
    asyncio.run(main())
