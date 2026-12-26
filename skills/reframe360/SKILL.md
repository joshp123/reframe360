---
name: reframe360
description: Turn raw Insta360 360° recordings (.insv/.lrv) into clean flat video clips ready for DaVinci Resolve or another NLE using reframe360. Use whenever scouting, tracking, reframing, exporting, or inspecting 360° camera footage.
---

<!-- Written by AI on 2026.12.26 by model gemini 4 neon. -->

# Editing 360° Footage with reframe360

The goal is clean, intentional flat video masters from raw Insta360 `.insv` and `.lrv` recordings, ready to cut, grade, and finish in an NLE such as DaVinci Resolve.

## Scope Boundary: reframe360 vs NLE

`reframe360` owns only work that requires the full 360° sphere, dual-lens calibration, or camera IMU telemetry:

- Discovering material across raw `.insv`/`.lrv` folders (`recording list`, `recording scan`, `recording inspect`).
- Tracking subjects across the 360° sphere (`track create`, `track correct`, `track inspect`).
- Directing one editable virtual camera move (`shot init`, `shot validate`, `shot preview`) with decoupled projection/FOV, FlowState horizon levelling, over-the-top tilts, virtual shutter motion blur, and camera-coupled speed ramps/freezes/slow-motion.
- Exporting full-quality `.mov` (10-bit ProRes 422 HQ) masters or `.mp4` viewing copies with explicit colour pipelines (`clip export`), plus full-fidelity inspection of any flat video (`clip inspect`, `clip frames`).

DaVinci Resolve (or another NLE) owns flat-clip finishing: timeline assembly, cuts, transitions, titles, music, audio wind/voice cleanup, colour grading beyond Log/LUT, grain removal, uniform flat-clip slow motion (Speed Warp), and final delivery encoding.

## How 360° Footage Behaves Differently

- **Rotating the virtual camera is not moving the camera.** Parallax comes only from physical movement (walking, driving, extending a selfie stick). Rotating in place pans across the sphere; combining physical motion with deliberate re-aiming creates depth.
- **Multiple angles exist at the same instant.** One recording holds the environment ahead, the person holding the stick, and the reaction behind simultaneously. Export separate shots of the same moment when the cut wants coverage.
- **Over-the-top moves pass cleanly over 90°.** When an overhead subject (such as a motorway sign or bridge) passes slightly beside the camera, following raw `(yaw, pitch)` swings sideways near zenith. Projecting the track onto a fixed vertical plane (`follow[].axes: "vertical_plane"` with `plane_heading_deg`) tilts smoothly past 90° without a pole jump.
- **Following raw subject positions can inject bob.** Footsteps bounce vertically on a walking subject. Use `follow[].axes: "yaw_only"` or increase `follow[].smoothing_s` so the horizon and pitch stay steady while horizontal framing follows.
- **Camera-body swings bake physical blur into raw exposures.** FlowState stabilises camera orientation, not motion blur already recorded while the shutter was open. `recording inspect` and `shot validate` report exact source and output frame numbers of raw blur spikes (`raw_blur_spikes`) and low-gravity intervals (`low_gravity_trust_ranges`) so you can frame or trim around them.
- **Scouting and judging need different fidelity.** Adaptive contact sheets (`recording scan`) let you cover hours of footage quickly, and proxy previews (`shot preview`) check timing and framing in seconds. Neither can judge final image sharpness, 1–2 frame camera shakes, cut-edge repeated frames, or optical-flow artefacts. Judge finished clips and cuts with `clip inspect` and native-resolution every-frame `clip frames` (`every: 1`, no `max_width`).
- **Match motion across cuts.** `shot validate` reports `cut_handoff` entry and exit angular velocities (`yaw_deg_per_s`, `pitch_deg_per_s`, `roll_deg_per_s`, `playback_speed`) so consecutive shots handed to Resolve connect cleanly in motion.

## Command Composition

CLI commands use noun-verb groups (`reframe360 recording scan ...`, `reframe360 shot validate -`, `reframe360 clip frames ...`) and accept `shot.json` from a file or stdin (`-`); MCP exposes the exact same `snake_case` tools and schemas:

- **Discover:** `recording list` (paired files, duration, fps, frame count, colour) -> `recording scan` (adaptive ~24 pages, horizon band `-25°..+45°` by default; use `--reference-frame camera-heading` for vehicle/moving-camera shoots so forward stays consistent and `--center-yaw 180` if forward lands on the sheet edge; narrow with `--start`/`--end`/`--interval`/`--every-nth-frame` and `--yaw`/`--pitch`/`--fov`) -> `recording inspect` (yaw/pitch grid, red dual-lens seam, IMU blur spikes).
- **Track (when needed):** `track create` (by spherical angles or a 2D normalised `[x0, y0, x1, y1]` box in a displayed view) -> inspect the verification sheet and `measured`/`interpolated`/`lost` intervals -> `track correct` if any frame drifted.
- **Direct & validate:** `shot init` (from a raw recording or an existing master `.mov` with optional `--recording` to reopen and revise) -> edit `shot.json` (`source_time_s`, `yaw_deg`, `pitch_deg`, `roll_deg`, `horizontal_fov_deg`, `projection`, `virtual_shutter_angle_deg`, `follow` with `{track, from_frame, to_frame, blend_in_frames, blend_out_frames, axes, plane_heading_deg, weight, smoothing_s, screen_x, screen_y, auto_fov}`, `keep_in_frame` with `{track, from_frame, to_frame, margin}`) -> `shot validate` -> `shot preview`.
- **Export & verify:** `clip export` with an explicit `color_grade` (`none` for ungraded Log/HLG masters into Resolve, `rec709` for viewing copies, or a `.cube` LUT; add `strip_metadata: true` on public shares) -> `clip inspect` and `clip frames` (`around_second` at every cut or flagged frame).

Report tool bugs, friction, or missing capabilities in the `complaints` field on any call (leaving out personal names, places, and dates).
