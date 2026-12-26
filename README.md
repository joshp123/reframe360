# reframe360

Lets an AI agent edit 360° video from Insta360 cameras (X4, X4 Air, X5, X6) over [MCP](https://modelcontextprotocol.io) or the command line, without Insta360 Studio.

Give an agent your raw `.insv` and `.lrv` recordings. It looks around the full sphere, aims and animates a virtual camera, stabilises and levels the horizon, stitches the two lenses, and renders standard `.mov` (10-bit ProRes 422 HQ) or `.mp4` (H.264) clips in the colour you choose: ungraded camera-native, Rec.709, or through a `.cube` LUT. The clips drop straight into DaVinci Resolve, Premiere, Avid, ffmpeg, or another agent workflow for cutting, grading, sound, and titles.

## How an agent works with it

1. **List what is in the folder.** `list_clips` scans a folder for raw Insta360 recordings (showing each clip's first moment, length, camera, filming time, and colour mode) and reads back the metadata of any finished clips `reframe360` already rendered there.

2. **Look around the sphere.** `inspect_sphere` lays the whole sphere flat with a level horizon and a yaw and pitch grid, so the agent can read off where subjects are. A yellow outline shows a planned framing, red dots mark where the two lenses meet, and `swings` reports when the camera itself was swung fast.

![The whole sphere at two moments, with a planned framing](docs/sphere.jpg)

3. **Preview a camera move.** `preview_reframe` renders stills of the move in seconds, always in normal colour so the agent can check framing before rendering.

![Six frames of a camera move](docs/preview.jpg)

4. **Check a draft, then render.** `reframe_clip` with `draft` produces a small proxy video with sound in a few seconds. Without `draft`, it renders from the full 8K `.insv` recording, keeping the horizon level and the picture steady whatever the camera did. Below, the stick spins at 850° a second: raw on the left, rendered on the right.

![The same two seconds, spinning as recorded and still as rendered](docs/spin.gif)

Every finished render requires an explicit `grade` (`none` for camera-native ungraded footage, `rec709` for normal colour, or the path to a `.cube` LUT), so an agent never silently bakes in a grade you did not ask for.

Every finished clip also stores a JSON note in its metadata recording its colour, source file, filming time, dimensions, codec, camera settings, and keyframes (the filming time is in the standard `creation_time` field as well, and in `.mov` files in a timecode track, so that editors can sort by it). Calling `list_clips` on your output folder reads those notes back, so editors and agents avoid colour-space mistakes and can return to the original recording for another angle.

Automatic subject tracking (following a person through the sphere) is planned for the next release.

## Install

### With Nix (Apple Silicon and Linux)

Nix builds from source and bundles its own `ffmpeg`:

```sh
nix run github:joshp123/reframe360 -- --help        # try it
nix profile install github:joshp123/reframe360      # install it
```

The first build takes a minute or two, which is longer than most MCP clients wait, so run it once yourself first. If Nix says flakes are experimental, add `--extra-experimental-features 'nix-command flakes'`.

### Prebuilt downloads (macOS and Linux)

Without Nix, install [ffmpeg](https://ffmpeg.org/download.html) 5.1 or newer so that `ffmpeg` and `ffprobe` are on your `PATH` (or set `FFMPEG` and `FFPROBE`).

| Platform | Download | Notes |
| --- | --- | --- |
| Mac with Apple Silicon (macOS 14.4+) | `macos-arm64` | Tested on Apple Silicon |
| Mac with Intel (macOS 14.4+) | `macos-x86_64` | Built on Apple Silicon and tested in emulation only; open an issue if it fails to start on real hardware |
| Linux x86_64 | `linux-x86_64` | |
| Linux arm64 | `linux-arm64` | |

For Windows, [build from source](#windows-x64). There is no prebuilt Windows download yet.

Download and unpack the archive for your platform (replace `macos-arm64` as needed):

```sh
curl -L https://github.com/joshp123/reframe360/releases/latest/download/reframe360-macos-arm64.tar.gz | tar -xz
./reframe360 --help
```

### Windows x64

From the checkout, run the following in PowerShell 7.3 or later with Git, LLVM (Clang 16+ and lld-link), the Visual Studio C++ build tools and the Windows SDK installed.

```powershell
.\build-windows.ps1
.\dist\reframe360.exe --help
```

The script downloads and verifies Blood 0.0.23 and FFmpeg 9.1, fetches the locked packages, runs the tests and builds the CLI and MCP server. Keep `reframe360.exe`, `ffmpeg.exe` and `ffprobe.exe` together in `dist`. The two FFmpeg tools are located relative to the executable, so the directory can be moved. Explicit `FFMPEG` and `FFPROBE` environment variables take precedence.

```powershell
$clip = 'D:\Camera files\VID_20260101_120000_00_001.insv'
.\dist\reframe360.exe inspect-sphere $clip --count 4 -o .\sphere.jpg
.\dist\reframe360.exe reframe-clip $clip -o .\shot.mp4 --grade none --keyframes '[{"t":0,"yaw":0},{"t":3,"yaw":30}]'
```

To use MCP on Windows, set the client's command to the absolute path of `dist\reframe360.exe` and its arguments to `["mcp"]`. The checked-in development configuration uses `devenv`.

### Connect to an AI agent (MCP)

In Claude Code:

```sh
claude mcp add reframe360 -- nix run github:joshp123/reframe360 -- mcp   # with Nix
claude mcp add reframe360 -- /path/to/reframe360 mcp                      # with a download
```

In other MCP clients (Codex, Antigravity, and others):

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

Long 4K renders can take several minutes. Raise your client's tool timeout (`tool_timeout_sec` in Codex, `timeoutSeconds` in Antigravity) if it cuts renders short. If a client cancels a call or disconnects, `reframe360` stops rendering promptly.

### Working from a checkout

In a clone of this repository, [devenv](https://devenv.sh) provides a `reframe360` command that always builds from your checkout. Claude Code, Codex, and Antigravity pick up the checked-in MCP configuration once you trust the folder. Run `devenv shell` once yourself first so the initial download and build finishes before an agent connects.

### Upgrading from v0.2.0

Version 0.2.0 was a Python prototype installed with `pip` that fails on X4 and X5 recordings (`Expected >=55 MEI tokens`). Use one of the installs above instead.

Notable changes since v0.2.0:

- Start the MCP server with `reframe360 mcp`.
- `yaw_smooth` is now `follow_seconds`, `no_stab` is `mode: camera`, `aspect` is `width` and `height`, `ease` is `smooth` or `linear`, and `reframe_clip` requires `grade` (`none`, `rec709`, or a `.cube` file).
- `export_resolve_fusion` was removed because it exported camera moves without video. For DaVinci Resolve, render a `.mov` clip with `grade` set to `none`.

## Tools

| Tool | What it does |
| --- | --- |
| `list_clips` | Lists raw 360° recordings in a folder (with first frame, length, camera, time, and colour) and reads back metadata from clips already rendered by `reframe360` |
| `inspect_sphere` | Shows the full 360° sphere at chosen moments with a yaw and pitch grid, lens seam markers, optional framing outline, and fast camera swings |
| `preview_reframe` | Renders a contact sheet of stills for a planned camera move in seconds, in normal colour |
| `reframe_clip` | Renders a stabilised `.mov` (10-bit ProRes 422 HQ) or `.mp4` (H.264) clip with explicit colour (`none`, `rec709`, or a `.cube` LUT); `draft` makes a quick proxy clip first |

The command line exposes the same tools and arguments as the MCP server. Both take their help text and JSON schemas from the same definitions, and errors explain what went wrong and what to try next. Run `reframe360 <tool> --help` for full options:

```sh
reframe360 list-clips DCIM/Camera01 -o clips.jpg
reframe360 inspect-sphere clip.insv -t 2,4,6 -o sphere.jpg
reframe360 reframe-clip clip.insv -o shot.mp4 --grade rec709 \
  --keyframes '[{"t":3.4,"yaw":3,"pitch":-6,"fov":72},{"t":8.6,"yaw":2,"pitch":24,"fov":150}]'
```

Each keyframe sets where the virtual camera points at recording time `t` (in seconds): `yaw` right, `pitch` above the horizon, `roll` clockwise, and horizontal `fov`, all in degrees. The virtual camera passes through every keyframe exactly and eases smoothly between them (`smooth` or `linear`). Setting `fov` to 200 or more with `pitch` at -90 produces a little planet. Adding `at` (output time in seconds) ramps speed smoothly between keyframes or freezes the recording while the virtual camera keeps moving.

## Reporting problems and ideas

Every tool accepts `complaints` (`--complaints` on the command line) so an agent can report bugs, confusion, or missing features alongside its next call.

By default, nothing is sent over the network. The tool returns a link that opens a pre-filled GitHub issue for you to read, edit, and submit if you wish. When the call involves a recording, the link includes technical diagnostics (lens calibration, clock, motion, camera settings, and seam alignment) and strips out the picture, sound, serial number, places, dates, and folder or file names. The factory calibration identifies your camera uniquely across issues.

Set `REFRAME360_COMPLAINTS` to a file path to append complaints locally instead. `devenv shell` sets it to `complaints.md` in the checkout, which git ignores.

## Supported cameras

| Camera / mode | Status |
| --- | --- |
| Insta360 X6 | Tested on 8K originals and proxies, in I-Log and standard colour, with bare lenses and ND64 filters. Lens guards untested |
| Insta360 X5 | Tested on an 8K motorcycle recording with bare lenses (joined within 0.2°, level until the final two seconds of a hard turn). Dive housing stitching is broken |
| Insta360 X4 | Tested on a 4K recording with a lens guard. If the camera misses the guard, the seam can be about 1.5° off |
| Insta360 X4 Air | Tested on an 8K original and its proxy, with bare lenses |
| Dolby Vision (HLG) | Renders with `grade` set to `none` or a `.cube` LUT made for HLG; built-in HLG-to-Rec.709 conversion is not supported yet. Tested on a relabelled X4 recording |
| X3 and older | Unsupported |

Long motorcycle rides with heavy vibration and sustained corners can still cause a few degrees of horizon drift. If a recording fails, report it through `complaints` or [open an issue](https://github.com/joshp123/reframe360/issues).

Use the files straight off the camera (`.insv` and `.lrv`). Exported videos drop the lens calibration and gyro data. Keep each `.lrv` proxy beside its `.insv` original: inspecting and drafts read the proxy, and full renders read the `.insv`.

## How it works

- **Lens calibration:** Each file stores factory calibration for both lenses. `reframe360` corrects for ND filters and lens guards when the camera records them.
- **Seam alignment:** Because the lenses sit 33 mm apart, nearby objects shift across the seam. On every frame, `reframe360` measures the offset around the seam and splits the correction between both lenses.
- **Stabilisation:** `reframe360` reads the gyro at about 1000 Hz, works out its bias from gravity, and projects each row at the time the sensor exposed it to undo rolling shutter.
- **Single-pass projection:** Every output pixel samples the raw dual-fisheye recording once, without stitching to an intermediate equirectangular video first.
- **Motion blur:** When the virtual camera moves, `reframe360` averages each frame across the shutter window set by `shutter_angle` (180° by default, 0 to disable).

## Measured against v0.2.0

Version 0.3 rewrote `reframe360` in [Blood](https://github.com/anomalyco/blood), and the same rendering pipeline powers v0.5. Left is v0.2.0, right is the Blood rewrite, on the same clip, moment, and aim:

![The same frame from v0.2.0 and from this version](docs/old-and-new.jpg)

| Measured on X6 recordings | v0.2.0 | v0.5 |
| --- | --- | --- |
| 8K originals | upside down | right way up |
| Seam offset on distant scenery | 0.22° | 0.07° |
| Seam offset on objects within ~3 m | 1.08° | 0.09° |
| Seam offset on distant scenery through ND64 | 4.90° | 0.11° |
| Seam offset on nearby objects through ND64 | 5.25° | 0.31° |
| Residual shake during camera swings (worst 5% of frames) | 0.30° | 0.17° |
| I-Log colour difference from Insta360's LUT (mean 8-bit levels) | 17.0 | 1.4 |
| Render time for 6 s at 720p from proxy (M4 MacBook Pro) | 43 s | 2.7 s |

At 1080p, 1° is about 20 pixels. Seam figures are medians across ~50 moments from seven clips; near the camera through an ND filter, the worst tenth of frames is still around 2° off. Shake measures frame-to-frame motion change.

## Building from source

`nix build` builds and tests the package. For local development, use [devenv](https://devenv.sh) or install Blood 0.0.23 and Clang 16 or newer:

```sh
devenv shell      # provides Blood and ffmpeg, and rebuilds `reframe360` on demand
blood pkg fetch   # fetches Blood dependencies once
blood test
blood build --lto thin -o reframe360
```

After running `blood pkg update`, update `outputHash` in `nix/reframe360.nix` with the hash `nix build` reports.

## Thanks

[Gyroflow's telemetry-parser](https://github.com/AdrianEddy/telemetry-parser) and the format notes in [orbis-reframe](https://github.com/Schabo/orbis-reframe) made the camera files readable (no code from either project is used). The I-Log curve comes from Insta360's white paper.

MIT licensed.

---

[For AI agents](https://jjpcodes.com/agents/reframe360/)
