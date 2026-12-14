#!/usr/bin/env python3
"""Fast pure-stdlib 6-angle shaded contact sheet renderer for MagicaVoxel .vox files."""

import argparse
import math
import os
import sys
import time
from typing import Dict, List, Tuple

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
if SCRIPT_DIR not in sys.path:
    sys.path.insert(0, SCRIPT_DIR)

from vox_io import read_vox, write_png_rgba

PANEL_W = 300
PANEL_H = 220
COLS = 3
ROWS = 2
SHEET_W = PANEL_W * COLS  # 900
SHEET_H = PANEL_H * ROWS  # 440

BG_COLOR = (232, 236, 242, 255)
BORDER_COLOR = (190, 198, 210, 255)
LABEL_BG = (24, 28, 36, 220)
LABEL_FG = (242, 246, 252, 255)

# Minimal 5x7 bitmap font for panel labels
FONT_5X7: Dict[str, List[str]] = {
    "A": ["01110", "10001", "10001", "11111", "10001", "10001", "10001"],
    "D": ["11110", "10001", "10001", "10001", "10001", "10001", "11110"],
    "E": ["11111", "10000", "10000", "11110", "10000", "10000", "11111"],
    "F": ["11111", "10000", "10000", "11110", "10000", "10000", "10000"],
    "I": ["11111", "00100", "00100", "00100", "00100", "00100", "11111"],
    "N": ["10001", "11001", "10101", "10011", "10001", "10001", "10001"],
    "O": ["01110", "10001", "10001", "10001", "10001", "10001", "01110"],
    "P": ["11110", "10001", "10001", "11110", "10000", "10000", "10000"],
    "R": ["11110", "10001", "10001", "11110", "10100", "10010", "10001"],
    "S": ["01111", "10000", "10000", "01110", "00001", "00001", "11110"],
    "T": ["11111", "00100", "00100", "00100", "00100", "00100", "00100"],
    "3": ["11110", "00001", "00001", "01110", "00001", "00001", "11110"],
    "4": ["10010", "10010", "10010", "11111", "00010", "00010", "00010"],
    "/": ["00001", "00010", "00010", "00100", "01000", "01000", "10000"],
    " ": ["00000", "00000", "00000", "00000", "00000", "00000", "00000"],
}


def _norm(v: Tuple[float, float, float]) -> Tuple[float, float, float]:
    l = math.sqrt(v[0] * v[0] + v[1] * v[1] + v[2] * v[2])
    if l < 1e-9:
        return (0.0, 0.0, 1.0)
    return (v[0] / l, v[1] / l, v[2] / l)


def _cross(a: Tuple[float, float, float], b: Tuple[float, float, float]) -> Tuple[float, float, float]:
    return (
        a[1] * b[2] - a[2] * b[1],
        a[2] * b[0] - a[0] * b[2],
        a[0] * b[1] - a[1] * b[0],
    )


def _make_basis_from_forward(
    fwd_raw: Tuple[float, float, float],
    world_up: Tuple[float, float, float] = (0.0, 0.0, 1.0),
) -> Tuple[Tuple[float, float, float], Tuple[float, float, float], Tuple[float, float, float]]:
    """Build orthonormal (right, up, forward) camera basis where forward points toward camera."""
    fwd = _norm(fwd_raw)
    right = _norm(_cross(world_up, fwd))
    up = _norm(_cross(fwd, right))
    return right, up, fwd


VIEWS = [
    ("SIDE", (0.0, -1.0, 0.0), (0.0, 0.0, 1.0), (-1.0, 0.0, 0.0)),
    ("FRONT", (-1.0, 0.0, 0.0), (0.0, 0.0, 1.0), (0.0, 1.0, 0.0)),
    ("REAR", (1.0, 0.0, 0.0), (0.0, 0.0, 1.0), (0.0, -1.0, 0.0)),
    ("FRONT 3/4", *_make_basis_from_forward((-0.68, 0.68, 0.28))),
    ("REAR 3/4", *_make_basis_from_forward((-0.68, -0.68, 0.28))),
    ("TOP", (1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0)),
]


def _extract_surface_voxels(
    voxels: Dict[Tuple[int, int, int], int],
    palette: Dict[int, Tuple[int, int, int, int]],
    cx: float,
    cy: float,
    cz: float,
) -> List[Tuple[float, float, float, int, int, int]]:
    """Keep only voxels with >=1 empty neighbor and compute normal + AO shading."""
    lx, ly, lz = _norm((-0.42, 0.48, 0.77))
    surface: List[Tuple[float, float, float, int, int, int]] = []
    vox_set = voxels  # dict membership is O(1)

    for (x, y, z), c in vox_set.items():
        nx = 0
        ny = 0
        nz = 0
        empty = 0

        if (x + 1, y, z) not in vox_set:
            nx += 1
            empty += 1
        if (x - 1, y, z) not in vox_set:
            nx -= 1
            empty += 1
        if (x, y + 1, z) not in vox_set:
            ny += 1
            empty += 1
        if (x, y - 1, z) not in vox_set:
            ny -= 1
            empty += 1
        if (x, y, z + 1) not in vox_set:
            nz += 1
            empty += 1
        if (x, y, z - 1) not in vox_set:
            nz -= 1
            empty += 1

        if empty == 0:
            continue

        nlen = math.sqrt(nx * nx + ny * ny + nz * nz)
        ndotl = (nx * lx + ny * ly + nz * lz) / nlen if nlen > 0 else 0.3
        # Smooth studio shading that keeps colors vibrant
        shade = 0.68 + 0.24 * max(0.0, ndotl) + 0.12 * (empty / 6.0)
        if shade > 1.06:
            shade = 1.06

        r, g, b, _ = palette.get(c, (200, 200, 200, 255))
        sr = min(255, int(r * shade))
        sg = min(255, int(g * shade))
        sb = min(255, int(b * shade))
        surface.append((x - cx, y - cy, z - cz, sr, sg, sb))

    return surface


def _draw_label(sheet: bytearray, ox: int, oy: int, text: str) -> None:
    pad_x, pad_y = 6, 4
    text_w = len(text) * 6 - 1
    box_w = text_w + pad_x * 2
    box_h = 7 + pad_y * 2
    bx0, by0 = ox + 8, oy + 8

    for py in range(by0, min(SHEET_H, by0 + box_h)):
        row_off = py * SHEET_W
        for px in range(bx0, min(SHEET_W, bx0 + box_w)):
            off = (row_off + px) * 4
            sheet[off] = LABEL_BG[0]
            sheet[off + 1] = LABEL_BG[1]
            sheet[off + 2] = LABEL_BG[2]
            sheet[off + 3] = 255

    cx = bx0 + pad_x
    cy = by0 + pad_y
    for ch in text:
        glyph = FONT_5X7.get(ch, FONT_5X7[" "])
        for gy, row_bits in enumerate(glyph):
            py = cy + gy
            if py >= SHEET_H:
                continue
            for gx, bit in enumerate(row_bits):
                if bit == "1":
                    px = cx + gx
                    if px < SHEET_W:
                        off = (py * SHEET_W + px) * 4
                        sheet[off] = LABEL_FG[0]
                        sheet[off + 1] = LABEL_FG[1]
                        sheet[off + 2] = LABEL_FG[2]
                        sheet[off + 3] = 255
        cx += 6


def render_contact_sheet(vox_path: str, out_png_path: str) -> float:
    """Render a 6-panel shaded contact sheet PNG for the given .vox file. Returns elapsed seconds."""
    t0 = time.perf_counter()
    (sx, sy, sz), voxels, palette = read_vox(vox_path)

    if not voxels:
        buf = bytearray(BG_COLOR * (SHEET_W * SHEET_H))
        write_png_rgba(out_png_path, SHEET_W, SHEET_H, bytes(buf))
        return time.perf_counter() - t0

    xs = [p[0] for p in voxels]
    ys = [p[1] for p in voxels]
    zs = [p[2] for p in voxels]
    cx = (min(xs) + max(xs)) * 0.5
    cy = (min(ys) + max(ys)) * 0.5
    cz = (min(zs) + max(zs)) * 0.5

    surface = _extract_surface_voxels(voxels, palette, cx, cy, cz)

    # Initialize sheet background
    sheet = bytearray(BG_COLOR) * (SHEET_W * SHEET_H)

    # Subtle grid dividers
    for c in range(1, COLS):
        dx = c * PANEL_W
        for py in range(SHEET_H):
            off = (py * SHEET_W + dx) * 4
            sheet[off : off + 4] = bytes(BORDER_COLOR)
    for r in range(1, ROWS):
        dy = r * PANEL_H
        for px in range(SHEET_W):
            off = (dy * SHEET_W + px) * 4
            sheet[off : off + 4] = bytes(BORDER_COLOR)

    margin = 0.86
    usable_w = PANEL_W * margin
    usable_h = (PANEL_H - 22) * margin  # reserve top strip for label

    for idx, (label, right, up, fwd) in enumerate(VIEWS):
        col = idx % COLS
        row = idx // COLS
        ox = col * PANEL_W
        oy = row * PANEL_H

        rx, ry, rz = right
        ux, uy, uz = up
        fx, fy, fz = fwd

        # Compute projected bounds of bounding box corners to size cleanly
        hx = (max(xs) - min(xs)) * 0.5 + 1.0
        hy = (max(ys) - min(ys)) * 0.5 + 1.0
        hz = (max(zs) - min(zs)) * 0.5 + 1.0
        span_u = abs(rx) * hx * 2 + abs(ry) * hy * 2 + abs(rz) * hz * 2
        span_v = abs(ux) * hx * 2 + abs(uy) * hy * 2 + abs(uz) * hz * 2
        scale = min(usable_w / max(1.0, span_u), usable_h / max(1.0, span_v))

        splat = max(2, int(math.ceil(scale)))
        half_splat = splat // 2
        pcx = ox + PANEL_W * 0.5
        pcy = oy + 12 + (PANEL_H - 12) * 0.5

        zbuf = [-1e9] * (PANEL_W * PANEL_H)

        for vx, vy, vz, sr, sg, sb in surface:
            u = vx * rx + vy * ry + vz * rz
            v = vx * ux + vy * uy + vz * uz
            d = vx * fx + vy * fy + vz * fz

            px_c = int(round(pcx + u * scale))
            py_c = int(round(pcy - v * scale))

            x0 = px_c - half_splat
            y0 = py_c - half_splat
            x1 = x0 + splat
            y1 = y0 + splat

            # Clamp to panel bounds
            lx0 = max(ox + 1, x0) - ox
            lx1 = min(ox + PANEL_W - 1, x1) - ox
            ly0 = max(oy + 1, y0) - oy
            ly1 = min(oy + PANEL_H - 1, y1) - oy
            if lx0 >= lx1 or ly0 >= ly1:
                continue

            for ly_i in range(ly0, ly1):
                z_row = ly_i * PANEL_W
                s_row = (oy + ly_i) * SHEET_W
                for lx_i in range(lx0, lx1):
                    zi = z_row + lx_i
                    if d > zbuf[zi]:
                        zbuf[zi] = d
                        off = (s_row + ox + lx_i) * 4
                        sheet[off] = sr
                        sheet[off + 1] = sg
                        sheet[off + 2] = sb
                        sheet[off + 3] = 255

        _draw_label(sheet, ox, oy, label)

    write_png_rgba(out_png_path, SHEET_W, SHEET_H, bytes(sheet))
    return time.perf_counter() - t0


def main() -> None:
    parser = argparse.ArgumentParser(description="Render 6-angle contact sheet PNG from .vox")
    parser.add_argument("in_vox", help="Input .vox file path")
    parser.add_argument("out_png", help="Output contact sheet PNG path")
    args = parser.parse_args()

    elapsed = render_contact_sheet(args.in_vox, args.out_png)
    print(f"Rendered 6-view contact sheet to {args.out_png} in {elapsed:.2f}s")


if __name__ == "__main__":
    main()
