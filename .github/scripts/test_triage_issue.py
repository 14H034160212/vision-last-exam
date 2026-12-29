#!/usr/bin/env python3
"""Offline unit tests for .github/scripts/triage_issue.py."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path
from unittest.mock import patch

SCRIPTS_DIR = Path(__file__).resolve().parent
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import triage_issue as ti  # noqa: E402


class IssueTriageTests(unittest.TestCase):
    def test_classify_design_todo_triggers(self):
        for title in (
            "[Audit] Audio-only shortcut in badminton task",
            "[Data review] trans-rover-slip-001 timestamps",
            "[Annotation review] bio-bird-source-001",
            "[Solvability] game-15puzzle-blind-001",
            "[Task design] bio-canine-attack-anticipation-001",
        ):
            with self.subTest(title=title):
                self.assertEqual(ti.classify_issue(title, "", set()), "design-todo")

        # Dropdown selection in task-fix.yml also routes to design-todo
        self.assertEqual(
            ti.classify_issue("[Fix] foo-001", "Category: Solvability / calibration / redesign (design-todo -> v0.2)", {"task-fix"}),
            "design-todo",
        )
        # Existing design-todo label always stays design-todo
        self.assertEqual(ti.classify_issue("Some title", "", {"design-todo", "task-fix"}), "design-todo")

    def test_classify_task_fix_and_idea(self):
        self.assertEqual(ti.classify_issue("[Fix] geo-001: reject NaN", "", set()), "task-fix")
        self.assertEqual(ti.classify_issue("[Grading] inclusive boundary", "", set()), "task-fix")
        self.assertEqual(ti.classify_issue("[Idea] astro-moon-relight-001", "", set()), "idea")
        self.assertIsNone(ti.classify_issue("General question", "", set()))

    def test_design_todo_assigns_core_owners(self):
        calls = []

        def fake_api(endpoint, *, method="GET", payload=None, paginate=False):
            calls.append((method, endpoint, payload))
            if method == "GET" and endpoint.endswith("/issues/99"):
                return {
                    "state": "open",
                    "title": "[Audit] Shortcut in clip 3",
                    "body": "Details",
                    "user": {"login": "alice"},
                    "labels": [],
                    "assignees": [],
                }
            return {}

        cfg = {"triage": {"design_admins": ["tongxuluo", "bijiaxihh"]}}
        with patch.object(ti, "gh_api", side_effect=fake_api), patch.object(ti, "load_config", return_value=cfg):
            bucket = ti.triage_issue("o/r", 99)

        self.assertEqual(bucket, "design-todo")
        self.assertTrue(any(m == "POST" and ep.endswith("/issues/99/labels") and p == {"labels": ["design-todo"]} for m, ep, p in calls))
        self.assertTrue(any(m == "POST" and ep.endswith("/issues/99/assignees") and p == {"assignees": ["tongxuluo", "bijiaxihh"]} for m, ep, p in calls))

    def test_mechanical_task_fix_assigns_lowest_load_non_author(self):
        calls = []

        def fake_api(endpoint, *, method="GET", payload=None, paginate=False):
            calls.append((method, endpoint, payload))
            if method == "GET" and endpoint.endswith("/issues/101"):
                return {
                    "state": "open",
                    "title": "[Fix] crash on null JSON",
                    "body": "Category: Verifier crash / bad-input handling (v0.2)",
                    "user": {"login": "rev_a"},
                    "labels": [{"name": "task-fix"}],
                    "assignees": [],
                }
            return {}

        cfg = {"categories": {"task-fix": ["rev_a", "rev_b", "rev_c"]}}
        with patch.object(ti, "gh_api", side_effect=fake_api), patch.object(ti, "load_config", return_value=cfg), patch.object(
            ti, "fetch_task_fix_loads", return_value={"rev_a": 0, "rev_b": 5, "rev_c": 1}
        ):
            bucket = ti.triage_issue("o/r", 101)

        self.assertEqual(bucket, "task-fix")
        # rev_a is the author (excluded); rev_c has load 1 < rev_b load 5 -> assigns rev_c
        self.assertTrue(any(m == "POST" and ep.endswith("/issues/101/assignees") and p == {"assignees": ["rev_c"]} for m, ep, p in calls))

    def test_idea_issue_assigns_idea_admins(self):
        calls = []

        def fake_api(endpoint, *, method="GET", payload=None, paginate=False):
            calls.append((method, endpoint, payload))
            if method == "GET" and endpoint.endswith("/issues/311"):
                return {
                    "state": "open",
                    "title": "[Idea] astro-moon-relight-001",
                    "body": "Proposal",
                    "user": {"login": "bob"},
                    "labels": [],
                    "assignees": [],
                }
            return {}

        cfg = {"triage": {"idea_admins": ["tongxuluo"]}}
        with patch.object(ti, "gh_api", side_effect=fake_api), patch.object(ti, "load_config", return_value=cfg):
            bucket = ti.triage_issue("o/r", 311)

        self.assertEqual(bucket, "idea")
        self.assertTrue(any(m == "POST" and ep.endswith("/issues/311/labels") and p == {"labels": ["idea"]} for m, ep, p in calls))
        self.assertTrue(any(m == "POST" and ep.endswith("/issues/311/assignees") and p == {"assignees": ["tongxuluo"]} for m, ep, p in calls))


if __name__ == "__main__":
    unittest.main()
