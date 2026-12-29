# GoPro MAX camera originals

reframe360 can open an original GoPro MAX 5.6K `.360` recording directly. It uses the same CLI, MCP tools, shot format, projections, grading and export verification as Insta360. The renderer reads both HEVC video tracks and the camera's GPMF metadata locally. There is no intermediate panorama, Insta360 file conversion or GoPro desktop application.

[Build from source](../README.md#building-and-testing-from-source). Put FFmpeg and ffprobe on PATH or set `FFMPEG` and `FFPROBE`. A Windows build can also find both executables beside `reframe360.exe`. The usual optional [tracking and interpolation backends](../README.md#optional-backends-swappable) still apply.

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

## Optional MAX preview file

Keep the camera's two files in the same folder with the same stem, for example `GS010001.360` and `GS010001.LRV`. Lowercase `.lrv` works too. Pass the **original .360** to the tool and leave it in the shot. The companion alone cannot replace the original. It is optional and contributes video pixels only. The original supplies the recording identity, usable frames, pose, exposure, audio and final export.

Folder thumbnails, scans, frame inspection, tracking and shot previews can use the companion automatically. To compare the same view at preview size, run

```sh
reframe360 shot preview shot.json -o quick.mp4
reframe360 shot preview shot.json --original -o detail.mp4
reframe360 recording inspect ../card/GS010001.360 --original --frames 0 -o first.jpg
```

Check `source_quality` (`proxy` or `original`) and `rendered_from` in the preview result. The validation record still names the original. Scans report `decoded_from` and inspections report `looked_at`. Use `--original` on scan, inspect, track or shot preview for fine detail and seam checks. In MCP set `original` to true. Use `clip export` for full output resolution.

### How reframe360 selects and maps the proxy

- The companion must be an unambiguous regular file with one 1408 × 704 H.264 BT.709 video stream, one GoPro metadata stream and front/back fisheye projection (`FSFB`). The original must identify its cube projection (`EACO`). The creation time, media ID (`MUID`), geometry and both lens calibrations must match. The decoded GPMF payload must match byte for byte. Its digest stays in memory.
- The LRV starts at zero at the original rate and covers every paired frame. Normally it has the same length or one extra picture. The original always sets the last usable frame. Frame zero stays at zero.
- Some MAX cameras save exactly eight extra pictures at the end of the LRV, about 267 ms at 30000/1001 fps. The reader accepts this specific difference only at that rate with equal-length HEVC strips, a 90 kHz clock on all three video tracks and one matching AAC clock in each file. Both AAC tracks must start at zero on a 48 kHz clock and end at the same tick strictly inside the final paired frame. All identity and sensor checks still apply. The extra pictures are never selected. Other length mismatches use the original.
- A missing, unsupported or mismatched companion leaves the original in use. If the decoder cannot supply a requested proxy frame, the tool retries with original pixels. It never writes to the pair. A damaged or missing original cannot be rescued by the LRV.
- Each half is a 704 × 704 lens view. The renderer applies the camera's radial polynomial, axis stretch and relative lens rotation, then stitches the two projected views. The current model assumes recentered 3008-pixel crops of a 4056 × 3040 calibration grid. It estimates row timing from the original gyro with a 21 ms top-to-bottom readout. The middle row shares the original exposure pose. Both crop and readout are empirical estimates from one real camera pair.
- The proxy has less detail and a different stitch from the in-camera cube. Nearby objects, lens joins and rapid pans can differ by several pixels. Check any critical framing with the original.

## Supported layout and limits

- Use two unrotated GoPro HEVC tracks, each 4096 × 1344, with the same constant rate between 23.976 and 30 fps and the same 8-bit BT.709 colour tags and range. The two tracks and the `gpmd` track must start together at zero. The usable count is the shorter track. One extra video frame on a single strip is allowed. Larger discrepancies fail validation.
- A GoPro Player MP4 export, a single lens, other raster sizes and MAX2 are outside this implementation.
- In the `.360` original, both video strips form an equi-angular cubemap. The upper strip contains left, front and right. The lower strip contains down, back and up with rotated axes. Each outer face carries a 64-column overlap. The sampler blends both copies and projects directly to the requested view. It samples individual rays at cube edges. The camera has already mapped its lenses, so the Insta360 optical profiles, adaptive dual-fisheye seam solver and sensor-row timing model do not apply. Nearby objects can still show parallax in the overlap.
- For the `.360` original, one exposure pose covers all six faces. There is no additional rolling-shutter correction per sensor row. A fast turn can leave physical motion blur. Use `recording inspect` to check the shutter and gyro diagnostics.
- The [GPMF](https://gopro.github.io/gpmf-parser/) reader requires per-frame camera orientation (`CORI`), gravity (`GRAV`) and shutter (`SHUT`), plus timestamped and calibrated `GYRO` and `ACCL`. Image orientation (`IORI`) can be absent, identity or a small rotation around the optical axis. The reader accounts for up to 10 degrees of in-camera roll. Other substantial rotations are unsupported. Frame channels may have up to two extra samples at the end. Corrupt fields, gaps within a channel, incompatible clocks and unsupported image rotations fail explicitly. Metadata capture is limited to 64 MiB per recording.
- In the renderer's right/down/forward frame, inverse IORI maps image rays to camera coordinates. Inverse CORI then carries these rays into the recording's initial frame. Gravity is transformed into image coordinates using IORI. Gravity sets up and corrects slow residual tilt. Heading follow uses incremental rotation near vertical where the projected front lens cannot determine yaw. The measured 10 ms timing adjustment applies only to the raw IMU used for motion diagnostics, gravity confidence and proxy row correction. The per-frame orientation and shutter stay on the video clock. Further camera modes and firmware versions need independent timing checks.

### Shutter timestamps

Some MAX recordings have short deviations in the start time (`STMP`) of a shutter packet. Each `SHUT` row still carries the exposure duration for one frame. Open the unmodified `.360` file with its optional LRV beside it. The reader matches exposures to video frames by row index in memory. It keeps the original exposure values, video timing and sensor bytes. The exact GPMF comparison for LRV selection still uses the original bytes.

The usual tolerance is 1 ms relative to the frame clock anchored at the first `CORI` sample. Only `SHUT` can exceed this tolerance. The following checks apply to recordings with complete orientation data. The [one-frame exception](#early-max-exposure-and-orientation-boundaries) below has separate limits.

- The first and last packets are within 1 ms. No deviation exceeds 10 ms, less than a third of a frame at every supported rate.
- At most two consecutive packets exceed 1 ms. Across the recording the limit is 10% of shutter packets rounded down, with one isolated deviation allowed on short clips.
- Every shutter packet has a continuous sample counter (`TSMP`). Shutter, camera orientation and gravity have equal row counts, including any extra rows at the end.

`recording inspect` reports `max_shutter_alignment` only when this exception was used. Its `packets` field counts affected packets across the recording and `max_error_us` gives the largest absolute deviation in microseconds to two decimal places. Shot validation, preview and export include a warning for the recording. A larger or sustained offset still fails. Check the original file if this happens. Orientation, gravity and IMU checks are unchanged.

### Early MAX exposure and orientation boundaries

Some cameras record one more exposure and video frame than orientation and gravity samples. When `CORI`, `IORI` and `GRAV` all end exactly one frame early, the reader can use their common range. It reports `max_unoriented_tail_frames` of 1 in `recording inspect` and drops the final picture. The original file stays unchanged. Use the reported `frame_count` when trimming or seeking.

This exception requires continuous counters on all four channels and at least three packets per channel. Each attitude channel must stay within one sample of the cumulative exposure count at each packet boundary and agree exactly before the final packet. In this case only, fewer than half the shutter packets may exceed 1 ms and at most three in a row. The 10 ms limit, first and last anchors, and strict orientation and gravity clocks still apply. The actual exposure values are preserved.

When the final orientation sample is missing or the recording has significant in-camera roll, previews use the original video strips. The camera-fixed LRV cannot confirm the same timing and image transform in these cases.

## Reproduce the checks

Run `blood check`, `blood test` and the release build described in the README. The unit tests cover packed faces, all twelve cube boundaries, overlap blending, colour sampling, missing and shifted telemetry, sign changes in quaternions, rapid turns and movement across both poles.

The optional end-to-end test uses Python 3 and FFmpeg with `libx265`, `libx264` and AAC encoders to create temporary synthetic pairs. It exercises a late shutter packet, checks the alignment diagnostics and rejects an LRV with different raw timestamps. A second pair at 30000/1001 fps checks the last usable frame, the eight-picture tail and fallback when the audio durations differ. Normal camera decoding requires only an HEVC decoder. From the repository root run

```sh
python3 helpers/check-max.py ./reframe360
```

On Windows pass the path to the built executable, for example `py helpers/check-max.py .\dist\reframe360.exe`. The test creates a 25 fps chart with six different face levels, timed orientation changes, an extra frame on one strip, synthetic IMU data and silent audio. It checks folder discovery, the camera and world views, calibrated synthetic LRV selection, the original override and decoded H.264 output. It exercises missing, truncated, mispaired and corrupt proxies and checks that export still reads the original. It does not read user footage.

For a real-camera comparison, record a textured distant background with both cameras. Include a stationary interval, a fast pan, a tilt through vertical and a pass across each lens join. Use the same subject, resolution, projection, field of view, output rate and viewing direction. Align the initial view before comparing body hold against world lock. Measure background motion between frames, horizon drift, seam displacement and preview-to-export alignment. Inspect a frame-accurate seek near the end and check audio duration. Keep all recordings, derived frames and location information outside the repository.

One 29.97 fps MAX original was exercised on Windows x64 and Linux x86-64. Further Windows x64 testing covered 33 real 29.97 fps pairs. All originals opened, including 11 with short shutter timestamp deviations. All 33 companions worked for previews. In the 13 pairs with eight extra LRV pictures, the front and back views matched the original timing without an offset throughout the shared interval. The first surplus frame was rejected. These checks cover unmodified camera files. Real near-vertical footage, direct X4 comparisons, other MAX frame rates and the macOS hardware path still require validation. Synthetic coverage alone cannot establish equal image quality.
