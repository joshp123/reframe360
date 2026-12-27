"""Package the same files as the native download, with the binary's own MCP tools."""

import json
import os
from pathlib import Path
import subprocess
import sys
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo


def describe(executable):
    requests = [
        {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {
            "protocolVersion": "2025-11-25", "capabilities": {},
            "clientInfo": {"name": "mcpb", "version": "1"},
        }},
        {"jsonrpc": "2.0", "method": "notifications/initialized"},
        {"jsonrpc": "2.0", "id": 2, "method": "tools/list"},
    ]
    messages = "".join(json.dumps(request) + "\n" for request in requests)
    replies = subprocess.check_output(
        [executable.resolve(), "mcp"], input=messages.encode(), timeout=30
    ).splitlines()
    init, listing = (json.loads(reply)["result"] for reply in replies)
    server = init["serverInfo"]
    tools = [{"name": t["name"], "description": t["description"]} for t in listing["tools"]]
    if server["name"] != "reframe360" or not tools or listing.get("nextCursor"):
        raise SystemExit("Expected the complete reframe360 tool list")
    return server["version"], tools


def package(target, folder):
    platform = {"macos": "darwin", "linux": "linux", "windows": "win32"}[target.split("-")[0]]
    entry = "reframe360.exe" if platform == "win32" else "reframe360"
    version, tools = describe(folder / entry)
    if os.getenv("GITHUB_REF_TYPE") == "tag" and os.environ["GITHUB_REF_NAME"] != "v" + version:
        raise SystemExit(f"Release tag does not match reframe360 {version}")

    files = [entry, "LICENSE"]
    config = {"command": "${__dirname}/" + entry, "args": ["mcp"]}
    if platform == "win32":
        files.extend([
            "ffmpeg.exe", "ffprobe.exe", "FFmpeg-COPYING.txt", "x264-COPYING.txt",
            "nv-codec-headers-COPYING.txt",
        ])
    elif platform == "darwin":
        config["env"] = {
            "PATH": "/opt/homebrew/bin:/usr/local/bin:${HOME}/.nix-profile/bin:/run/current-system/sw/bin:/usr/bin:/bin"
        }

    manifest = json.loads(Path(__file__).with_name("mcpb.json").read_text(encoding="utf-8"))
    manifest.update(
        version=version,
        server={"type": "binary", "entry_point": entry, "mcp_config": config},
        compatibility={"platforms": [platform]},
        tools=tools,
    )
    with ZipFile(f"reframe360-{target}.mcpb", "w") as archive:
        for name in sorted(files + ["manifest.json"]):
            member = ZipInfo(name)
            member.create_system = 3
            member.external_attr = (0o100755 if name == "reframe360" else 0o100644) << 16
            if name == "manifest.json":
                data = (json.dumps(manifest, indent=2) + "\n").encode()
            else:
                data = (folder / name).read_bytes()
            archive.writestr(member, data, compress_type=ZIP_DEFLATED)


if __name__ == "__main__":
    package(sys.argv[1], Path(sys.argv[2]))
