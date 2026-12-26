# reframe360

`reframe360` lets an AI agent inspect, stabilise, stitch, aim, and render raw Insta360 360° recordings (`.insv` and `.lrv`) into ordinary video clips over MCP or the CLI, replacing manual keyframing in Insta360 Studio.

## Purpose and scope

This tool implements the 360° stage of a professional editing workflow, driven by an agent. It starts with raw camera files and ends with finished flat clips, graded or ungraded, delivered as one long clip or a folder of separate clips ready for any downstream editor or agent workflow (DaVinci Resolve, Premiere, Avid, ffmpeg, or anything else).

This boundary is an explicit decision by the maintainer (Josh): `reframe360` handles only work that requires the full 360° sphere, dual-lens calibration, or camera telemetry, plus full-fidelity inspection of exported flat clips (`clip inspect`, `clip frames`). That includes folder/recording scouting (`recording list`, `recording scan`, `recording inspect`), 3D spherical subject tracking (`track create`, `track correct`, `track inspect`), authoring and validating one editable `shot.json` (`shot init`, `shot validate`, `shot preview`) with decoupled lens projections, continuous over-the-top camera tilts, FlowState horizon levelling, dual-lens stitching, adaptive virtual shutter motion blur, camera-coupled speed ramps/freezes/slow-motion, and verified rendering with explicit colour pipelines (`clip export`).

Work that edits ordinary flat video belongs in downstream editors and tools, including DaVinci Resolve's scripting API. Keep timeline assembly, cuts, trims, transitions, titles, audio mixing, music, loudness normalisation, uniform flat-clip slow-mo / Speed Warp, grain removal, and editor-specific project exporters (such as Resolve Fusion comps) out of this repository unless the maintainer asks to expand scope. Deferred 360° enhancements live in `docs/BACKLOG.md`.

Keep two workflow safeguards intact:

- Require an explicit colour choice on every finished render (ungraded camera-native, Rec.709, or a `.cube` LUT) so an agent never silently bakes in a grade the caller did not ask for.
- Write structured, agent-readable metadata into every rendered clip (source recording, filming timestamp, camera move, and colour profile or LUT) and read it back cleanly through the tool interface, so downstream tools and agents can sort multi-camera footage, avoid colour-space mistakes, and return to the original recording for another angle.

## Agent interface

AI agents are the primary users of `reframe360`, so the interface must be self-documenting without requiring the caller to read source code or the README.

Tool definitions and `///` doc comments in `src/tools.blood` are the single source of truth for both CLI `--help` and MCP `tools/list`, generated at compile time by `@derive(cli.Command, ToolList, ArgumentType)`. The compiler rejects undocumented fields. Write descriptions that state concrete defaults, units, and behaviour.

When a call fails, return a message that explains why it failed and what the caller should change or check next.

Every tool accepts `complaints` so agents can report bugs, confusion, or missing features. When `REFRAME360_COMPLAINTS` points to a file, entries append locally. Otherwise the tool returns a pre-filled GitHub issue URL with local paths, filenames, dates, and media stripped out. Leave submission to the user by returning that link rather than sending anything over the network, because users must see and approve what leaves their machine.

## Working in this repository

The tool is written in [Blood](https://github.com/anomalyco/blood), developed in `devenv`, and packaged with Nix.

Run development commands inside `devenv shell`, which pins Blood and `ffmpeg` and points `REFRAME360_COMPLAINTS` at the git-ignored `complaints.md`. Use `blood check`, `blood test`, and `blood build --lto thin -o reframe360`. Run `nix build` whenever you change dependencies, packaging, or the toolchain.

Keep `version` in `package.blood` and `VERSION` in `src/main.blood` identical. After `blood pkg update`, update `outputHash` in `nix/reframe360.nix`. CI builds `macos-arm64`, `macos-x86_64` (cross-compiled with `--target macos-x64 --lto full`), `linux-x86_64`, and `linux-arm64` with `MACOSX_DEPLOYMENT_TARGET=14.4`. Keep `README.md` download links and documentation aligned with what is actually released and implemented.

Unit tests (`blood test`) verify geometry, orientation, and parsing, while changes to rendering, stitching, colour, metadata, or the MCP/CLI interface need end-to-end verification on real `.insv` and `.lrv` recordings. Inspect the rendered frames, video, metadata, and actual tool responses directly.

8K 360° decoding and rendering can consume gigabytes of RAM if `ffmpeg` buffers frames unboundedly. Keep memory bounded and make sure renders stop promptly when an MCP client cancels or disconnects.

This repository is public, so keep personal footage, unapproved people, camera serial numbers, and private paths out of git, tests, and `docs/`.
