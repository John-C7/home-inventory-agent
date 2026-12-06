# 009 tasks

Legend: **HAND-WRITTEN — learner implements** · **AI may implement**

| # | Task | Scenarios | Who |
|---|---|---|---|
| T-009-01 | Model lock, licence guard, `make models`, the CI `uv tree` deny check | SC-009-14, 15 | AI may implement |
| T-009-02 | **MPS smoke matrix:** load and run each candidate (OWLv2-b16e, GDINO-tiny fp32, LLMDet-tiny fp32, SAM 2.1-s, DINOv2-b, RT-DETRv2) on MPS and CPU. Record latency, peak memory, errors and CPU/MPS output parity in `docs/mps-matrix.md` | research gaps | AI may implement. **HAND-WRITTEN:** read the table and choose the defaults |
| T-009-03 | **RED:** scenario tests with the procedural fixture (pasted CC0 objects, known boxes and masks) | all | AI may implement (in a separate session) |
| T-009-04 | Job queue: schema, claim, heartbeat, reaper, backoff, error classes, the 2-process race test | SC-009-10, 11, 12, 13 | AI may implement |
| T-009-05 | Prompt builder + the `detector_prompts` category field | SC-009-02 | AI may implement |
| T-009-06 | `Detector` protocol, OWLv2 + GDINO/LLMDet implementations, the SAHI adapter | SC-009-03, 04, 19 | AI may implement |
| T-009-07 | Segmentation → crop → re-ID wiring (008 modules) | SC-009-01 | AI may implement |
| T-009-08 | **Placement algorithm** (overlap, specificity, anchor, homography hook) | SC-009-05, 06, 07 | **HAND-WRITTEN — learner implements** (small, geometric, and worth knowing cold) |
| T-009-09 | Emission rules (one per item per session, conflicts) | SC-009-08, 09 | **HAND-WRITTEN — learner implements** |
| T-009-10 | Backend: the sighting extension (status, session staging, idempotency, evidence), finalize → one commit, review fold | SC-009-01, 10, 20 | AI may implement |
| T-009-11 | Observation schema file + validation on both sides | SC-009-17 | AI may implement |
| T-009-12 | Zone-mask API + validation + the web mask editor | SC-009-16 | AI may implement |
| T-009-13 | Network egress test (`HF_HUB_OFFLINE`, socket guard) | SC-009-18 | AI may implement |
| T-009-14 | Eval harness `make eval-detect`: matching, size buckets, AP (cross-checked with pycocotools), end-to-end metrics, per-item r̂ᵢ with Wilson CI, `evals/detection.md` | Metrics | AI may implement |
| T-009-15 | Pick the per-category operating thresholds from the PR curves, and the default detector (OWLv2 vs LLMDet) from the eval. Write the ADR | Metrics, open questions | **HAND-WRITTEN — learner implements** |
| T-009-16 | Session page with box overlays, dead-job list | – | AI may implement |
| T-009-17 | `make bench-detect` (latency, RSS) | Constraints | AI may implement |
