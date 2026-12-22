#!/usr/bin/env python3
"""Generate the MPEG_scene_dynamic + MPEG_scene_interactivity reference scene (ISO/IEC 23090-14:2025, 5.2.4 and 8.2.3).

scene_dynamic_interactivity.gltf: a floor, a small grey cube, a red "probe" cube, a green and a blue cube, and a camera.
MPEG_scene_interactivity holds proximity triggers between the red cube (reference node) and the green or the blue cube,
and ACTION_SET_MATERIAL actions. MPEG_scene_dynamic points to scene_dynamic_interactivity.mp4, a 'mett' track whose
samples are scene updates: the first sample is the document of the file, the others are JSON Patches (RFC 6902)
applied to the previous document (update_mode 0). The updates move the red cube, which drives the triggers, and add,
remove or keep behaviors, so that each case of 8.2.3 (Figure 13) happens once, at a known time:

  - an on-going behavior that an update removes: its interrupt action is processed, then it stops;
  - an on-going behavior with a pending delay that is still defined after an update: it continues, and its delayed
    action runs once;
  - a behavior added by an update fires;
  - an update removes a node in the middle of the nodes array: the client updates the references (5.2.4), including
    those of the interactivity, and a behavior written in the new numbering works;
  - a node added by an update, with a node-level collision trigger, takes part in a collision trigger.

No user input is needed. The media plays once (the material changes made by the actions are not part of the document,
so a loop would not start from the original look). Every update keeps the scene graph consistent (5.2.4): the script
applies each patch, renumbers the references as the client does, and checks every reference.

Requires the gltf-mpeg-media tool (tools/gltf-mpeg-media) and the GPAC Python bindings (see the tool's README).

Usage: make_scene_dynamic_interactivity.py [--gpac <GPAC tree or prefix>] [--table]
"""

import argparse
import copy
import json
import struct
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.dont_write_bytecode = True  # no __pycache__ next to the content
sys.path.insert(0, str(HERE.parent / "tools" / "gltf-mpeg-media" / "src"))
sys.path.insert(0, str(HERE))

from gltf_mpeg_media import gltf as G  # noqa: E402
from gltf_mpeg_media import timeline as T  # noqa: E402
from gltf_mpeg_media.chain import Packager  # noqa: E402
from gltf_mpeg_media.model import METADATA, MediaInfo, TrackInfo  # noqa: E402
from make_scene_dynamic import ARRAY_BUFFER, ELEMENT_ARRAY_BUFFER, FLOAT, UNSIGNED_SHORT, _pointer, box, look_at_x  # noqa: E402

NAME = "scene_dynamic_interactivity"
MEDIA = f"{NAME}.mp4"
DURATION = 20.0
CUBE = 0.3
Y = CUBE / 2

# node indices of the original document
FLOOR, SPACER, RED, GREEN, BLUE, CAMERA = 0, 1, 2, 3, 4, 5
# materials
M_FLOOR, M_GREY, M_RED, M_GREEN, M_BLUE, M_YELLOW, M_WHITE = range(7)
# meshes
FLOOR_MESH, YELLOW_MESH = 0, 5

# MPEG_scene_interactivity enumerations (Tables 33 to 43), numeric as in the other scenes of this repository
TRIGGER_COLLISION, TRIGGER_PROXIMITY = 0, 1
ACTION_SET_MATERIAL = 6
FIRST_ENTER, EACH_ENTER, ACTIVE_ON = 0, 1, 2
SEQUENTIAL = 0

NEAR = 0.4  # distanceUpperLimit of the proximity triggers
GREEN_POS, BLUE_POS = [-0.45, Y, 0.0], [0.45, Y, 0.0]
RED_AWAY = [0.0, Y, 0.75]
RED_NEAR_GREEN = [-0.45, Y, 0.32]
RED_NEAR_BLUE = [0.45, Y, 0.32]
SI = "/scenes/0/extensions/MPEG_scene_interactivity"


def set_material(nodes, material, delay=None):
    a = {"type": ACTION_SET_MATERIAL, "nodes": nodes, "material": material}
    if delay:
        a["delay"] = delay
    return a


def behavior(triggers, actions, control, interrupt=None):
    b = {"triggers": triggers, "actions": actions, "triggersCombinationControl": "#" + str(triggers[0]),
         "triggersActivationControl": control, "actionsControl": SEQUENTIAL}
    if interrupt is not None:
        b["interruptAction"] = interrupt
    return b


def proximity(reference, node):
    return {"type": TRIGGER_PROXIMITY, "referenceNode": reference, "nodes": [node],
            "distanceLowerLimit": 0.0, "distanceUpperLimit": NEAR}


def base_document():
    blob = bytearray()
    g = {"asset": {"version": "2.0", "generator": "rt-xr-content make_scene_dynamic_interactivity.py"},
         "scene": 0, "scenes": [{"name": NAME, "nodes": []}],
         "nodes": [], "meshes": [], "materials": [], "accessors": [], "bufferViews": [], "cameras": [],
         "extensionsUsed": ["KHR_materials_unlit", "MPEG_scene_interactivity", "MPEG_node_interactivity"]}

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

    for name, color in (("floor", [0.35, 0.35, 0.38, 1]), ("grey", [0.55, 0.55, 0.55, 1]),
                        ("red", [0.9, 0.15, 0.15, 1]), ("green", [0.15, 0.8, 0.2, 1]),
                        ("blue", [0.2, 0.35, 0.95, 1]), ("yellow", [0.95, 0.8, 0.1, 1]),
                        ("white", [1, 1, 1, 1])):
        G.append(g, "materials", {"name": name, "pbrMetallicRoughness": {"baseColorFactor": color},
                                  "extensions": {"KHR_materials_unlit": {}}})

    def mesh(name, geometry, material):
        pos, nrm, idx, col = geometry
        indices = G.append(g, "accessors", {
            "bufferView": view(struct.pack(f"<{len(idx)}H", *idx), ELEMENT_ARRAY_BUFFER),
            "componentType": UNSIGNED_SHORT, "count": len(idx), "type": "SCALAR"})
        return G.append(g, "meshes", {"name": name, "primitives": [{
            "attributes": {"POSITION": floats(pos, "VEC3", minmax=True), "NORMAL": floats(nrm, "VEC3"),
                           "COLOR_0": floats(col, "VEC4")},
            "indices": indices, "material": material}]})

    meshes = [mesh("floor", box(2.0, 0.02, 2.0), M_FLOOR), mesh("spacer", box(0.15, 0.15, 0.15), M_GREY),
              mesh("red", box(CUBE, CUBE, CUBE), M_RED), mesh("green", box(CUBE, CUBE, CUBE), M_GREEN),
              mesh("blue", box(CUBE, CUBE, CUBE), M_BLUE), mesh("yellow", box(CUBE, CUBE, CUBE), M_YELLOW)]
    assert meshes[FLOOR_MESH] == FLOOR_MESH and meshes[YELLOW_MESH] == YELLOW_MESH

    def node(**kw):
        n = G.append(g, "nodes", kw)
        g["scenes"][0]["nodes"].append(n)
        return n

    # the floor is a static collider: it takes part in the physics only until a collision trigger references it
    floor_collision = {"type": TRIGGER_COLLISION, "collider": FLOOR_MESH, "isStatic": True, "usePhysics": False}
    assert node(name="floor", mesh=meshes[0], translation=[0, -0.01, 0],
                extensions={"MPEG_node_interactivity": {"triggers": [floor_collision]}}) == FLOOR
    assert node(name="spacer", mesh=meshes[1], translation=[0, 0.075, -0.7]) == SPACER
    assert node(name="red", mesh=meshes[2], translation=RED_AWAY) == RED
    assert node(name="green", mesh=meshes[3], translation=GREEN_POS) == GREEN
    assert node(name="blue", mesh=meshes[4], translation=BLUE_POS) == BLUE
    camera = G.append(g, "cameras", {"type": "perspective",
                                     "perspective": {"yfov": 0.8, "znear": 0.05, "zfar": 50, "aspectRatio": 1.78}})
    eye = [0, 1.8, 3.6]
    assert node(name="camera", camera=camera, translation=eye, rotation=look_at_x(eye, (0, 0.2, 0))) == CAMERA

    g["scenes"][0]["extensions"] = {"MPEG_scene_interactivity": {
        "triggers": [proximity(RED, GREEN),        # 0: the red cube is near the green one
                     proximity(RED, BLUE)],        # 1: the red cube is near the blue one
        "actions": [set_material([GREEN], M_WHITE),                # 0
                    set_material([GREEN], M_GREY),                 # 1: interrupt action of behavior 1
                    set_material([BLUE], M_YELLOW, delay=3.0)],    # 2: 3 s after the red cube comes near the blue one
        "behaviors": [behavior([1], [2], EACH_ENTER),              # 0: blue turns yellow 3 s after the red cube comes near
                      behavior([0], [0], ACTIVE_ON, interrupt=1)],  # 1: green is white while the red cube is near
    }}
    g["buffers"] = [{"uri": f"{NAME}.bin", "byteLength": len(blob)}]
    return g, bytes(blob)


# -- JSON Patch, with the reference update of 5.2.4, and the consistency check -------------------------------------

MARK = "\u0001origin"


def _node_refs(doc, visit, new_nodes=()):
    """Calls visit(owner, key, index_in_list_or_None) on every node reference: scene roots, children, and the
    node references of MPEG_scene_interactivity and MPEG_node_interactivity (as rt-xr-gITFast renumbers them).
    The children and node-level extensions of the nodes in new_nodes are skipped (written by the patch)."""
    for s in doc["scenes"]:
        for i in range(len(s.get("nodes", []))):
            visit(s["nodes"], i)
        si = s.get("extensions", {}).get("MPEG_scene_interactivity", {})
        for t in si.get("triggers", []):
            for i in range(len(t.get("nodes", []))):
                visit(t["nodes"], i)
            for k in ("referenceNode", "cameraNode"):
                if k in t:
                    visit(t, k)
        for a in si.get("actions", []):
            for i in range(len(a.get("nodes", []))):
                visit(a["nodes"], i)
    for n, nd in enumerate(doc["nodes"]):
        if n in new_nodes:
            continue
        for i in range(len(nd.get("children", []))):
            visit(nd["children"], i)
        for t in nd.get("extensions", {}).get("MPEG_node_interactivity", {}).get("triggers", []):
            for i in range(len(t.get("nodes", []))):
                visit(t["nodes"], i)


def apply_patch(doc, patch):
    """RFC 6902 add, remove and replace, applied to the numbering of `doc`; then the references to the nodes that
    were already there follow their node (5.2.4: the client updates all references). A removed node's references
    become -1, which check_consistent() refuses. Commands on a node that does not exist are not used here."""
    out = copy.deepcopy(doc)
    for i, nd in enumerate(out["nodes"]):
        nd[MARK] = i
    for op in patch:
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
    base_count = len(doc["nodes"])
    mapping = [-1] * base_count
    new_nodes = set()
    for i, nd in enumerate(out["nodes"]):
        origin = nd.pop(MARK, -1)
        if origin >= 0:
            mapping[origin] = i
        else:
            new_nodes.add(i)

    def renumber(owner, key):
        v = owner[key]
        if 0 <= v < base_count:
            owner[key] = mapping[v]

    if mapping != list(range(base_count)) or len(out["nodes"]) != base_count:
        _node_refs(out, renumber, new_nodes)
    return out


def check_consistent(doc, label):
    n = len(doc["nodes"])

    def node_ok(owner, key):
        assert 0 <= owner[key] < n, f"{label}: node reference {owner[key]} of {n} nodes"

    _node_refs(doc, node_ok)
    seen_as_child = set()
    for i, nd in enumerate(doc["nodes"]):
        for c in nd.get("children", []):
            assert c != i and c not in seen_as_child, f"{label}: node {c}"
            seen_as_child.add(c)
        if "mesh" in nd:
            assert 0 <= nd["mesh"] < len(doc["meshes"]), f"{label}: node {i} references mesh {nd['mesh']}"
    si = doc["scenes"][0].get("extensions", {}).get("MPEG_scene_interactivity", {})
    triggers, actions = len(si.get("triggers", [])), len(si.get("actions", []))
    for a in si.get("actions", []):
        if "material" in a:
            assert 0 <= a["material"] < len(doc["materials"]), f"{label}: material {a['material']}"
    for b in si.get("behaviors", []):
        assert all(0 <= t < triggers for t in b["triggers"]), f"{label}: behavior triggers {b['triggers']}"
        assert all(0 <= a < actions for a in b["actions"]), f"{label}: behavior actions {b['actions']}"
        if "interruptAction" in b:
            assert 0 <= b["interruptAction"] < actions, f"{label}: interruptAction {b['interruptAction']}"


# -- the timeline: (t, sample, expected) ----------------------------------------------------------------------------

def timeline_entries(doc0):
    # after t=12 (the spacer, node 1, is deleted) the nodes are renumbered: red 1, green 2, blue 3, camera 4
    red, green, blue = RED - 1, GREEN - 1, BLUE - 1
    drop = {"name": "drop", "mesh": YELLOW_MESH, "translation": [0, 1.0, 0],
            "extensions": {"MPEG_node_interactivity": {"triggers": [{
                "type": TRIGGER_COLLISION, "collider": YELLOW_MESH, "isStatic": False, "usePhysics": True,
                "useGravity": True, "mass": 1.0}]}}}
    return [
        (0, ("gltf", doc0),
         "the original scene (sync sample: the document of the file). Behavior 0: the blue cube turns yellow 3 s after "
         "the red cube comes near it. Behavior 1: the green cube is white while the red cube is near it"),
        (2, ("patch", [{"op": "replace", "path": f"/nodes/{RED}/translation", "value": RED_NEAR_GREEN}]),
         "the red cube moves next to the green cube: behavior 1 is on-going, the green cube turns white"),
        (5, ("patch", [{"op": "remove", "path": f"{SI}/behaviors/1"}]),
         "the update removes behavior 1 while it is on-going: its interrupt action turns the green cube grey, then it "
         "stops (Figure 13); behavior 0, not on-going, is built again from the new document"),
        (7, ("patch", [{"op": "replace", "path": f"/nodes/{RED}/translation", "value": RED_NEAR_BLUE}]),
         "the red cube moves next to the blue cube: behavior 0 launches its action, delayed by 3 s"),
        (8, ("patch", [{"op": "add", "path": f"{SI}/actions/-", "value": set_material([RED], M_WHITE)},
                       {"op": "add", "path": f"{SI}/behaviors/-", "value": behavior([1], [3], ACTIVE_ON)}]),
         "an update adds behavior 1 (the red cube is white while it is near the blue one): it fires, the red cube turns "
         "white. Behavior 0 is on-going (its delay is pending) and still defined: it continues"),
        (10, None, "behavior 0's delayed action runs once: the blue cube turns yellow"),
        (11, ("patch", [{"op": "replace", "path": f"/nodes/{RED}/translation", "value": RED_AWAY}]),
         "the red cube moves away"),
        (12, ("patch", [{"op": "remove", "path": f"/scenes/0/nodes/{SPACER}"},
                        {"op": "remove", "path": f"/nodes/{SPACER}"}]),
         "the small grey cube, node 1, is deleted: the nodes after it are renumbered, and the client updates the "
         "references, those of the interactivity included (5.2.4)"),
        (14, ("patch", [{"op": "add", "path": f"{SI}/actions/-", "value": set_material([green], M_GREEN)},
                        {"op": "add", "path": f"{SI}/behaviors/-", "value": behavior([0], [4], ACTIVE_ON)},
                        {"op": "replace", "path": f"/nodes/{red}/translation", "value": RED_NEAR_GREEN}]),
         f"written in the new numbering (red {red}, green {green}): behavior 2 makes the green cube green again while "
         "the red cube is near it, and the red cube moves next to it"),
        (16, ("patch", [{"op": "add", "path": "/nodes/-", "value": drop},
                        {"op": "add", "path": "/scenes/0/nodes/-", "value": 5},
                        {"op": "add", "path": f"{SI}/triggers/-", "value": {"type": TRIGGER_COLLISION,
                                                                            "nodes": [FLOOR, 5]}},
                        {"op": "add", "path": f"{SI}/actions/-", "value": set_material([FLOOR], M_WHITE)},
                        {"op": "add", "path": f"{SI}/behaviors/-", "value": behavior([2], [5], EACH_ENTER)}]),
         "a yellow cube (new node 5, node-level collision with gravity) appears above the floor and falls; when it "
         "lands, the collision trigger between the floor and it fires behavior 3: the floor turns white. Behavior 2 is "
         "on-going and still defined: it continues"),
    ]


def describe(sample):
    if sample is None:
        return "(no sample)"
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
    for t, sample, _ in entries:
        if sample is None:
            continue
        kind, value = sample
        state = value if kind == "gltf" else apply_patch(state, value)
        check_consistent(state, f"t={t}")
    # the end state: the references written before the deletion were renumbered
    si = state["scenes"][0]["extensions"]["MPEG_scene_interactivity"]
    assert si["triggers"][0] == proximity(RED - 1, GREEN - 1), si["triggers"][0]
    assert si["actions"][2]["nodes"] == [BLUE - 1], si["actions"][2]
    assert len(si["behaviors"]) == 4
    return state


# -- build ------------------------------------------------------------------------------------------------------

def scene_document():
    """The glTF of the scene, with MPEG_media and MPEG_scene_dynamic (one 'mett' track, ID 1)."""
    g, blob = base_document()
    info = MediaInfo(uri=MEDIA, mime_type="application/mp4",
                     tracks=[TrackInfo(METADATA, "1", "#track_ID=1", "mett")])
    p = Packager(g)
    m = p.add_media([info], name=f"{NAME} scene updates", autoplay=True, loop=False)
    p.bind_scene_dynamic(m)
    return g, blob, info


def build(gpac_path):
    from gltf_mpeg_media.package.gpac_mux import mux
    from gltf_mpeg_media.probe import probe

    g, blob, expected_info = scene_document()
    check_consistent(g, "file")
    entries = timeline_entries(g)
    check_timeline(entries)
    samples = [{"t": t, sample[0]: sample[1]} for t, sample, _ in entries if sample is not None]
    doc = {"tracks": [{"type": "mett", "id": 1, "duration": DURATION, "samples": samples}]}
    (HERE / f"{NAME}.timeline.json").write_text(json.dumps(doc, indent=1) + "\n")
    mux(T.parse(doc), HERE / MEDIA, gpac_path=gpac_path)
    written = probe(str(HERE / MEDIA), uri=MEDIA)
    assert written.to_alternative() == expected_info.to_alternative(), (written, expected_info)
    (HERE / f"{NAME}.bin").write_bytes(blob)
    G.save(g, HERE / f"{NAME}.gltf")
    print(f"written {NAME}.gltf, {NAME}.bin, {MEDIA} ({len(samples)} samples), {NAME}.timeline.json")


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
