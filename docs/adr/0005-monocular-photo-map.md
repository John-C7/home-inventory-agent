# ADR-0005: The photo map is monocular: one photo at a time, placed by hand, shift from right angles

**Status:** superseded by ADR-0018 (2026-10-03) · **Date:** 2026-10-01

## Context
The owner wants a 2D/3D map of their home from photos. Spec 012's accurate pipeline (COLMAP SfM, a metric ArUco marker, Gaussian splats with Brush) needs a video walk, heavy tools, and many minutes per room. We wanted something that works today, from a few phone photos, on a laptop, with permissive licences.

## Options
1. **SfM first (012).** Accurate and automatic, but slow and tool-heavy.
2. **A metric monocular model** (Depth Anything V2 Metric Indoor Small). It gives metres directly, but there's no trustworthy ONNX export: one is Keras-only, and another is an anonymous upload with zero downloads. Exporting it ourselves needs PyTorch.
3. **The relative monocular model (Depth Anything V2 Small, onnx-community export, Apache-2.0) with its own calibration.** This is option 3's catch: relative inverse depth has an unknown scale and shift.
   - **Scale** comes from the phone height the user gives.
   - **Shift:** planarity can't determine it, because an affine change of inverse depth maps planes to planes. The right angles between floor, walls and furniture can (the Manhattan assumption).
   - Photos without clear structure borrow the room's median shift.

## Decision
Option 3, placed by hand on the 014 plan (position + heading), with pitch and roll from the fitted floor. A ray-cast synthetic room checks every piece of maths exactly. A CC0 photo of a real room was checked by hand:
- right-angle error 0.15°, floor RMSE 0.7 cm, a plausible room depth;
- a cluttered photo correctly falls back and warns.

## Consequences
- Maps are approximate (±10–20 cm) and depend on honest placement. The UI says so, and every proposal is a suggestion you apply with one click.
- Nothing needs a GPU, and the model is 99 MB, pinned by revision and SHA-256.
- `mapping.py` accepts `kind: "metric"` already, so option 2 can drop in later.

## Revisit when
012's SfM lands. Its poses replace manual placement, and its dense points replace single-view lifting. Or when a verified metric ONNX export exists.
