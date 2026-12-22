#!/usr/bin/env python3
"""Generate the MPEG_viewport_recommended reference scenes (ISO/IEC 23090-14:2025, 5.5.1).

A ring of eight coloured pillars around a white block. The scene object carries MPEG_viewport_recommended, which
drives the camera node of the scene with timed translation, rotation and camera parameters (Table 19):
  - translation (FLOAT VEC3): the camera orbits the ring once every 20 s, 5.5 m from the centre, 2.4 m high.
  - rotation (FLOAT VEC4, unit quaternion): the camera looks at the centre of the ring.
  - parameters (FLOAT VEC4): perspective (aspectRatio, yfov, zfar, znear) or orthographic (xmag, ymag, zfar, znear).
    The view zooms in from 5 s to 8 s, and zfar comes down to 5.9 m from 14 s to 16 s, which clips the pillars on
    the far side of the ring.

Scenes:
  - viewport_recommended.gltf: perspective camera; translation, rotation and parameters.
  - viewport_recommended_ortho.gltf: orthographic camera; translation, rotation and orthographic parameters.
  - viewport_recommended_pose.gltf: perspective camera; translation and rotation only, the camera keeps its glTF
    parameters.
  - viewport_recommended_type_mismatch.gltf: perspective camera, but the extension says "orthographic": the player
    should warn and use the type of the camera object (Table 19 ties the parameters to the camera object).

The timed values come from viewport_recommended.mp4: four timed metadata tracks (translation, rotation, perspective
parameters, orthographic parameters), 30 samples per second, looping every 20 s. ISO/IEC 23090-14 gives no carriage
for these accessors (5.5.1.3 NOTE); the tracks use 'tacc', the convention of the XR player's media pipeline
(rt-xr-maf-native): big-endian floats, a whole number of accessor elements per sample.

Requires the gltf-mpeg-media tool (tools/gltf-mpeg-media) and the GPAC Python bindings (see the tool's README).

Usage: make_viewport_recommended.py [--gpac <GPAC tree or prefix>] [--table]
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
RATE = 30                       # samples per second of every track
TRACKS = ("translation", "rotation", "perspective", "orthographic")

ORBIT_RADIUS, ORBIT_HEIGHT = 5.5, 2.4
TARGET = (0.0, 0.5, 0.0)
RING_RADIUS = 0.9
ASPECT = 1.78                   # informative: the screen decides the rendered aspect ratio
YFOV, YFOV_ZOOMED = 0.8, 0.35   # radians
YMAG, YMAG_ZOOMED = 1.6, 0.7    # metres, half height of the orthographic view
# zfar while clipped: beyond the block (5.3 m to 5.7 m from the camera) and the near and side pillars (4.6 m to 5.6 m),
# short of the far pillars (6.1 m to 6.4 m)
ZNEAR, ZFAR, ZFAR_CLIPPED = 0.05, 50.0, 5.9


# -- the timed values -------------------------------------------------------------------------------------------

def position_at(t):
    a = 2 * math.pi * t / DURATION
    return (ORBIT_RADIUS * math.sin(a), ORBIT_HEIGHT, ORBIT_RADIUS * math.cos(a))


def look_at(position, target):
    """Unit quaternion (x, y, z, w) turning -Z (the view direction of a glTF camera) towards target, keeping +Y up."""
    f = [target[k] - position[k] for k in range(3)]
    n = math.sqrt(sum(c * c for c in f))
    f = [c / n for c in f]
    # camera basis: right = f x up, up' = right x f; rotation matrix columns are (right, up', -f)
    up = (0.0, 1.0, 0.0)
    r = (f[1] * up[2] - f[2] * up[1], f[2] * up[0] - f[0] * up[2], f[0] * up[1] - f[1] * up[0])
    rn = math.sqrt(sum(c * c for c in r))
    r = [c / rn for c in r]
    u = (r[1] * f[2] - r[2] * f[1], r[2] * f[0] - r[0] * f[2], r[0] * f[1] - r[1] * f[0])
    b = (-f[0], -f[1], -f[2])
    m00, m01, m02 = r[0], u[0], b[0]
    m10, m11, m12 = r[1], u[1], b[1]
    m20, m21, m22 = r[2], u[2], b[2]
    trace = m00 + m11 + m22
    if trace > 0:
        s = 0.5 / math.sqrt(trace + 1.0)
        q = ((m21 - m12) * s, (m02 - m20) * s, (m10 - m01) * s, 0.25 / s)
    elif m00 > m11 and m00 > m22:
        s = 2.0 * math.sqrt(1.0 + m00 - m11 - m22)
        q = (0.25 * s, (m01 + m10) / s, (m02 + m20) / s, (m21 - m12) / s)
    elif m11 > m22:
        s = 2.0 * math.sqrt(1.0 + m11 - m00 - m22)
        q = ((m01 + m10) / s, 0.25 * s, (m12 + m21) / s, (m02 - m20) / s)
    else:
        s = 2.0 * math.sqrt(1.0 + m22 - m00 - m11)
        q = ((m02 + m20) / s, (m12 + m21) / s, 0.25 * s, (m10 - m01) / s)
    n = math.sqrt(sum(c * c for c in q))
    return tuple(c / n for c in q)


def zoom_at(t):
    """0 (wide) to 1 (zoomed in): in from 5 s to 6.5 s, out from 6.5 s to 8 s."""
    if 5.0 <= t < 8.0:
        return math.sin(math.pi * (t - 5.0) / 3.0)
    return 0.0


def zfar_at(t):
    return ZFAR_CLIPPED if 14.0 <= t < 16.0 else ZFAR


def perspective_at(t):
    z = zoom_at(t)
    return (ASPECT, YFOV + (YFOV_ZOOMED - YFOV) * z, zfar_at(t), ZNEAR)


def orthographic_at(t):
    z = zoom_at(t)
    ymag = YMAG + (YMAG_ZOOMED - YMAG) * z
    return (ymag * ASPECT, ymag, zfar_at(t), ZNEAR)


EXPECTED = [
    ("0-20", "translation, rotation", "the camera orbits the ring once, anticlockwise seen from above, always looking at "
                                      "the white block; at 0 s it is in front (+Z), at 5 s on the right (+X), at 10 s "
                                      "behind, at 15 s on the left"),
    ("5-8", "parameters", "the view zooms in on the block and back out (perspective yfov 0.8 to 0.35 rad; "
                          "orthographic ymag 1.6 m to 0.7 m)"),
    ("14-16", "parameters", "zfar is 5.9 m: the pillars on the far side of the ring disappear, the near ones and "
                            "the block stay"),
    ("0-20", "(pose scene)", "the camera orbits as above, with the yfov of its glTF camera object"),
    ("load", "(type mismatch scene)", "a warning that the extension type differs from the camera object type; the "
                                       "perspective parameters are applied"),
]


def timeline():
    times = [i / RATE for i in range(int(DURATION * RATE))]
    tracks = []
    for i, fn in enumerate((position_at, lambda t: look_at(position_at(t), TARGET), perspective_at, orthographic_at)):
        tracks.append({"type": "float", "id": i + 1, "duration": DURATION,
                       "samples": [{"t": t, "values": [round(v, 6) for v in fn(t)]} for t in times]})
    return {"tracks": tracks}


def table():
    rows = ["| t (s) | Timed value | Expected |", "|---|---|---|"]
    rows += [f"| {t} | {value} | {expected} |" for t, value, expected in EXPECTED]
    return "\n".join(rows)


# -- geometry and glTF ------------------------------------------------------------------------------------------

def box(sx, sy, sz):
    """A box with its base at y = 0; faces shaded by a fixed factor each (unlit), so that the volume reads."""
    hx, hy, hz = sx / 2, sy / 2, sz / 2
    faces = [((1, 0, 0), (0, 1, 0), (0, 0, 1)), ((-1, 0, 0), (0, 1, 0), (0, 0, -1)),
             ((0, 1, 0), (0, 0, 1), (1, 0, 0)), ((0, -1, 0), (0, 0, -1), (1, 0, 0)),
             ((0, 0, 1), (1, 0, 0), (0, 1, 0)), ((0, 0, -1), (-1, 0, 0), (0, 1, 0))]
    shade = (0.75, 0.75, 1.0, 0.45, 0.9, 0.6)
    pos, nrm, idx, col = [], [], [], []
    for (n, u, v), f in zip(faces, shade):
        base = len(pos)
        for su, sv in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
            p = [(hx, hy, hz)[k] * (n[k] + su * u[k] + sv * v[k]) for k in range(3)]
            p[1] += hy
            pos.append(tuple(p))
            nrm.append(n)
            col.append((f, f, f, 1.0))
        idx += [base, base + 1, base + 2, base, base + 2, base + 3]
    return pos, nrm, idx, col


class Builder:
    def __init__(self, name):
        self.blob = bytearray()
        self.g = {"asset": {"version": "2.0", "generator": "rt-xr-content make_viewport_recommended.py"},
                  "scene": 0, "scenes": [{"name": name, "nodes": []}],
                  "nodes": [], "meshes": [], "materials": [], "accessors": [], "bufferViews": [], "cameras": [],
                  "extensionsUsed": ["KHR_materials_unlit"]}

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

    def mesh(self, name, geometry, color):
        pos, nrm, idx, col = geometry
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

    def finish(self):
        self.g["buffers"] = [{"byteLength": len(self.blob),
                              "uri": "data:application/octet-stream;base64," + base64.b64encode(bytes(self.blob)).decode()}]
        return self.g


def ring(name, orthographic=False):
    b = Builder(name)
    b.node(name="floor", mesh=b.mesh("floor", box(2.6, 0.02, 2.6), [0.35, 0.35, 0.38, 1]), translation=[0, -0.02, 0])
    b.node(name="centre", mesh=b.mesh("centre", box(0.45, 0.9, 0.45), [0.95, 0.95, 0.95, 1]))
    for i in range(8):
        a = 2 * math.pi * i / 8
        r, g_, bl = colorsys.hsv_to_rgb(i / 8, 0.75, 0.95)
        height = 0.5 + 0.15 * (i % 4)
        b.node(name=f"pillar {i}", mesh=b.mesh(f"pillar {i}", box(0.22, height, 0.22), [r, g_, bl, 1]),
               translation=[RING_RADIUS * math.sin(a), 0, RING_RADIUS * math.cos(a)])
    if orthographic:
        camera = {"type": "orthographic",
                  "orthographic": {"xmag": YMAG * ASPECT, "ymag": YMAG, "zfar": ZFAR, "znear": ZNEAR}}
    else:
        camera = {"type": "perspective",
                  "perspective": {"aspectRatio": ASPECT, "yfov": YFOV, "zfar": ZFAR, "znear": ZNEAR}}
    cam = G.append(b.g, "cameras", camera)
    start = position_at(0.0)
    b.node(name="camera", camera=cam, translation=list(start), rotation=list(look_at(start, TARGET)))
    return b.finish()


# -- scenes -----------------------------------------------------------------------------------------------------

def build(gpac_path):
    # imported here so that --table works without GPAC
    from gltf_mpeg_media.package.gpac_mux import mux
    from gltf_mpeg_media.probe import probe

    doc = timeline()
    (HERE / "viewport_recommended.timeline.json").write_text(json.dumps(doc, indent=1) + "\n")
    tracks = T.parse(doc)
    media_file = HERE / "viewport_recommended.mp4"
    mux(tracks, media_file, gpac_path=gpac_path)
    info = probe(str(media_file), uri=media_file.name)
    track = {name: i for i, name in enumerate(TRACKS)}

    def scene(name, orthographic=False, type_=None, params=None, pose_only=False):
        g = ring(name, orthographic)
        p = Packager(g, count=4)
        m = p.add_media([info], name="viewport_recommended timed camera", autoplay=True, loop=True)
        p.bind_viewport_recommended(
            name="orbit", type_=type_, translation=(m, track["translation"]), rotation=(m, track["rotation"]),
            parameters=None if pose_only else (m, track[params]), update_rate=RATE)
        G.save(g, HERE / f"{name}.gltf")

    scene("viewport_recommended", params="perspective")
    scene("viewport_recommended_ortho", orthographic=True, type_="orthographic", params="orthographic")
    scene("viewport_recommended_pose", pose_only=True)
    scene("viewport_recommended_type_mismatch", type_="orthographic", params="perspective")
    print(f"written 4 scenes, {media_file.name} ({len(tracks)} tracks of {len(tracks[0].samples)} samples)")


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
