# 012 tasks

Legend: **HAND-WRITTEN — learner implements** · **AI may implement**

| # | Task | Scenarios | Who |
|---|---|---|---|
| T-012-01 | **RED:** scenario tests (synthetic walkthrough, fixtures, Playwright for the viewer) | all | AI may implement (in a separate session) |
| T-012-02 | `recon capture`: an ffmpeg pipe → 007 ingest, with no temp files. Frame selection | SC-012-02, 03 | AI may implement |
| T-012-03 | Features + COLMAP DB + mapper (global, with incremental fallback). Manifest | SC-012-01 | AI may implement |
| T-012-04 | **ArUco scale + gravity Sim3** (triangulate the corners, compute the scale, align the normal to +z). The manual two-point scale | SC-012-01, 04 | **HAND-WRITTEN — learner implements** (the similarity-transform maths) |
| T-012-05 | Trainer adapters (Brush first; msplat; OpenSplat external + licence gate). Pin the Brush flags | SC-012-01, 13 | AI may implement |
| T-012-06 | Compression via splat-transform, file serving with Range/ETag, recon endpoints, activation | SC-012-05, 16 | AI may implement |
| T-012-07 | Viewer: Spark + boxes + answer mode + fallbacks + the test hook | SC-012-06, 08, 15 | AI may implement |
| T-012-08 | Box editor (TransformControls, snapping, save) | SC-012-07 | AI may implement |
| T-012-09 | 2D floor plan `#/plan` + the location `polygon` field | SC-012-08 | AI may implement |
| T-012-10 | Get a real RoomPlan JSON export of a staged room, pin the encoding, and write the fixture | SC-012-09, 11 | **HAND-WRITTEN — learner implements** (you need the device and must check the fixture for personal data) |
| T-012-11 | RoomPlan parser, frame conversion, proposal, apply-in-one-commit | SC-012-09, 10, 11 | AI may implement |
| T-012-12 | **Umeyama alignment + RMS gate** | SC-012-12 | **HAND-WRITTEN — learner implements** |
| T-012-13 | Git guard against splat and point-cloud files | SC-012-14 | AI may implement |
| T-012-14 | `make eval-recon` + `evals/recon.md`, `evals/viewer.md` | Metrics | AI may implement |
| T-012-15 | ADR: splats vs point cloud vs mesh. ADR: Brush vs OpenSplat (licence) | – | **HAND-WRITTEN — learner implements** |
