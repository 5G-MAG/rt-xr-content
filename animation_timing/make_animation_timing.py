#!/usr/bin/env python3
"""Generate the MPEG_animation_timing reference scenes (ISO/IEC 23090-14:2025, 5.5.2 and 7.6).

animation_timing_basic.gltf: smoke test. Three cubes with one glTF animation each:
  - animation 0 "spin":   the red cube turns 270 degrees about Y (4 s, keyframes every second)
  - animation 1 "slide":  the green cube rises from 0.95 m to 1.55 m (4 s)
  - animation 2 "pulse":  the blue cube grows from 0.6 to 1.4 times its size (4 s)
The first and last poses differ, so stop_at_initial and stop_at_final can be told apart.

A 'glat' timed metadata track (animation_timing_basic.mp4) drives them. The media loops every 20 s.
A glTF animation plays once, so the timeline starts the clips with 'loop' (frames 0 to 4, the whole clip) to keep
them moving and make each later event visible:

   t (s)  event                                         expected
   0      loop 0, 1, 2 over frames 0-4                   all three move continuously
   5      pause 0                                        red stops a quarter of the way through its turn
   7      play 0; update 1 speed 2                       red resumes, plays to the end of its turn once and stays
                                                         there; green loops twice as fast
   10     stop_at_final 1; loop 2 speed -1               green stops at the top; blue loops backwards (shrinks)
   13     loop 0 between frames 1 and 3                  red loops over the 1 s - 3 s part of its turn
   16     apply_to_all stop_at_initial                   all three back to their first pose, stopped
   18     apply_to_all restart                           all three play once from the beginning

The cubes are 0.4 m apart and the camera 3.5 m away, so that the row fits a portrait phone screen.

Requires the gltf-mpeg-media tool (tools/gltf-mpeg-media) and the GPAC Python bindings (see the tool's README).

Usage: make_animation_timing.py [--gpac <GPAC tree or prefix>]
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
from gltf_mpeg_media.package.gpac_mux import mux  # noqa: E402
from gltf_mpeg_media.probe import probe  # noqa: E402

FLOAT, UNSIGNED_SHORT = 5126, 5123
ARRAY_BUFFER, ELEMENT_ARRAY_BUFFER = 34962, 34963

DURATION = 20.0
KEY_TIMES = [0.0, 1.0, 2.0, 3.0, 4.0]


def cube(size):
    h = size / 2
    faces = [((1, 0, 0), (0, 1, 0), (0, 0, 1)), ((-1, 0, 0), (0, 1, 0), (0, 0, -1)),
             ((0, 1, 0), (0, 0, 1), (1, 0, 0)), ((0, -1, 0), (0, 0, -1), (1, 0, 0)),
             ((0, 0, 1), (1, 0, 0), (0, 1, 0)), ((0, 0, -1), (-1, 0, 0), (0, 1, 0))]
    pos, nrm, idx = [], [], []
    for n, u, v in faces:
        base = len(pos)
        for su, sv in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
            pos.append(tuple(h * (n[k] + su * u[k] + sv * v[k]) for k in range(3)))
            nrm.append(n)
        # counter-clockwise seen from outside: u x v = n for every face above
        idx += [base, base + 1, base + 2, base, base + 2, base + 3]
    return pos, nrm, idx


def quat_y(angle):
    return (0.0, math.sin(angle / 2), 0.0, math.cos(angle / 2))


class Builder:
    def __init__(self):
        self.blob = bytearray()
        self.g = {"asset": {"version": "2.0", "generator": "rt-xr-content make_animation_timing.py"},
                  "scene": 0, "scenes": [{"name": "animation_timing", "nodes": []}],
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

    def mesh(self, name, color, size=0.3):
        pos, nrm, idx = cube(size)
        mat = G.append(self.g, "materials", {"name": name, "pbrMetallicRoughness": {"baseColorFactor": color},
                                             "extensions": {"KHR_materials_unlit": {}}})
        indices = G.append(self.g, "accessors", {
            "bufferView": self.view(struct.pack(f"<{len(idx)}H", *idx), ELEMENT_ARRAY_BUFFER),
            "componentType": UNSIGNED_SHORT, "count": len(idx), "type": "SCALAR"})
        return G.append(self.g, "meshes", {"name": name, "primitives": [{
            "attributes": {"POSITION": self.floats(pos, "VEC3", ARRAY_BUFFER, minmax=True),
                           "NORMAL": self.floats(nrm, "VEC3", ARRAY_BUFFER)},
            "indices": indices, "material": mat}]})

    def node(self, **kw):
        n = G.append(self.g, "nodes", kw)
        self.g["scenes"][0]["nodes"].append(n)
        return n

    def animation(self, name, node, path, values, type_):
        times = self.floats(KEY_TIMES, "SCALAR", minmax=True)
        output = self.floats(values, type_)
        G.append(self.g, "animations", {"name": name,
                                        "samplers": [{"input": times, "output": output, "interpolation": "LINEAR"}],
                                        "channels": [{"sampler": 0, "target": {"node": node, "path": path}}]})

    def finish(self):
        self.g["buffers"] = [{"byteLength": len(self.blob),
                              "uri": "data:application/octet-stream;base64," + base64.b64encode(bytes(self.blob)).decode()}]
        return self.g


def basic_scene():
    b = Builder()
    red = b.node(name="spin", mesh=b.mesh("red", [0.9, 0.15, 0.15, 1], size=0.25), translation=[-0.4, 1.2, 0])
    green = b.node(name="slide", mesh=b.mesh("green", [0.15, 0.8, 0.2, 1], size=0.25), translation=[0, 1.2, 0])
    blue = b.node(name="pulse", mesh=b.mesh("blue", [0.2, 0.35, 0.95, 1], size=0.25), translation=[0.4, 1.2, 0])
    b.animation("spin", red, "rotation", [quat_y(t / 4 * 1.5 * math.pi) for t in KEY_TIMES], "VEC4")
    b.animation("slide", green, "translation", [(0, 0.95 + 0.15 * t, 0) for t in KEY_TIMES], "VEC3")
    b.animation("pulse", blue, "scale", [(s, s, s) for s in (0.6 + 0.2 * t for t in KEY_TIMES)], "VEC3")
    camera = G.append(b.g, "cameras", {"type": "perspective",
                                       "perspective": {"yfov": 0.8, "znear": 0.05, "zfar": 50, "aspectRatio": 1.78}})
    b.node(name="camera", camera=camera, translation=[0, 1.2, 3.5])
    return b.finish()


def basic_timeline():
    def ev(index, state, **kw):
        return dict(index=index, state=state, **kw)
    samples = [
        {"t": 0, "events": [ev(i, "loop", startFrame=0, endFrame=4) for i in range(3)]},
        {"t": 5, "events": [ev(0, "pause")]},
        {"t": 7, "events": [ev(0, "play"), ev(1, "update", speed=2.0)]},
        {"t": 10, "events": [ev(1, "stop_at_final"), ev(2, "loop", speed=-1.0, startFrame=0, endFrame=4)]},
        {"t": 13, "events": [ev(0, "loop", startFrame=1, endFrame=3)]},
        {"t": 16, "applyToAll": True, "events": [ev(0, "stop_at_initial")]},
        {"t": 18, "applyToAll": True, "events": [ev(0, "restart")]},
    ]
    return {"tracks": [{"type": "glat", "duration": DURATION, "samples": samples}]}


def build(name, scene, timeline_doc, gpac_path):
    timeline_file = HERE / f"{name}.timeline.json"
    timeline_file.write_text(json.dumps(timeline_doc, indent=1) + "\n")
    tracks = T.parse(timeline_doc)
    media_file = HERE / f"{name}.mp4"
    mux(tracks, media_file, gpac_path=gpac_path)

    info = probe(str(media_file), uri=media_file.name)
    p = Packager(scene, count=4)
    m = p.add_media([info], name=f"{name} animation timing", autoplay=True, loop=True)
    p.bind_animation_timing(m, count=tracks[0].max_sample_size, track=0)
    G.save(scene, HERE / f"{name}.gltf")
    print(f"written {name}.gltf, {media_file.name} ({len(tracks[0].samples)} samples), {timeline_file.name}")


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--gpac", help="GPAC source tree built in place, or install prefix (default: $GPAC_PATH)")
    args = ap.parse_args()
    build("animation_timing_basic", basic_scene(), basic_timeline(), args.gpac)


if __name__ == "__main__":
    main()
