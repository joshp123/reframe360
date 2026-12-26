<!-- Written by AI on 2026.12.26 by model gemini 4 neon. -->

# Backlog

Items intentionally deferred past v0.6 so the core 360° reframing workflow stays fast, simple, and rock-solid.

## 1. Automated isolated stick-flick blur repair

**Problem:** Handheld selfie-stick footsteps or wrist flicks (e.g. >300°/s spikes during a 5 ms shutter) bake 40–65 px of physical motion blur into 1–2 isolated raw frames even when the IMU stabiliser holds the world steady.

**Current behaviour (v0.6):** `recording inspect` and `shot validate` flag exact source and output frame numbers where `peak_gyro_deg_per_s * exposure_s` exceeds the blur threshold (and `clip inspect` flags sharp frame-to-frame focus drops), so an agent can trim around them or inspect them at full frame rate.

**Planned upgrade:**
- Optional `--repair-jolts` pass that detects isolated 1–2 frame gyro-spike blurs bracketed by sharp frames and replaces them via optical-flow interpolation from the sharp neighbours (verified end-to-end on real multi-frame stretches, never silently dropping or duplicating frames).
- Longer continuous camera blur: evaluate gyro-guided deep video deblurring (e.g. GyroDVD, CVPR 2026) once an open, fast, cross-platform checkpoint is practical.

## 2. Near-object optical-flow / AI seam stitching

**Problem:** Dual 360° lenses sit ~32.6 mm apart, creating up to ~33 px of parallax at 1 m across the 90° lens seam (vs ~1.6 px on distant scenery).

**Current behaviour (v0.6):** Factory calibration, ND64/guard lens profile scaling, Chromatic Calibration (seam colour matching), and fixed-offset seam alignment handle distant and mid-range scenes cleanly, and `shot validate` / `recording inspect` report exact frame ranges where a tracked subject or tight crop crosses the dual-lens seam.

**Planned upgrade:** Local optical-flow or depth-aware seam warping near the 90° overlap band, strictly behind the existing `Stitcher` boundary so distant scenes pay zero extra render cost and suffer no temporal swimming.

## 3. Pluggable higher-tier VFI models for extreme foreground occlusion

**Problem:** Fast foreground limbs moving across bright backgrounds during slow-motion (`< 1×`) camera-coupled speed ramps can ghost under lightweight two-frame optical flow.

**Current behaviour (v0.6):** Camera-coupled `< 1×` slow motion uses one benchmarked interpolator behind a clean swappable boundary, always fed sharp (`shutter = 0`) frames prior to virtual blur; uniform flat-clip slow motion and Speed Warp remain in DaVinci Resolve.

**Planned upgrade:** Support dropping in newer arbitrary-timestep / non-uniform VFI models (e.g. RIFE 4.26 ONNX, BiM-VFI, GIMM-VFI) through the same frame-interpolation interface without changing the Blood core.

## 4. Multi-camera GPS / route indexing

**Problem:** Insta360 X6 has no built-in GPS unless paired with a phone or GPS remote, though companion cameras (e.g. GoPro) or GPX logs can record UTC-timestamped routes.

**Planned upgrade:** Optional sidecar GPX/GPMF timestamp alignment (`recording inspect --gps <track.gpx>`) reporting real UTC timestamps and coordinates — strictly as structured metadata, never baked-in map graphics.
