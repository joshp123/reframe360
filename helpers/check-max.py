"""Exercise the MAX CLI offline with synthetic HEVC strips, AVC fisheyes, GPMF and audio."""

import argparse
import json
import math
import os
from pathlib import Path
from struct import pack, unpack_from
import subprocess
import tempfile


FPS = 25
# Forward, right, back, left, up and down in the camera's right/down/forward frame.
H = math.sqrt(0.5)
POSES = [(1, 0, 0, 0), (H, 0, H, 0), (0, 0, 1, 0),
         (H, 0, -H, 0), (H, H, 0, 0), (H, -H, 0, 0)]
FRAMES = 4 * len(POSES)
STAMP = "creation_time=2000-01-01T00:00:00Z"
MEDIA_ID = bytes(range(1, 33))
PROXY_MARK = 16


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


def box(name, content):
    return pack(">I4s", 8 + len(content), name) + content


def boxes(data):
    """Split the small, non-fragmented MP4s written by this test."""
    at = 0
    while at < len(data):
        size, name = unpack_from(">I4s", data, at)
        if not 8 <= size <= len(data) - at:
            raise ValueError("Unexpected synthetic MP4 box layout")
        yield name, data[at + 8:at + size]
        at += size


def camera_settings(path, projection):
    """Install matching synthetic geometry in the trailing movie box without moving media."""
    def device(name, fields):
        return tag(b"DEVC", b"\0", 1, tag(b"DVNM", b"c", len(name), name) + fields)

    def number(key, value):
        return tag(key, b"d", 8, pack(">d", value))

    geometry = (number(b"ANGX", 0) + number(b"ANGY", 180) + number(b"ANGZ", 0)
                + tag(b"CALW", b"L", 4, pack(">I", 4056)) + tag(b"CALH", b"L", 4, pack(">I", 3040)))
    lens = (tag(b"KLNS", b"d", 40, pack(">5d", 1076, -64, 8, -5, .7))
            + number(b"CTRX", 0) + number(b"CTRY", 0) + number(b"SFTR", 1) + number(b"MFOV", 100))
    settings = (device(b"Global Settings", tag(b"PRJT", b"F", 4, projection))
                + device(b"Geometry Calibrations", geometry)
                + device(b"Back Lens", lens) + device(b"Front Lens", lens))
    parts = list(boxes(path.read_bytes()))
    name, movie = parts.pop()
    if name != b"moov":
        raise ValueError("Expected FFmpeg to put the movie box last")
    children = list(boxes(movie))
    extra = b"".join(v for k, v in children if k == b"udta")
    udta = extra + box(b"MUID", MEDIA_ID) + box(b"GPMF", settings.ljust(25600, b"\0"))
    movie = b"".join(box(k, v) for k, v in children if k != b"udta") + box(b"udta", udta)
    path.write_bytes(b"".join(box(k, v) for k, v in parts) + box(b"moov", movie))


def metadata_track(payload):
    """Describe one gpmd sample so FFmpeg can remux it with a known codec tag."""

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
        "-metadata", STAMP, "-metadata:s:v", "handler_name=GoPro H.265", "-c:d", "copy", "-c:a", "aac",
        "-f", "mp4", "chart.360",
    ], cwd=cwd, check=True)
    camera_settings(cwd / "chart.360", b"EACO")


def proxy_file(cwd):
    # Each fisheye sees half of the same six-face chart. Alternate the intensity
    # so we can detect a one-frame slip and check the decoded source independently of the JSON.
    faces = bytearray([255]) * (1408 * 704)
    for side in (0, 1):
        for row in range(704):
            dy = row - 351.5
            for col in range(704):
                dx = (col - 351.5) * (1 if side == 0 else -1)
                radius2 = dx * dx + dy * dy
                if radius2 > 351 ** 2:
                    continue
                if radius2 < 190 ** 2:
                    face = 2 * side
                elif abs(dx) > abs(dy):
                    face = 1 if dx > 0 else 3
                else:
                    face = 4 if dy < 0 else 5
                faces[row * 1408 + side * 704 + col] = face

    def frame(mark):
        levels = bytearray([16]) * 256
        for i in range(6):
            levels[i] = round(16 + (26 + 40 * i + mark) * 219 / 255)
        return faces.translate(levels) + bytes([128]) * (len(faces) // 2)

    pair = frame(PROXY_MARK) + frame(-PROXY_MARK)
    path = cwd / "chart.LRV"
    subprocess.run([
        os.getenv("FFMPEG", "ffmpeg"), "-v", "error", "-nostdin",
        "-f", "rawvideo", "-pix_fmt", "yuv420p", "-video_size", "1408x704", "-framerate", str(FPS),
        "-i", "pipe:0", "-i", "sensor.mp4", "-map", "0:v", "-map", "1:d", "-c:d", "copy",
        "-c:v", "libx264", "-preset", "ultrafast", "-color_range", "tv",
        "-x264-params", "colorprim=bt709:transfer=bt709:colormatrix=bt709",
        "-colorspace", "bt709", "-color_trc", "bt709", "-color_primaries", "bt709",
        "-metadata", STAMP, "-metadata:s:v", "handler_name=GoPro AVC", "-f", "mp4", path.name,
    ], input=bytes(pair) * (FRAMES // 2), cwd=cwd, check=True)
    camera_settings(path, b"FSFB")
    return path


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

    def check_listing(filename):
        listing = run("recording", "list", ".", "-o", filename)
        if (listing["recordings_found"] != 1 or len(listing["recordings"]) != 1
                or listing["recordings"][0]["frame_count"] != FRAMES):
            raise ValueError("Incorrect pairing or frame count")

    def preview(filename, source, *options):
        result = run("shot", "preview", "world.json", *options, "-o", filename)
        quality = "original" if source == "chart.360" else "proxy"
        if (not result["is_preview"] or result["source_quality"] != quality
                or Path(result["rendered_from"]) != Path(source)
                or result["validation"]["recording"] != "chart.360"):
            raise ValueError(f"{filename} expected {source}, got {result['rendered_from']}")

    camera_file(cwd)
    proxy = proxy_file(cwd)
    check_listing("list.jpg")
    for label, source, args in [("default", proxy.name, []), ("original", "chart.360", ["--original"])]:
        result = run("recording", "inspect", "chart.360", *args, "--frames", f"0,{FRAMES - 1}",
                     "-o", f"inspect-{label}.jpg")
        if Path(result["looked_at"]) != Path(source) or result["shown_frames"] != [0, FRAMES - 1]:
            raise ValueError(f"Incorrect {label} inspection source or frame clock")
    scan = run("recording", "scan", "chart.360", "--every-nth-frame", "12", "-o", "scan")
    index = json.loads((cwd / scan["index_path"]).read_text(encoding="utf-8"))
    entry, = index["recordings"]
    if entry["source"] != "chart.360" or Path(entry["decoded_from"]) != Path(proxy.name):
        raise ValueError("The scan lost the original identity or skipped its proxy")

    for mode in ("world", "camera"):
        shot = f"{mode}.json"
        run("shot", "init", "chart.360", "--end", str(FRAMES / FPS), "--reference-frame", mode,
            "--width", "640", "--height", "360", "--fov", "60", "-o", shot)
        if not run("shot", "validate", shot)["valid"]:
            raise ValueError("Unexpected validation failure")
        video = f"{mode}.mp4"
        result = run("clip", "export", shot, "--color-grade", "rec709", "-o", video)
        if (not result["verification"]["verified"] or not result["verification"]["has_audio"]
                or result["rendered_from"] != "chart.360"):
            raise ValueError("Export verification failed")
        expected = [26 + 40 * (i // 4) if mode == "world" else 26 for i in range(FRAMES)]
        verify_centres(video, expected)
        if mode == "world":
            preview("preview.mp4", proxy.name)
            verify_centres("preview.mp4", [v + (PROXY_MARK if i % 2 == 0 else -PROXY_MARK)
                                          for i, v in enumerate(expected)])
            preview("original.mp4", "chart.360", "--original")
            verify_centres("original.mp4", expected)

    # Test the lowercase suffix too, including on case-insensitive file systems.
    valid = proxy.read_bytes()
    proxy.unlink()
    preview("missing.jpg", "chart.360", "--frames", "0")
    peer = cwd / "chart.lrv"
    peer.write_bytes(valid)
    preview("lowercase.jpg", peer.name, "--frames", f"0,{FRAMES - 1}")
    other_id = valid.replace(box(b"MUID", MEDIA_ID), box(b"MUID", MEDIA_ID[::-1]), 1)
    peer.write_bytes(other_id)
    preview("unrelated.jpg", "chart.360", "--frames", "0")

    # The media ID, clocks and calibration still match, but one exposure differs.
    sensors = telemetry()
    shutter = sensors.index(b"SHUT") + 8
    altered = sensors[:shutter] + pack(">f", .005) + sensors[shutter + 4:]
    peer.write_bytes(valid.replace(sensors, altered, 1))
    preview("different-telemetry.jpg", "chart.360", "--frames", "0")

    # Damage just the final AVC sample. A late decoder failure must restart
    # the whole preview from the original, including frames already rendered.
    peer.write_bytes(valid)
    packets = json.loads(subprocess.check_output([
        os.getenv("FFPROBE", "ffprobe"), "-v", "error", "-select_streams", "v:0",
        "-show_packets", "-show_entries", "packet=pos,size", "-of", "json", peer.name,
    ], cwd=cwd))["packets"]
    pos, size = int(packets[-1]["pos"]), int(packets[-1]["size"])
    peer.write_bytes(valid[:pos] + bytes(size) + valid[pos + size:])
    preview("decode-retry.mp4", "chart.360")
    verify_centres("decode-retry.mp4", [26 + 40 * (i // 4) for i in range(FRAMES)])

    peer.write_bytes(valid[:-12])
    preview("truncated.jpg", "chart.360", "--frames", "0")
    peer.write_bytes(b"")
    check_listing("empty.jpg")
    preview("fallback.mp4", "chart.360")
    verify_centres("fallback.mp4", [26 + 40 * (i // 4) for i in range(FRAMES)])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("binary", type=Path, help="Path to the built reframe360 executable")
    with tempfile.TemporaryDirectory(prefix="reframe360-max-") as directory:
        check(parser.parse_args().binary.resolve(strict=True), Path(directory))
    print("MAX fixture passed for six faces, LRV selection, fallback, export and camera hold.")
