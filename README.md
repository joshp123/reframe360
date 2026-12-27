# reframe360

Lets an AI agent inspect, track, stabilise, reframe, and export raw 360° video from Insta360 cameras (X4, X4 Air, X5, X6) over [MCP](https://modelcontextprotocol.io) or the command line, without Insta360 Studio.

https://github.com/user-attachments/assets/459e4abf-515b-4c0b-a3a0-ab3377f56ac9

[4K on YouTube](https://youtu.be/Z4CS9c43VTE)

Give an agent raw `.insv` and `.lrv` recordings. It scouts whole folders with adaptive contact sheets, inspects exact frames with IMU telemetry, tracks subjects across the 360° sphere, authors one editable `shot.json` with independent curves for timing and camera motion, validates optical and framing risks before rendering, and exports 10-bit ProRes 422 HQ (`.mov`) masters or H.264 (`.mp4`) viewing copies with mandatory post-export verification.

## Scope: reframe360 vs NLE

- **reframe360** owns everything requiring the full 360° sphere, dual-lens calibration, or camera IMU telemetry: folder/recording scouting, spherical subject tracking, FlowState horizon levelling, Direction Lock, rolling-shutter correction, lens guard / ND filter profiles, decoupled lens projections (`rectilinear`, `panini`, `fisheye`, `stereographic`), over-the-top camera moves, adaptive virtual shutter motion blur, camera-coupled speed ramps/freezes/slow-motion, explicit Log/LUT/Rec.709 export, and full-fidelity flat-clip QC (`clip inspect`, `clip frames`).
- **DaVinci Resolve (or any NLE)** owns flat-clip finishing: timeline assembly, cuts, transitions, titles, music, audio cleanup, colour grading beyond Log/LUT, grain removal, uniform flat-clip slow-mo / Speed Warp, and delivery encoding.

Deferred features are tracked in [docs/BACKLOG.md](docs/BACKLOG.md).

## Commands and MCP Tools

The CLI (`reframe360 <noun> <verb>`) and MCP server (`reframe360 mcp`, `snake_case` names) share one compile-time schema generated from `src/tools.blood`:

| Group | CLI (`noun verb`) | MCP Tool | Purpose |
| --- | --- | --- | --- |
| **Recording** | `recording list <folder>` | `recording_list` | List paired `.insv`/`.lrv` recordings, duration, colour mode, thumbnails, and exported clips with embedded metadata |
| | `recording scan <path> -o DIR` | `recording_scan` | Fast folder/recording contact sheets; adaptive ~24-page budget and `-25°..+45°` horizon band by default (`--full-sphere`, `--interval`, `--every-nth-frame`, `--yaw/--pitch/--fov` overrides); skips damaged files |
| | `recording inspect <file>` | `recording_inspect` | Full-sphere yaw/pitch grid + red stitch seam + optional planned `shot.json` outline, or directional crop, plus IMU `swings`, `raw_blur_spikes`, and `low_gravity_trust_ranges` |
| **Track** | `track create <file>` | `track_create` | Track a subject from spherical angles or a normalised 2D `[x0,y0,x1,y1]` box into a portable `.track.json` with honest `measured`/`interpolated`/`lost` intervals and a verification sheet |
| | `track correct <track.json>` | `track_correct` | Add or replace sighting(s) on drifted/lost frames and retrack cleanly |
| | `track inspect <track.json>` | `track_inspect` | Render cropped verification tiles and bounding boxes along a saved track |
| **Shot** | `shot init <recording-or-clip>` | `shot_init` | Generate an editable starter `shot.json` from a recording or extract the embedded `shot.json` from an existing master clip |
| | `shot validate <shot.json \| ->` | `shot_validate` | Shift-left pre-flight check: rejects impossible optics (e.g. `200° rectilinear`), reports exact output-frame blur spikes, seam crossings, low-gravity ranges, over-zoom, `keep_in_frame` violations, slow-mo segments, and `cut_handoff` motion |
| | `shot preview <shot.json \| ->` | `shot_preview` | Render stills (`.jpg`) or a fast proxy video (`.mp4`/`.mov`) stamped `is_preview: true` over the full shot or `--start-frame`/`--end-frame` |
| **Clip** | `clip export <shot.json \| -> -o OUT` | `clip_export` | Full 8K render to `.mov` (10-bit ProRes 422 HQ) or `.mp4` (H.264) with explicit `--color-grade` (`none`, `rec709`, or `.cube`), optional `--strip-metadata`, speed-matched audio, 16-bit slow-mo VFI, and mandatory post-export verification |
| | `clip inspect <video>` | `clip_inspect` | Inspect ANY flat `.mp4`/`.mov`: embedded shot metadata, bitrate/bpp warning, audio sync, scene cut frames, repeated/near-identical adjacent frames, and single-frame focus/blur drops |
| | `clip frames <video> -o DIR` | `clip_frames` | Extract actual frames from ANY flat `.mp4`/`.mov` at native resolution and every single frame (`every: 1`) by default in bounded pages or `--around-second T --radius-frames 12`; warns explicitly if subsampled |

### Composing on the command line

```sh
# 1. Discover material across a shoot folder (adaptive ~24 pages, horizon band)
reframe360 recording scan DCIM/Camera01 -o sheets

# 2. Inspect exact moments with grid, stitch seam, and IMU blur spikes
reframe360 recording inspect VID_..._001.insv -t 10,12.5,15 -o inspect.jpg

# 3. Create, validate, preview, and export one editable shot
reframe360 shot init VID_..._001.insv --start 10 --end 14.5 --yaw 0 -o shot.json
reframe360 shot validate shot.json
reframe360 shot preview shot.json -o preview.mp4
reframe360 clip export shot.json -o master.mov --color-grade none

# 4. Verify the exported clip (or any NLE assembly) at native resolution
reframe360 clip inspect master.mov
reframe360 clip frames master.mov --around-second 1.5 --radius-frames 12 -o verify_frames
```

Unix piping works cleanly (`reframe360 shot init clip.insv | reframe360 shot validate -`): structured JSON goes to stdout, progress and errors go to stderr, and exit codes distinguish success (`0`), runtime errors (`1`), and validation/usage errors (`2`).

### H.264 encoding for MP4

`clip export` and `shot preview` use software encoding (libx264, fast preset, CRF 18) by default. To offload H.264 encoding to an NVIDIA GPU, choose NVENC for that render. The shot file stays portable. Stitching, stabilisation, grading and MOV/ProRes output are unchanged.

```sh
reframe360 shot preview shot.json -o preview.mp4 --encoder nvenc
reframe360 clip export shot.json -o viewing.mp4 --color-grade rec709 --encoder nvenc --max-bitrate-mbps 120
```

NVENC uses the P6 preset, high-quality tuning and variable bitrate with target quality 18. Both encoders output 8-bit 4:2:0 video. The default rate limit scales with output dimensions and frame rate (0.35 bits per pixel per frame for software, 0.48 for NVENC). At 3840 × 2160 and 30 fps this gives about 87 and 119 Mbit/s respectively. Override it with `--max-bitrate-mbps` (1–1000). The encoder can use short bursts above this rate, so a short clip may average more.

MCP accepts `encoder` (`software` or `nvenc`) and `max_bitrate_mbps` on both tools. Video results and embedded clip metadata identify the FFmpeg encoder used.

NVENC requires a compatible NVIDIA GPU, driver and FFmpeg build. Check for `h264_nvenc` in `ffmpeg -hide_banner -encoders`. You can set `FFMPEG` to an alternative executable, including with the Nix package. If NVENC cannot start, the render fails with a diagnostic. Retry with `--encoder software` to use the CPU.

### `shot.json` schema

`shot init` writes a starter `shot.json` whose independent curves are keyed by output frame index (`{"frame": 0, "value": ..., "ease": "smooth"|"linear"}`):

- **Timing & optics:** `recording`, `reference_frame` (`world` | `camera_heading` | `camera`), `heading_smoothing_s`, `horizon_offset_deg` (`{pitch_deg, roll_deg}`), `lens_profile` (`auto` | `bare` | `nd` | `guard`), `width`, `height`, `frame_rate` (`{frames, seconds}`), `duration_frames`, `projection` (`rectilinear` | `panini` | `fisheye` | `stereographic`), `sound` (`clip` | `none`).
- **Independent channels:** `source_time_s` (monotone; equal consecutive values freeze time, `< 1x` slows down with 16-bit VFI, `> 1x` speeds up), `yaw_deg`, `pitch_deg` (unconstrained for over-the-top moves past ±90°), `roll_deg`, `horizontal_fov_deg`, `virtual_shutter_angle_deg`.
- **Timed subject following (`follow`):** array of `{track, from_frame, to_frame, blend_in_frames, blend_out_frames, axes ("full"|"yaw_only"|"pitch_only"|"vertical_plane"), plane_heading_deg, weight, smoothing_s, screen_x, screen_y, auto_fov}`. Relative `track` paths resolve relative to the `shot.json` folder first.
- **Framing checks (`keep_in_frame`):** array of `{track, from_frame, to_frame, margin}` verified by `shot validate` before rendering.

## Install

### Windows x64

Download the [Windows ZIP](https://github.com/joshp123/reframe360/releases/latest/download/reframe360-windows-x86_64.zip) and extract it. Keep `reframe360.exe`, `ffmpeg.exe` and `ffprobe.exe` together. No build tools or WSL are needed. For MCP, set the command to the full path of `reframe360.exe` and the arguments to `["mcp"]`.

The ZIP covers scouting, reframing, preview, export and clip inspection. The default tracker and slow-motion interpolator require macOS. See [optional backends](#optional-backends-swappable) for overrides. The [FFmpeg sources and build script](https://github.com/joshp123/reframe360/releases/latest/download/ffmpeg-windows-source.tar) accompany each Windows release. The Windows build enables both libx264 and h264_nvenc. Only NVENC requires an NVIDIA GPU.

### With Nix (Apple Silicon and Linux)

Nix builds from source and bundles `ffmpeg`:

```sh
nix run github:joshp123/reframe360 -- --help        # try it
nix profile install github:joshp123/reframe360      # install it
```

### Working from a checkout (`devenv`)

In a clone of this repository, [devenv](https://devenv.sh) provides a `reframe360` command that builds directly from your checkout (including the macOS 16-bit VideoToolbox slow-motion helper `reframe360-vfi` when `swiftc` is present) and points `REFRAME360_COMPLAINTS` at local git-ignored `complaints.md`:

```sh
devenv shell
reframe360 --help
```

### Connect to an AI agent (MCP)

```sh
claude mcp add reframe360 -- nix run github:joshp123/reframe360 -- mcp
```

Or in any MCP client config:

```json
{
  "mcpServers": {
    "reframe360": {
      "command": "/path/to/reframe360",
      "args": ["mcp"]
    }
  }
}
```

An agent skill teaching 360° workflow craft and tool composition lives at [skills/reframe360/SKILL.md](skills/reframe360/SKILL.md).

## Optional Backends (Swappable)

- **Camera-coupled slow-motion interpolation (`< 1x`):** Uses the bundled macOS VideoToolbox 16-bit half-float helper (`helpers/reframe360-vfi.swift`, also installed to `$out/share/reframe360/reframe360-vfi.swift` by Nix). `devenv` builds it automatically on macOS; Nix package users on macOS 15+ can compile it with `swiftc -O -parse-as-library reframe360-vfi.swift -o reframe360-vfi` and point `REFRAME360_INTERPOLATOR` at it (or plug in any other interpolator on any platform).
- **3D spherical subject tracking:** Defaults to `helpers/reframe360-track-edgetam.py` (CoreML EdgeTAM; set `REFRAME360_EDGETAM_MODELS` and optionally `REFRAME360_TRACKER_PYTHON`). Swap in any tracker implementing the simple JSON request/response protocol via `REFRAME360_TRACKER`.

## Reporting Problems and Ideas

Every tool accepts `complaints` (`--complaints` on CLI). When `REFRAME360_COMPLAINTS` is set to a file path, entries append locally. Otherwise the tool returns a pre-filled GitHub issue link with personal paths, filenames, dates, and media stripped out; nothing is sent over the network unless you submit it.

## Supported Cameras

- **Insta360 X6, X5, X4, X4 Air:** Supported on raw `.insv` originals and `.lrv` proxies, including I-Log, standard Rec.709, bare lenses, ND filters, and lens guards (`--lens-profile auto|bare|nd|guard`).
- **Dolby Vision (HLG):** Export with `--color-grade none` or a `.cube` LUT for HLG.
- **X3 and older:** Unsupported.

## Building and Testing from Source

```sh
devenv shell
blood pkg fetch
blood test
blood build --lto thin -o reframe360
```

MIT licensed. [Contributors](contributors.md).

---

[For AI agents](https://jjpcodes.com/agents/reframe360/)
