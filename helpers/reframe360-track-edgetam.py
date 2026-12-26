#!/usr/bin/env python3
"""
Replaceable EdgeTAM CoreML 3D spherical subject-tracking backend for reframe360.

Protocol:
    reframe360-track-edgetam.py <request.json> <response.json>

Request JSON:
    {
      "frames_dir": "/path/to/equirectangular/jpegs_or_raw",
      "frame_width": 2048,
      "frame_height": 1024,
      "frames": [ { "frame": 19975, "time_s": 799.0, "path": ".../f000000.jpg" }, ... ],
      "sightings": [ { "frame": 19975, "time_s": 799.0, "yaw_deg": 58.0, "pitch_deg": 10.0, "width_deg": 16.0, "height_deg": 12.0 } ]
    }

Response JSON:
    {
      "backend": "edgetam-coreml",
      "samples": [
        { "frame": 19975, "time_s": 799.0, "status": "measured", "yaw_deg": 58.1, "pitch_deg": 10.2, "width_deg": 16.0, "height_deg": 12.0 }
      ]
    }
"""

import functools
import json
import logging
import math
import os
import sys
import warnings

warnings.filterwarnings("ignore")
logging.disable(logging.WARNING)

import cv2
import numpy as np
from PIL import Image
import coremltools as ct

UP = np.array([0.0, -1.0, 0.0], dtype=np.float64)


def vec_from_yp(yaw_deg: float, pitch_deg: float) -> np.ndarray:
    y, p = math.radians(yaw_deg), math.radians(pitch_deg)
    return np.array([math.cos(p) * math.sin(y), -math.sin(p), math.cos(p) * math.cos(y)], dtype=np.float64)


def yp_from_vec(d: np.ndarray) -> tuple[float, float]:
    d = d / max(float(np.linalg.norm(d)), 1e-12)
    yaw = math.degrees(math.atan2(float(d[0]), float(d[2])))
    pitch = math.degrees(math.asin(max(-1.0, min(1.0, float(-d[1])))))
    return yaw, pitch


def frame_basis(d: np.ndarray, prev_basis: np.ndarray | None = None) -> np.ndarray:
    z = d / max(float(np.linalg.norm(d)), 1e-12)
    if prev_basis is not None:
        # Parallel transport previous basis onto z to avoid pole twist when subject passes overhead.
        z0 = prev_basis[:, 2]
        v = np.cross(z0, z)
        c = float(np.dot(z0, z))
        if c > -0.999:
            K = np.array([[0.0, -v[2], v[1]], [v[2], 0.0, -v[0]], [-v[1], v[0], 0.0]])
            R = np.eye(3) + K + (K @ K) / max(1.0 + c, 1e-6)
            x = R @ prev_basis[:, 0]
            x = x - np.dot(x, z) * z
            x /= max(float(np.linalg.norm(x)), 1e-12)
            y = np.cross(z, x)
            return np.column_stack([x, y, z])
    ref = UP if abs(float(z[1])) < 0.95 else np.array([0.0, 0.0, 1.0])
    x = np.cross(ref, z)
    x /= max(float(np.linalg.norm(x)), 1e-12)
    y = np.cross(z, x)
    return np.column_stack([x, y, z])


def render_tangent_view(eq_bgr: np.ndarray, basis: np.ndarray, side: int, fov_deg: float) -> np.ndarray:
    h, w = eq_bgr.shape[:2]
    f = (side * 0.5) / math.tan(math.radians(fov_deg) * 0.5)
    grid = (np.arange(side, dtype=np.float32) - (side - 1) * 0.5)
    xx, yy = np.meshgrid(grid, grid)
    rays = np.stack([xx, yy, np.full_like(xx, f)], axis=-1)
    rays /= np.linalg.norm(rays, axis=-1, keepdims=True)
    world = rays @ basis.T.astype(np.float32)
    yaw = np.arctan2(world[..., 0], world[..., 2])
    pitch = np.arcsin(np.clip(-world[..., 1], -1.0, 1.0))
    map_x = ((yaw / math.pi + 1.0) * 0.5 * w).astype(np.float32) % w
    map_y = np.clip((0.5 - pitch / math.pi) * h, 0.0, h - 1.0).astype(np.float32)
    return cv2.remap(eq_bgr, map_x, map_y, cv2.INTER_LINEAR, borderMode=cv2.BORDER_WRAP)


def direction_out_of_view(basis: np.ndarray, px: float, py: float, side: int, fov_deg: float) -> np.ndarray:
    f = (side * 0.5) / math.tan(math.radians(fov_deg) * 0.5)
    ray = np.array([px - (side - 1) * 0.5, py - (side - 1) * 0.5, f], dtype=np.float64)
    ray /= max(float(np.linalg.norm(ray)), 1e-12)
    return basis @ ray


def find_models_dir() -> str:
    env = os.environ.get("REFRAME360_EDGETAM_MODELS")
    candidates = [env] if env else []
    candidates.extend([
        os.path.expanduser("~/.local/share/reframe360/edgetam-coreml"),
        os.path.join(os.path.dirname(os.path.abspath(__file__)), "edgetam-coreml"),
    ])
    for c in candidates:
        if c and os.path.isdir(os.path.join(c, "EdgeTAMVideoImageEncoder.mlpackage")):
            return c
    raise RuntimeError(
        "EdgeTAM CoreML models not found. Set REFRAME360_EDGETAM_MODELS to the folder containing "
        "EdgeTAMVideoImageEncoder.mlpackage, EdgeTAMVideoInitializer.mlpackage, "
        "EdgeTAMVideoMemoryEncoder.mlpackage, and EdgeTAMVideoPropagator.mlpackage."
    )


class EdgeTamCoreML:
    side = 1024

    def __init__(self, models_dir: str):
        ne = ct.ComputeUnit.CPU_AND_NE
        al = ct.ComputeUnit.ALL
        masked_dir = os.path.join(os.path.dirname(models_dir.rstrip("/")), "coreml-masked")
        prop_path = os.path.join(masked_dir, "EdgeTAMVideoPropagator.mlpackage")
        if not os.path.isdir(prop_path):
            prop_path = os.path.join(models_dir, "EdgeTAMVideoPropagator.mlpackage")
        self.enc = ct.models.MLModel(os.path.join(models_dir, "EdgeTAMVideoImageEncoder.mlpackage"), compute_units=ne)
        self.ini = ct.models.MLModel(os.path.join(models_dir, "EdgeTAMVideoInitializer.mlpackage"), compute_units=al)
        self.mem = ct.models.MLModel(os.path.join(models_dir, "EdgeTAMVideoMemoryEncoder.mlpackage"), compute_units=ne)
        self.pro = ct.models.MLModel(prop_path, compute_units=ne)
        self.temporal = None
        self.seed = None
        self.recent = []

    def _parse(self, out):
        score = float(out["object_score"].ravel()[0])
        mask = out["high_res_mask"][0, 0] > 0
        ys, xs = mask.any(1).nonzero()[0], mask.any(0).nonzero()[0]
        if not len(ys):
            return None
        n = int(mask.sum())
        if n <= 12 or score <= 0.0:
            return None
        cx = float((mask.sum(0) * np.arange(mask.shape[1])).sum() / n)
        cy = float((mask.sum(1) * np.arange(mask.shape[0])).sum() / n)
        return float(xs[0]), float(ys[0]), float(xs[-1] + 1), float(ys[-1] + 1), cx, cy, score

    def _features(self, bgr: np.ndarray):
        return self.enc.predict({"image": Image.fromarray(bgr[:, :, ::-1])})

    def start(self, bgr: np.ndarray, box: tuple[float, float, float, float]):
        f = self._features(bgr)
        o = self.ini.predict({
            "initial_vision_features": f["initial_vision_features"],
            "high_res_feature_0": f["high_res_feature_0"],
            "high_res_feature_1": f["high_res_feature_1"],
            "point_coords": np.array([[[box[0], box[1]], [box[2], box[3]]]], np.float16),
            "point_labels": np.array([[2, 3]], np.int32),
            "mask_input": np.zeros((1, 1, 1024, 1024), np.float16),
        })
        m = self.mem.predict({
            "raw_vision_features": f["raw_vision_features"],
            "high_res_mask": np.where(o["high_res_mask"] > 0, 30.0, -30.0).astype(np.float16),
            "object_score": o["object_score"],
        })
        self.temporal = m["temporal_positions"].astype(np.float32)
        self.seed = (m["memory_features"], m["memory_positions"], o["object_pointer"])
        self.recent = []
        return self._parse(o)

    def look(self, bgr: np.ndarray):
        f = self._features(bgr)
        sp = np.zeros((1, 7, 512, 64), np.float32)
        po = np.zeros_like(sp)
        pt = np.zeros((1, 16, 256), np.float32)

        def place(entry, slot, row):
            sp[0, slot] = entry[0][0]
            po[0, slot] = entry[1][0] + self.temporal[row]

        place(self.seed, 6, 6)
        pt[0, 0] = self.seed[2][0]
        for b, entry in enumerate(reversed(self.recent[-6:])):
            place(entry, b, b)
        for k, entry in enumerate(reversed(self.recent[-15:])):
            pt[0, k + 1] = entry[2][0]
        o = self.pro.predict({
            "raw_vision_features": f["raw_vision_features"],
            "high_res_feature_0": f["high_res_feature_0"],
            "high_res_feature_1": f["high_res_feature_1"],
            "spatial_bank": sp.astype(np.float16),
            "spatial_positions": po.astype(np.float16),
            "pointer_bank": pt.astype(np.float16),
            "attention_bias": np.zeros((1, 1, 1, 3648), np.float16),
        })
        self.recent = (self.recent + [(o["memory_features"], o["memory_positions"], o["object_pointer"])])[-15:]
        return self._parse(o)


def main():
    if len(sys.argv) != 3:
        sys.exit("usage: reframe360-track-edgetam.py <request.json> <response.json>")
    req = json.loads(open(sys.argv[1]).read())
    frames_meta = req["frames"]
    sightings = sorted(req["sightings"], key=lambda s: s["frame"])
    if not frames_meta or not sightings:
        sys.exit("request requires non-empty frames and sightings")

    models_dir = find_models_dir()
    net = EdgeTamCoreML(models_dir)
    side = net.side

    # Stream frames on demand with a bounded LRU cache so long tracks never exhaust RAM.
    @functools.lru_cache(maxsize=64)
    def load_image(idx: int) -> np.ndarray:
        im = cv2.imread(frames_meta[idx]["path"])
        if im is None:
            sys.exit(f"could not read equirectangular frame {frames_meta[idx]['path']}")
        return im

    n = len(frames_meta)
    frame_nums = [fm["frame"] for fm in frames_meta]
    step = 1 if n <= 260 else 2

    def nearest_idx(target_frame: int) -> int:
        return min(range(n), key=lambda idx: abs(frame_nums[idx] - target_frame))

    def sweep(start_idx: int, s: dict, direction: int, stop_idx: int) -> dict[int, tuple[np.ndarray, float, float]]:
        measured = {}
        d = vec_from_yp(s["yaw_deg"], s["pitch_deg"])
        size = [max(s["width_deg"] * max(math.cos(math.radians(s["pitch_deg"])), 0.25), 2.0), max(s["height_deg"], 2.0)]
        prev_basis = None
        prev_measured_d = d
        lost = 0
        j = start_idx
        first = True
        while (stop_idx - j) * direction >= 0:
            basis = frame_basis(d, prev_basis)
            fov = min(float(np.clip(2.8 * max(size), 55.0, 135.0)) * (1.10 ** min(lost, 5)), 155.0)
            view_img = render_tangent_view(load_image(j), basis, side, fov)
            # Exact rectilinear tangent projection: tan(half_angle) / tan(half_fov) instead of linear ratio!
            f_px = (side * 0.5) / math.tan(math.radians(fov) * 0.5)
            hx = min(f_px * math.tan(math.radians(min(size[0] * 0.5, 72.0))), side * 0.46)
            hy = min(f_px * math.tan(math.radians(min(size[1] * 0.5, 72.0))), side * 0.46)
            box = (side * 0.5 - hx, side * 0.5 - hy, side * 0.5 + hx, side * 0.5 + hy)
            res = net.start(view_img, box) if first else net.look(view_img)
            first = False
            if res is not None:
                x0, y0, x1, y1, cx, cy, _score = res
                cand_d = direction_out_of_view(basis, cx, (y0 + y1) * 0.5, side, fov)
                # Reject sudden background/cloud jumps (> 22 deg/frame after sighting frame).
                jump_deg = math.degrees(math.acos(max(-1.0, min(1.0, float(np.dot(cand_d, prev_measured_d))))))
                max_jump = 45.0 if j == start_idx else (22.0 * (lost + 1) * step)
                if jump_deg <= max_jump:
                    d = cand_d
                    prev_measured_d = cand_d
                    # Exact angular span from edge rays of the predicted box.
                    l_ray = direction_out_of_view(basis, x0, (y0 + y1) * 0.5, side, fov)
                    r_ray = direction_out_of_view(basis, x1, (y0 + y1) * 0.5, side, fov)
                    t_ray = direction_out_of_view(basis, (x0 + x1) * 0.5, y0, side, fov)
                    b_ray = direction_out_of_view(basis, (x0 + x1) * 0.5, y1, side, fov)
                    w_ang = math.degrees(math.acos(max(-1.0, min(1.0, float(np.dot(l_ray, r_ray))))))
                    h_ang = math.degrees(math.acos(max(-1.0, min(1.0, float(np.dot(t_ray, b_ray))))))
                    size = [max(w_ang, 1.5), max(h_ang, 1.5)]
                    prev_basis = basis
                    lost = 0
                    measured[j] = (d, size[0], size[1])
                else:
                    lost += 1
                    if lost >= 10:
                        break
            else:
                lost += 1
                if lost >= 12:
                    break
            j += direction * step
        return measured

    s_indices = [nearest_idx(s["frame"]) for s in sightings]
    # Keep best measured observation (closest to its initiating sighting).
    best: dict[int, tuple[int, tuple[np.ndarray, float, float]]] = {}
    for i, s in enumerate(sightings):
        idx = s_indices[i]
        fwd_stop = n - 1 if i == len(sightings) - 1 else s_indices[i + 1]
        bwd_stop = 0 if i == 0 else s_indices[i - 1]
        for direction, stop_idx in ((1, fwd_stop), (-1, bwd_stop)):
            if direction < 0 and idx == bwd_stop:
                continue
            for j, obs in sweep(idx, s, direction, stop_idx).items():
                dist = abs(j - idx)
                if j not in best or dist < best[j][0]:
                    best[j] = (dist, obs)

    if not best:
        # Tracker did not lock on any frame: honestly mark every frame lost at the sighting position.
        s0 = sightings[0]
        samples = [
            {
                "frame": fm["frame"],
                "time_s": fm["time_s"],
                "status": "lost",
                "yaw_deg": round(s0["yaw_deg"], 3),
                "pitch_deg": round(s0["pitch_deg"], 3),
                "width_deg": round(s0["width_deg"], 2),
                "height_deg": round(s0["height_deg"], 2),
            }
            for fm in frames_meta
        ]
    else:
        known = sorted(best.keys())
        first_known, last_known = known[0], known[-1]
        X = np.array([[*best[j][1][0], math.log(best[j][1][1]), math.log(best[j][1][2])] for j in known], dtype=np.float64)
        Q = np.array([np.interp(range(n), known, X[:, c]) for c in range(5)], dtype=np.float64).T
        samples = []
        for j, fm in enumerate(frames_meta):
            d = Q[j, :3]
            d = d / max(float(np.linalg.norm(d)), 1e-12)
            yaw, pitch = yp_from_vec(d)
            w_deg = math.exp(float(Q[j, 3]))
            h_deg = math.exp(float(Q[j, 4]))
            if j in best:
                status = "measured"
            elif first_known < j < last_known:
                # Check gap to nearest measured frame: gaps <= 12 frames (~0.5s) are interpolated, longer are lost.
                nearest_gap = min(abs(j - k) for k in known)
                status = "interpolated" if nearest_gap <= max(step * 4, 8) else "lost"
            else:
                status = "lost"
            samples.append({
                "frame": fm["frame"],
                "time_s": fm["time_s"],
                "status": status,
                "yaw_deg": round(yaw, 3),
                "pitch_deg": round(pitch, 3),
                "width_deg": round(w_deg, 2),
                "height_deg": round(h_deg, 2),
            })

    out = {"backend": "edgetam-coreml", "samples": samples}
    tmp = sys.argv[2] + ".tmp"
    with open(tmp, "w") as fp:
        json.dump(out, fp)
    os.replace(tmp, sys.argv[2])


if __name__ == "__main__":
    main()
