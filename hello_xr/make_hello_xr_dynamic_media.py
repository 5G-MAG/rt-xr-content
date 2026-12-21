#!/usr/bin/env python3
# SPDX-License-Identifier: BSL-1.0
"""Package the hello_xr dynamic variant's sync document and scene patches."""
import argparse
import json
from pathlib import Path

from gltf_mpeg_media.package.gpac_mux import mux
from gltf_mpeg_media.timeline import parse


def timeline(gltf):
    scene = gltf["scenes"][0]
    nodes = gltf["nodes"]
    probe = next(i for i, node in enumerate(nodes) if node.get("name") == "Probe")
    added_mesh = next(i for i, mesh in enumerate(gltf["meshes"]) if mesh["name"] == "Added")
    behaviors = scene["extensions"]["MPEG_scene_interactivity"]["behaviors"]
    added = {"name": "AddedCube", "mesh": added_mesh, "scale": [0.2] * 3, "translation": [0, 1.6, -1.6]}
    return {"tracks": [{"type": "mett", "duration": 12, "samples": [
        {"t": 0, "gltf": gltf},
        {"t": 2, "patch": [{"op": "replace", "path": f"/nodes/{probe}/translation", "value": [0.04, 1.25, -1.6]}]},
        {"t": 4, "patch": [{"op": "remove", "path": (
            f"/scenes/0/extensions/MPEG_scene_interactivity/behaviors/{len(behaviors) - 1}"
        )}]},
        {"t": 6, "patch": [{"op": "add", "path": "/nodes/-", "value": added},
                           {"op": "add", "path": "/scenes/0/nodes/-", "value": len(nodes)}]},
        {"t": 8, "patch": [{"op": "remove", "path": f"/scenes/0/nodes/{len(scene['nodes'])}"},
                           {"op": "remove", "path": f"/nodes/{len(nodes)}"}]},
    ]}]}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--gpac", help="GPAC source tree built in place, or install prefix")
    args = parser.parse_args()
    here = Path(__file__).resolve().parent
    gltf = json.loads((here / "hello_xr_dynamic.gltf").read_text())
    mux(parse(timeline(gltf)), here / "hello_xr_dynamic.mp4", gpac_path=args.gpac)
