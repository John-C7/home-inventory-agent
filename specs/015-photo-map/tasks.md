# 015 tasks

- [x] T1 [AI] Synthetic ray-cast room + independent camera axes + FakeDepth (test harness for everything below)
- [x] T2 [AI] Vectorised RANSAC floor fit with the floor-like constraint (SC-015-05)
- [x] T3 [AI] Manhattan shift search, the fallback shift and the room median (SC-015-06, SC-015-09)
- [x] T4 [AI] camera_to_plan and lift (SC-015-05, SC-015-06)
- [x] T5 [AI] Top-down raster, floor extent, furniture blobs with the wall filter (SC-015-07, SC-015-11)
- [x] T6 [AI] Scans: versioned shots and poses, EXIF focal length before stripping (SC-015-01..03, 12, 13)
- [x] T7 [AI] Build with a per-photo depth cache and a build key for staleness (SC-015-08, SC-015-10)
- [x] T8 [AI] ONNX runner, pinned download with SHA-256, truststore TLS, `make depth` (SC-015-04, SC-015-14)
- [x] T9 [AI] From photos UI: upload, place and aim on the plan, build, proposals (SC-015-15)
- [ ] T10 [HAND] Re-derive the Manhattan argument on paper: show that an affine change of inverse depth maps planes to planes, and when it keeps angles. Add the derivation to `docs/adr/0005`
- [ ] T11 [HAND] Evaluate on 10 of your own room photos (never commit them): note the right-angle error, tilt, and how far the fitted room is from your tape measure. Write the numbers to `evals/photo-map.md`
- [ ] T12 [AI] Optional metric model: export Depth-Anything-V2-Metric-Indoor-Small to ONNX with a pinned script, and add `kind: "metric"` to `depth.py` behind a config flag
