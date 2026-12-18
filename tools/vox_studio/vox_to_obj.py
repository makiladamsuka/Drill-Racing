#!/usr/bin/env python3
"""Pure-stdlib MagicaVoxel (.vox) to Wavefront (.obj + .mtl + palette .png) exporter for Godot 4."""

import argparse
import os
import sys
from typing import Dict, Tuple

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
if SCRIPT_DIR not in sys.path:
    sys.path.insert(0, SCRIPT_DIR)

from vox_io import read_vox, write_png_rgba

# 6 faces in Godot Y-up coordinates (gx = x, gy = z, gz = y) with verified CCW outward winding
FACES = [
    # (dx, dy_vox, dz_vox), (nx, ny, nz), 4 corner offsets in (dx, dz_up, dy_depth)
    ((1, 0, 0),  (1, 0, 0),  ((1, 0, 0), (1, 1, 0), (1, 1, 1), (1, 0, 1))),
    ((-1, 0, 0), (-1, 0, 0), ((0, 0, 1), (0, 1, 1), (0, 1, 0), (0, 0, 0))),
    ((0, 0, 1),  (0, 1, 0),  ((0, 1, 0), (0, 1, 1), (1, 1, 1), (1, 1, 0))),
    ((0, 0, -1), (0, -1, 0), ((0, 0, 1), (0, 0, 0), (1, 0, 0), (1, 0, 1))),
    ((0, 1, 0),  (0, 0, 1),  ((0, 0, 1), (1, 0, 1), (1, 1, 1), (0, 1, 1))),
    ((0, -1, 0), (0, 0, -1), ((1, 0, 0), (0, 0, 0), (0, 1, 0), (1, 1, 0))),
]


def export_vox_to_obj(vox_path: str, out_obj_path: str, voxel_size: float = 0.08) -> Tuple[int, int]:
    """Export a .vox file to .obj, .mtl, and a 256x1 palette PNG. Returns (num_verts, num_faces)."""
    (sx, sy, sz), voxels, palette = read_vox(vox_path)
    out_dir = os.path.dirname(os.path.abspath(out_obj_path))
    os.makedirs(out_dir, exist_ok=True)
    stem = os.path.splitext(os.path.basename(out_obj_path))[0]

    mtl_name = f"{stem}.mtl"
    pal_name = f"{stem}_palette.png"
    mtl_path = os.path.join(out_dir, mtl_name)
    pal_path = os.path.join(out_dir, pal_name)

    # 1. Write 256x1 palette PNG
    pal_buf = bytearray(256 * 4)
    for idx in range(1, 256):
        r, g, b, a = palette.get(idx, (200, 200, 200, 255))
        off = idx * 4
        pal_buf[off] = r
        pal_buf[off + 1] = g
        pal_buf[off + 2] = b
        pal_buf[off + 3] = 255
    write_png_rgba(pal_path, 256, 1, bytes(pal_buf))

    # 2. Write .mtl referencing palette PNG
    with open(mtl_path, "w") as f:
        f.write(f"newmtl {stem}_mat\n")
        f.write("Ka 0.2 0.2 0.2\n")
        f.write("Kd 1.0 1.0 1.0\n")
        f.write("Ks 0.0 0.0 0.0\n")
        f.write(f"map_Kd {pal_name}\n")

    # 3. Build exposed-face mesh with shared vertices
    cx = sx * 0.5
    cy = sy * 0.5
    vert_map: Dict[Tuple[int, int, int], int] = {}
    verts = []
    uvs = [((i + 0.5) / 256.0, 0.5) for i in range(256)]
    normals = [n for _, n, _ in FACES]
    faces_out = []

    def get_vert(vx: int, vy_up: int, vz_depth: int) -> int:
        key = (vx, vy_up, vz_depth)
        idx = vert_map.get(key)
        if idx is None:
            idx = len(verts) + 1
            vert_map[key] = idx
            verts.append((
                (vx - cx) * voxel_size,
                vy_up * voxel_size,
                (vz_depth - cy) * voxel_size,
            ))
        return idx

    for (x, y, z), c in voxels.items():
        uv_idx = max(1, min(255, c)) + 1  # 1-based OBJ vt index
        for f_idx, ((dx, dy, dz), _, corners) in enumerate(FACES):
            if (x + dx, y + dy, z + dz) in voxels:
                continue
            n_idx = f_idx + 1
            v_ids = [get_vert(x + cx_o, z + cz_o, y + cy_o) for (cx_o, cz_o, cy_o) in corners]
            faces_out.append((v_ids, uv_idx, n_idx))

    with open(out_obj_path, "w") as f:
        f.write(f"mtllib {mtl_name}\n")
        f.write(f"o {stem}\n")
        for gx, gy, gz in verts:
            f.write(f"v {gx:.5f} {gy:.5f} {gz:.5f}\n")
        for u, v in uvs:
            f.write(f"vt {u:.6f} {v:.6f}\n")
        for nx, ny, nz in normals:
            f.write(f"vn {nx} {ny} {nz}\n")
        f.write(f"usemtl {stem}_mat\n")
        for (v0, v1, v2, v3), vt, vn in faces_out:
            f.write(f"f {v0}/{vt}/{vn} {v1}/{vt}/{vn} {v2}/{vt}/{vn} {v3}/{vt}/{vn}\n")

    return len(verts), len(faces_out)


def main() -> None:
    parser = argparse.ArgumentParser(description="Export .vox to .obj/.mtl/palette.png for Godot 4")
    parser.add_argument("in_vox", help="Input .vox file")
    parser.add_argument("out_obj", help="Output .obj path")
    parser.add_argument("--size", type=float, default=0.08, help="Voxel size in meters (default 0.08)")
    args = parser.parse_args()
    nv, nf = export_vox_to_obj(args.in_vox, args.out_obj, args.size)
    print(f"Exported {args.out_obj}: {nv} vertices, {nf} faces")


if __name__ == "__main__":
    main()
