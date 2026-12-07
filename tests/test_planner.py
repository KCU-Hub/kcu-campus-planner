import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path

import planner


class PlannerTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        old = planner.DATA
        planner.DATA = Path(self.tmp.name)
        self.addCleanup(setattr, planner, "DATA", old)
        self.today = datetime.now(planner.KST).date()
        self.exam = {
            "kind": "exam",
            "key": "course/term",
            "title": "가상 과목 시험",
            "day": str(self.today + timedelta(days=2)),
            "step": "10:00 시험 시작",
            "url": planner.BASE + "/ko/dashboard",
        }
        self.program = {
            "kind": "program",
            "key": "abc/A",
            "title": "실습 A",
            "day": "",
            "step": "온라인 강의실 확인",
            "survey": True,
            "url": planner.STATUS_URL,
        }

    def test_hidden_does_not_remove(self):
        planner.merge([self.exam])
        planner.merge([])
        self.assertEqual(len(planner.agenda()["activities"]), 1)

    def test_reschedule_removes_old_reminder_and_no_duplicate(self):
        planner.merge([self.exam])
        self.assertEqual(len(planner.agenda()["alerts"]), 1)
        changed = dict(self.exam, day=str(self.today + timedelta(days=3)))
        planner.merge([changed, changed])
        state = planner.agenda()
        self.assertEqual(len(state["alerts"]), 1)
        self.assertIn("일정 변경", state["alerts"][0]["message"])
        self.assertEqual(state["activities"][0]["calendarDay"], changed["day"])

    def test_changed_start_time_on_same_day(self):
        planner.merge([self.exam, dict(self.exam, step="12:00 시험 시작")])
        self.assertIn("12:00", planner.agenda()["alerts"][0]["message"])

    def test_sessions_keep_independent_survey_and_attendance(self):
        planner.merge([self.program, dict(self.program, key="abc/B", title="실습 B")])
        first = planner.agenda()["activities"][0]
        self.assertFalse(first["surveyed"])
        planner.update(first["id"], "attend", True)
        planner.merge([self.program])
        state = planner.agenda()
        self.assertEqual(sum(a["attended"] for a in state["activities"]), 1)
        self.assertTrue(any("설문" in n["message"] for n in state["alerts"]))
        planner.update(first["id"], "survey", True)
        self.assertEqual(
            next(
                a["next"]
                for a in planner.agenda()["activities"]
                if a["id"] == first["id"]
            ),
            "참여 기록 완료",
        )

    def test_source_evidence_preserved_when_list_has_no_status(self):
        planner.merge([dict(self.program, attended=True, surveyed=True), self.program])
        self.assertTrue(planner.agenda()["activities"][0]["portalSurveyed"])

    def test_notice_follow_and_detail_retained(self):
        board = {
            "kind": "notice",
            "key": "board/date/title",
            "title": "가상 공모전",
            "day": "",
            "url": planner.BASE + "/ko/board/official-ann",
        }
        planner.merge(
            [board, dict(board, url=board["url"] + "/12", day="2026-12-14"), board]
        )
        item = planner.agenda()["activities"][0]
        self.assertFalse(item["followed"])
        self.assertEqual(item["day"], "2026-12-14")
        self.assertTrue(item["url"].endswith("/12"))
        planner.follow(item["id"], "2026-12-10")
        self.assertEqual(planner.agenda()["activities"][0]["calendarDay"], "2026-12-10")

    def test_invalid_batch_rolls_back(self):
        with self.assertRaises(ValueError):
            planner.merge([self.program, dict(self.exam, day="2026-02-31")])
        self.assertEqual(planner.agenda()["activities"], [])

    def test_vod_progress_does_not_imply_survey_submission(self):
        planner.merge([self.program])
        obs = {"title": self.program["title"], "courseId": "100", "done": 0, "total": 1}
        self.assertEqual(planner.course_progress(obs), 1)
        self.assertIn("남은 동영상", planner.agenda()["activities"][0]["next"])
        planner.course_progress(dict(obs, done=1))
        planner.course_progress(dict(obs, done=1))
        state = planner.agenda()
        self.assertIn("설문 참여 여부 확인", state["activities"][0]["next"])
        self.assertFalse(state["activities"][0]["surveyed"])
        self.assertEqual(len(state["alerts"]), 1)

    def test_ambiguous_course_title_not_merged(self):
        planner.merge([self.program, dict(self.program, key="other")])
        self.assertEqual(
            planner.course_progress(
                {
                    "title": self.program["title"],
                    "courseId": "100",
                    "done": 1,
                    "total": 1,
                }
            ),
            0,
        )

    def test_unknown_origin_rejected(self):
        with self.assertRaises(ValueError):
            planner.merge([dict(self.program, url="https://example.com")])
