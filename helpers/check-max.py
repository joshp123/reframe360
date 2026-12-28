"""Exercise the MAX CLI offline with synthetic HEVC strips, GPMF and audio."""

import argparse
import json
import math
import os
from pathlib import Path
from struct import pack
import subprocess
import tempfile


FPS = 25
# Forward, right, back, left, up and down in the camera's right/down/forward frame.
H = math.sqrt(0.5)
POSES = [(1, 0, 0, 0), (H, 0, H, 0), (0, 0, 1, 0),
         (H, 0, -H, 0), (H, H, 0, 0), (H, -H, 0, 0)]
FRAMES = 4 * len(POSES)


def tag(key, kind, size, data):
    return pack(">4scBH", key, kind, size, len(data) // size) + data + bytes(-len(data) % 4)


def telemetry():
    def stream(name, kind, size, data):
        b = tag(b"STMP", b"J", 8, pack(">Q", 1000000))
        if kind == b"s":
            b += tag(b"SCAL", b"s", 2, pack(">h", 10000 if name != b"ACCL" else 1000))
        if name in (b"GYRO", b"ACCL"):
            b += tag(b"MTRX", b"f", 36, pack(">9f", 1, 0, 0, 0, 1, 0, 0, 0, 1))
        return tag(b"STRM", b"\0", 1, b + tag(name, kind, size, data))

    cori, gravity = bytearray(), bytearray()
    for w, x, y, z in POSES:
        cori += pack(">4h", *(round(v * 10000) for v in (w, x, y, z))) * 4
        down = (2 * (x * y - w * z), 1 - 2 * (x * x + z * z), 2 * (y * z + w * x))
        gravity += pack(">3h", *(round(v * 10000) for v in down)) * 4
    fields = (stream(b"CORI", b"s", 8, cori)
              + stream(b"GRAV", b"s", 6, gravity)
              + stream(b"SHUT", b"f", 4, pack(">f", .004) * FRAMES)
              + stream(b"GYRO", b"s", 6, bytes(6 * FRAMES * 32))
              + stream(b"ACCL", b"s", 6, pack(">3h", 9807, 0, 0) * FRAMES * 8))
    return tag(b"DEVC", b"\0", 1, fields)


def metadata_track(payload):
    """Describe one gpmd sample so FFmpeg can remux it with a known codec tag."""
    def box(name, content):
        return pack(">I4s", 8 + len(content), name) + content

    def words(*values):
        return pack(f">{len(values)}I", *values)

    ftyp = box(b"ftyp", b"isom" + words(512) + b"isomiso2")
    mdat = box(b"mdat", payload)
    matrix = words(65536, 0, 0, 0, 65536, 0, 0, 0, 1 << 30)
    clock = words(0, 0, 0, FPS, FRAMES)
    mvhd = box(b"mvhd", clock + words(65536, 1 << 24, 0, 0) + matrix + bytes(24) + words(2))
    tkhd = box(b"tkhd", words(3, 0, 0, 1, 0, FRAMES) + bytes(16) + matrix + bytes(8))
    mdhd = box(b"mdhd", clock + words(0))
    hdlr = box(b"hdlr", bytes(8) + b"meta" + bytes(12) + b"GoPro MET\0")
    dinf = box(b"dinf", box(b"dref", words(0, 1) + box(b"url ", words(1))))
    stbl = box(b"stsd", words(0, 1) + box(b"gpmd", words(0, 1)))
    stbl += box(b"stts", words(0, 1, 1, FRAMES))
    stbl += box(b"stsc", words(0, 1, 1, 1, 1))
    stbl += box(b"stsz", words(0, len(payload), 1))
    stbl += box(b"stco", words(0, 1, len(ftyp) + 8))
    minf = box(b"minf", box(b"nmhd", words(0)) + dinf + box(b"stbl", stbl))
    trak = box(b"trak", tkhd + box(b"mdia", mdhd + hdlr + minf))
    return ftyp + mdat + box(b"moov", mvhd + trak)


def camera_file(cwd):
    def strip(shades, count):
        graph = f"color=black:s=4096x1344:r={FPS}:d={count/FPS}"
        for shade, x, width in zip(shades, [0, 1376, 2720], [1376, 1344, 1376]):
            graph += f",drawbox=x={x}:y=0:w={width}:h=1344:color=0x{shade * 0x010101:06x}:t=fill"
        # An alternating stripe makes accidental repeats visible to the export verifier.
        return graph + ",drawbox=x=0:y=460:w=4096:h=110:color=white:t=fill:enable='mod(n,2)'"

    (cwd / "sensor.mp4").write_bytes(metadata_track(telemetry()))
    # One extra frame on the first strip and non-adjacent video streams.
    subprocess.run([
        os.getenv("FFMPEG", "ffmpeg"), "-v", "error", "-nostdin",
        "-f", "lavfi", "-i", strip([146, 26, 66], FRAMES + 1),
        "-f", "lavfi", "-i", strip([226, 106, 186], FRAMES),
        "-f", "lavfi", "-i", f"anullsrc=r=48000:cl=stereo:d={FRAMES/FPS}",
        "-i", "sensor.mp4", "-map", "0:v", "-map", "2:a", "-map", "3:d", "-map", "1:v",
        "-c:v", "libx265", "-preset", "ultrafast", "-x265-params", "log-level=error:pools=4:colorprim=bt709:transfer=bt709:colormatrix=bt709",
        "-color_range", "tv", "-colorspace", "bt709", "-color_trc", "bt709", "-color_primaries", "bt709",
        "-metadata:s:v", "handler_name=GoPro H.265", "-c:d", "copy", "-c:a", "aac",
        "-f", "mp4", "chart.360",
    ], cwd=cwd, check=True)


def check(exe, cwd):
    def run(*args):
        data = subprocess.check_output([exe, *args], cwd=cwd)
        return json.loads(data)

    def verify_centres(video, expected):
        centres = subprocess.check_output([
            os.getenv("FFMPEG", "ffmpeg"), "-nostdin", "-v", "error", "-i", video,
            "-vf", "crop=16:16,scale=1:1", "-f", "rawvideo", "-pix_fmt", "gray", "-",
        ], cwd=cwd)
        if len(centres) != FRAMES or any(abs(a - b) > 5 for a, b in zip(centres, expected)):
            raise ValueError(f"{video} unexpected centre levels {list(centres)}")

    camera_file(cwd)
    # A companion file must never be treated as an Insta360 proxy or opened for a preview.
    (cwd / "chart.lrv").touch()
    listing = run("recording", "list", ".", "-o", "list.jpg")
    if listing["recordings_found"] != 1 or listing["recordings"][0]["frame_count"] != FRAMES:
        raise ValueError("Incorrect pairing or frame count")
    for mode in ("world", "camera"):
        shot = f"{mode}.json"
        run("shot", "init", "chart.360", "--end", str(FRAMES / FPS), "--reference-frame", mode,
            "--width", "640", "--height", "360", "--fov", "60", "-o", shot)
        if not run("shot", "validate", shot)["valid"]:
            raise ValueError("Unexpected validation failure")
        video = f"{mode}.mp4"
        result = run("clip", "export", shot, "--color-grade", "rec709", "-o", video)
        if not result["verification"]["verified"] or not result["verification"]["has_audio"]:
            raise ValueError("Export verification failed")
        expected = [26 + 40 * (i // 4) if mode == "world" else 26 for i in range(FRAMES)]
        verify_centres(video, expected)
        if mode == "world":
            preview = run("shot", "preview", shot, "-o", "preview.mp4")
            if preview["source_quality"] != "original" or not preview["is_preview"]:
                raise ValueError("Preview used the wrong source")
            verify_centres("preview.mp4", expected)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("binary", type=Path, help="Path to the built reframe360 executable")
    with tempfile.TemporaryDirectory(prefix="reframe360-max-") as directory:
        check(parser.parse_args().binary.resolve(strict=True), Path(directory))
    print("MAX fixture passed for all six faces, preview, export and camera hold.")
