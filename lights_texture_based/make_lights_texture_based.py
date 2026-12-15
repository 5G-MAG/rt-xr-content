#!/usr/bin/env python3
"""Generate the MPEG_lights_texture_based reference scenes (ISO/IEC 23090-14:2025, 8.4.2.1).

Three spheres in a column under an image-based light, and nothing else that lights them:
  - "mirror" (top): metallic, roughness 0.05: reflects the specular image sharply;
  - "satin" (middle): metallic, roughness 0.45: blurred reflection;
  - "matte" (bottom): white dielectric, roughness 1: mostly diffuse.

The specular image is an equirectangular sky (1024 x 512) made by ffmpeg:
  - upper half: a sky whose colours go from day (blue) at 0 s to dusk (purple to orange) at 10 s and back at 20 s;
  - lower half: a dark checkered ground;
  - four coloured markers on the horizon, one per axis: red towards -Z, green towards +X, blue towards +Z and
    yellow towards -X, and a white sun between -Z and +X.
  The direction of a pixel is: u = 0.5 + atan2(z, x) / (2 pi), v = acos(y) / pi (v = 0 at the top of the image),
  in glTF coordinates (+Y up).

Scenes:
  - lights_texture_based.gltf: the specular image is a video texture (lights_texture_based_sky.mp4, 10 frames per
    second, looping every 20 s). lights_texture_based.mp4 carries the timed values, 5 samples per second, looping
    every 20 s, in three 'tacc' tracks:
      1. intensity (FLOAT SCALAR): 1.0, 2.0 from 6 s to 8 s, 0.25 from 12 s to 14 s;
      2. rotation (FLOAT VEC4, unit quaternion x, y, z, w): one turn about +Y every 20 s;
      3. irradiance (FLOAT VEC3, 9 elements = 27 floats): computed from the video frame at the same time.
  - lights_texture_based_still.gltf: the specular image is a still image (the frame at 0 s,
    lights_texture_based_still.png). Only the irradiance accessor, which Table 56 makes mandatory, is given:
    lights_texture_based_still.mp4, one 'tacc' track with the coefficients of that frame, 1 sample per second.

Irradiance coefficients: 9 RGB coefficients, in the order of Table 56 ([r0, g0, b0, r1, g1, b1, ...]), for the real
spherical harmonics up to l = 2 in the order (l, m) = (0, 0), (1, -1), (1, 0), (1, 1), (2, -2), (2, -1), (2, 0),
(2, 1), (2, 2), with the basis
    Y00 = 0.282095, Y1-1 = 0.488603 y, Y10 = 0.488603 z, Y11 = 0.488603 x,
    Y2-2 = 1.092548 xy, Y2-1 = 1.092548 yz, Y20 = 0.315392 (3 z^2 - 1), Y21 = 1.092548 xz, Y22 = 0.546274 (x^2 - y^2)
evaluated in glTF coordinates. Each coefficient is the projection of the linear radiance of the specular image
(sRGB decoded, before rotation and intensity) convolved with the clamped cosine: E_lm = A_l L_lm, A_0 = pi,
A_1 = 2 pi / 3, A_2 = pi / 4. The irradiance in direction n is sum(E_lm Y_lm(n)); a Lambertian surface of albedo a
reflects a E(n) / pi.

ISO/IEC 23090-14 gives no carriage for these accessors; 'tacc' is the convention of the XR player's media pipeline
(rt-xr-maf-native): big-endian floats, a whole number of accessor elements per sample.

Requires ffmpeg (libx264), the gltf-mpeg-media tool (tools/gltf-mpeg-media) and the GPAC Python bindings (see the
tool's README).

Usage: make_lights_texture_based.py [--gpac <GPAC tree or prefix>] [--table]
"""

import argparse
import base64
import json
import math
import struct
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.dont_write_bytecode = True  # no __pycache__ next to the content
sys.path.insert(0, str(HERE.parent / "tools" / "gltf-mpeg-media" / "src"))

from gltf_mpeg_media import gltf as G  # noqa: E402
from gltf_mpeg_media import timeline as T  # noqa: E402
from gltf_mpeg_media.chain import Packager  # noqa: E402

FLOAT, UNSIGNED_SHORT = 5126, 5123
ARRAY_BUFFER, ELEMENT_ARRAY_BUFFER = 34962, 34963

DURATION = 20.0
VIDEO_FPS = 10
RATE = 5                     # samples per second of the timed values
WIDTH, HEIGHT = 1024, 512
SH_W, SH_H = 64, 32          # resolution the irradiance is computed at

SKY = "lights_texture_based_sky.mp4"
VALUES = "lights_texture_based.mp4"
STILL_IMAGE = "lights_texture_based_still.png"
STILL_VALUES = "lights_texture_based_still.mp4"


# -- the timed values -------------------------------------------------------------------------------------------

def intensity_at(t):
    if 6.0 <= t < 8.0:
        return 2.0
    if 12.0 <= t < 14.0:
        return 0.25
    return 1.0


def rotation_at(t):
    """One turn about +Y every 20 s."""
    a = 2 * math.pi * t / DURATION
    return [0.0, math.sin(a / 2), 0.0, math.cos(a / 2)]


EXPECTED = [
    ("0", "sky", "day: blue sky, the red marker straight ahead of the camera, the white sun above it to the right"),
    ("0-20", "sky", "the sky turns to dusk (purple at the top, orange at the horizon) at 10 s and back to day at 20 s"),
    ("0-20", "rotation", "the sky, its markers and the reflections turn once about the vertical axis"),
    ("6-8", "intensity", "the reflections and the background are twice as bright"),
    ("12-14", "intensity", "the reflections and the background are dark (a quarter of the intensity)"),
    ("0-20", "spheres", "the mirror sphere shows the sky and the ground sharply, the satin sphere blurred, "
                        "the matte sphere takes the average colour of the sky"),
]


def table():
    rows = ["| t (s) | Value | Expected |", "|---|---|---|"]
    rows += [f"| {t} | {value} | {expected} |" for t, value, expected in EXPECTED]
    return "\n".join(rows)


# -- the specular image -----------------------------------------------------------------------------------------

def mix(a, b, w):
    return f"(({a})*(1-({w}))+({b})*({w}))"


def sky_expression(channel):
    """ffmpeg geq expression of one channel (0 red, 1 green, 2 blue) of the panorama at time T."""
    u, v = "(X/W)", "(Y/H)"
    w = f"(0.5-0.5*cos(2*PI*T/{DURATION}))"                    # 0 day, 1 dusk
    day_zenith, day_horizon = (30, 80, 200), (170, 205, 245)
    dusk_zenith, dusk_horizon = (60, 25, 110), (250, 140, 50)
    zenith = mix(day_zenith[channel], dusk_zenith[channel], w)
    horizon = mix(day_horizon[channel], dusk_horizon[channel], w)
    sky = mix(zenith, horizon, f"({v}/0.5)")
    ground_base = (60, 55, 50)[channel]
    ground = f"({ground_base}+25*mod(floor({u}*32)+floor({v}*16),2))"
    color = f"if(lt({v},0.5),{sky},{ground})"
    # horizon markers: (u, colour)
    markers = [(0.25, (230, 30, 30)), (0.5, (30, 200, 60)), (0.75, (40, 60, 230)), (0.0, (240, 220, 40))]
    for uc, c in markers:
        du = f"abs({u}-{uc})" if uc else f"min({u},1-{u})"
        color = f"if(lt({du},0.02)*between({v},0.36,0.5),{c[channel]},{color})"
    # the sun between -Z and +X, above the horizon
    sun = f"lt(hypot(({u}-0.375)*2,{v}-0.3),0.035)"
    color = f"if({sun},255,{color})"
    return color


def make_sky(path):
    geq = ":".join(f"{c}='{sky_expression(i)}'" for i, c in enumerate("rgb"))
    cmd = ["ffmpeg", "-v", "error", "-y", "-f", "lavfi",
           "-i", f"color=black:s={WIDTH}x{HEIGHT}:r={VIDEO_FPS}:d={DURATION},format=rgb24,geq={geq}",
           "-c:v", "libx264", "-profile:v", "main", "-pix_fmt", "yuv420p", "-crf", "20", "-g", str(VIDEO_FPS),
           "-threads", "1", "-fflags", "+bitexact", "-flags:v", "+bitexact", "-map_metadata", "-1",
           "-movflags", "+faststart", str(path)]
    subprocess.run(cmd, check=True)


def make_still(video, path):
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(video), "-frames:v", "1", "-fflags", "+bitexact",
                    "-flags:v", "+bitexact", str(path)], check=True)


def decoded_frames(video, rate):
    """The frames of `video` at `rate` frames per second, as SH_W x SH_H rgb24 rows."""
    out = subprocess.run(["ffmpeg", "-v", "error", "-i", str(video), "-vf",
                          f"fps={rate},scale={SH_W}:{SH_H}:flags=area", "-f", "rawvideo", "-pix_fmt", "rgb24",
                          "-"], check=True, capture_output=True).stdout
    size = SH_W * SH_H * 3
    return [out[i:i + size] for i in range(0, len(out) - size + 1, size)]


def srgb_to_linear(c):
    c /= 255.0
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


SRGB = [srgb_to_linear(float(i)) for i in range(256)]
A = (math.pi, 2 * math.pi / 3, 2 * math.pi / 3, 2 * math.pi / 3,
     math.pi / 4, math.pi / 4, math.pi / 4, math.pi / 4, math.pi / 4)


def basis(x, y, z):
    return (0.282095, 0.488603 * y, 0.488603 * z, 0.488603 * x,
            1.092548 * x * y, 1.092548 * y * z, 0.315392 * (3 * z * z - 1), 1.092548 * x * z,
            0.546274 * (x * x - y * y))


# per pixel of the SH_W x SH_H image: the basis values times the solid angle
PIXEL_WEIGHTS = []
for _j in range(SH_H):
    _theta = math.pi * (_j + 0.5) / SH_H
    _d_omega = (2 * math.pi / SH_W) * (math.pi / SH_H) * math.sin(_theta)
    for _i in range(SH_W):
        _phi = 2 * math.pi * ((_i + 0.5) / SH_W - 0.5)
        _x, _y, _z = math.sin(_theta) * math.cos(_phi), math.cos(_theta), math.sin(_theta) * math.sin(_phi)
        PIXEL_WEIGHTS.append([b * _d_omega for b in basis(_x, _y, _z)])


def irradiance(frame):
    """27 floats: E_lm per RGB channel, [r0, g0, b0, r1, ...]."""
    coeffs = [[0.0, 0.0, 0.0] for _ in range(9)]
    for p, weights in enumerate(PIXEL_WEIGHTS):
        rgb = (SRGB[frame[3 * p]], SRGB[frame[3 * p + 1]], SRGB[frame[3 * p + 2]])
        for k, wk in enumerate(weights):
            c = coeffs[k]
            c[0] += rgb[0] * wk
            c[1] += rgb[1] * wk
            c[2] += rgb[2] * wk
    return [round(A[k] * c, 6) for k in range(9) for c in coeffs[k]]


def timelines(frames):
    times = [i / RATE for i in range(int(DURATION * RATE))]
    if len(frames) < len(times):
        raise RuntimeError(f"{len(frames)} decoded frames for {len(times)} samples")
    animated = {"tracks": [
        {"type": "float", "id": 1, "duration": DURATION, "samples": [{"t": t, "values": [intensity_at(t)]} for t in times]},
        {"type": "float", "id": 2, "duration": DURATION, "samples": [{"t": t, "values": rotation_at(t)} for t in times]},
        {"type": "float", "id": 3, "duration": DURATION,
         "samples": [{"t": t, "values": irradiance(frames[i])} for i, t in enumerate(times)]},
    ]}
    first = irradiance(frames[0])
    still = {"tracks": [
        {"type": "float", "id": 1, "duration": DURATION,
         "samples": [{"t": float(t), "values": first} for t in range(int(DURATION))]},
    ]}
    return animated, still


# -- geometry and glTF ------------------------------------------------------------------------------------------

def sphere(radius, rings=32, segments=64):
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


class Builder:
    def __init__(self, name):
        self.blob = bytearray()
        self.g = {"asset": {"version": "2.0", "generator": "rt-xr-content make_lights_texture_based.py"},
                  "scene": 0, "scenes": [{"name": name, "nodes": []}],
                  "nodes": [], "meshes": [], "materials": [], "accessors": [], "bufferViews": [], "cameras": []}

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

    def geometry(self, geometry):
        pos, nrm, idx = geometry
        indices = G.append(self.g, "accessors", {
            "bufferView": self.view(struct.pack(f"<{len(idx)}H", *idx), ELEMENT_ARRAY_BUFFER),
            "componentType": UNSIGNED_SHORT, "count": len(idx), "type": "SCALAR"})
        return {"POSITION": self.floats(pos, "VEC3", ARRAY_BUFFER, minmax=True),
                "NORMAL": self.floats(nrm, "VEC3", ARRAY_BUFFER)}, indices

    def mesh(self, name, attributes, indices, color, metallic, roughness):
        mat = G.append(self.g, "materials", {"name": name, "pbrMetallicRoughness": {
            "baseColorFactor": color, "metallicFactor": metallic, "roughnessFactor": roughness}})
        return G.append(self.g, "meshes", {"name": name, "primitives": [{
            "attributes": dict(attributes), "indices": indices, "material": mat}]})

    def node(self, **kw):
        n = G.append(self.g, "nodes", kw)
        self.g["scenes"][0]["nodes"].append(n)
        return n

    def finish(self):
        self.g["buffers"] = [{"byteLength": len(self.blob),
                              "uri": "data:application/octet-stream;base64," + base64.b64encode(bytes(self.blob)).decode()}]
        return self.g


def spheres(name):
    b = Builder(name)
    attributes, indices = b.geometry(sphere(0.3))
    # a column, so that the three spheres fit a portrait and a landscape screen
    for label, y, color, metallic, roughness in (("mirror", 0.7, [0.95, 0.95, 0.95, 1], 1.0, 0.05),
                                                 ("satin", 0.0, [0.95, 0.95, 0.95, 1], 1.0, 0.45),
                                                 ("matte", -0.7, [0.9, 0.9, 0.9, 1], 0.0, 1.0)):
        b.node(name=label, mesh=b.mesh(label, attributes, indices, color, metallic, roughness), translation=[0, y, 0])
    camera = G.append(b.g, "cameras", {"type": "perspective", "perspective": {"yfov": 0.8, "znear": 0.05, "zfar": 50}})
    b.node(name="camera", camera=camera, translation=[0, 0, 3.0])
    return b.finish()


# -- scenes -----------------------------------------------------------------------------------------------------

def build(gpac_path):
    # imported here so that --table works without GPAC
    from gltf_mpeg_media.package.gpac_mux import mux
    from gltf_mpeg_media.probe import probe

    make_sky(HERE / SKY)
    make_still(HERE / SKY, HERE / STILL_IMAGE)
    animated, still = timelines(decoded_frames(HERE / SKY, RATE))
    for doc, media in ((animated, VALUES), (still, STILL_VALUES)):
        (HERE / media.replace(".mp4", ".timeline.json")).write_text(json.dumps(doc, indent=1) + "\n")
        mux(T.parse(doc), HERE / media, gpac_path=gpac_path)
    sky_info = probe(str(HERE / SKY), uri=SKY)

    # video specular image, timed intensity, rotation and irradiance
    g = spheres("lights_texture_based")
    p = Packager(g, count=4)
    sky = p.add_media([sky_info], name="lights_texture_based specular image", autoplay=True, loop=True)
    texture = p.bind_video(sky, None, name="specular image")
    m = p.add_media([probe(str(HERE / VALUES), uri=VALUES)], name="lights_texture_based timed values",
                    autoplay=True, loop=True)
    p.bind_light_texture_based([texture], (m, 2), intensity=(m, 0), rotation=(m, 1), name="sky", nature="VIRTUAL",
                               update_rate=RATE)
    G.save(g, HERE / "lights_texture_based.gltf")

    # still specular image, constant irradiance
    g = spheres("lights_texture_based_still")
    sampler = G.append(g, "samplers", {"magFilter": 9729, "minFilter": 9729})
    image = G.append(g, "images", {"uri": STILL_IMAGE, "mimeType": "image/png"})
    texture = G.append(g, "textures", {"name": "specular image", "sampler": sampler, "source": image})
    p = Packager(g, count=4)
    m = p.add_media([probe(str(HERE / STILL_VALUES), uri=STILL_VALUES)],
                    name="lights_texture_based_still irradiance", autoplay=True, loop=True)
    p.bind_light_texture_based([texture], (m, 0), name="sky", nature="VIRTUAL", update_rate=1)
    G.save(g, HERE / "lights_texture_based_still.gltf")
    print(f"written lights_texture_based.gltf, lights_texture_based_still.gltf, {SKY}, {STILL_IMAGE}, "
          f"{VALUES} (3 tracks of {len(animated['tracks'][0]['samples'])} samples), {STILL_VALUES}")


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
