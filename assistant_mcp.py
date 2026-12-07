"""실행: uv run --script assistant_mcp.py"""

# /// script
# requires-python = ">=3.10"
# dependencies = ["mcp>=1.12,<2"]
# ///
from mcp.server.fastmcp import FastMCP

import planner

mcp = FastMCP("KCU 캠퍼스 플래너")


@mcp.tool()
def list_activities(kind: str = "", followed_only: bool = True) -> list[dict]:
    """이 컴퓨터에 저장된 개인 활동, 다음 할 일, 마감과 마지막 확인 시간을 조회합니다.
    모집 공지를 찾을 때는 kind='notice', followed_only=False를 사용하세요.
    """
    return [
        a
        for a in planner.agenda()["activities"]
        if (not kind or a["kind"] == kind) and (a["followed"] or not followed_only)
    ]


@mcp.tool()
def follow_activity(activity_id: str, reminder_date: str = "") -> str:
    """사용자가 챙겨 달라고 한 활동을 개인 캘린더에 넣습니다. 개인 알림일은 YYYY-MM-DD입니다."""
    planner.follow(activity_id, reminder_date)
    return "개인 플래너에 반영했습니다."


@mcp.tool()
def list_alerts() -> list[dict]:
    """일정 변경, 임박한 일정, 새 모집 공지와 설문 확인 알림을 읽습니다."""
    return planner.agenda()["alerts"]


if __name__ == "__main__":
    mcp.run()
