# Research notes: perception and 3D stack (specs 007–013)

**Checked:** 2026-09-30 **Target:** Apple M4 Mac, PyTorch MPS (no CUDA), Python 3.12, public personal repo, local-first.
**Method:** LICENSE files, READMEs and Hugging Face model cards and API tags, fetched directly where possible. When a claim rests only on a search summary or on memory, it's marked **unverified**. Licences change, so re-check them before pinning a model (spec 009 `models.lock.toml`).

> **The rule for this repo:** a *default* component must have **permissive code and weights** (MIT, Apache-2.0 or BSD) and run on M4.
> - Anything copyleft (GPL/AGPL), non-commercial (CC BY-NC, NC-SA, research-only), or under a custom restrictive licence may only be an **opt-in** extra. It's downloaded by the user, never vendored or committed, and it's blocked by the licence guard (SC-009-14) unless it's explicitly allowed.
> - Weights are never committed, whatever their licence.

---

## 1. Recommended default stack (permissive, runs on M4)

| Stage | Default | Code / weights licence | Device on M4 | Notes |
|---|---|---|---|---|
| EXIF strip / re-encode | Pillow (already in MVP) | MIT-CMU (HPND) | CPU | Decode, apply orientation, re-encode. Drop all metadata |
| Face detection (redaction) | **OpenCV YuNet** `face_detection_yunet_2023mar.onnx` | MIT / MIT | CPU (`cv2.FaceDetectorYN`) | Fallback: MediaPipe BlazeFace full-range (Apache-2.0) |
| Person detection (redaction) | **RT-DETRv2** `PekingU/rtdetr_v2_r18vd` (COCO `person`) | Apache-2.0 / Apache-2.0 | CPU safe. MPS unverified | `RTDetrV2ForObjectDetection` |
| Quality gate | OpenCV Laplacian variance + luminance histogram | Apache-2.0 | CPU | |
| Open-vocabulary detection | **OWLv2** `google/owlv2-base-patch16-ensemble` | Apache-2.0 / Apache-2.0 | MPS (plain ViT, no custom kernels). No known MPS bug | `Owlv2ForObjectDetection`. Alternates below |
| Sliced inference | **SAHI** 0.12.x | MIT | n/a | Needs a custom `DetectionModel` wrapper for OWLv2 (see §3) |
| Segmentation | **SAM 2.1** `facebook/sam2.1-hiera-small` (base-plus for enrolment) | Apache-2.0 / Apache-2.0 | MPS "preliminary" per Meta; CPU fallback | `Sam2Model`, `Sam2Processor` |
| Re-ID embeddings | **DINOv2** `facebook/dinov2-base` (ViT-B/14, 86M, 768-d) | Apache-2.0 / Apache-2.0 | MPS | `AutoModel`, `AutoImageProcessor` |
| Place recognition (L2) | **MegaLoc** (`torch.hub gmberton/MegaLoc`) | MIT / MIT | Pure PyTorch, MPS likely (unverified) | 8448-d descriptor. Baseline: DINOv2 GeM |
| Local features + matching | **DISK + LightGlue** (cvg/LightGlue or kornia) | Apache-2.0 / Apache-2.0 | MPS-aware (pruning off on MPS) | SuperPoint excluded (see traps) |
| SfM / pose | **COLMAP 4.2** (`brew install colmap`) + **pycolmap 4.2.1** | BSD-3 | CPU (sparse only; dense MVS needs CUDA) | Global mapper (the former GLOMAP) is built in |
| Depth (L3) | **Depth Anything V2 Small** (relative) + scale/shift alignment to SfM points | Apache-2.0 / Apache-2.0 | MPS (repo picks cuda→mps→cpu) | Metric option: MoGe-2 ViT-S (MIT), MPS unverified |
| Splat training | **Brush** (Rust, WebGPU → Metal) | Apache-2.0 | Metal | Alt: msplat (Apache-2.0, pure Metal) |
| Splat compression | **splat-transform** (PlayCanvas) | MIT | CPU (Node) | PLY → SOG/SPZ |
| Browser viewer | **Spark** `@sparkjsdev/spark` (three.js) | MIT | WebGL2 | Reads PLY, SPZ, SPLAT, KSPLAT, SOG |
| Floor plan import | Apple **RoomPlan** `CapturedRoom` JSON (Codable) | Apple SDK (on-device, iOS) | iPhone/iPad with LiDAR | USDZ as a visual extra |
| Chat alias resolution | **Ollama** + a tool-capable model (e.g. `qwen3`) | Ollama MIT. **Weights licence per model** | Metal | Optional; alias lookup is the fallback |
| Auth (013) | **PyJWT** `pyjwt[crypto]` with `PyJWKClient` | MIT | n/a | Alt: authlib (BSD-3) |

**Why OWLv2 is the default and not Grounding DINO:** both are Apache-2.0 and in HF Transformers.
- OWLv2 is a plain ViT with no custom kernels. It takes a *list* of text queries, which maps one-to-one onto category and alias prompts, and it gives one score per query.
- Grounding DINO / MM-GDINO / LLMDet are stronger on LVIS. But they use deformable attention: there's a reported fp16/bf16 `grid_sample` crash, so they must run in fp32 on MPS. Prompts also go in as one period-separated string with a token limit.
- Both detector families sit behind one `Detector` interface (spec 009), so the choice is a config change. The evaluation (009) decides the final default.

---

## 2. Open-vocabulary detectors

| Name | Code | Weights | M4 | Sizes | Python | Sources |
|---|---|---|---|---|---|---|
| **OWLv2** | Apache-2.0 (transformers) | Apache-2.0 | MPS OK in principle (no custom ops) | base-p16 (-ensemble / -finetuned), large-p14-ensemble ≈0.4B | `Owlv2Processor`, `Owlv2ForObjectDetection` / `AutoModelForZeroShotObjectDetection`, then `processor.post_process_grounded_object_detection(outputs, threshold=0.1, target_sizes=…, text_labels=…)`. The processor pads to a square | https://huggingface.co/google/owlv2-base-patch16-ensemble · https://huggingface.co/docs/transformers/model_doc/owlv2 |
| **Grounding DINO** (HF) | Apache-2.0 | Apache-2.0 | fp32 only on MPS (fp16 grid_sample dtype crash). `disable_custom_kernels` exists | tiny, base (≈0.2B each) | `AutoModelForZeroShotObjectDetection`, `IDEA-Research/grounding-dino-tiny`. Prompt: lower-case `"watch. charger."`. `post_process_grounded_object_detection(outputs, input_ids, threshold=0.25, text_threshold=0.25, target_sizes)`. Old cards say `box_threshold`; current docs say `threshold` | https://huggingface.co/IDEA-Research/grounding-dino-tiny · https://huggingface.co/docs/transformers/model_doc/grounding-dino |
| **MM-Grounding-DINO** | Apache-2.0 | Apache-2.0 | as above | tiny/base/large | `MMGroundingDinoForObjectDetection`, e.g. `openmmlab-community/mm_grounding_dino_tiny_o365v1_goldg_v3det` | https://huggingface.co/docs/transformers/model_doc/mm-grounding-dino |
| **LLMDet** (2025) | Apache-2.0 | Apache-2.0 | as MM-GDINO | tiny/base/large. LVIS minival AP 50.7 / 54.3 / 56.6 | `iSEE-Laboratory/llmdet_tiny` via `AutoModelForZeroShotObjectDetection` | https://huggingface.co/iSEE-Laboratory/llmdet_tiny |
| **OmDet-Turbo** | Apache-2.0 | Apache-2.0 | MPS unverified | swin-tiny ≈0.1B | `OmDetTurboForObjectDetection`, `omlab/omdet-turbo-swin-tiny-hf` | https://huggingface.co/docs/transformers/model_doc/omdet-turbo |
| **Florence-2** | MIT | MIT | Native class avoids the old `flash_attn` requirement on Mac. MPS unverified | base 0.23B, large 0.77B | `Florence2ForConditionalGeneration` + `AutoProcessor`, ids `florence-community/Florence-2-base` (no `trust_remote_code`). Tasks `<OPEN_VOCABULARY_DETECTION>`, `<CAPTION_TO_PHRASE_GROUNDING>`, `<OD>`. It **doesn't give calibrated per-box scores**, which is a problem for SAHI merging and thresholds | https://huggingface.co/docs/transformers/model_doc/florence2 · https://github.com/microsoft/OmniParser/issues/224 |
| **SAM 3 / 3.1** (Meta, Nov 2025 / Mar 2026) | **SAM License** (custom) | SAM License, **gated** | The official repo needs CUDA 12.6+ and Triton. The HF transformers port reportedly runs on Apple Silicon (a user report, unverified by me). An MPS PR is open (facebookresearch/sam3#627) | 848M | `Sam3Model`, `Sam3Processor`, `facebook/sam3`. Text prompt → masks, boxes, scores | https://github.com/facebookresearch/sam3 · https://huggingface.co/docs/transformers/model_doc/sam3 |
| **YOLO-World (Ultralytics)** | **AGPL-3.0** | **AGPL-3.0** (Ultralytics: the licence "covers the training code and the models produced") | `device="mps"` accepted | v8 s/m/l/x-world(v2) | `ultralytics.YOLOWorld` | https://docs.ultralytics.com/models/yolo-world · https://www.ultralytics.com/license |
| **YOLO-World (original, AILab-CVC)** | **GPL-3.0** | GPL-3.0 (`wondervictor/YOLO-World`) | mmyolo/mmcv stack, painful on Mac. CPU/MPS unverified | S/M/L/X | repo scripts | https://github.com/AILab-CVC/YOLO-World |
| **YOLOE (original, THU-MIG)** and **YOLOE-26** (Ultralytics) | **AGPL-3.0** (a fork of Ultralytics) | AGPL-3.0 | as Ultralytics | v8-S/M/L 12/27/45M; 26 n–x | `ultralytics.YOLOE` | https://github.com/THU-MIG/yoloe · https://docs.ultralytics.com/models/yoloe |
| Qwen3-VL (grounding VLM) | Apache-2.0 (4B card) | Apache-2.0 | heavy for batch jobs. Box coordinate format unverified | 4B/8B/30B-A3B | `Qwen3VLForConditionalGeneration` (transformers ≥ 4.57) | https://huggingface.co/Qwen |
| Moondream2 | Apache-2.0 | Apache-2.0 | the card's example uses `mps` | 2B | `trust_remote_code=True`, `model.detect()` | https://huggingface.co/vikhyatk/moondream2 |
| Moondream3-preview | **BSL 1.1** + additional use grant | same | unverified | 9B MoE / 2B active | – | HF card |
| Rex-Omni | **IDEA License 1.0 + Qwen Research License** | same | CUDA docs only | 3B | `RexOmniWrapper` | HF card |
| DINO-X / Grounding DINO 1.5/1.6 | API only (cloud) | no weights | – | – | DeepDataSpace API | – (**violates local-first; excluded**) |
| RF-DETR | Apache-2.0 (XL/2XL: PML 1.0) | same | – | – | closed-set COCO, **not open-vocabulary** | – |

**Answer on YOLO-World / YOLOE:**
- **Yes, both are AGPL-3.0 through Ultralytics, and that covers code and weights.**
- The original YOLO-World is **GPL-3.0**, which is still copyleft. The original YOLOE is **AGPL-3.0**.
- There is no permissive route to either.
- A public repo could legally use them only by licensing the whole repo under AGPL-3.0. They are **excluded** from the default. CI fails if `ultralytics` shows up in the dependency tree (SC-009-15).
- SAHI's `yolo-world` and `yoloe` model types go through Ultralytics, so they're excluded too.

## 3. SAHI (sliced inference)

- **Licence:** MIT (https://github.com/obss/sahi/blob/main/LICENSE). Latest PyPI release is 0.12.6 (2026-08-16) (https://pypi.org/project/sahi/).
- **`get_sliced_prediction(image, detection_model, …)` defaults:**
  - `slice_height` / `slice_width` = None, with `auto_slice_resolution=True`
  - `overlap_height_ratio` / `overlap_width_ratio` = 0.2
  - `perform_standard_pred=True`
  - `postprocess_type="GREEDYNMM"` (or NMM, NMS, LSNMS), `postprocess_match_metric="IOS"`, `postprocess_match_threshold=0.5`, `postprocess_class_agnostic=False`
- **HF support:**
  - The `huggingface` model type covers `AutoModelForObjectDetection` (DETR family).
  - On `main`, zero-shot support is detected only for **Grounding DINO**, via `post_process_grounded_object_detection` or the `GroundingDino` class name. It takes `text_prompt` / `text_labels`, `text_threshold`.
  - **OWLv2, MM-GDINO, LLMDet and OmDet-Turbo need a custom `sahi.models.base.DetectionModel` subclass** (implement `load_model`, `perform_inference`, `_create_object_prediction_list_from_original_predictions`). I found this by reading the code, not by running it.
  - Unverified: whether 0.12.6 on PyPI already ships the zero-shot code that's on `main`.

## 4. Segmentation: SAM 2 / 2.1 / 3

- **SAM 2 / 2.1:**
  - **Apache-2.0** for code and weights, not gated (https://github.com/facebookresearch/sam2).
  - Sizes: tiny 38.9M, small 46M, base-plus 80.8M, large 224.4M.
  - Native transformers classes: `Sam2Model`, `Sam2Processor` (https://huggingface.co/docs/transformers/model_doc/sam2). Or `pip install sam2` (1.1.0).
  - The official notebooks warn: *"Support for MPS devices is preliminary … might give numerically different outputs and sometimes degraded performance."*
  - So spec 009 includes a CPU vs MPS mask-IoU parity test.
- **SAM 3 / 3.1:**
  - The custom **SAM License** (updated 19 Nov 2025) covers code and weights ("SAM Materials"). Gated on HF.
  - It allows commercial use and redistribution *under the licence*, with a copy included. It bans military, ITAR and espionage uses, and forbids reverse engineering.
  - It isn't OSI-approved, so it's opt-in only.
  - It's the most interesting "detect + segment by concept" option (it could replace OWLv2 + SAM 2). The official repo is CUDA-only. Running it on MPS through transformers is **unverified**.

## 5. Embeddings: DINOv2 / DINOv3

- **DINOv2:**
  - **Apache-2.0** for code and weights (https://github.com/facebookresearch/dinov2).
  - ViT-S/14 21M (384-d), B/14 86M (768-d), L/14 300M (1024-d), g/14 1.1B (1536-d). Variants with registers exist.
  - `AutoModel.from_pretrained("facebook/dinov2-base")`. No MPS issues documented. xformers is optional.
  - Unverified: whether the bicubic position-embedding interpolation has a native MPS kernel on every PyTorch version (reportedly added in 2.8). Set `PYTORCH_ENABLE_MPS_FALLBACK=1`.
  - The Cell-DINO and Channel-Adaptive variants are FAIR non-commercial. Don't use them.
- **DINOv3** (Aug 2025):
  - The custom **"DINOv3 License"**, **gated** (https://github.com/facebookresearch/dinov3, https://ai.meta.com/resources/models-and-libraries/dinov3-license).
  - ViT-S/16 21M, S+ 29M, B 86M, L 300M, H+ 840M, 7B. ConvNeXt T/S/B/L.
  - `DINOv3ViTModel` (transformers ≥ 4.56), e.g. `facebook/dinov3-vits16-pretrain-lvd1689m`.
  - Opt-in only. Spec 008 evaluates it as an ablation if the user accepts the licence.

## 6. Depth

| Model | Code | Weights | M4 | Notes / source |
|---|---|---|---|---|
| **DA V2 Small** (relative) | Apache-2.0 | **Apache-2.0** | cuda→mps→cpu in the repo | `depth-anything/Depth-Anything-V2-Small-hf`, `pipeline("depth-estimation")`. 24.8M. https://github.com/DepthAnything/Depth-Anything-V2 |
| DA V2 Base / Large / Giant (relative) | Apache-2.0 | **CC BY-NC 4.0** | – | README licence section. **Excluded** |
| DA V2 Metric (Hypersim indoor ≤ 20 m) | Apache-2.0 | **Conflicting:** the original `.pth` repos are tagged `apache-2.0` on HF (even Base/Large), which contradicts the README's NC rule for Base/Large. The `-hf` ports have **no licence tag**. The Hypersim dataset terms weren't checked | – | Use Small from the original repo if needed. https://huggingface.co/depth-anything/Depth-Anything-V2-Metric-Hypersim-Large |
| Depth Anything 3 | Apache-2.0 | Apache-2.0 for Small, Base, **DA3METRIC-LARGE**, Mono-Large. CC BY-NC for Giant, Large, Nested | hard `xformers` dependency, a likely blocker | https://github.com/ByteDance-Seed/Depth-Anything-3 |
| **MoGe-2** | MIT | MIT | MoGe-2 on MPS unverified. **MoGe-3 officially doesn't support macOS** | metric, 35M–331M, `Ruicheng/moge-2-vits-normal`. https://github.com/microsoft/MoGe |
| Apple Depth Pro | Apple licence | **Conflicting** (the GitHub LICENSE vs the HF tag `apple-amlr`) | unverified | Excluded until clarified |
| UniDepth | CC BY-NC 4.0 | CC BY-NC 4.0 | CUDA + xformers | Excluded |

**Default for L3 (spec 011):** DA V2 Small relative depth, aligned per image to the sparse SfM points that project into it, with a least-squares scale and shift. SfM scale is fixed by an ArUco marker (§9). This avoids every metric-weights licence question. MoGe-2 is the first metric alternative to evaluate.

## 7. Visual place recognition (L2)

| Name | Code | Weights | Descriptor | Entry | Source |
|---|---|---|---|---|---|
| **MegaLoc** | MIT | MIT (HF tag) | 8448-d (DINOv2-B/14 + SALAD-style aggregator) | `torch.hub.load("gmberton/MegaLoc","get_trained_model")` | https://github.com/gmberton/MegaLoc · https://huggingface.co/gberton/MegaLoc |
| SALAD | **GPL-3.0** | not stated | 8448-d | `torch.hub.load("serizba/salad","dinov2_salad")` | https://github.com/serizba/salad |
| CliqueMining | **GPL-3.0** | not stated | – | – | https://github.com/serizba/cliquemining |
| AnyLoc | BSD-3 | DINOv2 (Apache); VLAD centres unlicensed (OneDrive) | 49152-d (ViT-G VLAD) | `torch.hub.load("AnyLoc/DINO","get_vlad_model",…)` (marked WIP) | https://github.com/AnyLoc/AnyLoc |
| BoQ | MIT | not stated | 12288-d | `torch.hub.load("amaralibey/bag-of-queries","get_trained_boq",…)` | https://github.com/amaralibey/Bag-of-Queries |
| EigenPlaces | MIT | not stated | 128–2048-d | `torch.hub.load("gmberton/eigenplaces",…)` | https://github.com/gmberton/EigenPlaces |
| DINOv2 CLS / GeM | Apache-2.0 | Apache-2.0 | 768-d (B/14) | `AutoModel` | – |

None of these states official MPS support. They're plain PyTorch, so they are *likely* to work, but that's **unverified**. In a home with 6–10 viewpoints the task is easy, so the DINOv2 GeM baseline may be enough. Spec 011 measures both.

## 8. Matching, SfM, feed-forward reconstruction

| Name | Code | Weights | M4 | Source |
|---|---|---|---|---|
| hloc | Apache-2.0 | inherits each extractor's licence | hard-codes cuda-or-cpu, so **CPU on a Mac** unless patched | https://github.com/cvg/Hierarchical-Localization |
| **SuperPoint** (Magic Leap) | **"Academic or non-profit organization noncommercial research use only"**, no redistribution | same | – | https://github.com/magicleap/SuperPointPretrainedNetwork/blob/master/LICENSE |
| SuperGlue | same Magic Leap NC licence | same | – | hloc submodule |
| **LightGlue** | Apache-2.0 | Apache-2.0 (matcher) | MPS-aware (pruning disabled on MPS). Flash attention is CUDA-only | https://github.com/cvg/LightGlue |
| **DISK** | Apache-2.0 | Apache-2.0 per the LightGlue README (upstream not stated) | plain CNN | https://github.com/cvlab-epfl/disk |
| ALIKED | BSD-3 | BSD-3 | `deform_conv2d` has **no MPS kernel** (pytorch/vision#7490), so CPU | https://github.com/Shiaoming/ALIKED |
| SIFT + LightGlue | Apache-2.0 (SIFT patent expired 2020) | Apache-2.0 | CPU | LightGlue README |
| XFeat | Apache-2.0 | not stated separately | CPU-oriented | https://github.com/verlab/accelerated_features |
| RoMa | MIT | MIT | unverified | https://github.com/Parskatt/RoMa |
| **COLMAP 4.2** | BSD-3 ("new BSD") | – | `brew install colmap` (arm64, no CUDA). FAQ: without CUDA you get everything "except the dense reconstruction part" | https://formulae.brew.sh/formula/colmap · https://colmap.github.io/faq.html |
| **pycolmap 4.2.1** | BSD-3 | – | `macosx_14_0_arm64` wheels, cp310–cp314 | https://pypi.org/project/pycolmap/ |
| GLOMAP | BSD-3 | – | standalone repo **archived 2026-03-09**. Now `colmap global_mapper` | https://github.com/colmap/glomap |
| VGGT | "VGGT License v1" (commercial OK, military banned) | `VGGT-1B`: **CC BY-NC 4.0**. `VGGT-1B-Commercial`: VGGT licence, **gated** | official code is CUDA-oriented. An unofficial fp32 MPS port exists | https://github.com/facebookresearch/vggt |
| **MapAnything** | Apache-2.0 | `facebook/map-anything`: CC BY-NC. **`facebook/map-anything-apache`: Apache-2.0** (2026-01-20) | MPS unverified | https://github.com/facebookresearch/map-anything |
| Pi3 / Pi3X | BSD-3 | **CC BY-NC 4.0** | CUDA bf16 | https://github.com/yyfz/Pi3 |
| **MASt3R / MASt3R-SfM** | **CC BY-NC-SA 4.0** | CC BY-NC-SA 4.0 **plus training-set licences** (mapfree is "very restrictive") | no CPU/MPS guidance | https://github.com/naver/mast3r |
| DUSt3R | **CC BY-NC-SA 4.0** | same | – | https://github.com/naver/dust3r |

## 9. Gaussian splatting and viewers

- **Brush:**
  - **Apache-2.0**. Rust + Burn on WebGPU, so it uses Metal on macOS (https://github.com/ArthurBrussee/brush).
  - Input: COLMAP or nerfstudio datasets. Output: PLY.
  - It's a fork of a google-research repo, so keep its NOTICE and attribution.
  - The CLI flag names (`--total-steps`, `--export-path`, …) come from secondary sources and are **unverified**. Run `brush --help` and pin the flags in spec 012's plan.
- **msplat:**
  - Apache-2.0. Pure Metal, needs macOS 14+ (https://github.com/rayanht/msplat).
  - Input: COLMAP, nerfstudio, Polycam. Output: PLY.
  - The author's speed claim is unverified.
- **OpenSplat:**
  - **AGPL-3.0**. Metal support. Input: COLMAP, nerfstudio, OpenSfM, ODX. Output: `splat.ply` (also `.splat`, `.spz`). Flags `-n`, `-o` (https://github.com/pierotofy/OpenSplat).
  - It's allowed **only as an external CLI the user installs**. Never vendor it, link it or offer it as a service.
- **gsplat / nerfstudio splatfacto:** Apache-2.0 but **CUDA-only**, so they don't work on M4 (gsplat #163, nerfstudio #3290).
- **Spark:**
  - **MIT**, built by World Labs (https://github.com/sparkjsdev/spark).
  - `import { SparkRenderer, SplatMesh } from "@sparkjsdev/spark"`, then `new SplatMesh({ url })`. Renders together with three.js meshes, which is what the spot boxes need.
  - Formats: PLY (incl. compressed), SPZ, SPLAT, KSPLAT, SOG. The quick-start uses `three@0.180.0`. The minimum three.js version is unverified.
- **GaussianSplats3D:** MIT, but **no longer actively developed**, and its README recommends Spark (https://github.com/mkkellogg/GaussianSplats3D).
- **splat-transform:** **MIT** (https://github.com/playcanvas/splat-transform). PLY ↔ SOG/SPZ, with filters such as `-V opacity,gt,0.5`.

## 10. Apple RoomPlan

Source: https://developer.apple.com/documentation/roomplan

- **Devices:** a LiDAR device only (`RoomCaptureSession.isSupported`). iOS/iPadOS 16+.
- **`CapturedRoom`** is `Codable`, so it can be written as JSON with `JSONEncoder`.
  - Fields: `identifier`, `story`, `version`, `walls`, `doors`, `windows`, `openings`, `objects`. `floors` and `sections` are iOS 17+.
  - A Surface has `identifier`, `parentIdentifier?`, `category`, `confidence`, `transform` (simd_float4x4), `dimensions` (simd_float3), `polygonCorners`, `completedEdges`, `curve?`.
  - An Object has `category`, `confidence`, `transform`, `dimensions`, `attributes`.
- **`export(to:exportOptions:)`** writes **USDZ**, with the options `.parametric`, `.mesh` or `.model`. Whether `.mesh` is the default is unverified. Treat `.model` as iOS 17+.
- **`CapturedStructure`** (iOS 17+) merges rooms, via `StructureBuilder`.
- I found no official iOS 18 or 26 additions.
- **The importer (spec 012) consumes JSON, not USDZ.** JSON has the object categories, sizes and transforms directly.
- **Unverified:** the exact JSON encoding of `simd_float4x4`. It's believed to be a flat array of 16 floats in column-major order. Pin it with a real export fixture before writing the parser.

## 11. Ollama tool calling

Source: https://docs.ollama.com/capabilities/tool-calling

- **Request:** `POST /api/chat` with `"tools": [{"type":"function","function":{"name","description","parameters":<JSON Schema>}}]`.
- **Response:** `message.tool_calls[].function.{name, arguments}`, where `arguments` is a **JSON object** (not a string). Reply with `{"role":"tool","tool_name":…,"content":…}`.
- **Python:** `ollama.chat(model="qwen3", messages=…, tools=[find_item])`. The SDK derives the schema from type hints and the docstring.
- **Streaming with tools:** supported. Accumulate `tool_calls` across chunks.
- **Models tagged "tools":** llama3.1, llama3.2, qwen2.5, qwen3.
- **Licences:** Ollama itself is MIT (https://github.com/ollama/ollama). **Model weights are licensed separately.** Llama 3.x uses the Meta Llama Community Licence. Qwen3's licence is believed to be Apache-2.0 but is **unverified here**.

## 12. Face and person redaction (spec 007)

| Name | Code | Weights | Notes |
|---|---|---|---|
| **OpenCV YuNet** | MIT | MIT (`face_detection_yunet_2023mar.onnx`; 2026may dynamic and int8 variants exist) | `cv2.FaceDetectorYN.create(model, "", (w, h))`, arm64 wheel. https://github.com/opencv/opencv_zoo/tree/main/models/face_detection_yunet |
| MediaPipe BlazeFace full-range | Apache-2.0 | Apache-2.0 (per model card, read via summariser) | short-range is tuned for about 2 m, so use full-range. https://developers.google.com/edge/mediapipe/solutions/vision/face_detector |
| **RT-DETRv2** r18vd (`person`) | Apache-2.0 | Apache-2.0 | `RTDetrV2ForObjectDetection`. MPS unverified (grid_sample), CPU safe |
| DETR R50 | Apache-2.0 | Apache-2.0 | slower CPU fallback |
| InsightFace SCRFD | MIT code | **non-commercial weights** | Excluded |
| RetinaFace (biubug6) | MIT | weights/WIDER FACE terms unverified | Excluded until verified |
| MediaPipe SelfieSegmenter | Apache-2.0 | unverified (model-card PDF unreadable) | not needed |

---

## 13. Licensing traps (summary)

1. **Ultralytics YOLO, YOLO-World and YOLOE are AGPL-3.0 for code *and* weights.** The original YOLO-World is GPL-3.0 and the original YOLOE is AGPL-3.0. SAHI's `yolo-world` and `yoloe` backends pull in Ultralytics.
2. **SuperPoint and SuperGlue** (Magic Leap) are non-commercial research only and forbid redistribution. hloc's submodule and LightGlue's `superpoint.py` / `superpoint_v1.pth` fall under it. The SuperPoint-LightGlue matcher weights are Apache, but they're useless without SuperPoint.
3. **MASt3R and DUSt3R** are CC BY-NC-SA 4.0, plus the training-data licences.
4. **VGGT:** the code licence permits commercial use, but the *default* checkpoint `VGGT-1B` is CC BY-NC. Only the gated `VGGT-1B-Commercial` is usable commercially.
5. **MapAnything:** the default checkpoint is CC BY-NC. Pick `facebook/map-anything-apache`.
6. **Depth Anything V2:** Small is Apache-2.0. **Base, Large and Giant are CC BY-NC 4.0.** The metric checkpoint licences are contradictory.
7. **Depth Anything 3:** Large, Giant and Nested are CC BY-NC. The Mac blocker is `xformers`.
8. **OpenSplat is AGPL-3.0.** Brush and msplat are Apache-2.0.
9. **SALAD and CliqueMining are GPL-3.0.** Don't copy their code into the repo.
10. **SAM 3 / 3.1 and DINOv3** use custom Meta licences with gated downloads. They're usable, but not OSI-approved and not redistributable except under their terms.
11. **VPR weight files** (SALAD, BoQ, EigenPlaces, CliqueMining) have no stated licence of their own. Download them at runtime, never mirror them.
12. **Datasets and sample scenes** (Mip-NeRF 360, Spark demo assets, Hypersim, WIDER FACE) have their own terms. The public repo uses only the synthetic home.
13. **Ollama model weights** (Llama community licence, etc.) are separate from Ollama's MIT licence.

## 14. What I couldn't verify

- **End-to-end MPS runs** for OWLv2, Grounding DINO, MM-GDINO, LLMDet, OmDet-Turbo, Florence-2 (native), RT-DETRv2, MegaLoc, SALAD, AnyLoc, BoQ, MoGe-2, DA3, VGGT (official), MapAnything, RoMa, SAM 3 (transformers port).
  - Spec 009 task T-009-02 is an **MPS smoke matrix** that settles these on the actual machine.
- **SAHI 0.12.6 on PyPI:** whether it includes the HF zero-shot code that's on `main`.
- **Licences:**
  - DA V2 **metric** checkpoints (contradictory tags) and the Hypersim/VKITTI2 dataset terms.
  - Depth Pro weights (GitHub LICENSE vs `apple-amlr`).
  - The upstream DISK weights licence.
  - The XFeat, BoQ and EigenPlaces weights licences.
  - Qwen3 text weights.
- **Brush:** exact CLI flags and export format.
- **Spark:** minimum three.js version.
- **SuperSplat:** import and export formats.
- **RoomPlan:** the default `USDExportOptions`, the JSON encoding of `simd_float4x4`, and any iOS 18 or 26 additions.
- **Model sizes:** exact parameter counts for OWLv2-base, YOLO-World S–X, larger MM-GDINO/LLMDet, and YOLOE-26.
- **Speed:** performance claims (msplat's speed, SAM 2 degradation on MPS), not measured.
