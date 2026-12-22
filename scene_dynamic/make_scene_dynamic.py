#!/usr/bin/env python3
"""Generate the MPEG_scene_dynamic reference scene (ISO/IEC 23090-14:2025, 5.2.4 and 7.2).

scene_dynamic.gltf: a floor, a red, a green and a blue cube, and a camera. The file also holds a yellow cube mesh
that no node uses at first. MPEG_scene_dynamic on the scene points to scene_dynamic.mp4, a timed metadata track with
the sample entry 'mett' (mime_format model/gltf+json). Its samples are scene updates:
  - sync samples hold a complete glTF document;
  - the other samples hold a JSON Patch (RFC 6902), applied to the document of the previous sample (update_mode 0,
    the default when the sample entry has no GLTFPatchConfigBox).
The media loops every 20 s. The sample at 0 s is the document of scene_dynamic.gltf itself, so every loop starts
from the original scene.

The patches keep the scene graph consistent, as 5.2.4 requires: every node reference stays valid. A node is removed
from the scene before it is deleted, and only the last node of the nodes array is deleted, so that no index moves.
The script applies the patches itself and checks each resulting document. The geometry is in scene_dynamic.bin, so
that the documents carried in the sync samples stay small.

Requires the gltf-mpeg-media tool (tools/gltf-mpeg-media) and the GPAC Python bindings (see the tool's README).

Usage: make_scene_dynamic.py [--gpac <GPAC tree or prefix>] [--table]
"""

import argparse
import copy
import json
import math
import struct
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "tools" / "gltf-mpeg-media" / "src"))

from gltf_mpeg_media import gltf as G  # noqa: E402
from gltf_mpeg_media import timeline as T  # noqa: E402
from gltf_mpeg_media.chain import Packager  # noqa: E402
from gltf_mpeg_media.model import METADATA, MediaInfo, TrackInfo  # noqa: E402

NAME = "scene_dynamic"
MEDIA = f"{NAME}.mp4"
DURATION = 20.0
FLOAT, UNSIGNED_SHORT = 5126, 5123
ARRAY_BUFFER, ELEMENT_ARRAY_BUFFER = 34962, 34963

# node indices of the original document
FLOOR, RED, GREEN, BLUE, CAMERA = 0, 1, 2, 3, 4
YELLOW_MESH = 4
CUBE = 0.3
Y = CUBE / 2


# -- geometry and glTF ------------------------------------------------------------------------------------------

def box(sx, sy, sz):
    """A box centred on the origin; faces shaded by a fixed factor each (unlit), so that the volume reads."""
    hx, hy, hz = sx / 2, sy / 2, sz / 2
    faces = [((1, 0, 0), (0, 1, 0), (0, 0, 1)), ((-1, 0, 0), (0, 1, 0), (0, 0, -1)),
             ((0, 1, 0), (0, 0, 1), (1, 0, 0)), ((0, -1, 0), (0, 0, -1), (1, 0, 0)),
             ((0, 0, 1), (1, 0, 0), (0, 1, 0)), ((0, 0, -1), (-1, 0, 0), (0, 1, 0))]
    shade = (0.75, 0.75, 1.0, 0.45, 0.9, 0.6)
    pos, nrm, idx, col = [], [], [], []
    for (n, u, v), f in zip(faces, shade):
        base = len(pos)
        for su, sv in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
            pos.append(tuple((hx, hy, hz)[k] * (n[k] + su * u[k] + sv * v[k]) for k in range(3)))
            nrm.append(n)
            col.append((f, f, f, 1.0))
        idx += [base, base + 1, base + 2, base, base + 2, base + 3]
    return pos, nrm, idx, col


def quat_y(degrees):
    a = math.radians(degrees) / 2
    return [0.0, round(math.sin(a), 6), 0.0, round(math.cos(a), 6)]


def look_at_x(position, target):
    """Rotation about X turning -Z towards target (the camera is in the YZ plane)."""
    dy, dz = target[1] - position[1], target[2] - position[2]
    a = math.atan2(dy, -dz) / 2
    return [round(math.sin(a), 6), 0.0, 0.0, round(math.cos(a), 6)]


def base_document():
    blob = bytearray()
    g = {"asset": {"version": "2.0", "generator": "rt-xr-content make_scene_dynamic.py"},
         "scene": 0, "scenes": [{"name": NAME, "nodes": []}],
         "nodes": [], "meshes": [], "materials": [], "accessors": [], "bufferViews": [], "cameras": [],
         "extensionsUsed": ["KHR_materials_unlit"]}

    def view(data, target):
        while len(blob) % 4:
            blob.append(0)
        index = G.append(g, "bufferViews", {"buffer": 0, "byteOffset": len(blob), "byteLength": len(data),
                                            "target": target})
        blob.extend(data)
        return index

    def floats(rows, type_, minmax=False):
        flat = [c for r in rows for c in r]
        a = {"bufferView": view(struct.pack(f"<{len(flat)}f", *flat), ARRAY_BUFFER), "componentType": FLOAT,
             "count": len(rows), "type": type_}
        if minmax:
            n = len(flat) // len(rows)
            a["min"] = [min(flat[i::n]) for i in range(n)]
            a["max"] = [max(flat[i::n]) for i in range(n)]
        return G.append(g, "accessors", a)

    def mesh(name, geometry, color):
        pos, nrm, idx, col = geometry
        mat = G.append(g, "materials", {"name": name, "pbrMetallicRoughness": {"baseColorFactor": color},
                                        "extensions": {"KHR_materials_unlit": {}}})
        indices = G.append(g, "accessors", {
            "bufferView": view(struct.pack(f"<{len(idx)}H", *idx), ELEMENT_ARRAY_BUFFER),
            "componentType": UNSIGNED_SHORT, "count": len(idx), "type": "SCALAR"})
        return G.append(g, "meshes", {"name": name, "primitives": [{
            "attributes": {"POSITION": floats(pos, "VEC3", minmax=True), "NORMAL": floats(nrm, "VEC3"),
                           "COLOR_0": floats(col, "VEC4")},
            "indices": indices, "material": mat}]})

    meshes = [mesh("floor", box(2.0, 0.02, 2.0), [0.35, 0.35, 0.38, 1]),
              mesh("red", box(CUBE, CUBE, CUBE), [0.9, 0.15, 0.15, 1]),
              mesh("green", box(CUBE, CUBE, CUBE), [0.15, 0.8, 0.2, 1]),
              mesh("blue", box(CUBE, CUBE, CUBE), [0.2, 0.35, 0.95, 1]),
              mesh("yellow", box(CUBE, CUBE, CUBE), [0.95, 0.8, 0.1, 1])]
    assert meshes[YELLOW_MESH] == YELLOW_MESH

    def node(**kw):
        n = G.append(g, "nodes", kw)
        g["scenes"][0]["nodes"].append(n)
        return n

    assert node(name="floor", mesh=meshes[0], translation=[0, -0.01, 0]) == FLOOR
    assert node(name="red", mesh=meshes[1], translation=[-0.5, Y, 0]) == RED
    assert node(name="green", mesh=meshes[2], translation=[0, Y, 0]) == GREEN
    assert node(name="blue", mesh=meshes[3], translation=[0.5, Y, 0]) == BLUE
    camera = G.append(g, "cameras", {"type": "perspective",
                                     "perspective": {"yfov": 0.8, "znear": 0.05, "zfar": 50, "aspectRatio": 1.78}})
    eye = [0, 1.8, 3.6]
    assert node(name="camera", camera=camera, translation=eye, rotation=look_at_x(eye, (0, 0.2, 0))) == CAMERA
    g["buffers"] = [{"uri": f"{NAME}.bin", "byteLength": len(blob)}]
    return g, bytes(blob)


# -- JSON Patch, with the discard rule of 5.2.4, and the consistency check -----------------------------------------

def _pointer(doc, path):
    parts = [p.replace("~1", "/").replace("~0", "~") for p in path.split("/")[1:]]
    parent = doc
    for p in parts[:-1]:
        parent = parent[int(p)] if isinstance(parent, list) else parent[p]
    return parent, parts[-1]


def apply_patch(doc, patch):
    """RFC 6902 add, remove and replace. A command on a node that is not in the document is discarded (5.2.4)."""
    out = copy.deepcopy(doc)
    discarded = 0
    for op in patch:
        parts = op["path"].split("/")
        if len(parts) > 2 and parts[1] == "nodes" and parts[2].isdigit() and int(parts[2]) >= len(out["nodes"]):
            discarded += 1
            continue
        parent, key = _pointer(out, op["path"])
        if isinstance(parent, list):
            if op["op"] == "add":
                parent.insert(len(parent) if key == "-" else int(key), copy.deepcopy(op["value"]))
            elif op["op"] == "remove":
                del parent[int(key)]
            else:
                parent[int(key)] = copy.deepcopy(op["value"])
        else:
            if op["op"] in ("add", "replace"):
                if op["op"] == "replace" and key not in parent:
                    raise ValueError(f"replace of a missing member {op['path']}")
                parent[key] = copy.deepcopy(op["value"])
            else:
                del parent[key]
    return out, discarded


def check_consistent(doc, label):
    n = len(doc["nodes"])
    for s in doc["scenes"]:
        for r in s["nodes"]:
            assert 0 <= r < n, f"{label}: scene references node {r} of {n}"
    seen_as_child = set()
    for i, nd in enumerate(doc["nodes"]):
        for c in nd.get("children", []):
            assert 0 <= c < n and c != i, f"{label}: node {i} references child {c}"
            assert c not in seen_as_child, f"{label}: node {c} has two parents"
            seen_as_child.add(c)
        if "mesh" in nd:
            assert 0 <= nd["mesh"] < len(doc["meshes"]), f"{label}: node {i} references mesh {nd['mesh']}"
    roots = set(doc["scenes"][0]["nodes"])
    assert not roots & seen_as_child, f"{label}: a root node is also a child"


# -- the timeline: (t, sample, expected); a sample is ("gltf", document) or ("patch", operations) -------------------

def timeline_entries(doc0):
    yellow = {"name": "yellow", "mesh": YELLOW_MESH, "translation": [0, Y, 0.6]}
    doc1 = copy.deepcopy(doc0)  # second sync sample: the four cubes in a diagonal line, no hierarchy
    doc1["nodes"][RED]["translation"] = [-0.45, Y, -0.45]
    doc1["nodes"][GREEN]["translation"] = [-0.15, Y, -0.15]
    doc1["nodes"][BLUE]["translation"] = [0.15, Y, 0.15]
    doc1["nodes"].append(dict(yellow, translation=[0.45, Y, 0.45]))
    doc1["scenes"][0]["nodes"].append(len(doc1["nodes"]) - 1)
    return [
        (0, ("gltf", doc0), "the original scene: red, green and blue cubes in a row (sync sample: the document of the file)"),
        (3, ("patch", [{"op": "replace", "path": f"/nodes/{RED}/translation", "value": [-0.5, Y, 0.6]}]),
         "the red cube moves to the front"),
        (5, ("patch", [{"op": "add", "path": "/nodes/-", "value": yellow},
                       {"op": "add", "path": "/scenes/0/nodes/-", "value": 5}]),
         "a yellow cube appears in front of the green one (new node 5, with a mesh of the file)"),
        (7, ("patch", [{"op": "remove", "path": "/scenes/0/nodes/2"},
                       {"op": "add", "path": f"/nodes/{BLUE}/children", "value": [GREEN]},
                       {"op": "replace", "path": f"/nodes/{GREEN}/translation", "value": [0, CUBE, 0]}]),
         "the green cube jumps onto the blue one: it becomes a child of the blue cube"),
        (9, ("patch", [{"op": "add", "path": f"/nodes/{BLUE}/rotation", "value": quat_y(45)}]),
         "the blue cube turns by 45 degrees, and the green cube on top of it turns with it"),
        (11, ("patch", [{"op": "remove", "path": "/scenes/0/nodes/1"}]),
         "the red cube disappears: it is no longer in the scene (the node stays in the document)"),
        (13, ("patch", [{"op": "remove", "path": "/scenes/0/nodes/3"},
                        {"op": "remove", "path": "/nodes/5"}]),
         "the yellow cube disappears: node 5, the last node, is deleted"),
        (15, ("gltf", doc1), "a new complete document: the four cubes in a diagonal line, the green one back on the floor"),
        (17, ("patch", [{"op": "replace", "path": "/nodes/9/translation", "value": [0, 1, 0]},
                        {"op": "replace", "path": f"/nodes/{GREEN}/translation", "value": [-0.15, Y, 0.55]}]),
         "the green cube moves forward; the command for node 9, which does not exist, is discarded"),
    ]


def describe(sample):
    kind, value = sample
    if kind == "gltf":
        return f"sync sample: glTF document ({len(value['nodes'])} nodes)"
    return "patch: " + "; ".join(f"{op['op']} `{op['path']}`" for op in value)


def table(entries):
    rows = ["| t (s) | Sample | Expected |", "|---|---|---|"]
    rows += [f"| {t} | {describe(sample)} | {expected} |" for t, sample, expected in entries]
    return "\n".join(rows)


def check_timeline(entries):
    state = None
    for t, (kind, value), _ in entries:
        if kind == "gltf":
            state = value
        else:
            state, discarded = apply_patch(state, value)
            expected_discards = sum(1 for op in value if op["path"].startswith("/nodes/9/"))
            assert discarded == expected_discards, f"t={t}: {discarded} commands discarded"
        check_consistent(state, f"t={t}")


# -- build ------------------------------------------------------------------------------------------------------

def scene_document():
    """The glTF of the scene, with MPEG_media and MPEG_scene_dynamic. The media is described as it will be written
    (one 'mett' track, ID 1), so that the document can be carried in its own track; build() checks it after muxing."""
    g, blob = base_document()
    info = MediaInfo(uri=MEDIA, mime_type="application/mp4",
                     tracks=[TrackInfo(METADATA, "1", "#track_ID=1", "mett")])
    p = Packager(g)
    m = p.add_media([info], name=f"{NAME} scene updates", autoplay=True, loop=True)
    p.bind_scene_dynamic(m)
    return g, blob, info


def build(gpac_path):
    from gltf_mpeg_media.package.gpac_mux import mux
    from gltf_mpeg_media.probe import probe

    g, blob, expected_info = scene_document()
    entries = timeline_entries(g)
    check_timeline(entries)
    doc = {"tracks": [{"type": "mett", "id": 1, "duration": DURATION, "samples": [
        {"t": t, kind: value} for t, (kind, value), _ in entries]}]}
    (HERE / f"{NAME}.timeline.json").write_text(json.dumps(doc, indent=1) + "\n")
    mux(T.parse(doc), HERE / MEDIA, gpac_path=gpac_path)
    written = probe(str(HERE / MEDIA), uri=MEDIA)
    assert written.to_alternative() == expected_info.to_alternative(), (written, expected_info)
    (HERE / f"{NAME}.bin").write_bytes(blob)
    G.save(g, HERE / f"{NAME}.gltf")
    print(f"written {NAME}.gltf, {NAME}.bin, {MEDIA} ({len(entries)} samples), {NAME}.timeline.json")


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--gpac", help="GPAC source tree built in place, or install prefix (default: $GPAC_PATH)")
    ap.add_argument("--table", action="store_true", help="print the expected result as Markdown")
    args = ap.parse_args()
    if args.table:
        g, _, _ = scene_document()
        print(table(timeline_entries(g)))
    else:
        build(args.gpac)


if __name__ == "__main__":
    main()
