import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import campus_agent as agent
import planner


class CampusAgentTests(unittest.TestCase):
    def setUp(self):
        home = tempfile.TemporaryDirectory()
        self.addCleanup(home.cleanup)
        location = patch.object(planner, "DATA", Path(home.name))
        location.start()
        self.addCleanup(location.stop)
        self.item = {
            "kind": "notice",
            "key": "demo",
            "title": "데이터 공모전",
            "url": planner.BASE + "/ko/board/official-ann",
        }
        planner.merge([self.item])
        self.send = Mock()

    def test_assignment_is_required_and_auto_follow_is_explicit(self):
        with patch.object(
            agent, "judge", return_value=("follow", "자료 분석 대회가 열립니다.")
        ) as judge:
            agent.tick("test", self.send)
            judge.assert_not_called()
            agent.assign("자료 분석 공모전을 알려줘.")
            agent.tick("test", self.send)
            agent.tick("test", self.send)
            self.assertEqual(judge.call_count, 1)
            self.assertFalse(planner.agenda()["activities"][0]["followed"])
            n = agent.suggestions()[0]["id"]
            agent.resolve(n, True)
            agent.resolve(n, True)
            self.assertTrue(planner.agenda()["activities"][0]["followed"])
            agent.tick("test", self.send)
            self.send.assert_called_once()

    def test_auto_follow_committed_before_delivery_and_retried(self):
        agent.assign("자료 분석 공모전을 캘린더에 등록해.", True)
        self.send.side_effect = [OSError("offline"), None]
        with patch.object(
            agent, "judge", return_value=("follow", "자료 분석 대회입니다.")
        ) as judge:
            with self.assertRaises(OSError):
                agent.tick("test", self.send)
            self.assertTrue(planner.agenda()["activities"][0]["followed"])
            agent.tick("test", self.send)
            self.assertEqual(judge.call_count, 1)
            self.assertEqual(self.send.call_args_list[0], self.send.call_args_list[1])

    def test_new_state_invalidates_old_proposal_and_irrelevant_is_silent(self):
        agent.assign("공모전을 알려줘.")
        with patch.object(
            agent, "judge", return_value=("suggest", "공모전을 확인해 주세요.")
        ):
            agent.tick("test", self.send)
        proposal = agent.suggestions()[0]["id"]
        planner.merge([dict(self.item, day="2027-01-01")])
        with self.assertRaises(ValueError):
            agent.resolve(proposal, True)
        self.assertEqual(agent.suggestions(), [])
        with patch.object(agent, "judge", return_value=("skip", "")):
            agent.tick("test", self.send)
            agent.assign("")
            agent.tick("test", self.send)
        self.send.assert_called_once()
