# reframe360

Lets an AI agent edit 360° video from Insta360 cameras, without Insta360 Studio.

The camera records in every direction at once. The agent looks around the recording, decides where a virtual camera should point at each moment, and gets back a normal video: steady, level, with the two lenses joined and the colour converted. It talks to agents over [MCP](https://modelcontextprotocol.io), and works from the command line too.

[![Four moments of an edit made by an agent](docs/edit.jpg)](https://github.com/joshp123/reframe360/releases/download/v0.3.0/arch.mp4)

*[Watch the edit](https://github.com/joshp123/reframe360/releases/download/v0.3.0/arch.mp4) (19 seconds, here without its sound and with two passers-by blurred). Claude Opus 5.6 made it from five raw recordings in five minutes, rendering included. It had no other tools, and one instruction: "Make me a landscape video of 15 to 20 seconds out of them, with me in it."*

## How an agent works with it

**1. It looks around.** `inspect_sphere` lays the whole sphere flat, with the horizon level and a grid of yaw and pitch, so the agent can read off where things are. Yellow is the framing it has in mind, and red dots mark where the two lenses meet.

![The whole sphere at two moments, with a planned framing](docs/sphere.jpg)

**2. It tries a camera move.** `preview_reframe` shows frames of the move in about a second.

![Six frames of a camera move](docs/preview.jpg)

**3. It watches a draft.** `reframe_clip` with `draft` makes a small video of the move, with its sound, in a second or two.

**4. It renders.** `reframe_clip` draws the move from the full 8K recording. The picture stays steady and level whatever the camera did. Here the stick is spun at 850° a second: on the left as recorded, on the right as rendered.

![The same two seconds, spinning as recorded and still as rendered](docs/spin.gif)

## Install

With [Nix](https://nixos.org/download/), on Apple Silicon or Linux. It brings its own ffmpeg:

```sh
nix run github:joshp123/reframe360 -- --help        # try it
nix profile install github:joshp123/reframe360      # keep it
```

Nix builds it from source, which takes a minute or two the first time, longer than an agent waits: run it once yourself first. If Nix says that flakes are an experimental feature, add `--extra-experimental-features 'nix-command flakes'`.

Without Nix, you need [ffmpeg](https://ffmpeg.org/download.html) 5.1 or newer on your `PATH`. Then download reframe360 for your machine:

| Machine | Download |
| --- | --- |
| Mac with Apple Silicon, macOS 14.4 or newer | `macos-arm64` |
| Mac with an Intel processor, macOS 14.4 or newer | `macos-x86_64` |
| Linux | `linux-x86_64` or `linux-arm64` |

```sh
curl -L https://github.com/joshp123/reframe360/releases/latest/download/reframe360-macos-arm64.tar.gz | tar -xz
./reframe360 --help
```

Add it to your agent as an MCP server. In Claude Code:

```sh
claude mcp add reframe360 -- nix run github:joshp123/reframe360 -- mcp   # with Nix
claude mcp add reframe360 -- /path/to/reframe360 mcp                      # with the download
```

Other clients take the same command in their settings:

```json
{ "mcpServers": { "reframe360": { "command": "/path/to/reframe360", "args": ["mcp"] } } }
```

To work on reframe360 itself, use [devenv](https://devenv.sh) in a checkout. `devenv shell` gives you a `reframe360` command that is always the code in the checkout, and Claude Code, Codex and Antigravity find the MCP server when you start them there, once you trust the folder. Run `devenv shell` once yourself first: the first time, it downloads and builds for a minute or two, longer than an agent waits.

A long 4K shot can take minutes to render, and some clients give up on a tool sooner. Raise `tool_timeout_sec` for this server in Codex, or `timeoutSeconds` in Antigravity. A render stops when the client gives up on it or goes away.

### Coming from v0.2.0

Version 0.2.0 was written in Python and installed with `pip`. It stops at X4 and X5 recordings with "Expected >=55 MEI tokens". Use one of the installs above instead, on Intel Macs too. Only Windows has none: there, `git+https://github.com/joshp123/reframe360@v0.2.0` still works for X6 recordings.

The server is now started with `reframe360 mcp`. `yaw_smooth` is called `follow_seconds`, `no_stab` is `mode: camera`, `aspect` is `width` and `height`, and `ease` is `smooth` or `linear`.

## Tools

| Tool | What it does |
| --- | --- |
| `list_clips` | Finds the 360 clips in a folder and shows the first moment of each |
| `inspect_sphere` | Shows everything around the camera at several moments, with a yaw and pitch grid |
| `preview_reframe` | Shows frames of a planned camera move |
| `reframe_clip` | Renders the move: `.mp4` for sharing, or 10-bit ProRes `.mov` for editing in Resolve and the like. `draft` makes a quick small one first |
| `join_shots` | Joins rendered shots into one video, brings their sound to one loudness, and lays music under it if you give some |
| `inspect_cuts` | Shows the frames around every cut in a finished video, and measures its loudness |

The command line has the same tools with the same arguments, and `reframe360 <tool> --help` explains them:

```sh
reframe360 list-clips DCIM/Camera01 -o clips.jpg
reframe360 inspect-sphere clip.insv -t 2,4,6 -o sphere.jpg
reframe360 reframe-clip clip.insv -o shot.mp4 \
  --keyframes '[{"t":3.4,"yaw":3,"pitch":-6,"fov":72},{"t":8.6,"yaw":2,"pitch":24,"fov":150}]'
```

A keyframe says where the virtual camera looks at a time `t`, in seconds: `yaw` to the right, `pitch` above the horizon and `fov` across, all in degrees. The camera passes through every keyframe exactly and moves smoothly between them. A `fov` of 200 or more with `pitch` -90 makes a little planet. A keyframe can also say `at` which second of the shot it comes, which runs the clip faster in between, or stops the world while the view moves on.

## When something gets in the way

Every tool takes `complaints`, on the command line too: an agent says there what confused it or went wrong, as part of its next call. The answer then holds a link that opens a GitHub issue with the complaint filled in, for you to read and send. Nothing is sent by itself.

If the call was about a clip, technical facts about it go in as well: its lens calibration, clock, motion and settings, and how well the two lenses agree. They leave out the picture, the sound, the serial number, places, dates and file names. The calibration is unique to your camera, so two issues about the same camera can be told to belong together.

Set `REFRAME360_COMPLAINTS` to a file to collect complaints there instead, with everything about the call. `devenv shell` sets it to `complaints.md` in the checkout, which git ignores.

## Compared with v0.2.0

Version 0.3 is a rewrite in [Blood](https://github.com/anomalyco/blood). The left picture is v0.2.0, the right one is this version, with the same clip, moment and aim:

![The same frame from v0.2.0 and from this version](docs/old-and-new.jpg)

| Measured on X6 recordings | v0.2.0 | v0.3.0 |
| --- | --- | --- |
| 8K originals | upside down | right |
| How far apart the lenses put distant scenery where they meet | 0.22° | 0.07° |
| The same, for things up to about 3 m away | 1.08° | 0.09° |
| Distant scenery filmed through an ND filter | 4.90° | 0.11° |
| Things near the camera filmed through an ND filter | 5.25° | 0.31° |
| Shake left in a locked shot while the camera swings, its worst 5% of frames | 0.30° | 0.17° |
| I-Log colour, average difference from Insta360's own LUT, in 8-bit levels | 17.0 | 1.4 |
| Time to render a 6 s, 720p shot from the small proxy, on an M4 MacBook Pro | 43 s | 2.7 s |

In a 1080p picture, 1° is about 20 pixels. The rows about the join compare small patches of both lenses' pictures all the way around it, in about 50 moments of seven clips, and give the median. The match is not always found: near the camera and through an ND filter, the worst tenth is still about 2° out. Shake is how much the motion changes from one frame to the next.

`export_resolve_fusion` is gone: its Fusion setup needed a stitched video that the tool could not make. For Resolve, render a `.mov` with `grade` set to `none`.

## How it does it

- **The lenses.** Every camera stores its own factory calibration in each file. reframe360 corrects it for ND filters and lens guards, which the calibration leaves out.
- **The join.** The lenses sit 33 mm apart, so they see near things from two sides. For every frame, reframe360 finds how far apart the two pictures are all around the join, and moves both halfway.
- **Steadiness.** The gyro is read about 1000 times a second, its constant error is worked out from gravity, and every row of the picture is placed by the moment the sensor read it.
- **Sharpness.** Each pixel of the video is looked up in the recording once. Nothing is stitched first and cropped later.
- **Blur.** When the virtual camera moves, each frame is averaged over the time a film camera's shutter would be open. `shutter_angle` changes or stops this.

## Which cameras

| Camera | State |
| --- | --- |
| Insta360 X6 | Tested with 8K originals and proxies, in I-Log and standard colour, with bare lenses and ND64 filters. Not tested with Dolby Vision or lens guards |
| Insta360 X5 | Works on an 8K original from a motorcycle with bare lenses: joined within 0.2°, and level until the last two seconds of a hard turn. In a dive housing the join is broken |
| Insta360 X4 | Works on a 4K original with a lens guard. If the camera did not notice the guard, the join can be about 1.5° out |
| Insta360 X4 Air | Works on an 8K original and its proxy, with bare lenses |
| X3 and older | Not supported |

The X4, X4 Air and X5 were tried on one to two clips each, made public by their owners. Hard riding is the least certain: after minutes of engine vibration and corners the horizon may lean by a few degrees. If a clip fails, say so in `complaints` or [open an issue](https://github.com/joshp123/reframe360/issues).

Give it the files as they came off the camera (`.insv` or `.lrv`). Editing apps drop the lens and motion data when they export. Keep each `.lrv` beside its `.insv`: looking uses the small one, rendering the full one.

## Building it

`nix build` makes the package. To work on the code, use [devenv](https://devenv.sh), or Blood 0.0.23 and Clang 16 or newer:

```sh
devenv shell      # brings Blood and ffmpeg, and builds `reframe360` whenever you run it
blood pkg fetch   # gets Blood's own packages, once
blood test
blood build --lto thin -o reframe360
```

After `blood pkg update`, put the new hash of the packages into `nix/reframe360.nix`: `nix build` says what it is.

## Thanks

[Gyroflow's telemetry-parser](https://github.com/AdrianEddy/telemetry-parser) and the format notes of [orbis-reframe](https://github.com/Schabo/orbis-reframe) made the recordings readable. No code of theirs is used. The I-Log curve comes from Insta360's white paper.

MIT licensed.
