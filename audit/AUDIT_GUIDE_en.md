> **Language / 语言:** **English** | [中文](AUDIT_GUIDE.md)

# VLE v0.1 122-Task Full Audit Guide (Queue 04)

> This directory is maintained on the **`v0.2` pre-release branch**. Any team member with `write` access can edit this guide or update [`audit/v01_audit.csv`](v01_audit.csv) directly in GitHub's web editor. The ops dashboard syncs `v01_audit.csv` progress automatically.

## 1. Goal & Priority

Before releasing official `v0.2.0`, systematically audit all **122 frozen `v0.1` tasks** to eliminate unsolvable tasks, non-visual/audio-only shortcuts, ground-truth errors, and grading bugs:

- **High Priority (`status = Flagged`):** Tasks already flagged by community Issues (`linked_issues` lists the corresponding Issue numbers). Review these first.
- **Standard Sweep (`status = Pending`):** Remaining tasks without open issues; divide and review by Domain.

## 2. 4-Point Audit Checklist (per `docs/TASK_DESIGN.md`)

1. **Physical / Information-Theoretic Solvability:** Under strict airgapped execution, do `/workspace/` assets and `instruction.md` support a closed, unambiguous deterministic reasoning chain? Can you write a **3-sentence `Solvability Reason`**?
2. **Non-Visual Shortcut Resistance:**
   - Does a text-only / prompt-only blind guess score `0`? (Check label-order patterns, example leaks, `< 5%` random-guess baseline.)
   - For audio-visual tasks, can a solver earn full credit from audio alone while ignoring the video frames?
3. **Objective Ground Truth & Raw Media:** Are `tests/gt*` labels independently grounded, free of trim jumps, timestamp offsets, or annotation ambiguity?
4. **Difficulty & Taxonomy:** Does the task remain beyond frame-stepping human limits, and are its Domain and Capability classifications accurate?

## 3. `audit/v01_audit.csv` Status Values

| `status` | Meaning | Next Action |
| :--- | :--- | :--- |
| `Flagged` | Flagged by a community Issue (priority) | Claim by filling `auditor`, audit, and update to one of the three verdicts below |
| `Pending` | Not yet audited | Claim by filling `auditor` and audit |
| `Keep` | Verified solid quality | Retain in `v0.2.0` |
| `Revise` | Needs asset/calibration/GT/prompt redesign | Open a redesign PR targeting `v0.2` (add `allow-frozen-gt-edit` label if editing frozen GT/assets) |
| `Drop` | Fundamentally unsolvable or unfixable defect | Retire or replace on the `v0.2` branch |
