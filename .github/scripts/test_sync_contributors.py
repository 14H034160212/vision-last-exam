#!/usr/bin/env python3
"""Unit tests for .github/scripts/sync_contributors.py."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import sync_contributors as sc  # noqa: E402


class SyncContributorsTest(unittest.TestCase):
    def test_collect_filters_core_bots_and_unmerged(self) -> None:
        prs = [
            {"merged_at": "2026-12-24T00:00:00Z", "user": {"login": "jweihe", "type": "User"}},
            {"merged_at": "2026-12-25T00:00:00Z", "user": {"login": "Alita-xky", "type": "User"}},
            {"merged_at": "2026-12-25T00:00:00Z", "user": {"login": "2018cx", "type": "User"}},
            {"merged_at": "2026-12-25T00:00:00Z", "user": {"login": "2018cx", "type": "User"}},
            {"merged_at": None, "user": {"login": "unmerged-user", "type": "User"}},
            {"merged_at": "2026-12-25T00:00:00Z", "user": {"login": "YihDu", "type": "User"}},
            {"merged_at": "2026-12-25T00:00:00Z", "user": {"login": "joeyyhu", "type": "User"}},
            {"merged_at": "2026-12-25T00:00:00Z", "user": {"login": "dependabot[bot]", "type": "Bot"}},
        ]
        self.assertEqual(sc.collect_contributors(prs), ["2018cx", "Alita-xky", "jweihe"])

    def test_update_readme_text_en_and_zh(self) -> None:
        handles = ["2018cx", "Gdw040199"]
        en = f"| **Open-Source Contributors** | {sc.START_MARKER}old{sc.END_MARKER} |\n"
        zh = f"| **Open-Source Contributors** | {sc.START_MARKER}old{sc.END_MARKER} |\n"

        en_out = sc.update_readme_text(en, handles, ", ")
        zh_out = sc.update_readme_text(zh, handles, "、")

        self.assertIn(
            f"{sc.START_MARKER}[@2018cx](https://github.com/2018cx), [@Gdw040199](https://github.com/Gdw040199){sc.END_MARKER}",
            en_out,
        )
        self.assertIn(
            f"{sc.START_MARKER}[@2018cx](https://github.com/2018cx)、[@Gdw040199](https://github.com/Gdw040199){sc.END_MARKER}",
            zh_out,
        )
        self.assertEqual(sc.update_readme_text(en_out, handles, ", "), en_out)

    def test_missing_markers_raises(self) -> None:
        with self.assertRaises(ValueError):
            sc.update_readme_text("No markers here", ["2018cx"], ", ")


if __name__ == "__main__":
    unittest.main()
