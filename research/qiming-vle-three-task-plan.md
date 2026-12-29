## Design-guide audit 2026-12-29

This section documents critical official VLE rejection risks identified during a design-guide audit of the three proposed tasks. All three tasks remain **provisional** and should be **rejected** if no robust new mechanism can be demonstrated.

### Rejection Risk 1 — Task A (D12): Generic Tracking / Routine Person/Object Re-ID

Per the official design guide ([docs/TASK_DESIGN.md](../docs/TASK_DESIGN.md)), generic tracking or routine person/object re-identification is **not accepted** as a valid VLE task. Task A must therefore be redesigned around **independently observable hidden physical state transitions**, not generic tracking. The current formulation relying on document revision and identity tracking under occlusion risks rejection because it reduces to routine re-ID.

**Action required:** Redesign Task A to focus on hidden physical state changes (e.g., physical document alteration, material state transitions) that are independently observable and verifiable through captured sensor data, rather than relying on generic object tracking or re-identification.

### Rejection Risk 2 — Task B (D04): Static Cable Endpoint Tracing / Generic CV Segmentation

Per the official design guide ([docs/TASK_DESIGN.md](../docs/TASK_DESIGN.md) and [docs/CONTRIBUTING.md](../docs/CONTRIBUTING.md)), static cable endpoint tracing and generic computer-vision segmentation are **explicitly excluded** from valid VLE tasks. Task B must therefore use **nontrivial multi-view physical constraints**, not straightforward cable tracing. The current formulation of multi-layer apparatus connectivity reconstruction risks rejection if it reduces to simple endpoint tracing or segmentation.

**Action required:** Redesign Task B to require inference of physical connectivity through nontrivial multi-view geometric constraints (e.g., parallax, occlusion patterns, physical interference) that cannot be solved by static tracing or standard segmentation alone.

### Rejection Risk 3 — Task C (D01): Simple Periodic Peak Counting / FFT / Thresholding

Per the official design guide ([docs/TASK_DESIGN.md](../docs/TASK_DESIGN.md)), simple periodic peak counting, FFT analysis, or thresholding alone cannot qualify as a valid VLE task. Task C therefore needs **qualitatively novel inverse-physics visual inference** with independently recorded ground truth and **no temporal aliasing**. The current formulation of high-speed instrument event-order decoding risks rejection if it can be solved by basic signal-processing heuristics.

**Action required:** Redesign Task C to require genuine inverse-physics reasoning from visual observations, with independently recorded ground truth (e.g., synchronized sensor logs) that rules out temporal aliasing and cannot be solved by naive peak counting, FFT, or thresholding.

### Status

All three tasks above remain **provisional**. They should be **rejected** if no robust new mechanism can be demonstrated that addresses the above risks and satisfies the official design guide requirements.

**Citations:**
- [docs/TASK_DESIGN.md](../docs/TASK_DESIGN.md)
- [docs/CONTRIBUTING.md](../docs/CONTRIBUTING.md)
