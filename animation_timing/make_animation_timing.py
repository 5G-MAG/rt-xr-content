#!/usr/bin/env python3
"""Generate the MPEG_animation_timing reference scenes (ISO/IEC 23090-14:2025, 5.5.2 and 7.6).

Each scene is a glTF file with animated cubes, and an MP4 file with a 'glat' timed metadata track whose samples
(glTFAnimationSample, 7.6.3.2) control the glTF animations. The media loops, so the timeline repeats.

- animation_timing_basic.gltf: smoke test, three cubes, 20 s.
- animation_timing.gltf: every state of Table 26, speeds, frame ranges, apply_to_all, order_id, channel weights and
  a reserved state, four cubes, 60 s.

The expected result of each sample is listed with the timeline below, and in README.md (--table prints it).

A glTF animation plays once, so the timelines start the clips with 'loop' to keep them moving and make later events
visible. The first and last poses of every clip differ, so stop_at_initial and stop_at_final can be told apart.

Requires the gltf-mpeg-media tool (tools/gltf-mpeg-media) and the GPAC Python bindings (see the tool's README).

Usage: make_animation_timing.py [--gpac <GPAC tree or prefix>] [--table]
"""

import argparse
import base64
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

FLOAT, UNSIGNED_SHORT = 5126, 5123
ARRAY_BUFFER, ELEMENT_ARRAY_BUFFER = 34962, 34963

KEY_TIMES = [0.0, 1.0, 2.0, 3.0, 4.0]   # every clip lasts 4 s, one keyframe per second (frames 0 to 4)
RED, GREEN, BLUE, YELLOW = [0.9, 0.15, 0.15, 1], [0.15, 0.8, 0.2, 1], [0.2, 0.35, 0.95, 1], [0.95, 0.8, 0.1, 1]
CUBE = 0.25


# -- geometry and glTF -------------------------------------------------------------------------------------------

def cube(size):
    h = size / 2
    faces = [((1, 0, 0), (0, 1, 0), (0, 0, 1)), ((-1, 0, 0), (0, 1, 0), (0, 0, -1)),
             ((0, 1, 0), (0, 0, 1), (1, 0, 0)), ((0, -1, 0), (0, 0, -1), (1, 0, 0)),
             ((0, 0, 1), (1, 0, 0), (0, 1, 0)), ((0, 0, -1), (-1, 0, 0), (0, 1, 0))]
    # unlit faces are shaded by a fixed factor each, so that the cube reads as a volume and its rotation shows
    shade = (0.75, 0.75, 1.0, 0.45, 0.9, 0.6)
    pos, nrm, idx, col = [], [], [], []
    for (n, u, v), f in zip(faces, shade):
        base = len(pos)
        for su, sv in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
            pos.append(tuple(h * (n[k] + su * u[k] + sv * v[k]) for k in range(3)))
            nrm.append(n)
            col.append((f, f, f, 1.0))
        # counter-clockwise seen from outside: u x v = n for every face above
        idx += [base, base + 1, base + 2, base, base + 2, base + 3]
    return pos, nrm, idx, col


def quat_y(angle):
    return (0.0, math.sin(angle / 2), 0.0, math.cos(angle / 2))


class Builder:
    def __init__(self, name):
        self.blob = bytearray()
        self.g = {"asset": {"version": "2.0", "generator": "rt-xr-content make_animation_timing.py"},
                  "scene": 0, "scenes": [{"name": name, "nodes": []}],
                  "nodes": [], "meshes": [], "materials": [], "accessors": [], "bufferViews": [],
                  "animations": [], "cameras": [], "extensionsUsed": ["KHR_materials_unlit"]}

    def view(self, data, target=None):
        while len(self.blob) % 4:
            self.blob.append(0)
        v = {"buffer": 0, "byteOffset": len(self.blob), "byteLength": len(data)}
        if target:
            v["target"] = target
        self.blob += data
        return G.append(self.g, "bufferViews", v)

    def floats(self, rows, type_, target=None, minmax=False):
        flat = [c for r in rows for c in (r if isinstance(r, (tuple, list)) else (r,))]
        a = {"bufferView": self.view(struct.pack(f"<{len(flat)}f", *flat), target), "componentType": FLOAT,
             "count": len(rows), "type": type_}
        if minmax:
            n = len(flat) // len(rows)
            a["min"] = [min(flat[i::n]) for i in range(n)]
            a["max"] = [max(flat[i::n]) for i in range(n)]
        return G.append(self.g, "accessors", a)

    def mesh(self, name, color, size=CUBE):
        pos, nrm, idx, col = cube(size)
        mat = G.append(self.g, "materials", {"name": name, "pbrMetallicRoughness": {"baseColorFactor": color},
                                             "extensions": {"KHR_materials_unlit": {}}})
        indices = G.append(self.g, "accessors", {
            "bufferView": self.view(struct.pack(f"<{len(idx)}H", *idx), ELEMENT_ARRAY_BUFFER),
            "componentType": UNSIGNED_SHORT, "count": len(idx), "type": "SCALAR"})
        return G.append(self.g, "meshes", {"name": name, "primitives": [{
            "attributes": {"POSITION": self.floats(pos, "VEC3", ARRAY_BUFFER, minmax=True),
                           "NORMAL": self.floats(nrm, "VEC3", ARRAY_BUFFER),
                           "COLOR_0": self.floats(col, "VEC4", ARRAY_BUFFER)},
            "indices": indices, "material": mat}]})

    def node(self, **kw):
        n = G.append(self.g, "nodes", kw)
        self.g["scenes"][0]["nodes"].append(n)
        return n

    def animation(self, name, node, channels):
        """channels: list of (path, values, accessor type); channel i of the animation uses sampler i."""
        times = self.floats(KEY_TIMES, "SCALAR", minmax=True)
        samplers, targets = [], []
        for i, (path, values, type_) in enumerate(channels):
            samplers.append({"input": times, "output": self.floats(values, type_), "interpolation": "LINEAR"})
            targets.append({"sampler": i, "target": {"node": node, "path": path}})
        return G.append(self.g, "animations", {"name": name, "samplers": samplers, "channels": targets})

    def camera(self, z):
        camera = G.append(self.g, "cameras", {"type": "perspective",
                                              "perspective": {"yfov": 0.8, "znear": 0.05, "zfar": 50,
                                                              "aspectRatio": 1.78}})
        self.node(name="camera", camera=camera, translation=[0, 1.2, z])

    def finish(self):
        self.g["buffers"] = [{"byteLength": len(self.blob),
                              "uri": "data:application/octet-stream;base64," + base64.b64encode(bytes(self.blob)).decode()}]
        return self.g


def spin_values():
    return [quat_y(t / 4 * 1.5 * math.pi) for t in KEY_TIMES]          # 0 to 270 degrees about Y


def rise_values(y0, dy=0.6):
    return [(0, y0 + dy * t / 4, 0) for t in KEY_TIMES]


def grow_values():
    return [(s, s, s) for s in (0.6 + 0.2 * t for t in KEY_TIMES)]       # 0.6 to 1.4


# -- timelines: (t, sample, expected) ----------------------------------------------------------------------------

def ev(index, state, **kw):
    return dict(index=index, state=state, **kw)


def loop(index, start=0, end=4, **kw):
    return ev(index, "loop", startFrame=start, endFrame=end, **kw)


def all_(state):
    return {"applyToAll": True, "events": [ev(0, state)]}


BASIC_DURATION = 20.0
BASIC = [
    (0, {"events": [loop(0), loop(1), loop(2)]}, "all three move continuously"),
    (5, {"events": [ev(0, "pause")]}, "red stops a quarter of the way through its turn"),
    (7, {"events": [ev(0, "play"), ev(1, "update", speed=2.0)]},
     "red resumes, plays to the end of its turn once and stays there; green loops twice as fast"),
    (10, {"events": [ev(1, "stop_at_final"), loop(2, speed=-1.0)]},
     "green stops at the top; blue loops backwards (shrinks)"),
    (13, {"events": [loop(0, 1, 3)]}, "red loops over the 1 s - 3 s part of its turn"),
    (16, all_("stop_at_initial"), "all three back to their first pose, stopped"),
    (18, all_("restart"), "all three play once from the beginning"),
]

# animation 0 spin (red), 1 climb (green), 2 grow (blue), 3 combo (yellow: translation, rotation and scale channels)
FULL_DURATION = 60.0
FULL = [
    # basics on the red cube
    (0, {"events": [loop(0), loop(1), loop(2), loop(3)]}, "all four loop over their whole clip"),
    (3, {"events": [ev(0, "pause")]}, "red stops where it is (3/4 of its turn)"),
    (5, {"events": [ev(0, "play")]}, "red resumes, plays to the end of its turn once and stays there"),
    (8, {"events": [loop(0, speed=2.0)]}, "red loops twice as fast"),
    (10, {"events": [loop(0, speed=-1.0)]}, "red loops backwards"),
    # stops, restart, frame range and update on the blue cube
    (12, {"events": [ev(2, "stop_at_final")]}, "blue stops at its largest size"),
    (14, {"events": [ev(2, "stop_at_initial")]}, "blue stops at its smallest size"),
    (16, {"events": [ev(2, "restart")]}, "blue grows once from the smallest size and stays at the largest"),
    (20, {"events": [loop(2, 1, 3)]}, "blue loops between 1 s and 3 s of its clip (sizes 0.8 to 1.2)"),
    (22, {"events": [ev(2, "update", speed=0.5)]}, "blue keeps looping at half speed"),
    # relative loop on the green cube, then the whole scene
    (24, {"events": [ev(1, "loop_relative")]},
     "green climbs: each pass starts where the previous one ended (0.6 m higher)"),
    (30, {"events": [ev(1, "stop_at_initial")]}, "green back to its first position, stopped"),
    (32, all_("pause"), "every cube stops where it is"),
    (34, all_("play"), "every running cube resumes, playing to the end of its clip once"),
    # channel weights, order_id and a reserved state on the yellow cube
    (36, {"events": [loop(3, channels=[{"weight": 255, "channel": c} for c in range(3)])]},
     "yellow loops with all three channels at full weight"),
    (40, {"events": [loop(3, channels=[{"weight": w, "channel": c} for c, w in enumerate((255, 128, 0))])]},
     "yellow loops with channel weights 255, 128 and 0 (the player applies their mean, 0.5, to the whole animation)"),
    (44, {"events": [ev(3, "pause", order=2), loop(3, speed=2.0, order=1), loop(0, order=0)]},
     "lower order_id first: red loops again; yellow loops at speed 2 then pauses, so it ends paused"),
    (46, {"events": [ev(0, 9)]}, "reserved state 9: ignored with a warning, red keeps looping"),
    # the whole scene
    (48, all_("stop_at_initial"), "every cube back to its first pose, stopped"),
    (52, all_("restart"), "every cube plays once from the beginning"),
    (56, all_("stop_at_final"), "every cube at its last pose, stopped"),
]


def timeline(entries, duration):
    return {"tracks": [{"type": "glat", "duration": duration,
                        "samples": [dict(t=t, **sample) for t, sample, _ in entries]}]}


def describe(sample):
    parts = []
    for e in sample["events"]:
        state = e["state"]
        name = state if isinstance(state, str) else f"state {state}"
        text = (f"{name}" if sample.get("applyToAll") else f"{name} #{e['index']}")
        if e.get("speed", 1.0) != 1.0:
            text += f" speed {e['speed']:g}"
        if state == "loop" and (e["startFrame"], e["endFrame"]) != (0, 4):
            text += f" frames {e['startFrame']}-{e['endFrame']}"
        if e.get("order"):
            text += f" order {e['order']}"
        if e.get("channels"):
            text += " weights " + "/".join(str(c["weight"]) for c in e["channels"])
        parts.append(text)
    prefix = "apply_to_all " if sample.get("applyToAll") else ""
    return prefix + "; ".join(parts)


def table(entries):
    rows = ["| t (s) | Sample | Expected |", "|---|---|---|"]
    rows += [f"| {t} | {describe(sample)} | {expected} |" for t, sample, expected in entries]
    return "\n".join(rows)


# -- scenes ------------------------------------------------------------------------------------------------------

def basic_scene():
    b = Builder("animation_timing_basic")
    red = b.node(name="spin", mesh=b.mesh("red", RED), translation=[-0.4, 1.2, 0])
    green = b.node(name="slide", mesh=b.mesh("green", GREEN), translation=[0, 1.2, 0])
    blue = b.node(name="pulse", mesh=b.mesh("blue", BLUE), translation=[0.4, 1.2, 0])
    b.animation("spin", red, [("rotation", spin_values(), "VEC4")])
    b.animation("slide", green, [("translation", rise_values(0.95), "VEC3")])
    b.animation("pulse", blue, [("scale", grow_values(), "VEC3")])
    b.camera(3.5)
    return b.finish()


def full_scene():
    # a 2 x 2 grid that fits a portrait phone screen from 3.5 m
    b = Builder("animation_timing")
    red = b.node(name="spin", mesh=b.mesh("red", RED), translation=[-0.35, 1.55, 0])
    green = b.node(name="climb", mesh=b.mesh("green", GREEN), translation=[-0.35, 0.55, 0])
    blue = b.node(name="grow", mesh=b.mesh("blue", BLUE), translation=[0.35, 1.55, 0])
    yellow = b.node(name="combo", mesh=b.mesh("yellow", YELLOW), translation=[0.35, 0.85, 0])
    b.animation("spin", red, [("rotation", spin_values(), "VEC4")])
    # green rises 0.6 m with a small sideways wiggle, so that loop_relative shows it climbing pass after pass
    b.animation("climb", green, [("translation",
                                  [(-0.35 + 0.08 * math.sin(t * math.pi / 2), 0.55 + 0.15 * t, 0) for t in KEY_TIMES],
                                  "VEC3")])
    b.animation("grow", blue, [("scale", grow_values(), "VEC3")])
    # channel 0 translation, 1 rotation, 2 scale: the channel weights of the timeline address them
    b.animation("combo", yellow, [
        ("translation", [(0.35, 0.85 + 0.1 * math.sin(t * math.pi / 2), 0) for t in KEY_TIMES], "VEC3"),
        ("rotation", spin_values(), "VEC4"),
        ("scale", grow_values(), "VEC3"),
    ])
    b.camera(3.5)
    return b.finish()


def build(name, scene, entries, duration, gpac_path):
    # imported here so that --table works without GPAC
    from gltf_mpeg_media.package.gpac_mux import mux
    from gltf_mpeg_media.probe import probe

    doc = timeline(entries, duration)
    timeline_file = HERE / f"{name}.timeline.json"
    timeline_file.write_text(json.dumps(doc, indent=1) + "\n")
    tracks = T.parse(doc)
    media_file = HERE / f"{name}.mp4"
    mux(tracks, media_file, gpac_path=gpac_path)

    info = probe(str(media_file), uri=media_file.name)
    p = Packager(scene, count=4)
    m = p.add_media([info], name=f"{name} animation timing", autoplay=True, loop=True)
    p.bind_animation_timing(m, count=tracks[0].max_sample_size, track=0)
    G.save(scene, HERE / f"{name}.gltf")
    print(f"written {name}.gltf, {media_file.name} ({len(tracks[0].samples)} samples), {timeline_file.name}")


SCENES = {
    "animation_timing_basic": (basic_scene, BASIC, BASIC_DURATION),
    "animation_timing": (full_scene, FULL, FULL_DURATION),
}


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--gpac", help="GPAC source tree built in place, or install prefix (default: $GPAC_PATH)")
    ap.add_argument("--table", action="store_true", help="print the expected result of each sample as Markdown")
    args = ap.parse_args()
    for name, (scene, entries, duration) in SCENES.items():
        if args.table:
            print(f"### {name}.gltf ({duration:g} s, looping)\n\n{table(entries)}\n")
        else:
            build(name, scene(), entries, duration, args.gpac)


if __name__ == "__main__":
    main()
