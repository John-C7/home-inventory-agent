# Claude Code prompts: perception and 3D

Copy-paste prompts for building lastseen's computer-vision, locator-v2, 3D and auth features. They follow `../04-workflow.md`:
- spec first
- a RED commit of tests in one session, then a GREEN commit in a **fresh** session
- hand-written learning tasks left to you

## Perception & 3D (specs 007–013)

Run them in this order. Each prompt has **Phase A (tests, one session)** and **Phase B (implementation, a new session)**.

- **Dependencies:** 008's review-queue tasks (T-008-08…12) need 009's job queue and proposed sightings. Do 008 Phase B in two passes, as its prompt says.
- **013** can move earlier, as soon as gatehouse M5 (JWKS) and M6 (gateway BFF) exist. Nothing in 007–012 blocks it.

### Preamble (paste at the top of every prompt below)
```text
Repo: lastseen (public, personal). Read CLAUDE.md, docs/research-notes-perception.md, and specs/001-* … 006-* (the MVP contracts: never break their scenarios).
Rules:
- Work only from the spec folder named below (spec.md, plan.md, tasks.md). If the spec is ambiguous or contradicts the MVP code, stop and ask; don't guess.
- Every test names its scenario with @pytest.mark.scenario("SC-0NN-XX") (or the id in the test title for TS/Playwright). scripts/check-scenarios.sh must pass.
- Tasks marked "HAND-WRITTEN — learner implements": DO NOT implement them. Leave a clearly named stub that raises NotImplementedError("HAND-WRITTEN: T-0NN-XX"), with a docstring restating the contract from the spec, and make the tests that need it xfail(strict=True) with that reason. Don't write the maths in comments either.
- Licences: default components must be MIT/Apache-2.0/BSD for code AND weights. Never add ultralytics, insightface, SuperPoint/SuperGlue, MASt3R/DUSt3R, SALAD code, or CC BY-NC weights. Every model goes in perception/models.lock.toml with a pinned revision and licence. Weights are never committed.
- Privacy: never commit real photos, scans, splats or personal data. Tests use generated fixtures or synthetic-home renders only. No network calls at inference time.
- Apple M4, no CUDA: device "auto" = MPS with PYTORCH_ENABLE_MPS_FALLBACK=1, and CPU fallback. Tests must pass on CPU.
- Python 3.12 with uv. FastAPI backend in backend/. The new worker package is perception/. Web is React + Vite + TS in web/.
- Commits: spec(0NN) / test(SC-0NN-XX): red … / feat(SC-0NN-XX): green … Small commits. Don't push.
```

### 1. Spec 007: photo ingest and privacy
```text
<preamble>
Spec: specs/007-photo-ingest-privacy/.
Phase A (this session): implement T-007-01 (the uv workspace + perception/ skeleton + make models with the lock file) and T-007-02 (RED tests for SC-007-01…18).
Generate the fixture images in code: JPEGs with GPS/Make/serial EXIF via piexif, Orientation=6, Gaussian blur, underexposure. For faces and people, use synthetic renders, or images whose licence you record in evals/privacy/SOURCES.md (no photos of real people unless they are public domain and recorded).
Tests must fail for the right reason. Commit "test(SC-007-*): red — ingest and privacy". Stop and list which tests are xfail because of HAND-WRITTEN tasks (T-007-08, T-007-09).
Phase B (NEW session; paste the preamble plus): "Implement specs/007 tasks T-007-03…07, 10–13 until the red tests pass. Don't edit the tests unless one contradicts the spec; if so, stop and explain. Keep redaction fail-closed. Prove SC-007-06 with the temp-dir watch. Leave T-007-08 (coverage L1) and T-007-09 (threshold recalibration) as HAND-WRITTEN stubs. Finish with make eval-privacy output and a summary of timings from make bench-ingest."
```

### 2. Spec 008: item enrolment and re-ID
```text
<preamble>
Spec: specs/008-item-enrolment-reid/. It needs 007 merged.
Phase A: T-008-01, RED tests for SC-008-01…18. For the matching and calibration maths, write tests with hand-built score arrays and exact expected outcomes. For the embedding tests, use synthetic item renders. Commit red.
Phase B, pass 1 (NEW session): implement T-008-02, 03, 04, 06, 11 (SAM 2.1 crops, the DINOv2 embedder with the MPS/CPU parity test, gallery endpoints + enrol job, calibration dataset builder + shrinkage + Platt + yaml writer with dry-run diff, licence gate).
Leave T-008-05 (the matching decision rule) and T-008-07 (the threshold rule τ̂ᵢ) as HAND-WRITTEN stubs behind the ThresholdRule / match interfaces in plan.md. The enrol job may use a temporary centre-point SAM prompt if 009's detector isn't there yet; mark that with TODO(009).
Phase B, pass 2 (NEW session, after spec 009 is merged): implement T-008-08, 09, 10, 12, 13 (review queue + decisions → reviews JSONL commits, gallery growth, stale-calibration handling, the #/review swipe UI and enrol panel, make eval-reid).
```

### 3. Spec 009: detection pipeline
```text
<preamble>
Spec: specs/009-detection-pipeline/. It needs 007 and 008 pass 1.
Phase A: first do T-009-01 (lock + licence guard + the CI uv-tree deny check) and T-009-02 (the MPS smoke matrix → docs/mps-matrix.md: latency, peak RSS, errors, CPU-vs-MPS parity for OWLv2-b16e, GDINO-tiny fp32, LLMDet-tiny fp32, SAM 2.1-s, DINOv2-b, RT-DETRv2). Show me the table and wait for my choice of defaults.
Then T-009-03: RED tests for SC-009-01…20, using a procedural fixture (CC0 object cut-outs pasted onto CC0 room backgrounds at known boxes and masks; record the asset licences). Commit red.
Phase B (NEW session): implement T-009-04, 05, 06, 07, 10, 11, 12, 13, 14, 16, 17.
Key constraints: the SQLite job queue exactly as in the spec (BEGIN IMMEDIATE claim, lease, reaper, and the 2-process race test); a custom SAHI DetectionModel adapter for OWLv2; the additive sighting fields (status/session/observation/evidence) with Idempotency-Key and session staging so each session is still ONE commit; the worker reads photos only through the API.
Leave T-009-08 (placement algorithm), T-009-09 (emission rules) and T-009-15 (operating thresholds + default detector ADR) as HAND-WRITTEN stubs. Finish with make eval-detect on the fixture and make bench-detect numbers.
```

### 4. Spec 010: negative evidence and hide-and-seek
```text
<preamble>
Spec: specs/010-negative-evidence-coverage/. It needs 007–009.
Important: I write the RED tests for this spec myself (T-010-01), and I also write the Bayes update (T-010-03, 04), the metrics (T-010-08) and the recall MLE (T-010-09).
Phase A (this session): only scaffold. Create empty test modules with one skipped placeholder per scenario id (SC-010-01…19), each with the Given/When/Then copied into its docstring, so check-scenarios.sh passes. Create the package layout from plan.md (locator/v2.py, events.py, recall.py; evals/hs/*), with the HAND-WRITTEN functions as NotImplementedError stubs with typed signatures. Commit "chore(010): scaffold".
Phase B (NEW session, after I've written the tests and the hand-written parts): implement T-010-02, 05, 06, 07, 10, 11 around my code. Don't modify my files under locator/v2.py, evals/hs/metrics.py or evals/hs/fit_recall.py; if they have a bug, report it with a failing example instead of fixing it. Add the simulation trial generator and make eval-locator with the CI regression gate (top-3 −5 points fails).
```

### 5. Spec 011: place recognition and pose
```text
<preamble>
Spec: specs/011-place-recognition-pose/. L2 needs 009. L3 also needs 012's reconstruction (do the L3 tasks after 012 T-012-03/04).
Phase A: T-011-01, RED tests for SC-011-01…14 using synthetic-home renders with GT poses, depth and masks (if synthetic-home isn't ready, generate a small textured-box scene with known cameras in code). Commit red.
Phase B (NEW session): implement T-011-02, 04, 05, 06, 09, 10, 11, 12 (MegaLoc + DINOv2-GeM descriptors pinned in the lock; DISK+LightGlue on MPS fp32; MAGSAC homography + checks; photo record v2 intrinsics from EXIF focal at ingest; pycolmap absolute pose (verify the function names against the installed pycolmap 4.2 and note them in plan.md); geometric coverage; the fallback chain).
No SuperPoint anywhere (test it). Leave T-011-03 (the L2 decision rule), T-011-07 (depth alignment) and T-011-08 (lift + ray-interval vote) as HAND-WRITTEN stubs.
```

### 6. Spec 012: 3D view
```text
<preamble>
Spec: specs/012-3d-view/. It needs 007 and 009 (jobs). Web parts need 006.
Phase A: T-012-01, RED tests for SC-012-01…16 (a synthetic walkthrough with an ArUco floor marker; Playwright for the viewer via window.__lastseen3d). For RoomPlan, write the tests against a fixture file I'll provide (T-012-10 is mine); until then, mark those tests xfail with reason "fixture pending T-012-10". Commit red.
Phase B (NEW session): implement T-012-02, 03, 05, 06, 07, 08, 09, 11, 13, 14.
First run `brush --help` on the pinned Brush release and record the real flags in plan.md before writing the adapter. OpenSplat is an external subprocess only, behind licenses.allow_external. ffmpeg is the user's CLI: pipe the frames through memory into 007 ingest, never to temp files. Pin three.js to Spark's peer version. Leave T-012-04 (ArUco Sim3) and T-012-12 (Umeyama + RMS gate) as HAND-WRITTEN stubs. Commit only the synthetic demo SOG (≤ 10 MB) under synthetic-home/demo/.
```

### 7. Spec 013: gatehouse auth
```text
<preamble>
Spec: specs/013-gatehouse-auth/. It needs gatehouse M5 (issuer http://localhost:9000, JWKS http://localhost:9000/oauth2/jwks) and M6 (gateway on :8080, route /lastseen/** → http://localhost:8000 with StripPrefix=1 + TokenRelay) for the e2e tests only.
Phase A: T-013-01 (the refactor to per-request, per-household data roots, with all MVP tests green; commit it separately) and T-013-02 (the test issuer fixture: RSA+EC keys, a JWKS on an ephemeral port, mint()). I write the attack tests myself (T-013-03). Add placeholder skipped tests for SC-013-01…20 with the Given/When/Then in the docstrings. Commit.
Phase B (NEW session, after my attack tests are red): implement T-013-04, 06, 07, 09, 10, 11, 12, 13, 14, 16 with PyJWT's PyJWKClient-style key lookup under OUR KeySet (never from token headers). The web app uses relative api/ URLs, sends X-XSRF-TOKEN, and redirects to VITE_LOGIN_URL on a 401. The route-audit test must prove every /api/** route except /api/health has a scope dependency.
Leave T-013-05 (the JWKS cache state machine) and the authorize(principal, household, action) policy in T-013-08 as HAND-WRITTEN stubs. The e2e Playwright tests are marked e2e and skipped when gatehouse isn't running.
```
