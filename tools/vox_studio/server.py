#!/usr/bin/env python3
"""Local HTTP server for VoxStudio live-reload 3D & 2.5D .vox viewer."""

import argparse
import json
import os
import sys
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Dict, List, Optional

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
DEFAULT_ROOT = os.path.abspath(os.path.join(SCRIPT_DIR, "..", ".."))
if SCRIPT_DIR not in sys.path:
    sys.path.insert(0, SCRIPT_DIR)

from vox_io import render_godot_slices_bytes


def _safe_asset_path(assets_dir: str, relpath: str) -> Optional[str]:
    """Resolve relpath strictly inside assets_dir; return None if invalid or missing."""
    cleaned = urllib.parse.unquote(relpath).lstrip("/\\")
    if not cleaned:
        return None
    real_assets = os.path.realpath(assets_dir)
    candidate = os.path.realpath(os.path.join(real_assets, cleaned))
    if candidate != real_assets and not candidate.startswith(real_assets + os.sep):
        return None
    if not os.path.isfile(candidate) or not candidate.lower().endswith(".vox"):
        return None
    return candidate


def _list_models(assets_dir: str) -> List[Dict]:
    """List all .vox files in assets/vox and assets/previews/versions sorted newest first."""
    results: List[Dict] = []
    scan_dirs = [
        (os.path.join(assets_dir, "previews", "versions"), "version"),
        (os.path.join(assets_dir, "vox"), "final"),
    ]
    real_assets = os.path.realpath(assets_dir)
    for folder, group in scan_dirs:
        if not os.path.isdir(folder):
            continue
        for root_dir, _, files in os.walk(folder):
            for fname in files:
                if not fname.lower().endswith(".vox"):
                    continue
                full = os.path.join(root_dir, fname)
                if not os.path.isfile(full):
                    continue
                st = os.stat(full)
                rel = os.path.relpath(os.path.realpath(full), real_assets).replace(os.sep, "/")
                results.append(
                    {
                        "name": fname,
                        "relpath": rel,
                        "group": group,
                        "mtime": st.st_mtime,
                        "size": st.st_size,
                    }
                )
    results.sort(key=lambda item: item["mtime"], reverse=True)
    return results


def make_handler(project_root: str):
    assets_dir = os.path.join(os.path.abspath(project_root), "assets")
    viewer_path = os.path.join(SCRIPT_DIR, "viewer.html")

    class VoxStudioHandler(BaseHTTPRequestHandler):
        def log_message(self, fmt: str, *args) -> None:
            # Keep terminal output quiet during polling
            pass

        def _send_bytes(
            self,
            status: int,
            content_type: str,
            body: bytes,
            extra_headers: Optional[Dict[str, str]] = None,
        ) -> None:
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            if extra_headers:
                for k, v in extra_headers.items():
                    self.send_header(k, v)
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self) -> None:
            parsed = urllib.parse.urlparse(self.path)
            path = parsed.path

            if path == "/" or path == "/viewer.html":
                if not os.path.isfile(viewer_path):
                    self._send_bytes(404, "text/plain", b"viewer.html not found")
                    return
                with open(viewer_path, "rb") as f:
                    self._send_bytes(200, "text/html; charset=utf-8", f.read())
                return

            if path == "/api/models":
                models = _list_models(assets_dir)
                payload = json.dumps({"models": models}).encode("utf-8")
                self._send_bytes(200, "application/json; charset=utf-8", payload)
                return

            if path.startswith("/vox/"):
                rel = path[len("/vox/") :]
                target = _safe_asset_path(assets_dir, rel)
                if target is None:
                    self._send_bytes(404, "text/plain", b"Model not found")
                    return
                with open(target, "rb") as f:
                    self._send_bytes(200, "application/octet-stream", f.read())
                return

            if path == "/api/export_slices":
                qs = urllib.parse.parse_qs(parsed.query)
                rel = (qs.get("file") or [""])[0]
                target = _safe_asset_path(assets_dir, rel)
                if target is None:
                    self._send_bytes(404, "text/plain", b"Model not found")
                    return
                try:
                    png_bytes, _, _, _ = render_godot_slices_bytes(target)
                except Exception as exc:
                    self._send_bytes(500, "text/plain", f"Export failed: {exc}".encode("utf-8"))
                    return
                stem = os.path.splitext(os.path.basename(target))[0]
                self._send_bytes(
                    200,
                    "image/png",
                    png_bytes,
                    {"Content-Disposition": f'attachment; filename="{stem}_slices.png"'},
                )
                return

            self._send_bytes(404, "text/plain", b"Not found")

    return VoxStudioHandler


def create_server(
    project_root: str = DEFAULT_ROOT, host: str = "127.0.0.1", port: int = 8765
) -> ThreadingHTTPServer:
    handler_cls = make_handler(project_root)
    return ThreadingHTTPServer((host, port), handler_cls)


def main() -> None:
    parser = argparse.ArgumentParser(description="VoxStudio live-reload .vox viewer server")
    parser.add_argument("--host", default="127.0.0.1", help="Bind host (default 127.0.0.1)")
    parser.add_argument("--port", type=int, default=8765, help="Bind port (default 8765)")
    parser.add_argument("--root", default=DEFAULT_ROOT, help="Project root directory")
    args = parser.parse_args()

    srv = create_server(args.root, args.host, args.port)
    actual_port = srv.server_address[1]
    print(f"VoxStudio viewer running at http://{args.host}:{actual_port}/")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        print("\nStopping VoxStudio server.")
    finally:
        srv.server_close()


if __name__ == "__main__":
    main()
