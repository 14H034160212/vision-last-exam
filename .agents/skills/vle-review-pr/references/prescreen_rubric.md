# VLE New-Task Pre-Screen Rubric (Single Source of Truth)

This rubric distills [docs/CONTRIBUTING.md](../../../../docs/CONTRIBUTING.md) and [docs/TASK_DESIGN.md](../../../../docs/TASK_DESIGN.md) into one structured quality pre-screen specification shared by automated API pre-screening (`scripts/ai_prescreen_pr.py`) and local human/agent review (`.agents/skills/vle-review-pr/SKILL.md`).

---

## Decision Philosophy: Actionable Hard Defects vs. Human-Only Final Judgment

- **Actionable Bounce (`BOUNCE_FOR_FIX`, max 1 automated round):** Used ONLY for the **7 genuine hard defects** in Part A when backed by concrete, verifiable evidence across the PR description, submitted task files, `authoring/`, or the 3×3 keyframe sheet. Every note MUST be polite, cite the exact rule (`TASK_DESIGN.md §X.Y`), point to specific `file:line` or missing evidence, and invite the author to reply if anything was overlooked.
- **High-Confidence Reject (`provisional_tier = "Reject"` + `confidence = "high"`):** Reserved strictly for unmistakable AI slop or fundamental acceptance failures backed by concrete substantive Part A evidence (`weak_solvability_reason`, `missing_or_subjective_gt_provenance`, `prompt_verifier_mismatch_or_edge_bug`, `shortcut_or_high_random_baseline`, or `visible_leak_or_face_policy_conflict`). Never mark `Reject` with `confidence = "high"` solely for `missing_simulation_repro_script`, `suspected_visual_info_loss` (contact-sheet-only doubts), minor omissions, taxonomy debates, or verifier edge-case polish.
- **Advisory Only (`advisory_notes` — NEVER auto-bounce):** Used for frontier-model choice/outcome notes (when actually completed, not `pending`/`TBD`), geeky verifier edge cases (whitespace key collisions, float rounding, extra keys), minor `NOTICE` omissions, taxonomy debates, originality comparisons, and subjective curation taste (`Strong Accept` vs. `Borderline`).
- **Calibration Rule:** Do not invent extra acceptance criteria beyond `CONTRIBUTING.md` and `TASK_DESIGN.md`. Read BOTH the PR description AND `authoring/` files before flagging anything missing, never infer a bounce-worthy defect from lines omitted across a `...[truncated ...]` marker or a truncated `Authoring directory files` manifest, and do NOT treat `pending` / `TBD` / `outstanding` placeholders as completed evidence.

---

## Part A: 7 Hard Actionable Bounce Gates (`actionable_fixes`)

If **any** of these 7 gates fails with clear, verifiable evidence (after inspecting BOTH the PR description AND `authoring/`), recommend `BOUNCE_FOR_FIX`:

1. **`weak_solvability_reason` (`TASK_DESIGN.md §3.1–§3.2`):**
   - Check BOTH the PR description and `authoring/` files for a substantive 3–4 sentence `Solvability Reason` covering: (a) decisive frames/regions/bands, (b) extraction & derivation chain, and (c) uniqueness & why tolerance exceeds observation error.
   - Bounce if completely absent across both PR description and `authoring/`, purely hand-wavy buzzwords with zero concrete visual cue or derivation, OR if the task's own metadata/prompt/`authoring/` documents mathematically/physically underdetermined or unobservable target variables.
2. **`suspected_visual_info_loss` (`TASK_DESIGN.md §3.1–§3.2`, bounce-only — NEVER auto-close):**
   - Use ONLY when concrete evidence in the task files/metadata (or unmistakable full-frame masking, blackout, or clip cutoff in the 3×3 sheet) indicates critical physical variables are irreversibly obscured or truncated so the author should clarify or attach high-res keyframes.
   - **Important calibration:** The 3×3 contact sheet samples only 9 frames from the first media file, downscales each tile to `426×240`, and is viewed at low detail. NEVER bounce solely because small details look blurry/pixelated in the downscaled thumbnail or because a brief event may fall between sampled frames—put thumbnail-only doubts in `human_eye_checks` instead.
3. **`missing_or_subjective_gt_provenance` (`TASK_DESIGN.md §3.1`):**
   - Ground truth must originate from independent objective measurements or complete raw records (physical sensors, official scores, unedited post-cut reveals, calibrated instruments, or authoritative clinical/scientific gold standards)—never subjective visual estimates or LLM pseudo-labels.
   - Bounce if the PR/code reveals subjective guessing or LLM pseudo-labeling, or gives zero explanation (across PR description and `authoring/`) of how GT was objectively obtained.
4. **`missing_simulation_repro_script` (`TASK_DESIGN.md §3.1`, bounce-only — NEVER auto-close):**
   - If the task uses controlled simulation or synthetic rendering (declared in `task.toml`, PR description, or `authoring/`), it MUST include reproducible generation script(s) under `authoring/` (check the `Authoring directory files` manifest for `.py`/`.sh`/`.ipynb`/etc.) that regenerate the submitted media and ground truth from parameters/seeds.
   - Bounce ONLY for simulated/synthetic tasks whose `Authoring directory files` manifest is marked **`complete`** and shows zero reproduction/generation scripts. NEVER bounce when the manifest is marked `truncated`, and do NOT apply this gate to real-world captures or published scientific datasets.
5. **`prompt_verifier_mismatch_or_edge_bug` (`TASK_DESIGN.md §4.3`):**
   - Bounce ONLY for **substantive specification/verifier contradictions** (output filename, required JSON schema keys, units, coordinate frame, or tolerance/threshold mismatch between `instruction.md` and `tests/evaluate.py`) OR an **unhandled crash on malformed input** (missing file, invalid JSON, wrong type, `null`/`NaN`/`Inf` not exiting `0` with `reward = 0`).
   - Do **NOT** bounce for minor verifier edge cases (whitespace-stripped key collisions, pre-threshold float rounding drift, extra ignored keys)—put those in Part B `advisory_notes` instead (malformed JSON, `NaN`/`Infinity`, and duplicate JSON keys are checked deterministically by CI on new tasks).
6. **`shortcut_or_high_random_baseline` (`TASK_DESIGN.md §4.1–§4.2`):**
   - Bounce if the blind text-only baseline (0 images, 0 video) clearly achieves `reward = 1.0` on `evaluate.py` (or literal GT leaks in prompt examples / obvious periodic label order), OR if discrete random-guess pass probability is mathematically `>= 5%`.
7. **`visible_leak_or_face_policy_conflict` (`TASK_DESIGN.md §4.1`, `CONTRIBUTING.md`):**
   - Bounce if the 3×3 keyframe sheet (which always includes first & final frames) clearly shows uncropped answer reveals, subtitles/counter readouts leaking the answer, platform watermarks/URLs, OR clearly visible unmasked human faces while `task.toml` declares `face_policy = "strict_zero_face"`.

---

## Part B: Advisory Signals for Human Reviewers (`advisory_notes` — Never Auto-Bounce)

Always inspect and surface concisely for the human reviewers (NEVER put these into `actionable_fixes`):

1. **Frontier model self-evaluation (`TASK_DESIGN.md §2.2`):** Summarize which mainstream model(s) the author ran (GPT / Claude / Gemini / Qwen, etc., airgapped or not) and whether it failed (`reward = 0`) or passed. Do **NOT** bounce for using a non-Opus/non-Astra model or even if a tested model solved it (authors may still submit high-quality tasks with rationale for human evaluation); note if no frontier check was reported at all so reviewers can follow up.
2. **Verifier edge-case hygiene (`TASK_DESIGN.md §4.3`):** Note any missing non-CI edge checks (whitespace-stripped key collisions, pre-threshold `round()` float drift on inclusive bounds, or ignored extra keys) as non-blocking reviewer suggestions. (Malformed JSON, `NaN`/`Infinity`, and duplicate JSON keys are enforced deterministically by CI on new tasks.)
3. **Disclosure, `NOTICE`, & taxonomy (`CONTRIBUTING.md`, `TASK_DESIGN.md §1.1–§1.2`):** Note omitted AI usage disclosure, minor attribution/`NOTICE` gaps, or suspected `domain`/`capability` misclassifications as advisory hints.
4. **Real-world vs. controlled simulation & originality (`TASK_DESIGN.md §1.3, §3.1`):** Real-world captures and scientific recordings are strongly preferred; flag non-real-world / synthetic / simulated media so reviewers can discuss it individually (flag cheap static/matplotlib fake videos disguised as real-world capture!). Also name the 1–2 closest existing `v0.1` task IDs from `registry.json` and state whether the visual bottleneck genuinely changed.
5. **Difficulty, physics, audio shortcuts, & human-eye checks (`TASK_DESIGN.md §2.1, §3.4, §4.1`):** Flag suspected human-solvable / classical-CV / underdetermined physics patterns, remind reviewers to check audio-only shortcuts on `audio_visual` tasks, and list 3–5 concrete `human_eye_checks` (frames, regions, or physical cues) to verify directly on the raw media.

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
      "code": "weak_solvability_reason | suspected_visual_info_loss | missing_or_subjective_gt_provenance | missing_simulation_repro_script | prompt_verifier_mismatch_or_edge_bug | shortcut_or_high_random_baseline | visible_leak_or_face_policy_conflict",
      "rule_ref": "TASK_DESIGN.md §3.2",
      "location": "PR description / tasks/<id>/tests/evaluate.py:42",
      "issue": "One concise factual sentence.",
      "how_to_fix": "Exact concrete change or material to add."
    }
  ],
  "advisory_notes": [
    "Concise note for human reviewers (e.g. frontier model tested, closest v0.1 task ID, controlled simulation note, or non-blocking verifier hygiene suggestion)."
  ],
  "human_eye_checks": [
    "Specific frame/region/cue for human-eye inspection on raw media."
  ],
  "one_line_summary": "Single concise English or Chinese summary sentence."
}
```
