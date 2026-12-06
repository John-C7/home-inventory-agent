# 008 tasks

Legend: **HAND-WRITTEN — learner implements** · **AI may implement**

Order note: T-008-01…07 can be done before 009 (they need only enrolment photos). T-008-08…12 need 009's proposed sightings and job queue.

| # | Task | Scenarios | Who |
|---|---|---|---|
| T-008-01 | **RED:** tests from the scenarios (fixtures: synthetic item renders, hand-built score arrays for the matching and calibration maths) | all | AI may implement (in a separate session) |
| T-008-02 | SAM 2.1 wrapper + crop (box and point prompts, area-bound fallback) | SC-008-04 | AI may implement |
| T-008-03 | DINOv2 embedder (`crop-v1`, pooling, TTA, device fallback) + MPS/CPU parity test | SC-008-05 | AI may implement |
| T-008-04 | Gallery endpoints, item YAML gallery block, enrolment status, `enrol` job | SC-008-01, 02, 03, 16 | AI may implement |
| T-008-05 | Matching: candidate set, s₁/s₂, background-aware margin, outcome table | SC-008-06, 07, 08, 09 | **HAND-WRITTEN — learner implements** (it's the open-set decision rule, and an interview talking point) |
| T-008-06 | Calibration dataset builder (label sources, weights, disjointness), shrinkage, Platt fitting, yaml writer, dry run + diff | SC-008-10, 11 | AI may implement |
| T-008-07 | **The threshold rule τ̂ᵢ** (FPR target vs Youden vs cost-weighted). Plot the genuine/impostor histograms first, write the rule, and justify it in an ADR | SC-008-10 | **HAND-WRITTEN — learner implements** (the calibration choice) |
| T-008-08 | Review queue: projection, uncertainty ordering, decisions → review JSONL commit, sighting status effects | SC-008-12, 13, 14 | AI may implement |
| T-008-09 | Gallery growth from confirmations (farthest-point, cap, closeups protected) | SC-008-18 | AI may implement |
| T-008-10 | Stale calibration detection + `reembed` job | SC-008-15 | AI may implement |
| T-008-11 | Licence gate for the encoder (uses 009's `licenses.allow`) | SC-008-17 | AI may implement |
| T-008-12 | Web: enrol panel + `#/review` swipe queue with the "which one?" UI | SC-008-08, 14 | AI may implement |
| T-008-13 | `make eval-reid` harness + `evals/reid.md` | Metrics | AI may implement the harness. **HAND-WRITTEN:** interpret the results and write the README paragraph |
