"""Exercise encoder failure, cancellation and disconnect with a real, local shot.

Run on Linux or macOS with python3 tests/writer_failures.py ./reframe360 shot.json
and FFmpeg on PATH. The shot must reference a local .insv and contain at least
two normal frames. Only the encoder is replaced. Keep the input shot and footage
outside version control.
"""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
from threading import Timer


def rpc(method, params, request_id=None):
    msg = dict(jsonrpc="2.0", method=method, params=params)
    if request_id is not None:
        msg["id"] = request_id
    return json.dumps(msg) + "\n"


def run(exe, shot, mode, action):
    with tempfile.TemporaryDirectory() as folder:
        root = Path(folder)
        marker = root / "blocked"
        out = root / "clip.mp4"
        out.write_bytes(b"existing edit")
        stub = root / "ffmpeg"
        stub.write_text(f"""#!{sys.executable}
import os, sys, time
from pathlib import Path
if 'pipe:0' not in sys.argv:
    os.execvp(os.environ['REAL_FFMPEG'], ['ffmpeg', *sys.argv[1:]])
Path(sys.argv[-1]).touch()
assert sys.stdin.buffer.read(1)
if os.environ['WRITER_TEST'] == 'error':
    sys.exit('simulated encoder failure')
if os.environ['WRITER_TEST'] == 'flush':
    while sys.stdin.buffer.read(65536):
        pass
Path(os.environ['WRITER_MARKER']).touch()
time.sleep(20)
""")
        stub.chmod(0o700)
        env = dict(os.environ, FFMPEG=str(stub), WRITER_MARKER=str(marker),
                   WRITER_TEST=mode, REAL_FFMPEG=os.environ.get("FFMPEG") or "ffmpeg")
        args = dict(shot=str(shot), output_path=str(out), color_grade="none")

        with subprocess.Popen([exe, "mcp"], env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                              text=True, encoding="utf-8") as p:
            try:
                p.stdin.write(rpc("initialize", {"protocolVersion": "2025-11-25"}, 1))
                p.stdin.write(rpc("notifications/initialized", {}))
                p.stdin.write(rpc("tools/call", {"name": "clip_export", "arguments": args}, 2))
                p.stdin.flush()
                if mode != "error":
                    deadline = time.monotonic() + 40
                    while not marker.exists():
                        assert p.poll() is None and time.monotonic() < deadline, "encoder never blocked"
                        time.sleep(0.02)
                    time.sleep(0.35)
                if action == "cancel":
                    p.stdin.write(rpc("notifications/cancelled", {"requestId": 2}))
                if action == "disconnect":
                    p.stdin.close()
                else:
                    p.stdin.write(rpc("ping", {}, 3))
                    p.stdin.flush()
                    # Keep stdin open until the reply. Closing it signals a disconnect.
                    guard = Timer(40 if mode == "error" else 6, p.kill)
                    guard.start()
                    try:
                        for request in (1, 2, 3):
                            reply = json.loads(p.stdout.readline())
                            assert reply["id"] == request
                            if request == 2:
                                result = reply["result"]
                                assert result["isError"]
                                message = result["content"][0]["text"]
                                expected = "simulated encoder failure" if mode == "error" else "stopped"
                                assert expected in message, message
                    finally:
                        guard.cancel()
                    p.stdin.close()
                p.wait(timeout=6)
                assert p.returncode == 0
            finally:
                if p.poll() is None:
                    p.kill()
        assert out.read_bytes() == b"existing edit"
        assert not list(root.glob("clip.mp4.*")), "encoder left a partial file"
        print(mode, action, "passed", flush=True)


if __name__ == "__main__":
    exe, shot = map(Path, sys.argv[1:])
    for mode, action in [("error", "exit"), ("write", "cancel"),
                         ("write", "disconnect"), ("flush", "cancel")]:
        run(exe.resolve(), shot.resolve(), mode, action)
