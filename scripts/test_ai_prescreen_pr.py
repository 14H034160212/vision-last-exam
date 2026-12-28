#!/usr/bin/env python3
"""Offline unit tests for scripts/ai_prescreen_pr.py apply/anti-loop helpers."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path
from unittest.mock import patch

SCRIPTS_DIR = Path(__file__).resolve().parent
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import ai_prescreen_pr as ap  # noqa: E402


class AiPrescreenTests(unittest.TestCase):
    def test_render_bounce_comment_contains_markers_and_fixes(self):
        bundle = {"number": 42, "author": "alice", "head_sha": "a" * 40}
        verdict = {
            "recommendation": "BOUNCE_FOR_FIX",
            "provisional_tier": "Needs Fix",
            "closest_v01_task": "phys-pour-volume-001",
            "actionable_fixes": [
                {
                    "rule": "TASK_DESIGN.md §2.2",
                    "location": "PR description",
                    "evidence": "Missing airgapped xhigh failure log.",
                }
            ],
            "advisory_notes": [{"rule": "Originality", "note": "Check overlap with pour-volume."}],
            "human_eye_checks": ["Inspect frame 0 and final frame for leaks."],
        }
        body, is_bounce = ap.render_prescreen_comment(bundle, verdict)
        self.assertTrue(is_bounce)
        self.assertIn(ap.PRESCREEN_MARKER, body)
        self.assertIn(f"{ap.BOUNCE_MARKER_PREFIX}{'a' * 40} -->", body)
        self.assertIn("TASK_DESIGN.md §2.2", body)
        self.assertIn("at most once per PR", body)
        self.assertIn("Inspect frame 0 and final frame for leaks.", body)

    def test_render_pass_comment_has_no_bounce_marker(self):
        bundle = {"number": 42, "author": "alice", "head_sha": "b" * 40}
        verdict = {
            "recommendation": "PASS_TO_HUMAN",
            "provisional_tier": "Strong Accept",
            "actionable_fixes": [],
            "advisory_notes": [],
            "human_eye_checks": ["Verify native audio sync."],
        }
        body, is_bounce = ap.render_prescreen_comment(bundle, verdict)
        self.assertFalse(is_bounce)
        self.assertIn(ap.PRESCREEN_MARKER, body)
        self.assertNotIn(ap.BOUNCE_MARKER_PREFIX, body)
        self.assertIn("Verify native audio sync.", body)

    def test_check_apply_eligibility_enforces_anti_loop_and_scope(self):
        base_pr = {
            "state": "open",
            "draft": False,
            "user": {"login": "alice"},
            "labels": [{"name": "new-task"}],
            "requested_reviewers": [],
        }
        files = [{"filename": "tasks/phys-brand-new-001/task.toml"}]

        def fake_api(endpoint, env, paginate=False, method="GET", payload=None):
            if endpoint.endswith("/pulls/42"):
                return pr_obj
            if endpoint.endswith("/files?per_page=100"):
                return files
            if endpoint.endswith("/reviews?per_page=100"):
                return reviews_obj
            if endpoint.endswith("/comments?per_page=100"):
                return comments_obj
            raise AssertionError(endpoint)

        with patch.object(ap, "gh_api_json", side_effect=fake_api), patch.object(
            ap, "load_frozen_v01_ids", return_value={"phys-frozen-001"}
        ):
            # Clean new-task PR -> eligible
            pr_obj, reviews_obj, comments_obj = dict(base_pr), [], []
            ok, _ = ap.check_apply_eligibility("o/r", 42, {})
            self.assertTrue(ok)

            # Already pre-screened once -> ineligible (anti-loop)
            comments_obj = [{"body": f"{ap.PRESCREEN_MARKER}\nPrior run."}]
            ok, reason = ap.check_apply_eligibility("o/r", 42, {})
            self.assertFalse(ok)
            self.assertIn("anti-loop", reason)

            # Force overrides anti-loop
            ok, _ = ap.check_apply_eligibility("o/r", 42, {}, force=True)
            self.assertTrue(ok)

            # skip-ai-prescreen label -> ineligible
            comments_obj = []
            pr_obj = dict(base_pr, labels=[{"name": "new-task"}, {"name": ap.SKIP_LABEL}])
            ok, _ = ap.check_apply_eligibility("o/r", 42, {})
            self.assertFalse(ok)

            # Frozen v0.1 task-fix -> ineligible
            pr_obj = dict(base_pr)
            files = [{"filename": "tasks/phys-frozen-001/tests/evaluate.py"}]
            ok, _ = ap.check_apply_eligibility("o/r", 42, {})
            self.assertFalse(ok)

    def test_render_comment_supports_canonical_rubric_schema(self):
        bundle = {"number": 99, "author": "bob", "head_sha": "c" * 40}
        verdict = {
            "recommendation": "BOUNCE_FOR_FIX",
            "provisional_tier": "Needs Fix",
            "one_line_summary": "Missing xhigh failure run and tolerance mismatch.",
            "actionable_fixes": [
                {
                    "code": "prompt_verifier_mismatch_or_edge_bug",
                    "rule_ref": "TASK_DESIGN.md §4.3",
                    "location": "tasks/art-test-001/tests/evaluate.py:42",
                    "issue": "Instruction requires 1e-3 deg but verifier accepts 0.02 deg",
                    "how_to_fix": "Align evaluate.py tolerance with instruction.md",
                }
            ],
            "advisory_notes": [
                "Closest v0.1 task is art-lightfield-001; bottleneck differs.",
                "Verify physical glare cues in frame 4.",
            ],
            "human_eye_checks": ["Check final frame for uncropped answer overlay."],
        }
        body, is_bounce = ap.render_prescreen_comment(bundle, verdict)
        self.assertTrue(is_bounce)
        self.assertIn("**TASK_DESIGN.md §4.3** (`tasks/art-test-001/tests/evaluate.py:42`)", body)
        self.assertIn("Instruction requires 1e-3 deg", body)
        self.assertIn("Align evaluate.py tolerance with instruction.md.", body)
        self.assertIn("Closest v0.1 task is art-lightfield-001", body)
        self.assertIn("Missing xhigh failure run and tolerance mismatch.", body)

    def test_blind_probe_degrades_gracefully_on_model_error_or_skip(self):
        bundle = {"task_id": "phys-demo-001", "file_texts": {"tasks/phys-demo-001/instruction.md": "Predict JSON."}}
        self.assertIn("skipped", ap.run_blind_probe(bundle, "k", "https://example.invalid/v1", "skip", {}))
        with patch.object(ap, "call_openai_chat", side_effect=RuntimeError("model not found")):
            out = ap.run_blind_probe(bundle, "k", "https://example.invalid/v1", "gpt-4o-mini", {})
            self.assertIn("skipped due to model error", out)


if __name__ == "__main__":
    unittest.main()
