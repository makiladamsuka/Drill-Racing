#!/usr/bin/env python3
"""Pure-stdlib MagicaVoxel (.vox) reader/writer and Godot PNG slice exporter."""

import argparse
import os
import shutil
import struct
import zlib
from typing import Dict, Optional, Tuple

DEFAULT_PALETTE: Dict[int, Tuple[int, int, int, int]] = {
    i: ((i * 53) % 256, (i * 97) % 256, (i * 193) % 256, 255)
    for i in range(1, 256)
}


def read_vox(
    filepath: str,
) -> Tuple[Tuple[int, int, int], Dict[Tuple[int, int, int], int], Dict[int, Tuple[int, int, int, int]]]:
    """Read a MagicaVoxel .vox file and return ((sx, sy, sz), voxels, palette)."""
    with open(filepath, "rb") as f:
        data = f.read()

    if len(data) < 20 or data[:4] != b"VOX ":
        raise ValueError(f"Not a valid .vox file: {filepath}")

    offset = 8  # Skip 'VOX ' + version uint32
    main_id = data[offset : offset + 4]
    if main_id != b"MAIN":
        raise ValueError(f"Expected MAIN chunk, got {main_id!r}")

    main_content_size, main_children_size = struct.unpack_from("<II", data, offset + 4)
    offset += 12 + main_content_size
    end_offset = min(len(data), offset + main_children_size)

    size: Optional[Tuple[int, int, int]] = None
    voxels: Dict[Tuple[int, int, int], int] = {}
    palette: Dict[int, Tuple[int, int, int, int]] = dict(DEFAULT_PALETTE)

    while offset + 12 <= end_offset:
        chunk_id = data[offset : offset + 4]
        content_size, children_size = struct.unpack_from("<II", data, offset + 4)
        content_start = offset + 12
        content_end = content_start + content_size

        if chunk_id == b"SIZE" and content_size >= 12:
            size = struct.unpack_from("<III", data, content_start)
        elif chunk_id == b"XYZI" and content_size >= 4:
            (num_voxels,) = struct.unpack_from("<I", data, content_start)
            pos = content_start + 4
            for _ in range(num_voxels):
                if pos + 4 > content_end:
                    break
                x, y, z, c = struct.unpack_from("<BBBB", data, pos)
                voxels[(x, y, z)] = c
                pos += 4
        elif chunk_id == b"RGBA" and content_size >= 1024:
            palette = {}
            for idx in range(255):
                r, g, b, a = struct.unpack_from("<BBBB", data, content_start + idx * 4)
                palette[idx + 1] = (r, g, b, a)

        offset = content_end + children_size

    if size is None:
        raise ValueError(f"Missing SIZE chunk in {filepath}")

    return size, voxels, palette


def write_vox(
    filepath: str,
    size: Tuple[int, int, int],
    voxels: Dict[Tuple[int, int, int], int],
    palette: Dict[int, Tuple[int, int, int, int]],
) -> None:
    """Write voxels and palette to a MagicaVoxel v150 .vox binary file."""
    sx, sy, sz = size
    parent = os.path.dirname(filepath)
    if parent:
        os.makedirs(parent, exist_ok=True)

    size_content = struct.pack("<III", sx, sy, sz)
    size_chunk = b"SIZE" + struct.pack("<II", len(size_content), 0) + size_content

    vox_bytes = bytearray()
    vox_bytes.extend(struct.pack("<I", len(voxels)))
    for (x, y, z), c in sorted(voxels.items()):
        if 0 <= x < sx and 0 <= y < sy and 0 <= z < sz and 1 <= c <= 255:
            vox_bytes.extend(struct.pack("<BBBB", x, y, z, c))
    # Update exact count in case any out-of-bounds voxel was filtered
    actual_count = (len(vox_bytes) - 4) // 4
    struct.pack_into("<I", vox_bytes, 0, actual_count)
    xyzi_chunk = b"XYZI" + struct.pack("<II", len(vox_bytes), 0) + bytes(vox_bytes)

    rgba_bytes = bytearray()
    for i in range(1, 257):
        r, g, b, a = palette.get(i, (0, 0, 0, 0))
        rgba_bytes.extend(struct.pack("<BBBB", r, g, b, a))
    rgba_chunk = b"RGBA" + struct.pack("<II", len(rgba_bytes), 0) + bytes(rgba_bytes)

    children = size_chunk + xyzi_chunk + rgba_chunk
    main_chunk = b"MAIN" + struct.pack("<II", 0, len(children)) + children

    with open(filepath, "wb") as f:
        f.write(b"VOX ")
        f.write(struct.pack("<I", 150))
        f.write(main_chunk)


def _png_chunk(tag: bytes, payload: bytes) -> bytes:
    crc = zlib.crc32(tag + payload) & 0xFFFFFFFF
    return struct.pack(">I", len(payload)) + tag + payload + struct.pack(">I", crc)


def encode_png_rgba(width: int, height: int, rgba_bytes: bytes) -> bytes:
    """Encode raw top-down RGBA bytes into a PNG byte buffer using stdlib zlib."""
    stride = width * 4
    if len(rgba_bytes) != stride * height:
        raise ValueError(f"Expected {stride * height} RGBA bytes, got {len(rgba_bytes)}")

    raw = bytearray((stride + 1) * height)
    for row in range(height):
        src_off = row * stride
        dst_off = row * (stride + 1)
        raw[dst_off] = 0  # Filter type 0 (None)
        raw[dst_off + 1 : dst_off + 1 + stride] = rgba_bytes[src_off : src_off + stride]

    ihdr = struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0)
    idat = zlib.compress(bytes(raw), level=6)
    return (
        b"\x89PNG\r\n\x1a\n"
        + _png_chunk(b"IHDR", ihdr)
        + _png_chunk(b"IDAT", idat)
        + _png_chunk(b"IEND", b"")
    )


def write_png_rgba(filepath: str, width: int, height: int, rgba_bytes: bytes) -> None:
    """Write raw top-down RGBA bytes to a PNG file."""
    parent = os.path.dirname(filepath)
    if parent:
        os.makedirs(parent, exist_ok=True)
    with open(filepath, "wb") as f:
        f.write(encode_png_rgba(width, height, rgba_bytes))


def render_godot_slices_bytes(vox_path: str) -> Tuple[bytes, int, int, int]:
    """Render a .vox file into a horizontal Godot PNG slice strip and return (png_bytes, width, height, num_slices)."""
    (sx, sy, sz), voxels, palette = read_vox(vox_path)
    width = sx * sz
    height = sy
    buf = bytearray(width * height * 4)  # initialized to transparent (0,0,0,0)

    for (x, y, z), c in voxels.items():
        if not (0 <= x < sx and 0 <= y < sy and 0 <= z < sz):
            continue
        r, g, b, a = palette.get(c, (255, 0, 255, 255))
        if a == 0:
            continue
        px = z * sx + x
        py = sy - 1 - y
        off = (py * width + px) * 4
        buf[off] = r
        buf[off + 1] = g
        buf[off + 2] = b
        buf[off + 3] = a

    return encode_png_rgba(width, height, bytes(buf)), width, height, sz


def export_godot_slices(vox_path: str, out_png_path: str) -> Tuple[int, int, int]:
    """Export a .vox file to a Godot-ready horizontal PNG slice strip."""
    png_bytes, width, height, sz = render_godot_slices_bytes(vox_path)
    parent = os.path.dirname(out_png_path)
    if parent:
        os.makedirs(parent, exist_ok=True)
    with open(out_png_path, "wb") as f:
        f.write(png_bytes)
    return width, height, sz


def finalize_asset(
    subject: str, version_vox_path: str, project_root: str = ".", category: str = ""
) -> Tuple[str, str]:
    """Promote a version .vox to assets/vox/[category/]<subject>.vox and export Godot PNG slices."""
    vox_dir = os.path.join(project_root, "assets", "vox", category) if category else os.path.join(project_root, "assets", "vox")
    spr_dir = os.path.join(project_root, "assets", "sprites", category) if category else os.path.join(project_root, "assets", "sprites")
    final_vox = os.path.join(vox_dir, f"{subject}.vox")
    final_slices = os.path.join(spr_dir, f"{subject}_slices.png")
    os.makedirs(vox_dir, exist_ok=True)
    os.makedirs(spr_dir, exist_ok=True)

    if os.path.abspath(version_vox_path) != os.path.abspath(final_vox):
        shutil.copy2(version_vox_path, final_vox)
    export_godot_slices(final_vox, final_slices)
    return final_vox, final_slices


def main() -> None:
    parser = argparse.ArgumentParser(description="VoxStudio .vox I/O and Godot slice exporter")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_slices = sub.add_parser("slices", help="Export horizontal PNG slice strip from a .vox file")
    p_slices.add_argument("in_vox", help="Input .vox file path")
    p_slices.add_argument("out_png", help="Output PNG strip path")

    p_fin = sub.add_parser("finalize", help="Promote version .vox and export Godot PNG slices")
    p_fin.add_argument("subject", help="Asset subject name (e.g. bmw_m2_g87_zandvoort)")
    p_fin.add_argument("version_vox", help="Path to accepted version .vox file")
    p_fin.add_argument("--category", default="", help="Optional category subfolder (vehicles, trees, buildings, props)")
    p_fin.add_argument("--root", default=".", help="Project root directory")

    args = parser.parse_args()
    if args.cmd == "slices":
        w, h, n = export_godot_slices(args.in_vox, args.out_png)
        print(f"Exported {n} slices ({w}x{h}) to {args.out_png}")
    elif args.cmd == "finalize":
        fv, fs = finalize_asset(args.subject, args.version_vox, args.root, args.category)
        print(f"Finalized:\n  VOX: {fv}\n  PNG: {fs}")


if __name__ == "__main__":
    main()
