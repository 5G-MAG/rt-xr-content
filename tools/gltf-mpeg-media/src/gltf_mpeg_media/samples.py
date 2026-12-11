"""Timed metadata sample formats of ISO/IEC 23090-14 clause 7, and their sample entry fields.

Pure Python with no GPAC or Blender dependency, so other tools (e.g. a Blender add-on) can reuse it.
ISOBMFF stores integers and floats big-endian.
"""

import json
import struct

# 7.6.3.3, Table 26: state of an animation event
ANIMATION_STATES = {
    "play": 0,
    "stop_at_initial": 1,
    "stop_at_final": 2,
    "pause": 3,
    "restart": 4,
    "update": 5,
    "loop": 6,
    "loop_relative": 7,
}
STATE_LOOP = ANIMATION_STATES["loop"]

# Sample entry 4CCs (clause 7)
GLAT = "glat"   # 7.6 animation timing
METT = "mett"   # 7.2 glTF JSON and JSON patch
VCOR = "vcor"   # 7.4 vertex correspondence
POST = "post"   # 7.5 pose and weight
# Implementation convention of the XR player's media pipeline (rt-xr-maf-native), not ISO/IEC 23090-14: the elements of
# a timed accessor that the document gives no carriage for (MPEG_viewport_recommended, MPEG_lights_punctual,
# MPEG_lights_texture_based), big-endian, in a MetadataSampleEntry with no field
TACC = "tacc"

# 7.2.1: mime_format of a 'mett' sample entry carrying glTF documents and JSON patches
METT_MIME = "model/gltf+json"


def _state(value):
    if isinstance(value, str):
        try:
            return ANIMATION_STATES[value]
        except KeyError:
            raise ValueError(f"unknown animation state '{value}' (expected one of {', '.join(ANIMATION_STATES)})")
    if not 0 <= int(value) <= 63:
        raise ValueError(f"animation state {value} out of range (6 bits)")
    return int(value)


def glat_sample(events, apply_to_all=False):
    """glTFAnimationSample (7.6.3.2).

    `events`: list of dicts with keys `index` (glTF animation), `state` (name or number), optional `speed`
    (default 1.0, stored as signed 16.16 fixed point), `startFrame` and `endFrame` (state `loop` only),
    `order` (order_id, default 0) and `channels` (list of {"weight": 0..255, "channel": n}).
    """
    if apply_to_all and len(events) != 1:
        raise ValueError("apply_to_all requires exactly one event (7.6.3.3)")
    if len(events) > 0xFFFF:
        raise ValueError("too many events in one sample")
    out = bytearray(struct.pack(">BH", 0x80 if apply_to_all else 0, len(events)))
    for e in events:
        state = _state(e["state"])
        speed = int(round(float(e.get("speed", 1.0)) * 65536))
        if not -(1 << 31) <= speed < (1 << 31):
            raise ValueError(f"speed {e.get('speed')} does not fit 16.16 fixed point")
        out += struct.pack(">Ii", int(e["index"]), speed)
        out += struct.pack(">B", state)
        if state == STATE_LOOP:
            out += struct.pack(">II", int(e["startFrame"]), int(e["endFrame"]))
        channels = e.get("channels", [])
        out += struct.pack(">BI", int(e.get("order", 0)), len(channels))
        for c in channels:
            out += struct.pack(">BI", int(c["weight"]), int(c["channel"]))
    return bytes(out)


def parse_glat_sample(data):
    """Inverse of glat_sample, following the field order the XR player reads (for checks and inspection)."""
    apply_to_all = bool(data[0] & 0x80)
    (count,) = struct.unpack_from(">H", data, 1)
    p, events = 3, []
    for _ in range(count):
        index, speed = struct.unpack_from(">Ii", data, p)
        p += 8
        e = {"index": index, "speed": speed / 65536, "state": data[p]}
        p += 1
        if e["state"] == STATE_LOOP:
            e["startFrame"], e["endFrame"] = struct.unpack_from(">II", data, p)
            p += 8
        e["order"] = data[p]
        (nch,) = struct.unpack_from(">I", data, p + 1)
        p += 5
        e["channels"] = []
        for _ in range(nch):
            weight, channel = struct.unpack_from(">BI", data, p)
            e["channels"].append({"weight": weight, "channel": channel})
            p += 5
        events.append(e)
    if p != len(data):
        raise ValueError(f"glat sample has {len(data) - p} trailing bytes")
    return apply_to_all, events


def mett_sample(document):
    """A 'mett' sample (7.2.1): a glTF document (dict, sync sample) or a JSON patch (list, not sync), UTF-8."""
    if not isinstance(document, (dict, list)):
        raise ValueError("a mett sample is a glTF document (object) or a JSON patch (array)")
    return json.dumps(document, separators=(",", ":"), ensure_ascii=False).encode("utf-8"), isinstance(document, dict)


def vcor_entry_config(precision):
    """VertexCorrespondenceSampleEntry fields (7.4.2.2): precision (3 bits), reserved (5 bits)."""
    if not 1 <= precision <= 4:
        raise ValueError("vcor precision shall be 1 to 4 (7.4.2.3)")
    return bytes([precision << 5])


def vcor_sample(face_indices, precision):
    """VerticesCorrespondenceSample (7.4.3.2): vertex_count, then one face_index of `precision` bytes per vertex."""
    limit = 1 << (8 * precision)
    out = bytearray(struct.pack(">I", len(face_indices)))
    for f in face_indices:
        if not 0 <= f < limit:
            raise ValueError(f"face index {f} does not fit {precision} byte(s)")
        out += int(f).to_bytes(precision, "big")
    return bytes(out)


def post_entry_config(node_indices, morph_targets):
    """PoseTransformationSampleEntry fields (7.5.2.2): number_of_nodes, node_index[], number_of_morph_targets."""
    out = bytearray(struct.pack(">H", len(node_indices)))
    for n in node_indices:
        out += struct.pack(">I", n)
    out += struct.pack(">H", morph_targets)
    return bytes(out)


def post_sample(matrices, weights=()):
    """PoseTransformationSample (7.5.3.2): one column-major 4x4 float matrix per node, then the morph weights."""
    out = bytearray()
    for m in matrices:
        if len(m) != 16:
            raise ValueError("a pose matrix has 16 values")
        out += struct.pack(">16f", *m)
    out += struct.pack(f">{len(weights)}f", *weights)
    return bytes(out)


def float_sample(values):
    """Big-endian 32-bit floats: the element data of a FLOAT accessor (e.g. VEC3 values flattened)."""
    return struct.pack(f">{len(values)}f", *values)
