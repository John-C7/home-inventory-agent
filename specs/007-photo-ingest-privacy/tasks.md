# 007 tasks

Legend: **HAND-WRITTEN — learner implements** · **AI may implement**

| # | Task | Scenarios | Who |
|---|---|---|---|
| T-007-01 | uv workspace, `perception/` package skeleton, `make models` (pinned downloads, licence recorded) | SC-007-18 | AI may implement |
| T-007-02 | **RED:** tests from every scenario, with generated fixture images (GPS EXIF, orientation, blur, dark, faces from synthetic renders) | all | AI may implement (in a separate session from the implementation) |
| T-007-03 | Decode, orientation, sRGB, EXIF time read, metadata drop, JPEG marker checker | SC-007-01, 16, 17 | AI may implement |
| T-007-04 | Redaction: YuNet + RT-DETRv2, box growth, fill/pixelate, fail closed | SC-007-03, 04, 05 | AI may implement |
| T-007-05 | In-memory upload handling, the temp-dir watch test, original-hash absence test | SC-007-02, 06 | AI may implement |
| T-007-06 | Quality metrics and verdict | SC-007-08, 09 | AI may implement |
| T-007-07 | Session state machine, idle sweeper, JSONL writer, one commit at the terminal state, projection tables, rebuild | SC-007-10, 11, 12 | AI may implement |
| T-007-08 | Coverage L1 (noisy-OR, zone → spot inheritance, processed flag, occlusion) | SC-007-13, 14, 15 | **HAND-WRITTEN — learner implements** (it's the input to your locator. Know every term) |
| T-007-09 | Recalibrate the quality thresholds: label 50 private photos "would you retake?", plot the ROC for sharpness and luma, and pick warn/reject points. Record the choice in an ADR | Metrics | **HAND-WRITTEN — learner implements** (the threshold choice) |
| T-007-10 | Privacy eval set (synthetic humans) plus the `make eval-privacy` report `evals/privacy.md` (recall, over-redaction) as a CI gate | Metrics | AI may implement the harness. **HAND-WRITTEN:** review every miss image by hand |
| T-007-11 | Capture page in the web app (session, viewpoint picker, retake feedback) | SC-007-08, 10 | AI may implement |
| T-007-12 | Viewpoints CRUD | – | AI may implement |
| T-007-13 | Startup guard for `privacy.mode = off` | SC-007-07 | AI may implement |
| T-007-14 | ADR: synchronous redaction in the request path; fill vs blur | – | **HAND-WRITTEN — learner implements** |
