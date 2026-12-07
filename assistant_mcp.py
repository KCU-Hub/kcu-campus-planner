"""실행: uv run --script assistant_mcp.py"""

# /// script
# requires-python = ">=3.10"
# dependencies = ["mcp>=1.12,<2"]
# ///
from mcp.server.fastmcp import FastMCP

import campus_agent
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


@mcp.tool()
def set_assignment(instruction: str, auto_follow: bool = False) -> str:
    """학생이 지속적으로 맡긴 관심사와 조건을 저장하거나 수정합니다.
    기존 지시는 get_assignment로 확인해 새 조건과 합칩니다. 빈 지시는 중단입니다.
    auto_follow는 학생이 조건에 맞는 모집 공지를 알아서 캘린더에 넣으라고 했을 때만 켭니다.
    """
    campus_agent.assign(instruction, auto_follow)
    return (
        "맡은 일을 저장했습니다."
        if instruction.strip()
        else "지속 업무를 중단했습니다."
    )


@mcp.tool()
def get_assignment() -> dict:
    """비서가 기억하는 학생의 요청과 자동 등록 권한을 조회합니다."""
    return campus_agent.assignment()


@mcp.tool()
def list_suggestions() -> list[dict]:
    """비서가 맡은 일을 바탕으로 먼저 제안한 활동과 제안 번호를 조회합니다."""
    return campus_agent.suggestions()


@mcp.tool()
def resolve_suggestion(proposal_id: int, accept: bool, reminder_date: str = "") -> str:
    """학생이 수락하거나 거절한 제안을 처리합니다. 수락은 개인 캘린더 등록이며 학교에는 제출하지 않습니다."""
    return campus_agent.resolve(proposal_id, accept, reminder_date)


if __name__ == "__main__":
    mcp.run()
