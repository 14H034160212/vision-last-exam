# Qiming VLE Three-Task Development Plan

## Status: HYPOTHESES ONLY — NOT YET VALIDATED

All three tasks described below are **proposed hypotheses only**. None have been validated, tested, or submitted as pull requests. Each requires extensive independent verification before submission.

## Task A: D12 — Occluded Physical Document Revision and Identity Tracking with Independent Camera Capture/Action Log

**Concept:** Design a VLE task where a model must track revisions and identity of a physical document under occlusion, using an independent camera capture and action log as ground truth.

**Requirements before submission:**
- Separate real licensed assets (physical documents, camera captures, action logs)
- Objective ground truth derived independently from the action log
- Harbor 1.4 compliant task package
- Oracle and nop baseline verification
- Robustness testing against adversarial conditions
- Frontier-model testing to confirm discriminability
- Originality check against existing tasks
- 1 PR per task

## Task B: D04 — Multi-Layer Scientific Apparatus Connectivity Reconstruction Using Real Captured Views and Independently Measured Connectivity

**Concept:** Design a VLE task where a model must reconstruct multi-layer connectivity of a scientific apparatus from real captured views, with ground truth from independently measured physical connectivity.

**Requirements before submission:**
- Separate real licensed assets (apparatus views, connectivity measurements)
- Objective ground truth from independent physical measurement
- Harbor 1.4 compliant task package
- Oracle and nop baseline verification
- Robustness testing against adversarial conditions
- Frontier-model testing to confirm discriminability
- Originality check against existing tasks
- 1 PR per task

## Task C: D01 — High-Speed Instrument Event-Order Decoding with Real Video and Independent Synchronized Sensor Log

**Concept:** Design a VLE task where a model must decode the correct event order from high-speed instrument video, with ground truth from an independently synchronized sensor log.

**Requirements before submission:**
- Separate real licensed assets (high-speed video, synchronized sensor logs)
- Objective ground truth from independent sensor data
- Harbor 1.4 compliant task package
- Oracle and nop baseline verification
- Robustness testing against adversarial conditions
- Frontier-model testing to confirm discriminability
- Originality check against existing tasks
- 1 PR per task

## General Notes

- **No task PR has been submitted.** All three tasks remain in the proposal/hypothesis phase.
- **Coauthorship is not guaranteed.** Any coauthorship will be determined through discussion with task maintainers per the contribution guidelines.
- Each task must independently pass all validation gates before submission.
- No tests have been completed for any of the three tasks at this time.
