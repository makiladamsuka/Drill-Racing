#!/usr/bin/env python3
"""Reusable pure-stdlib voxel sculpting primitives, resolution presets, and version manager."""

import math
import os
import re
import sys
from typing import Dict, Optional, Tuple

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
if SCRIPT_DIR not in sys.path:
    sys.path.insert(0, SCRIPT_DIR)

from render_views import render_contact_sheet
from vox_io import write_vox

# All presets stay within MagicaVoxel's 126x126x126 classic single-model limit.
PRESETS: Dict[str, Tuple[int, int, int]] = {
    "prop": (24, 24, 32),
    "vehicle": (60, 114, 38),
    "building": (80, 80, 100),
}


class VoxelCanvas:
    """Mutable 3D voxel grid with curved sculpting helpers and versioned saving."""

    def __init__(
        self,
        sx: int,
        sy: int,
        sz: int,
        palette: Optional[Dict[int, Tuple[int, int, int, int]]] = None,
    ) -> None:
        self.sx = int(sx)
        self.sy = int(sy)
        self.sz = int(sz)
        self.voxels: Dict[Tuple[int, int, int], int] = {}
        self.palette: Dict[int, Tuple[int, int, int, int]] = dict(palette or {})

    @classmethod
    def from_preset(
        cls,
        preset_name: str,
        palette: Optional[Dict[int, Tuple[int, int, int, int]]] = None,
        size_override: Optional[Tuple[int, int, int]] = None,
    ) -> "VoxelCanvas":
        """Create a VoxelCanvas using a named preset ('prop', 'vehicle', 'building') or custom size."""
        if size_override is not None:
            sx, sy, sz = size_override
        else:
            key = preset_name.lower()
            if key not in PRESETS:
                raise ValueError(f"Unknown preset {preset_name!r}; expected one of {list(PRESETS)}")
            sx, sy, sz = PRESETS[key]
        return cls(sx, sy, sz, palette)

    def set(self, x: float, y: float, z: float, c: int) -> None:
        ix, iy, iz = int(round(x)), int(round(y)), int(round(z))
        if 0 <= ix < self.sx and 0 <= iy < self.sy and 0 <= iz < self.sz and 1 <= c <= 255:
            self.voxels[(ix, iy, iz)] = c

    def delete(self, x: float, y: float, z: float) -> None:
        self.voxels.pop((int(round(x)), int(round(y)), int(round(z))), None)

    def fill_box(
        self, x0: float, x1: float, y0: float, y1: float, z0: float, z1: float, c: int
    ) -> None:
        for x in range(int(math.floor(x0)), int(math.floor(x1)) + 1):
            for y in range(int(math.floor(y0)), int(math.floor(y1)) + 1):
                for z in range(int(math.floor(z0)), int(math.floor(z1)) + 1):
                    self.set(x, y, z, c)

    def fill_ellipsoid(
        self,
        cx: float,
        cy: float,
        cz: float,
        rx: float,
        ry: float,
        rz: float,
        c: int,
        carve: bool = False,
    ) -> None:
        """Fill (or carve) a smooth 3D ellipsoid centered at (cx, cy, cz)."""
        for x in range(int(math.floor(cx - rx)), int(math.ceil(cx + rx)) + 1):
            for y in range(int(math.floor(cy - ry)), int(math.ceil(cy + ry)) + 1):
                for z in range(int(math.floor(cz - rz)), int(math.ceil(cz + rz)) + 1):
                    d = ((x - cx) / max(1e-5, rx)) ** 2 + ((y - cy) / max(1e-5, ry)) ** 2 + (
                        (z - cz) / max(1e-5, rz)
                    ) ** 2
                    if d <= 1.0:
                        if carve:
                            self.delete(x, y, z)
                        else:
                            self.set(x, y, z, c)

    def fill_cylinder_x(
        self, x0: float, x1: float, cy: float, cz: float, radius: float, c: int, carve: bool = False
    ) -> None:
        """Fill (or carve) a cylinder aligned along the X axis."""
        r2 = radius * radius
        for x in range(int(math.floor(x0)), int(math.floor(x1)) + 1):
            for y in range(int(math.floor(cy - radius)), int(math.ceil(cy + radius)) + 1):
                for z in range(int(math.floor(cz - radius)), int(math.ceil(cz + radius)) + 1):
                    if (y - cy) ** 2 + (z - cz) ** 2 <= r2:
                        if carve:
                            self.delete(x, y, z)
                        else:
                            self.set(x, y, z, c)

    def fill_cylinder_y(
        self, cx: float, y0: float, y1: float, cz: float, radius: float, c: int, carve: bool = False
    ) -> None:
        """Fill (or carve) a cylinder aligned along the Y axis."""
        r2 = radius * radius
        for y in range(int(math.floor(y0)), int(math.floor(y1)) + 1):
            for x in range(int(math.floor(cx - radius)), int(math.ceil(cx + radius)) + 1):
                for z in range(int(math.floor(cz - radius)), int(math.ceil(cz + radius)) + 1):
                    if (x - cx) ** 2 + (z - cz) ** 2 <= r2:
                        if carve:
                            self.delete(x, y, z)
                        else:
                            self.set(x, y, z, c)

    def fill_cylinder_z(
        self, cx: float, cy: float, z0: float, z1: float, radius: float, c: int, carve: bool = False
    ) -> None:
        """Fill (or carve) a vertical cylinder aligned along the Z axis."""
        r2 = radius * radius
        for z in range(int(math.floor(z0)), int(math.floor(z1)) + 1):
            for x in range(int(math.floor(cx - radius)), int(math.ceil(cx + radius)) + 1):
                for y in range(int(math.floor(cy - radius)), int(math.ceil(cy + radius)) + 1):
                    if (x - cx) ** 2 + (y - cy) ** 2 <= r2:
                        if carve:
                            self.delete(x, y, z)
                        else:
                            self.set(x, y, z, c)

    def carve_wheel_arch(
        self, x0: float, x1: float, yc: float, zc: float, arch_radius: float
    ) -> None:
        """Carve a clean circular wheel well before placing a round wheel."""
        self.fill_cylinder_x(x0, x1, yc, zc, arch_radius, c=1, carve=True)

    def build_round_wheel(
        self,
        x0: int,
        x1: int,
        yc: float,
        zc: float,
        tire_radius: float,
        rim_radius: float,
        is_left: bool,
        tire_c: int,
        rim_c: int,
        spoke_c: int,
        caliper_c: Optional[int] = None,
        lettering_c: Optional[int] = None,
        center_cap_c: Optional[int] = None,
        num_spokes: int = 5,
    ) -> None:
        """Build a truly round tire with beveled shoulder, spokes, brake caliper, and sidewall lettering."""
        outer_x = x0 if is_left else x1
        rim_x = x0 + 1 if is_left else x1 - 1
        y_min = int(math.floor(yc - tire_radius - 1))
        y_max = int(math.ceil(yc + tire_radius + 1))
        z_min = max(0, int(math.floor(zc - tire_radius - 1)))
        z_max = int(math.ceil(zc + tire_radius + 1))

        for x in range(x0, x1 + 1):
            for y in range(y_min, y_max + 1):
                for z in range(z_min, z_max + 1):
                    dy = y - yc
                    dz = z - zc
                    dist = math.hypot(dy, dz)
                    if dist <= tire_radius:
                        if x == outer_x and dist > tire_radius - 0.8:
                            continue
                        c = tire_c
                        if dist <= rim_radius and x in (outer_x, rim_x):
                            if x == outer_x:
                                c = rim_c if dist > rim_radius - 1.0 else tire_c
                            else:
                                angle = math.atan2(dz, dy)
                                spoke = abs(math.cos(angle * num_spokes))
                                if dist <= 1.2:
                                    c = center_cap_c if (center_cap_c and dist <= 0.7) else spoke_c
                                elif spoke > 0.68:
                                    c = spoke_c
                                elif caliper_c and dy > 1.1 and abs(dz) < 2.0 and 1.6 < dist < rim_radius * 0.8:
                                    c = caliper_c
                                else:
                                    c = rim_c
                        self.set(x, y, z, c)

        if lettering_c is not None:
            r_txt = (tire_radius + rim_radius) * 0.5
            for deg in range(-120, -55, 13):
                rad = math.radians(deg)
                self.set(outer_x, yc + r_txt * math.cos(rad), zc + r_txt * math.sin(rad), lettering_c)
            for deg in range(60, 125, 13):
                rad = math.radians(deg)
                self.set(outer_x, yc + r_txt * math.cos(rad), zc + r_txt * math.sin(rad), lettering_c)

    def save_version(
        self, subject: str, project_root: str = ".", render_preview: bool = True
    ) -> Tuple[str, str]:
        """Save next incremented version assets/previews/versions/<subject>_vN.vox and render 6-view sheet."""
        versions_dir = os.path.join(project_root, "assets", "previews", "versions")
        previews_dir = os.path.join(project_root, "assets", "previews")
        os.makedirs(versions_dir, exist_ok=True)
        os.makedirs(previews_dir, exist_ok=True)

        pattern = re.compile(rf"^{re.escape(subject)}_v(\d+)\.vox$")
        max_ver = 0
        for fname in os.listdir(versions_dir):
            m = pattern.match(fname)
            if m:
                max_ver = max(max_ver, int(m.group(1)))

        next_ver = max_ver + 1
        vox_path = os.path.join(versions_dir, f"{subject}_v{next_ver}.vox")
        write_vox(vox_path, (self.sx, self.sy, self.sz), self.voxels, self.palette)

        sheet_path = os.path.join(previews_dir, f"{subject}_latest_sheet.png")
        if render_preview:
            render_contact_sheet(vox_path, sheet_path)

        return vox_path, sheet_path
