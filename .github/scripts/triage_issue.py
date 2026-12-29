#!/usr/bin/env python3
"""Auto-triage newly opened or updated VLE Issues into Queue 3 (`design-todo`),
Queue 1 (`task-fix`), or `idea` without manual maintainer routing.

Rules:
- Queue 3 (`design-todo`): title matches `[Audit]`, `[Data review]`,
  `[Annotation review]`, `[Solvability]`, or `[Task design]`, OR body selects
  `Solvability / calibration / redesign`, OR `design-todo` label is already set
  -> ensure `design-todo` label and assign `[triage].design_admins`
  (`@tongxuluo`, `@bijiaxihh`).
- Queue 1 (`task-fix`): non-design-todo Issue with `task-fix` label or title
  matching `[Fix]` / `[Grading]` -> ensure `task-fix` label; if unassigned,
  assign the lowest-loaded member of `[categories].task-fix` (excluding author).
- `[Idea]` Issue -> ensure `idea` label (no forced assignee).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
import tomllib
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
REVIEWERS_CONFIG = REPO_ROOT / ".github" / "reviewers.toml"

DESIGN_TITLE_RE = re.compile(
    r"\[(?:audit|data\s+review|annotation\s+review|solvability|task\s+design)\]",
    re.I,
)
DESIGN_BODY_RE = re.compile(r"solvability\s*/\s*calibration\s*/\s*redesign", re.I)
FIX_TITLE_RE = re.compile(r"\[(?:fix|grading)\]", re.I)
IDEA_TITLE_RE = re.compile(r"^\s*\[idea\]", re.I)

ISSUE_LABELS: dict[str, tuple[str, str]] = {
    "design-todo": ("D93F0B", "Design, data, solvability, or GT dispute requiring core-team triage (Queue 3)"),
    "task-fix": ("FBCA04", "Mechanical repair on an existing released task (Queue 1)"),
    "idea": ("5319E7", "New task or new domain pitch"),
}


def load_config() -> dict:
    if not REVIEWERS_CONFIG.is_file():
        return {}
    return tomllib.loads(REVIEWERS_CONFIG.read_text(encoding="utf-8"))


def gh_api(endpoint: str, *, method: str = "GET", payload: dict | None = None, paginate: bool = False):
    cmd = ["gh", "api", endpoint, "--method", method]
    if paginate:
        cmd.extend(["--paginate", "--slurp"])
    stdin_text = None
    if payload is not None:
        cmd.extend(["--input", "-"])
        stdin_text = json.dumps(payload)
    proc = subprocess.run(cmd, input=stdin_text, text=True, capture_output=True)
    if proc.returncode != 0:
        raise RuntimeError(f"gh api {method} {endpoint} failed: {proc.stderr.strip()}")
    data = json.loads(proc.stdout) if proc.stdout.strip() else None
    if paginate and isinstance(data, list) and all(isinstance(p, list) for p in data):
        return [item for page in data for item in page]
    return data


def classify_issue(title: str, body: str, labels: set[str]) -> str | None:
    if (
        "design-todo" in labels
        or DESIGN_TITLE_RE.search(title or "")
        or DESIGN_BODY_RE.search(body or "")
    ):
        return "design-todo"
    if "task-fix" in labels or FIX_TITLE_RE.search(title or ""):
        return "task-fix"
    if "idea" in labels or IDEA_TITLE_RE.search(title or ""):
        return "idea"
    return None


def fetch_task_fix_loads(repo: str, pool: list[str]) -> dict[str, int]:
    """Count global cumulative workload per pool member so Fix Issue routing stays balanced
    with PR reviews (open task-fix Issues + open PRs pending/reviewed + recent closed reviewed PRs).
    """
    loads = {u.lower(): 0 for u in pool}
    if not loads:
        return loads
    try:
        open_issues = gh_api(
            f"repos/{repo}/issues?state=open&labels=task-fix&per_page=100",
            paginate=True,
        ) or []
        for item in open_issues:
            if not isinstance(item, dict) or "pull_request" in item:
                continue
            lbls = {str(l.get("name") or "") for l in (item.get("labels") or [])}
            if "design-todo" in lbls:
                continue
            for a in item.get("assignees") or []:
                low = str(a.get("login") or "").lower()
                if low in loads:
                    loads[low] += 1

        # Add global cumulative PR workload (open pending + open reviewed + recent 100 closed reviewed)
        # using sync_pr_queue.fetch_reviewer_workloads when available.
        sync_path = Path(__file__).resolve().parent / "sync_pr_queue.py"
        pr_loads: dict[str, int] = {}
        if sync_path.is_file():
            import importlib.util

            spec = importlib.util.spec_from_file_location("_vle_spq_triage", sync_path)
            if spec and spec.loader:
                mod = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(mod)  # type: ignore[union-attr]
                fn = getattr(mod, "fetch_reviewer_workloads", None)
                if callable(fn):
                    pr_loads = fn(repo, set(pool)) or {}

        if pr_loads:
            for low, cnt in pr_loads.items():
                if low in loads:
                    loads[low] += int(cnt)
        else:
            open_prs = gh_api(f"repos/{repo}/pulls?state=open&per_page=100", paginate=True) or []
            for pr in open_prs:
                if not isinstance(pr, dict) or pr.get("draft"):
                    continue
                lbls = {str(l.get("name") or "") for l in (pr.get("labels") or [])}
                if "design-todo" in lbls or "infra" in lbls:
                    continue
                for r in pr.get("requested_reviewers") or []:
                    low = str(r.get("login") or "").lower()
                    if low in loads:
                        loads[low] += 1
    except Exception as exc:
        print(f"::warning::Could not fetch live task-fix loads ({exc}); falling back to hash tie-break.", file=sys.stderr)
    return loads


def pick_lowest_load_member(pool: list[str], loads: dict[str, int], *, issue_number: int, author: str) -> str | None:
    cands = [u for u in pool if u.lower() != author.lower()]
    if not cands:
        return None
    return min(
        cands,
        key=lambda u: (
            loads.get(u.lower(), 0),
            int(hashlib.sha256(f"issue:{issue_number}:{u.lower()}".encode()).hexdigest(), 16),
        ),
    )


def ensure_label(repo: str, name: str, dry_run: bool) -> None:
    if name not in ISSUE_LABELS or dry_run:
        return
    color, desc = ISSUE_LABELS[name]
    try:
        gh_api(f"repos/{repo}/labels", method="POST", payload={"name": name, "color": color, "description": desc})
    except Exception:
        pass  # already exists


def triage_issue(repo: str, issue_number: int, *, dry_run: bool = False) -> str | None:
    issue = gh_api(f"repos/{repo}/issues/{issue_number}")
    if not isinstance(issue, dict) or issue.get("state") != "open" or "pull_request" in issue:
        print(f"Issue #{issue_number}: closed or PR; skipping.")
        return None

    title = str(issue.get("title") or "")
    body = str(issue.get("body") or "")
    author = str(((issue.get("user") or {}).get("login")) or "")
    labels = {str(l.get("name") or "") for l in (issue.get("labels") or [])}
    assignees = {str(a.get("login") or "").lower() for a in (issue.get("assignees") or []) if a.get("login")}

    bucket = classify_issue(title, body, labels)
    if not bucket:
        print(f"Issue #{issue_number}: no auto-triage rule matched; leaving untouched.")
        return None

    cfg = load_config()
    labels_to_add: list[str] = []
    assignees_to_add: list[str] = []

    if bucket == "design-todo":
        if "design-todo" not in labels:
            labels_to_add.append("design-todo")
        design_admins = list((cfg.get("triage") or {}).get("design_admins") or ["tongxuluo", "bijiaxihh"])
        for u in design_admins:
            if u.lower() not in assignees:
                assignees_to_add.append(u)
    elif bucket == "task-fix":
        if "task-fix" not in labels:
            labels_to_add.append("task-fix")
        if not assignees:
            pool = list((cfg.get("categories") or {}).get("task-fix") or cfg.get("default") or [])
            loads = fetch_task_fix_loads(repo, pool)
            chosen = pick_lowest_load_member(pool, loads, issue_number=issue_number, author=author)
            if chosen:
                assignees_to_add.append(chosen)
    elif bucket == "idea":
        if "idea" not in labels:
            labels_to_add.append("idea")
        if not assignees:
            idea_admins = list((cfg.get("triage") or {}).get("idea_admins") or ["tongxuluo"])
            for u in idea_admins:
                if u.lower() != author.lower() and u.lower() not in assignees:
                    assignees_to_add.append(u)

    for lbl in labels_to_add:
        ensure_label(repo, lbl, dry_run)
    if labels_to_add:
        print(f"Issue #{issue_number}: bucket={bucket} -> adding labels {labels_to_add}")
        if not dry_run:
            gh_api(f"repos/{repo}/issues/{issue_number}/labels", method="POST", payload={"labels": labels_to_add})
    if assignees_to_add:
        print(f"Issue #{issue_number}: bucket={bucket} -> assigning {assignees_to_add}")
        if not dry_run:
            gh_api(
                f"repos/{repo}/issues/{issue_number}/assignees",
                method="POST",
                payload={"assignees": assignees_to_add},
            )
    return bucket


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--repo", required=True)
    ap.add_argument("--issue", type=int, required=True)
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()
    triage_issue(args.repo, args.issue, dry_run=args.dry_run)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
