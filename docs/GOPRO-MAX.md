# GoPro MAX camera originals

This fork can open an original 5.6K `.360` recording directly. It uses the same CLI, MCP tools, shot format, projections, grading and export verification as Insta360. The renderer reads both HEVC video tracks and the camera's GPMF metadata locally. There is no intermediate panorama, Insta360 file conversion or GoPro desktop application.

Build [this branch from source](../README.md#building-and-testing-from-source). Put FFmpeg and ffprobe on PATH or set `FFMPEG` and `FFPROBE`. A Windows build can also find both executables beside `reframe360.exe`. The usual optional [tracking and interpolation backends](../README.md#optional-backends-swappable) still apply.

## Try a shot

Run these commands in a separate output directory. Replace the sample path and choose a time range inside your recording. Keep the original file unchanged.

```sh
reframe360 recording list ../card -o recordings.jpg
reframe360 recording scan ../card/GS010001.360 --full-sphere --interval 2 -o sheets
reframe360 recording inspect ../card/GS010001.360 -t 10,11,12 -o angles.jpg
reframe360 shot init ../card/GS010001.360 --start 10 --end 15 --reference-frame world --projection stereographic --fov 105 --width 1920 --height 1080 -o shot.json
reframe360 shot validate shot.json
reframe360 shot preview shot.json -o preview.mp4
reframe360 clip export shot.json --color-grade rec709 -o view.mp4
reframe360 clip inspect view.mp4
```

For a 10-bit ProRes 422 HQ master, use `reframe360 clip export shot.json --color-grade none -o master.mov`. The input remains 8-bit SDR. The master cannot recover extra source precision. Use `--strip-metadata` for a public MP4 that should omit the filename, date, timecode and editable shot.

| CLI reference frame | Behaviour |
| --- | --- |
| `world` | Keeps yaw fixed relative to the first frame of the recording while the body turns. Zero yaw is a local reference, independent of the trim point. |
| `camera-heading` | Follows the body's heading with a level horizon. In shot JSON use `camera_heading` and set `heading_smoothing_s` in seconds. |
| `camera` | Attaches the view to the camera body. Useful for comparing motion against the two stabilised modes. |

Adjust the independent yaw, pitch, roll, field of view and source time curves in the shot. Leave `lens_profile` at `auto`. For a constant tilt error use the shot's `horizon_offset_deg` pitch and roll trims. Check any low-gravity, blur or seam warnings in both the preview and the final clip.

## Supported layout and limits

- Use two unrotated GoPro HEVC tracks, each 4096 × 1344, with the same constant rate between 23.976 and 30 fps and the same 8-bit BT.709 colour tags and range. The two tracks and the `gpmd` track must start together at zero. The usable count is the shorter track. One extra video frame on a single strip is allowed. Larger discrepancies fail validation.
- The MAX `.LRV` companion has different optics. Scouting, tracking, stills, preview and export all read the original. Previewing requires more decoding work than an Insta360 proxy. A GoPro Player MP4 export, a single lens, other raster sizes and MAX2 are outside this implementation.
- Both video strips form an equi-angular cubemap. The upper strip contains left, front and right. The lower strip contains down, back and up with rotated axes. Each outer face carries a 64-column overlap. The sampler blends both copies and projects directly to the requested view. It samples individual rays at cube edges. The camera has already mapped its lenses, so the Insta360 optical profiles, adaptive dual-fisheye seam solver and sensor-row timing model do not apply. Nearby objects can still show parallax in the overlap.
- One exposure pose covers all six faces. There is no additional rolling-shutter correction per sensor row. A fast turn can leave physical motion blur. Use `recording inspect` to check the shutter and gyro diagnostics.
- The [GPMF](https://gopro.github.io/gpmf-parser/) reader requires per-frame camera orientation (`CORI`), gravity (`GRAV`) and shutter (`SHUT`), plus timestamped and calibrated `GYRO` and `ACCL`. Image orientation (`IORI`) must be absent or identity. Frame channels may have up to two extra samples at the end. Corrupt fields, missing frames, incompatible clocks and unsupported image rotations fail explicitly. Metadata capture is limited to 64 MiB per recording.
- In the renderer's right/down/forward frame, inverse CORI carries camera rays into the recording's initial frame. Gravity sets up and corrects slow residual tilt. Heading follow uses incremental rotation near vertical where the projected front lens cannot determine yaw. The measured 10 ms timing adjustment applies only to the raw IMU used for motion diagnostics and gravity confidence. The per-frame orientation and shutter stay on the video clock. Further camera modes and firmware versions need independent timing checks.

## Reproduce the checks

Run `blood check`, `blood test` and the release build described in the README. The unit tests cover packed faces, all twelve cube boundaries, overlap blending, colour sampling, missing and shifted telemetry, sign changes in quaternions, rapid turns and movement across both poles.

The optional end-to-end test uses Python 3 and an FFmpeg build with the `libx265` encoder to create a temporary synthetic file. Normal camera decoding requires only an HEVC decoder. From the repository root run

```sh
python3 helpers/check-max.py ./reframe360
```

On Windows pass the path to the built executable, for example `py helpers/check-max.py .\dist\reframe360.exe`. The test creates a 25 fps chart with six different face levels, timed orientation changes, an extra frame on one strip, synthetic IMU data and silent audio. It checks folder discovery, the camera and world views, preview and decoded H.264 output. It does not read user footage.

For a real-camera comparison, record a textured distant background with both cameras. Include a stationary interval, a fast pan, a tilt through vertical and a pass across each lens join. Use the same subject, resolution, projection, field of view, output rate and viewing direction. Align the initial view before comparing body hold against world lock. Measure background motion between frames, horizon drift, seam displacement and preview-to-export alignment. Inspect a frame-accurate seek near the end and check audio duration. Keep all recordings, derived frames and location information outside the repository.

A single 29.97 fps MAX original was exercised on Windows x64 and Linux x86-64. Real near-vertical footage, direct X4 comparisons, other MAX frame rates and the macOS hardware path still require validation. Synthetic coverage alone cannot establish equal image quality.
