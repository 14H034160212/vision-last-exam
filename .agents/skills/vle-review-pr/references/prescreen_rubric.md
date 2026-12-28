# VLE New-Task Pre-Screen Rubric (Single Source of Truth)

This rubric distills [docs/CONTRIBUTING.md](../../../../docs/CONTRIBUTING.md) and [docs/TASK_DESIGN.md](../../../../docs/TASK_DESIGN.md) into one structured pre-screen specification shared by automated API pre-screening (`scripts/ai_prescreen_pr.py`) and local human/agent review (`.agents/skills/vle-review-pr/SKILL.md`).

---

## Decision Philosophy: Actionable Bounce vs. Human-Only Final Judgment

- **Actionable Bounce (`waiting-on-author`, never closes the PR):** Used kindly as a lightweight maintainer triage aid when a submission is missing mandatory materials/explanations or has a concrete, fixable specification/verifier/sanitization defect. Every note MUST be polite, cite the exact rule (`CONTRIBUTING.md` or `TASK_DESIGN.md §X.Y`), point to specific `file:line` or missing fields, and invite the author to reply if anything looks mistaken so a human maintainer can step in.
- **Anti-Loop Guarantee:** Never trap a contributor in an automated AI-only rejection loop. Automated bounce applies at most once per PR (or is bypassed immediately via `skip-ai-prescreen`); once the author responds or updates, route to human reviewers with concise diagnostic notes.
- **Advisory Only (pass to human reviewers with diagnostic notes):** Used for subjective curation taste (`Strong Accept` vs. `Borderline`), nuanced originality comparisons, and fine-grained raw-video visual judgment that only human eyes on the original media can decide.
- **Calibration Rule:** Do not invent extra acceptance criteria beyond `CONTRIBUTING.md` and `TASK_DESIGN.md`. Do not bounce a PR for trivial wording polish or minor non-blocking suggestions.

---

## Part A: 8 Actionable Bounce Gates (`actionable_fixes`)

If **any** gate below fails with clear, verifiable evidence, recommend `BOUNCE_FOR_FIX` (`waiting-on-author`) with a concise bullet list of what the author needs to add or fix:

1. **`missing_frontier_baseline` (`TASK_DESIGN.md §2.2`):**
   - Check BOTH the PR description and `authoring/` files for at least 1 airgapped (`web_search = 0`) failure run (`reward = 0`) on a qualifying flagship model (`Claude Opus 5.6 xhigh` or `GPT-6.3 Astra xhigh`) with brief attribution showing visual/reasoning failure.
   - Bounce if completely missing, uses only non-qualifying weak models, or clearly failed only due to timeout, missing output file, or prompt/formatting ambiguity.
2. **`weak_solvability_reason` (`TASK_DESIGN.md §3.2`):**
   - Must contain a substantive 3–4 sentence `Solvability Reason` covering all 3 elements: (a) decisive frames/regions/bands, (b) extraction & derivation chain, and (c) uniqueness & why tolerance exceeds observation error.
   - Bounce if absent or purely hand-wavy buzzwords with no concrete cue/derivation.
3. **`missing_or_subjective_gt_provenance` (`TASK_DESIGN.md §3.1`):**
   - Ground truth must originate from independent objective measurements or complete raw records (sensors, official scores, unedited post-cut reveals, calibrated instruments, or authoritative clinical/scientific standards)—never subjective visual estimates or LLM pseudo-labels.
   - Bounce if the PR/code explicitly reveals subjective guessing or LLM pseudo-labeling, or gives zero explanation of how GT was objectively obtained (note: for legacy PRs opened before the PR template added `Ground Truth Provenance`, downgrade mere omission to Advisory unless subjective/LLM-labeled GT is evident).
4. **`missing_disclosure_or_notice` (`CONTRIBUTING.md` General Principles & Licenses):**
   - Bounce if `AI usage disclosure` is completely blank in the PR template, or if a third-party open dataset (`CC-BY`, `MIT`, etc.) requires attribution but omits `NOTICE` / source attribution.
5. **`prompt_verifier_mismatch_or_edge_bug` (`TASK_DESIGN.md §4.3`):**
   - Bounce if `instruction.md` and `tests/evaluate.py` have a concrete mismatch (output filename, JSON keys, units, coordinate frame, tolerance, or pass threshold), OR if `tests/evaluate.py` fails any of the 4 mandatory robustness rules:
     1. Bijection completeness (accepting extra/reused keys in 1-to-1 mappings);
     2. Key uniqueness (order-dependent duplicate JSON keys or whitespace-stripped key collisions);
     3. Inclusive boundary precision (pre-threshold `round()` or float drift flipping exact boundary hits);
     4. Crash-free malformed handling (empty file, invalid JSON, wrong type, `null`/`NaN`/`Inf` must exit `0` with `reward = 0`).
6. **`shortcut_or_high_random_baseline` (`TASK_DESIGN.md §4.1–§4.2`):**
   - Bounce if the blind text-only baseline (0 images, 0 video) achieves `reward = 1.0` on `evaluate.py`, OR if discrete random-guess pass probability is mathematically `>= 5%`.
7. **`clear_taxonomy_misclassification` (`TASK_DESIGN.md §1.1–§1.2`):**
   - Bounce if `[metadata].domain` clearly classifies by recording device instead of discipline, OR `[metadata].capability` clearly violates the documented §1.2 definitions (e.g., labeling hidden physical-state inversion or odometry as `I. Micro-Perception` or `II. Hyper-Capacity` instead of `III. Super-Decoding`).
8. **`visible_leak_or_face_policy_conflict` (`TASK_DESIGN.md §4.1`, `CONTRIBUTING.md`):**
   - Bounce if the 3×3 keyframe sheet (which always includes first & final frames) clearly shows uncropped answer reveals, subtitles/counter readouts leaking the answer, platform watermarks/URLs, OR clearly visible unmasked human faces while `task.toml` declares `face_policy = "strict_zero_face"`.

---

## Part B: Advisory Signals for Human Reviewers (`advisory_notes` — Never Auto-Bounce)

Always inspect and surface concisely for the 2 human reviewers (without auto-bouncing on these alone):

1. **Originality & near-duplicate check (`TASK_DESIGN.md §1.3`):** Compare against same-domain tasks in `registry.json`; name the 1–2 closest existing task IDs and state whether the visual bottleneck genuinely changed.
2. **Difficulty & 5 disallowed patterns (`TASK_DESIGN.md §2.1`):** Flag suspected explicit state collapse, routine static vision, prior/complexity shortcuts, pseudo hyper-capacity, or off-the-shelf classical CV solvability (including if a low-res 3×3 sheet already appears trivially solvable).
3. **Physical well-posedness & §3.4 anti-patterns (`TASK_DESIGN.md §3.4`):** Flag suspected underdetermined physics (fully occluded chaotic acoustics, aliased low-FPS audio retrieval, uncalibrated monocular metric depth, fully occluded actuator decoding) or questionable tolerance bounds.
4. **Media authenticity & audio shortcuts (`TASK_DESIGN.md §3.1, §4.1`):** Flag suspected synthetic/rendered graphics (when not explicitly declared) and, for `audio_visual` tasks, remind reviewers to check whether audio alone can solve the task.
5. **Mandatory Human-Eye Checks (`human_eye_checks`):** List 3–5 concrete frames, regions, or physical cues the human reviewer should verify directly on the raw media.

---

## Required JSON Output Schema (`scripts/ai_prescreen_pr.py`)

```json
{
  "recommendation": "PASS_TO_REVIEWERS | BOUNCE_FOR_FIX",
  "provisional_tier": "Strong Accept | Borderline | Needs Fix | Reject",
  "confidence": "high | medium | low",
  "pillar_summary": {
    "general_principles": "pass | fix | warn",
    "positioning_originality": "pass | fix | warn",
    "difficulty_baseline": "pass | fix | warn",
    "solvability_gt": "pass | fix | warn",
    "anticheat_verifier": "pass | fix | warn"
  },
  "actionable_fixes": [
    {
      "code": "missing_frontier_baseline | weak_solvability_reason | missing_or_subjective_gt_provenance | missing_disclosure_or_notice | prompt_verifier_mismatch_or_edge_bug | shortcut_or_high_random_baseline | clear_taxonomy_misclassification | visible_leak_or_face_policy_conflict",
      "rule_ref": "TASK_DESIGN.md §2.2",
      "location": "PR description / tasks/<id>/tests/evaluate.py:42",
      "issue": "One concise factual sentence.",
      "how_to_fix": "Exact concrete change or material to add."
    }
  ],
  "advisory_notes": [
    "Concise note for human reviewers (e.g. closest v0.1 task ID, difficulty/physics/audio risk)."
  ],
  "human_eye_checks": [
    "Specific frame/region/cue for human-eye inspection on raw media."
  ],
  "one_line_summary": "Single concise English or Chinese summary sentence."
}
```
