---
name: vox-asset-maker
description: Automated multi-view reference to MagicaVoxel (.vox) asset generator with live 3D/2.5D preview, 6-angle visual critique loop, mid-loop text steering, and Godot 4 PNG sprite-stack export. Use when the user uploads reference photos of a car, prop, or building and wants an accurate .vox replica.
---

# VoxStudio Asset Maker Skill

Convert multiple reference views of **any subject** (vehicles, props, buildings) into an accurate MagicaVoxel `.vox` replica and Godot 4 horizontal PNG sprite-stack strip using a self-correcting visual loop with live human-in-the-loop steering.

## Tools & Paths
- `tools/vox_studio/vox_io.py`: `.vox` read/write, Godot PNG slice strip exporter (`slices`), and final promotion (`finalize`).
- `tools/vox_studio/render_views.py`: Fast 6-panel shaded contact sheet renderer (`SIDE`, `FRONT`, `REAR`, `FRONT 3/4`, `REAR 3/4`, `TOP`).
- `tools/vox_studio/sculpt_lib.py`: `VoxelCanvas`, smooth sculpting primitives (`fill_ellipsoid`, `fill_cylinder_*`, `carve_wheel_arch`, `build_round_wheel`), and `save_version()`.
- `tools/vox_studio/server.py` + `tools/vox_studio/viewer.html`: Live-reload 3D WebGL + 2.5D Sprite-Stack viewer (`http://127.0.0.1:8765/`).

## Resolution Presets
Always stay within MagicaVoxel's `126 x 126 x 126` classic single-model limit unless asked otherwise:
- **Prop** (`hydrant`, `streetlamp`, `mailbox`, `cone`): `24 x 24 x 32` (`VoxelCanvas.from_preset("prop", palette)`)
- **Vehicle** (`cars`, `cruisers`, `vans`): `60 x 114 x 38` (`VoxelCanvas.from_preset("vehicle", palette)`) — keep the front bonnet compact (`~25–27%` of total car length, windshield cowl starting right over the rear edge of the front wheel arch) so cars never look stretched in front.
- **Building**: `80 x 80 x 100` (`VoxelCanvas.from_preset("building", palette)`)
- Custom override: `VoxelCanvas(sx, sy, sz, palette)`

## Standard Workflow Loop

1. **Ensure Live Viewer Is Running (Optional / On User Request):**
   - Run `python3 tools/vox_studio/server.py` as a background daemon so the user can watch `v1, v2, v3...` update live at `http://127.0.0.1:8765/` in both **3D Voxel Orbit** and **2.5D Sprite-Stack** modes.
   - While `v(N+1)` is being generated, `v(N)` stays interactive in the browser.

2. **Analyze Reference Views:**
   - Study all uploaded views (proportions, overhangs, wheelbase, roof curve, cross-section rounding, color palette, key details).
   - Pick the right preset (`prop`, `vehicle`, or `building`).

3. **Generate -> Render -> Visually Critique -> Refine (2 to 4 Passes):**
   - Write a generator script in the conversation scratch directory importing `VoxelCanvas` from `tools/vox_studio/sculpt_lib.py`.
   - Call `vox_path, sheet_path = canvas.save_version(subject, project_root=".", render_preview=True)`.
     - This writes `assets/previews/versions/<subject>_vN.vox` (triggering live reload in `viewer.html`) and renders `assets/previews/<subject>_latest_sheet.png`.
   - Inspect `sheet_path` directly with `read_file` alongside the user's uploaded reference images.
   - Check specifically for:
     - **Proportions & overhangs** (`SIDE`, `FRONT`, `REAR`)
     - **Smooth curves vs. blocky/stepped edges** (`FRONT 3/4`, `REAR 3/4`)
     - **Zero geometry clipping** (e.g., tyres never poking through fenders, headlights/grilles sitting flush with curved bodywork)
     - **Silhouette & color accuracy** (`TOP` and 3/4 views)
   - Fix the biggest discrepancies and re-run `save_version(...)` until the 6-angle sheet matches the references cleanly.

4. **Handle Human Mid-Loop Steering:**
   - If the user sends a text correction (e.g. `"shorter nose"`, `"make roof rounder"`, `"revert to v2 and change wing"`), prioritize their feedback immediately on the next `save_version(...)` pass.

5. **Stop & Accept (Auto-Finalize):**
   - As soon as the user says **stop**, **accept**, or confirms they are satisfied with version `vN` (or the latest version), run:
     ```bash
     python3 tools/vox_studio/vox_io.py finalize <subject> assets/previews/versions/<subject>_vN.vox
     ```
   - This automatically promotes the `.vox` to `assets/vox/<subject>.vox` and exports the Godot-ready horizontal PNG slice strip to `assets/sprites/<subject>_slices.png`.
