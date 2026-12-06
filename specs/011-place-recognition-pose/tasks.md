# 011 tasks

Legend: **HAND-WRITTEN — learner implements** · **AI may implement**

| # | Task | Scenarios | Who |
|---|---|---|---|
| T-011-01 | **RED:** scenario tests on synthetic renders (poses, depth, masks) | all | AI may implement (in a separate session) |
| T-011-02 | Descriptors (MegaLoc, DINOv2 GeM), `vpr.db`, `vpr_index` job, lock entries | SC-011-01, 13 | AI may implement |
| T-011-03 | **L2 decision rule** (τ, δ, mismatch) and choosing τ/δ from the eval's score distributions | SC-011-01, 02, 03 | **HAND-WRITTEN — learner implements** |
| T-011-04 | DISK + LightGlue matching, homography + checks, polygon warp, coverage penalty | SC-011-04, 05 | AI may implement |
| T-011-05 | Photo record v2 `intrinsics` (007 ingest change + migration) | SC-011-11 | AI may implement |
| T-011-06 | Pose: retrieval, 2D–3D, pycolmap absolute pose, acceptance | SC-011-06, 11 | AI may implement |
| T-011-07 | **Depth alignment** (robust affine fit in disparity space) with a synthetic-plane unit test | SC-011-07 | **HAND-WRITTEN — learner implements** |
| T-011-08 | **Lift + ray-interval vote + nested-box rule** | SC-011-08, 09 | **HAND-WRITTEN — learner implements** (the camera maths: K⁻¹, cam_from_world inversion) |
| T-011-09 | Geometric coverage vis(B) with the depth test | SC-011-10 | AI may implement |
| T-011-10 | Spaces API + validation. The fallback chain + recorded reasons | SC-011-11, 14 | AI may implement |
| T-011-11 | Licence gates for SuperPoint and non-permissive depth | SC-011-06, 12 | AI may implement |
| T-011-12 | `make eval-localise` + `evals/localise.md` | Metrics | AI may implement |
| T-011-13 | ADR: hloc-style localisation without SuperPoint. ADR: homography (L2) vs pose (L3) | – | **HAND-WRITTEN — learner implements** |
