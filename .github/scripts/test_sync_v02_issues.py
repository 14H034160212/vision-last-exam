#!/usr/bin/env python3
"""Unit tests for .github/scripts/sync_v02_issues.py."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import sync_v02_issues as svi  # noqa: E402


class SyncV02IssuesTest(unittest.TestCase):
    def test_extract_closing_issue_numbers(self) -> None:
        nums = svi.extract_closing_issue_numbers(
            "[Fix] demo (Fixes #47)",
            "Closes #50\nResolved: #57\nMentions #99 without keyword\nFixes #49",
            pr_number=49,
        )
        self.assertEqual(nums, [47, 50, 57])

    def test_closes_v02_fixed_issues_but_protects_design_todo(self) -> None:
        open_issues = [
            {"number": 47, "state": "open", "labels": [{"name": "task-fix"}], "assignees": [{"login": "lijm48"}]},
            {"number": 132, "state": "open", "labels": [{"name": "design-todo"}], "assignees": [{"login": "tongxuluo"}]},
            {"number": 46, "state": "open", "labels": [{"name": "task-fix"}], "assignees": [{"login": "joeyyhu"}]},
            {"number": 99, "state": "open", "labels": [{"name": "task-fix"}], "assignees": [{"login": "lijm48"}]},
            {"number": 48, "state": "open", "pull_request": {}, "labels": [{"name": "task-fix"}], "assignees": []},
        ]
        merged_v02 = [
            {"number": 49, "merged_at": "2026-12-28T05:00:00Z", "title": "[Fix] a", "body": "Closes #47\nFixes #132"},
            {"number": 55, "merged_at": None, "title": "[Fix] closed unmerged", "body": "Closes #99"},
        ]
        open_prs = [
            {"number": 48, "draft": False, "title": "[Fix] b", "body": "Fixes #46", "labels": [{"name": "task-fix"}]},
            {"number": 100, "draft": True, "title": "[Fix] draft", "body": "Fixes #99", "labels": [{"name": "task-fix"}]},
        ]
        to_close, to_unassign = svi.plan_issue_actions(open_issues, merged_v02, open_prs)
        self.assertEqual(to_close, [(47, 49)])
        self.assertEqual(to_unassign, [(46, ["joeyyhu"], 48)])

    def test_already_closed_issue_not_also_unassigned(self) -> None:
        open_issues = [
            {"number": 57, "state": "open", "labels": [{"name": "task-fix"}], "assignees": [{"login": "joeyyhu"}]},
        ]
        merged_v02 = [
            {"number": 58, "merged_at": "2026-12-28T05:00:00Z", "title": "[Fix] x", "body": "Closes #57"},
        ]
        open_prs = [
            {"number": 93, "draft": False, "title": "[Fix] dup", "body": "Fixes #57", "labels": [{"name": "task-fix"}]},
        ]
        to_close, to_unassign = svi.plan_issue_actions(open_issues, merged_v02, open_prs)
        self.assertEqual(to_close, [(57, 58)])
        self.assertEqual(to_unassign, [])


if __name__ == "__main__":
    unittest.main()
