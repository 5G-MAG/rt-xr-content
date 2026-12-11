#!/usr/bin/env python3
"""Generate the MPEG_lights_punctual reference scenes (ISO/IEC 23090-14:2025, 8.4.2.2).

A floor, a back wall, two spheres and a box (lit PBR materials) under four KHR_lights_punctual lights:
  - light 0 "lamp":  point light, left. MPEG_lights_punctual timed color: the hue turns once every 10 s.
  - light 1 "spot":  spot light, right, pointing at the right sphere. Timed intensity and range.
  - light 2 "rim":   point light behind, blue. MPEG_lights_punctual entry without accessor: its KHR values stay
                     constant (Table 58: "in the absence of the accessor, the value in the referenced light is
                     considered as the constant value").
  - light 3 "fill":  dim directional light, no MPEG_lights_punctual entry (control).

Scenes:
  - lights_punctual.gltf: MPEG_lights_punctual in the shape of the JSON schema (A.16), a "lights" array. The timed
    values come from lights_punctual.mp4, three timed metadata tracks (color, intensity, range) of the 'tacc' sample
    entry, 10 samples per second, looping every 20 s.
  - lights_punctual_flat.gltf: the lamp only, in the flat shape of Table 58 (one light, members directly in the
    extension), fed by the same color track.
  - lights_punctual_static.gltf: the same lights as lights_punctual.gltf, with no media: every light keeps its KHR
    values.

ISO/IEC 23090-14 gives no carriage for these accessors; 'tacc' is the convention of the XR player's media pipeline
(rt-xr-maf-native): big-endian floats, a whole number of accessor elements per sample.

Requires the gltf-mpeg-media tool (tools/gltf-mpeg-media) and the GPAC Python bindings (see the tool's README).

Usage: make_lights_punctual.py [--gpac <GPAC tree or prefix>] [--table]
"""

import argparse
import base64
import colorsys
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

DURATION = 20.0
RATE = 10                    # samples per second of every track
TRACKS = ("color", "intensity", "range")

# KHR_lights_punctual lights: (name, type, position, aim target or None, color, intensity, range, spot cone)
LAMP, SPOT, RIM, FILL = 0, 1, 2, 3
LIGHTS = [
    ("lamp", "point", (-0.7, 0.75, 0.35), None, (1.0, 1.0, 1.0), 3.0, 1.3, None),
    ("spot", "spot", (0.9, 2.3, 0.9), (0.45, 0.35, 0.0), (1.0, 0.95, 0.85), 8.0, 6.0, (0.2, 0.35)),
    ("rim", "point", (0.0, 1.8, -1.2), None, (0.35, 0.5, 1.0), 3.0, 4.0, None),
    ("fill", "directional", (0.0, 3.0, 2.0), (0.0, 0.0, 0.0), (1.0, 1.0, 1.0), 1.5, None, None),
]


# -- the timed values -------------------------------------------------------------------------------------------

def color_at(t):
    """Linear RGB, full saturation: the hue turns once every 10 s."""
    return colorsys.hsv_to_rgb((t / 10.0) % 1.0, 1.0, 1.0)


def intensity_at(t):
    """Candela. Pulses between 2 and 10 every 4 s; off from 12 s to 14 s."""
    if 12.0 <= t < 14.0:
        return 0.0
    return 6.0 - 4.0 * math.cos(2 * math.pi * t / 4.0)


def range_at(t):
    """Metres. Sweeps from 2 m to 7 m and back over the 20 s (the spot is about 2.5 m from the right sphere)."""
    return 2.0 + 5.0 * (1 - abs(1 - 2 * t / DURATION))


EXPECTED = [
    ("0-20", "lamp", "color", "the left sphere and the floor around it turn red, yellow, green, cyan, blue, magenta "
                              "(one turn every 10 s, so twice per loop)"),
    ("0-12, 14-20", "spot", "intensity", "the spot on the right pulses from dim to bright every 4 s"),
    ("12-14", "spot", "intensity", "the spot is off"),
    ("0-20", "spot", "range", "the spot fades out at its range: weak at 0 s (range 2 m, short of the sphere), "
                              "strongest at 10 s (7 m), then weaker again"),
    ("0-20", "rim", "none", "constant blue rim light from behind (MPEG entry without accessor)"),
    ("0-20", "fill", "none", "constant dim white light from the front (no MPEG entry)"),
]


def timeline():
    times = [i / RATE for i in range(int(DURATION * RATE))]
    return {"tracks": [
        {"type": "float", "id": 1, "duration": DURATION, "samples": [{"t": t, "values": list(color_at(t))} for t in times]},
        {"type": "float", "id": 2, "duration": DURATION, "samples": [{"t": t, "values": [intensity_at(t)]} for t in times]},
        {"type": "float", "id": 3, "duration": DURATION, "samples": [{"t": t, "values": [range_at(t)]} for t in times]},
    ]}


def table():
    rows = ["| t (s) | Light | Timed value | Expected |", "|---|---|---|---|"]
    rows += [f"| {t} | {light} | {value} | {expected} |" for t, light, value, expected in EXPECTED]
    return "\n".join(rows)


# -- geometry and glTF ------------------------------------------------------------------------------------------

def sphere(radius, rings=24, segments=48):
    pos, nrm, idx = [], [], []
    for r in range(rings + 1):
        phi = math.pi * r / rings
        for s in range(segments + 1):
            theta = 2 * math.pi * s / segments
            n = (math.sin(phi) * math.cos(theta), math.cos(phi), math.sin(phi) * math.sin(theta))
            nrm.append(n)
            pos.append(tuple(radius * c for c in n))
    for r in range(rings):
        for s in range(segments):
            a = r * (segments + 1) + s
            b = a + segments + 1
            idx += [a, a + 1, b, a + 1, b + 1, b]
    return pos, nrm, idx


def box(sx, sy, sz):
    hx, hy, hz = sx / 2, sy / 2, sz / 2
    faces = [((1, 0, 0), (0, 1, 0), (0, 0, 1)), ((-1, 0, 0), (0, 1, 0), (0, 0, -1)),
             ((0, 1, 0), (0, 0, 1), (1, 0, 0)), ((0, -1, 0), (0, 0, -1), (1, 0, 0)),
             ((0, 0, 1), (1, 0, 0), (0, 1, 0)), ((0, 0, -1), (-1, 0, 0), (0, 1, 0))]
    pos, nrm, idx = [], [], []
    for n, u, v in faces:
        base = len(pos)
        for su, sv in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
            pos.append(tuple((hx, hy, hz)[k] * (n[k] + su * u[k] + sv * v[k]) for k in range(3)))
            nrm.append(n)
        idx += [base, base + 1, base + 2, base, base + 2, base + 3]
    return pos, nrm, idx


def aim(position, target):
    """Rotation turning -Z (the direction of a KHR spot or directional light) towards target."""
    d = [target[k] - position[k] for k in range(3)]
    length = math.sqrt(sum(c * c for c in d))
    d = [c / length for c in d]
    f = (0.0, 0.0, -1.0)
    axis = (f[1] * d[2] - f[2] * d[1], f[2] * d[0] - f[0] * d[2], f[0] * d[1] - f[1] * d[0])
    dot = sum(f[k] * d[k] for k in range(3))
    w = 1.0 + dot
    q = [axis[0], axis[1], axis[2], w]
    n = math.sqrt(sum(c * c for c in q))
    return [c / n for c in q]


class Builder:
    def __init__(self, name):
        self.blob = bytearray()
        self.g = {"asset": {"version": "2.0", "generator": "rt-xr-content make_lights_punctual.py"},
                  "scene": 0, "scenes": [{"name": name, "nodes": []}],
                  "nodes": [], "meshes": [], "materials": [], "accessors": [], "bufferViews": [], "cameras": [],
                  "extensionsUsed": ["KHR_lights_punctual"], "extensions": {"KHR_lights_punctual": {"lights": []}}}

    def view(self, data, target=None):
        while len(self.blob) % 4:
            self.blob.append(0)
        v = {"buffer": 0, "byteOffset": len(self.blob), "byteLength": len(data)}
        if target:
            v["target"] = target
        self.blob += data
        return G.append(self.g, "bufferViews", v)

    def floats(self, rows, type_, target=None, minmax=False):
        flat = [c for r in rows for c in r]
        a = {"bufferView": self.view(struct.pack(f"<{len(flat)}f", *flat), target), "componentType": FLOAT,
             "count": len(rows), "type": type_}
        if minmax:
            n = len(flat) // len(rows)
            a["min"] = [min(flat[i::n]) for i in range(n)]
            a["max"] = [max(flat[i::n]) for i in range(n)]
        return G.append(self.g, "accessors", a)

    def mesh(self, name, geometry, color, roughness=0.6):
        pos, nrm, idx = geometry
        mat = G.append(self.g, "materials", {"name": name, "pbrMetallicRoughness": {
            "baseColorFactor": color, "metallicFactor": 0.0, "roughnessFactor": roughness}})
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

    def light(self, name, type_, position, target, color, intensity, range_, cone):
        light = {"name": name, "type": type_, "color": list(color), "intensity": intensity}
        if range_ is not None:
            light["range"] = range_
        if cone is not None:
            light["spot"] = {"innerConeAngle": cone[0], "outerConeAngle": cone[1]}
        index = G.append(self.g["extensions"]["KHR_lights_punctual"], "lights", light)
        node = {"name": name, "translation": list(position), "extensions": {"KHR_lights_punctual": {"light": index}}}
        if target is not None:
            node["rotation"] = aim(position, target)
        self.node(**node)
        return index

    def finish(self):
        self.g["buffers"] = [{"byteLength": len(self.blob),
                              "uri": "data:application/octet-stream;base64," + base64.b64encode(bytes(self.blob)).decode()}]
        return self.g


def room(name):
    b = Builder(name)
    grey = [0.75, 0.75, 0.75, 1]
    b.node(name="floor", mesh=b.mesh("floor", box(3.0, 0.02, 3.0), grey, 0.9), translation=[0, -0.01, 0])
    b.node(name="wall", mesh=b.mesh("wall", box(3.0, 3.0, 0.02), grey, 0.9), translation=[0, 1.5, -1.5])
    white = [0.95, 0.95, 0.95, 1]
    b.node(name="left sphere", mesh=b.mesh("left sphere", sphere(0.3), white, 0.35), translation=[-0.45, 0.3, 0])
    b.node(name="right sphere", mesh=b.mesh("right sphere", sphere(0.3), white, 0.35), translation=[0.45, 0.3, 0])
    b.node(name="box", mesh=b.mesh("box", box(0.4, 0.5, 0.4), [0.9, 0.85, 0.7, 1], 0.7), translation=[0, 0.25, -0.75])
    for light in LIGHTS:
        b.light(*light)
    camera = G.append(b.g, "cameras", {"type": "perspective",
                                       "perspective": {"yfov": 0.8, "znear": 0.05, "zfar": 50, "aspectRatio": 1.78}})
    b.node(name="camera", camera=camera, translation=[0, 1.0, 3.6], rotation=aim((0, 1.0, 3.6), (0, 0.55, 0)))
    return b.finish()


# -- scenes -----------------------------------------------------------------------------------------------------

def build(gpac_path):
    # imported here so that --table works without GPAC
    from gltf_mpeg_media.package.gpac_mux import mux
    from gltf_mpeg_media.probe import probe

    doc = timeline()
    (HERE / "lights_punctual.timeline.json").write_text(json.dumps(doc, indent=1) + "\n")
    tracks = T.parse(doc)
    media_file = HERE / "lights_punctual.mp4"
    mux(tracks, media_file, gpac_path=gpac_path)
    info = probe(str(media_file), uri=media_file.name)

    # schema shape (A.16): a lights array
    g = room("lights_punctual")
    p = Packager(g, count=4)
    m = p.add_media([info], name="lights_punctual timed light values", autoplay=True, loop=True)
    p.bind_light_punctual(LAMP, nature="VIRTUAL", color=(m, TRACKS.index("color")), update_rate=RATE)
    p.bind_light_punctual(SPOT, nature="UNSPECIFIED", intensity=(m, TRACKS.index("intensity")),
                          range_=(m, TRACKS.index("range")), update_rate=RATE)
    p.bind_light_punctual(RIM, nature="PHYSICAL_VIRTUAL")
    G.save(g, HERE / "lights_punctual.gltf")

    # flat shape (Table 58): one light, its members directly in the extension
    g = room("lights_punctual_flat")
    p = Packager(g, count=4)
    m = p.add_media([info], name="lights_punctual timed light values", autoplay=True, loop=True)
    entry = p.bind_light_punctual(LAMP, nature="VIRTUAL", color=(m, TRACKS.index("color")), update_rate=RATE)
    g["extensions"]["MPEG_lights_punctual"] = entry
    G.save(g, HERE / "lights_punctual_flat.gltf")

    # no media: the KHR values stay constant
    g = room("lights_punctual_static")
    p = Packager(g)
    p.bind_light_punctual(LAMP, nature="VIRTUAL")
    p.bind_light_punctual(SPOT, nature="UNSPECIFIED")
    p.bind_light_punctual(RIM, nature="PHYSICAL_VIRTUAL")
    G.save(g, HERE / "lights_punctual_static.gltf")
    print(f"written lights_punctual.gltf, lights_punctual_flat.gltf, lights_punctual_static.gltf, "
          f"{media_file.name} ({len(tracks)} tracks of {len(tracks[0].samples)} samples)")


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--gpac", help="GPAC source tree built in place, or install prefix (default: $GPAC_PATH)")
    ap.add_argument("--table", action="store_true", help="print the expected result as Markdown")
    args = ap.parse_args()
    if args.table:
        print(table())
    else:
        build(args.gpac)


if __name__ == "__main__":
    main()
