#!/usr/bin/env python3
# SPDX-License-Identifier: BSL-1.0
"""Generate hello_xr.gltf: the OpenXR hello_xr scene as glTF 2.0 with MPEG extensions
(ISO/IEC 23090-14:2025, 2nd edition).

hello_xr (OpenXR-SDK-Source, src/tests/hello_xr) draws:
  - 25 cm cubes at the origin of these spaces (app space = LOCAL):
      ViewFront         VIEW,  (0, 0, -2)
      Local             LOCAL, identity
      Stage             STAGE, identity
      StageLeft         STAGE, (-2, 0, -2)
      StageRight        STAGE, ( 2, 0, -2)
      StageLeftRotated  STAGE, (-2, 0.5, -2), +3.14/3 rad about Y
      StageRightRotated STAGE, ( 2, 0.5, -2), -3.14/3 rad about Y
  - a 10 cm cube on each hand's grip pose, scaled 1.0 (open) to 0.5 (squeezed) by the squeeze value;
  - a haptic pulse when squeeze > 0.9, and quit on the menu button.
Cube faces: -X dark red, +X red, -Y dark green, +Y green, -Z dark blue, +Z blue, unlit.

Mapping to MPEG extensions:
  - Spaces -> MPEG_anchor trackables: STAGE -> TRACKABLE_FLOOR, VIEW -> TRACKABLE_VIEWER,
    grip poses -> TRACKABLE_CONTROLLER. LOCAL has no trackable: it is the glTF scene origin.
  - Squeeze -> MPEG_scene_interactivity: a TRIGGER_USER_INPUT per hand, and two behaviors per hand
    (EACH_ENTER -> ACTION_TRANSFORM to the squeezed size, EACH_EXIT -> back to the open size).
    The interactivity model has no analog input-to-property mapping, so the continuous scale
    becomes two states.
  - Haptic pulse -> ACTION_HAPTIC, run in parallel with the squeeze transform. The pulse is
    hello_xr_pulse.hmpg (ISO/IEC 23090-31 binary, made from hello_xr_pulse.hjif with the MPEG
    Haptics reference encoder), reached through MPEG_media -> MPEG_buffer_circular buffer ->
    MPEG_accessor_timed accessor -> MPEG_haptic hapticObject. hello_xr pulses only above
    squeeze 0.9; the scene can't express a threshold, so it pulses when the trigger activates.
  - Not mapped: quit (no action type for it).

Additions beyond hello_xr, to demonstrate media and texture extensions:
  - A 1.6 m x 0.9 m video screen on the stage, 3.5 m ahead and 1.5 m up. Its texture has the
    MPEG_texture_video extension: decoded frames of hello_xr_screen.mp4 (H.264, 640x360, 30 fps,
    10 s, looped) arrive through MPEG_media -> MPEG_buffer_circular buffer -> MPEG_accessor_timed
    accessor (RGB, one VEC3 per pixel). texture.source is a grey poster image
    (hello_xr_screen_poster.png), shown by players without MPEG_texture_video and until playback.
  - The video does not autoplay. ACTION_MEDIA controls it: right-hand A plays it (from the start),
    B pauses it. MEDIA_PLAY and MEDIA_PAUSE are the only control values the text and the schema
    agree on (23090-1), so RESUME and STOP are not used.

Usage: make_hello_xr_gltf.py [--variant NAME] [output.gltf]
"""
import argparse
import base64, json, math, os, struct
from collections import namedtuple
from pathlib import Path

SceneTools = namedtuple("SceneTools", "add behavior cube node timed_chain vec_accessor")
VARIANTS = {}

# --- Constants from ISO/IEC 23090-14 (integer enums, per the Annex A JSON schemas) ---
TRACKABLE_FLOOR, TRACKABLE_VIEWER, TRACKABLE_CONTROLLER = 0, 1, 2
TRIGGER_USER_INPUT = 2
ACTION_TRANSFORM, ACTION_MEDIA, ACTION_HAPTIC = 1, 4, 7
MEDIA_PLAY, MEDIA_PAUSE = 0, 1  # same values in Table 40 and the schema (unlike RESUME/STOP)
TRIGGER_ACTIVATE_EACH_ENTER, TRIGGER_ACTIVATE_EACH_EXIT = 1, 4
SEQUENTIAL, PARALLEL = 0, 1
HAPTIC_MODALITY_VIBROTACTILE = 5  # Table 46 (0-based); 23090-31 numbers it differently
HAPTIC_PLAY = 0
BODY_HAND_LEFT, BODY_HAND_RIGHT = 0x00000800, 0x00004000  # Table 48

# --- Haptic media ---
PULSE_FILE = "hello_xr_pulse.hmpg"
PULSE_MIME = "haptics/hmpg"  # RFC 9695; 23090-14 names no MIME type for haptics
UNSIGNED_BYTE, UNSIGNED_SHORT, FLOAT = 5121, 5123, 5126
ARRAY_BUFFER, ELEMENT_ARRAY_BUFFER = 34962, 34963
LINEAR, CLAMP_TO_EDGE = 9729, 33071

# --- Video media (not in hello_xr) ---
VIDEO_FILE = "hello_xr_screen.mp4"
VIDEO_POSTER = "hello_xr_screen_poster.png"
VIDEO_TRACK = "#track_ID=1"  # ISO/IEC 14496-12 Annex C URL fragment
VIDEO_CODECS = "avc1.42C01E"  # RFC 6381: H.264 Constrained Baseline, level 3.0
VIDEO_W, VIDEO_H, VIDEO_FPS = 640, 360, 30
SCREEN_W, SCREEN_H = 1.6, 0.9  # metres, 16:9
SCREEN_POS = [0.0, 1.5, -3.5]  # STAGE space

# --- Scene parameters from hello_xr ---
WORLD_CUBE = 0.25
HAND_CUBE = 0.10
HAND_SQUEEZED = 0.5  # 1.0 - 0.5 * squeeze, at squeeze = 1
HELLO_XR_ANGLE = 3.14 / 3.0  # hello_xr uses 3.14, not pi

RED, DARK_RED = (1, 0, 0), (0.25, 0, 0)
GREEN, DARK_GREEN = (0, 1, 0), (0, 0.25, 0)
BLUE, DARK_BLUE = (0, 0, 1), (0, 0, 0.25)


def cube_mesh_data():
    """36 vertices (12 triangles), flat per-face normal and colour, counter-clockwise outward."""
    h = 0.5
    faces = [  # (normal, colour)
        ((-1, 0, 0), DARK_RED), ((1, 0, 0), RED),
        ((0, -1, 0), DARK_GREEN), ((0, 1, 0), GREEN),
        ((0, 0, -1), DARK_BLUE), ((0, 0, 1), BLUE),
    ]
    pos, nrm, col = [], [], []
    for n, c in faces:
        # Two in-plane axes u, v with u x v = n, so (0,0)->(1,0)->(1,1) is CCW seen from outside.
        a = [i for i in range(3) if n[i] == 0]
        u = [0, 0, 0]; v = [0, 0, 0]
        u[a[0]] = 1; v[a[1]] = 1
        if cross(u, v) != list(n):
            u, v = v, u
        corner = lambda s, t: [n[i] * h + (s - 0.5) * u[i] + (t - 0.5) * v[i] for i in range(3)]
        for s, t in ((0, 0), (1, 0), (1, 1), (0, 0), (1, 1), (0, 1)):
            pos.append(corner(s, t)); nrm.append(list(n)); col.append(list(c))
    return pos, nrm, col


def cross(a, b):
    return [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]]


def quat_y(angle):
    """Rotation about +Y, counter-clockwise seen from above (hello_xr RotateCCWAboutYAxis)."""
    return [0.0, math.sin(angle / 2), 0.0, math.cos(angle / 2)]


def scale_matrix(s):
    """Column-major 4x4 uniform scale (glTF and the ACTION_TRANSFORM matrix)."""
    return [s, 0, 0, 0, 0, s, 0, 0, 0, 0, s, 0, 0, 0, 0, 1]


def quad_mesh_data(w, h):
    """Quad in the XY plane facing +Z (toward the viewer at the stage origin).
    glTF UV (0, 0) is the top-left of the image."""
    pos = [[-w / 2, -h / 2, 0.0], [w / 2, -h / 2, 0.0], [w / 2, h / 2, 0.0], [-w / 2, h / 2, 0.0]]
    uv = [[0.0, 1.0], [1.0, 1.0], [1.0, 0.0], [0.0, 0.0]]
    idx = [0, 1, 2, 0, 2, 3]  # counter-clockwise seen from +Z
    return pos, uv, idx


def scene_interactivity(gltf):
    return gltf["scenes"][0]["extensions"]["MPEG_scene_interactivity"]


def named_node(gltf, name):
    return next(index for index, node in enumerate(gltf["nodes"]) if node.get("name") == name)


def xr_input(side, path, **properties):
    return {"type": TRIGGER_USER_INPUT, "userInputDescription": f"/user/hand/{side}/input/{path}", **properties}


def solid_material(gltf, tools, name, color):
    return tools.add(gltf["materials"], {
        "name": name, "pbrMetallicRoughness": {"baseColorFactor": [*color, 1]},
        "extensions": {"KHR_materials_unlit": {}},
    })


def set_material(tools, actions, target, material, **properties):
    return tools.add(actions, {"type": 6, "nodes": [target], "material": material, **properties})


def build_inputs(gltf, tools):
    interactivity = scene_interactivity(gltf)
    triggers, actions = interactivity["triggers"], interactivity["actions"]
    gray = solid_material(gltf, tools, "Idle", (0.25, 0.25, 0.25))
    green = solid_material(gltf, tools, "Active", (0.05, 0.9, 0.2))
    blue = solid_material(gltf, tools, "HighPriority", (0.1, 0.4, 1))
    attributes = {key: value for key, value in gltf["meshes"][0]["primitives"][0]["attributes"].items()
                  if key != "COLOR_0"}
    mesh = tools.add(gltf["meshes"], {"primitives": [{"attributes": attributes, "material": gray}]})
    stage = gltf["nodes"][named_node(gltf, "StageAnchor")]
    stage_targets = stage["children"]

    def indicator(name, column, row):
        target = tools.node(name=name, mesh=mesh, scale=[0.16] * 3,
                            translation=[(column - 2) * 0.23, 1.65 - row * 0.23, -2.0])
        stage_targets.append(target)
        return target

    paths = [("right", "trigger/value"), ("right", "trigger/touch"), ("right", "thumbstick/x"),
             ("right", "thumbstick/y"), ("right", "thumbstick/click"), ("right", "thumbstick/touch"),
             ("left", "menu/click"), ("left", "x/click"), ("left", "y/click")]
    controls = [(0, 4), (1, 3), (2, 5), (1, 4), (1, 4), (1, 4), (1, 4), (1, 4), (1, 4)]
    input_triggers = []
    for index, ((side, path), (on, off)) in enumerate(zip(paths, controls)):
        target = indicator(path, index % 5, index // 5)
        trigger = tools.add(triggers, xr_input(side, path, nodes=[target]))
        input_triggers.append(trigger)
        active = set_material(tools, actions, target, green, **({"delay": 0.3} if index == 6 else {}))
        tools.behavior(trigger, [active], on)
        tools.behavior(trigger, [set_material(tools, actions, target, gray)], off)

    left, right = 0, 1  # Base squeeze triggers.
    trigger = input_triggers[0]
    target = indicator("Squeeze combinations", 4, 1)
    idle = set_material(tools, actions, target, gray)
    any_squeeze = f"(#{left}|#{right})"
    tools.behavior([left, right], [idle], 2, expression=f"~{any_squeeze}")
    tools.behavior([left, right, trigger], [set_material(tools, actions, target, green)], 2,
                   expression=f"{any_squeeze}&~#{trigger}", priority=1)
    tools.behavior([left, right], [set_material(tools, actions, target, blue)], 2,
                   expression=f"#{left}&#{right}", priority=2)
    tools.behavior([left, right, trigger], [idle], 2,
                   expression=f"{any_squeeze}&#{trigger}&~(#{left}&#{right})")


VARIANTS["inputs"] = build_inputs


def perspective_camera(gltf, tools, name, **properties):
    camera = tools.add(gltf.setdefault("cameras", []), {
        "type": "perspective", "perspective": {"yfov": 0.8, "znear": 0.05, "zfar": 30},
    })
    return tools.node(name=name, camera=camera, **properties)


def spin_clip(gltf, tools, targets):
    times = tools.vec_accessor([(0,), (0.5,), (1,)], "f", "SCALAR", target=None, minmax=True)
    rotations = tools.vec_accessor([quat_y(angle) for angle in (0, math.pi, 2 * math.pi)],
                                   "4f", "VEC4", target=None)
    return tools.add(gltf.setdefault("animations", []), {
        "name": "Spin",
        "samplers": [{"input": times, "output": rotations}],
        "channels": [{"sampler": 0, "target": {"node": target, "path": "rotation"}} for target in targets],
    })


def build_triggers(gltf, tools):
    interactivity = scene_interactivity(gltf)
    triggers, actions = interactivity["triggers"], interactivity["actions"]
    stage = gltf["nodes"][named_node(gltf, "StageAnchor")]["children"]
    left = named_node(gltf, "LeftHandCube")
    right = named_node(gltf, "RightHandCube")
    view = named_node(gltf, "ViewFront")
    target = tools.cube("CollisionTarget", 0.25, translation=[-0.4, 1.2, -0.5])
    spin = tools.cube("ProximitySpinner", 0.25, translation=[0.4, 1.2, -0.5])
    movable = tools.cube("ManipulationTarget", 0.2, translation=[0, 1.25, -0.75])
    marker = tools.cube("VisibleMarker", 0.15, translation=[0, 1.55, -0.75])
    stage.extend([target, spin, movable, marker])
    camera = perspective_camera(gltf, tools, "VisibilityCamera", translation=[0, 1.6, 0.4])
    gltf["scenes"][0]["nodes"].append(camera)

    volume_matrix = scale_matrix(1)
    volume_matrix[12:15] = [-0.4, 1.2, -0.5]
    volume = {"type": 0, "width": 0.27, "height": 0.27, "length": 0.27, "centroid": [0, 0, 0],
              "transformationMatrix": volume_matrix}
    collision = tools.add(triggers, {"type": 0, "nodes": [left], "primitives": [volume]})
    pair = tools.add(triggers, {"type": 0, "nodes": [right, target]})
    proximity = tools.add(triggers, {"type": 1, "nodes": [spin], "referenceNode": right,
                                    "distanceUpperLimit": 0.35})
    visibility = tools.add(triggers, {"type": 3, "nodes": [view], "cameraNode": camera})
    grab = tools.add(triggers, xr_input("right", "trigger/click", nodes=[movable]))
    stop = tools.add(triggers, xr_input("left", "x/click", nodes=[movable]))

    gltf["extensionsUsed"].append("MPEG_node_interactivity")
    for node_index in (left, right, target):
        gltf["nodes"][node_index]["extensions"] = {"MPEG_node_interactivity": {"triggers": [
            {"type": 0, "collider": 0, "isStatic": node_index == target, "usePhysics": False},
        ]}}
    gltf["nodes"][spin]["extensions"] = {"MPEG_node_interactivity": {"triggers": [
        {"type": 1, "upperDistanceWeight": 1.2, "lowerDistanceWeight": 1},
    ]}}
    gltf["nodes"][view]["extensions"] = {"MPEG_node_interactivity": {"triggers": [
        {"type": 3, "allowsPartialOcclusion": True, "mesh": 0},
    ]}}

    amber = solid_material(gltf, tools, "CollisionAmber", (1, 0.6, 0.08))
    tools.behavior(collision, [set_material(tools, actions, target, amber)], 1)
    tools.behavior(collision, [set_material(tools, actions, target, 0)], 4)
    tools.behavior(pair, [set_material(tools, actions, right, amber)], 1)
    tools.behavior(pair, [set_material(tools, actions, right, 0)], 4)
    animation = spin_clip(gltf, tools, [spin])
    tools.behavior(proximity, [tools.add(actions, {"type": 3, "animation": animation, "animationControl": 0})], 1)
    for control, status in ((1, 0), (5, 1)):
        activate = tools.add(actions, {"type": 0, "activationStatus": status, "nodes": [marker]})
        tools.behavior(visibility, [activate], control)
    block = tools.add(actions, {"type": 2, "nodes": [movable]})
    manipulate = tools.add(actions, {"type": 5, "nodes": [movable], "manipulateActionType": 0,
                                     "userInputDescription": "/user/hand/right/input/aim/pose"})
    tools.behavior(grab, [manipulate], 2, interruptAction=block)
    tools.behavior(stop, [block], 1, priority=1)


VARIANTS["triggers"] = build_triggers


def build_anchors(gltf, tools):
    extension = gltf["extensions"]["MPEG_anchor"]
    trackables, anchors = extension["trackables"], extension["anchors"]
    interactivity = scene_interactivity(gltf)
    play = tools.add(interactivity["actions"], {"type": ACTION_MEDIA, "media": 1, "mediaControl": MEDIA_PLAY})
    anchors[0].update(minimumRequiredSpace=[1.0, 0.1, 0.8], aligned=1, actions=[play])
    anchors[1]["requiresAnchoring"] = False
    for side, index in (("left", 2), ("right", 3)):
        trackables[index]["path"] = f"/user/hand/{side}/input/aim/pose"

    scene_nodes = gltf["scenes"][0]["nodes"]
    scaled_trackable = tools.add(trackables, {"type": TRACKABLE_FLOOR})
    scaled_anchor = tools.add(anchors, {"trackable": scaled_trackable, "requiresAnchoring": True, "aligned": 2})
    children = [tools.cube("ScaledFloorLeft", 0.25, translation=[-0.4, 0.15, -0.5]),
                tools.cube("ScaledFloorRight", 0.25, translation=[0.4, 0.15, -0.5])]
    scene_nodes.append(tools.node(name="ScaledFloor", children=children,
                                  extensions={"MPEG_anchor": {"anchor": scaled_anchor}}))

    plane = tools.add(trackables, {"type": 3, "geometricConstraint": 0})
    plane_anchor = tools.add(anchors, {"trackable": plane, "requiresAnchoring": True})
    scene_nodes.append(tools.cube("HorizontalPlane", 0.18, translation=[0.0, 0.12, -0.3],
                                  extensions={"MPEG_anchor": {"anchor": plane_anchor}}))


VARIANTS["anchors"] = build_anchors


def build_haptics(gltf, tools):
    extensions = gltf["extensions"]
    media = extensions["MPEG_media"]["media"]
    autoplay = tools.add(media, {"name": "Autoplay pulse", "autoplay": True, "loop": False,
                                "alternatives": [{"mimeType": PULSE_MIME, "uri": PULSE_FILE}]})
    objects = extensions["MPEG_haptic"]["hapticObjects"]
    size = gltf["accessors"][objects[0]["accessors"][0]]["count"]
    accessor = tools.timed_chain(autoplay, "Autoplay pulse", size, 2,
                                 {"componentType": UNSIGNED_BYTE, "count": size, "type": "SCALAR"})
    second = tools.add(objects, {"accessors": [accessor]})
    left = named_node(gltf, "LeftHandCube")
    right = named_node(gltf, "RightHandCube")
    view = named_node(gltf, "ViewFront")
    touch = tools.cube("HapticMaterialCube", 0.25, translation=[-0.3, 1.15, -0.5])
    near = tools.cube("HapticProximityCube", 0.25, translation=[0.3, 1.15, -0.5])
    stage = gltf["nodes"][named_node(gltf, "StageAnchor")]
    stage["children"].extend([touch, near])
    camera = perspective_camera(gltf, tools, "HapticVisibilityCamera", translation=[0, 1.6, 0.4])
    gltf["scenes"][0]["nodes"].append(camera)

    gltf["extensionsUsed"].append("MPEG_haptic_material")
    extensions["MPEG_haptic_material"] = {"materials": [{"name": "DefaultPulse"}]}
    gltf["nodes"][touch]["mesh"] = tools.add(gltf["meshes"], {
        **gltf["meshes"][0], "name": "HapticCube",
        "extensions": {"MPEG_haptic_material": {"hapticMaterialIndex": 0}},
    })

    interactivity = scene_interactivity(gltf)
    triggers, actions = interactivity["triggers"], interactivity["actions"]

    def pulse(trigger, target, hand, *, control=HAPTIC_PLAY, loop=False, washout=False,
              haptic_object=0, material=False):
        source = [] if material else [{"mediaIndex": 0, "perceptionIndices": [0],
                                       "hapticControl": control, "loop": loop}]
        node = {"node": target, "actionLocation": hand, "hapticActionMedias": source}
        if material:
            node["materialHapticModality"] = [4]
        else:
            node["hapticObject"] = haptic_object
        if washout:
            node["washout"] = True
        action = tools.add(actions, {"type": ACTION_HAPTIC, "hapticActionNodes": [node]})
        tools.behavior(tools.add(triggers, trigger), [action], 1)

    pulse(xr_input("left", "x/click"), left, BODY_HAND_LEFT, loop=True)
    pulse(xr_input("left", "y/click"), left, BODY_HAND_LEFT, control=3, washout=True)
    pulse({"type": 0, "nodes": [left, touch]}, touch, BODY_HAND_LEFT, material=True)
    pulse({"type": 1, "nodes": [near], "referenceNode": right, "distanceUpperLimit": 0.3},
          near, BODY_HAND_RIGHT, haptic_object=second)
    pulse({"type": 3, "nodes": [view], "cameraNode": camera}, view, BODY_HAND_RIGHT)


VARIANTS["haptics"] = build_haptics


def build_audio(gltf, tools):
    extension = "MPEG_audio_spatial"
    gltf["extensionsUsed"].append(extension)
    sample_rate, frame_samples = 48000, 1024
    media = gltf["extensions"]["MPEG_media"]["media"]
    tone = tools.add(media, {"name": "Stage tone", "autoplay": False, "loop": True,
                             "alternatives": [{"mimeType": "audio/mp4", "uri": "hello_xr_tone.mp4",
                                               "tracks": [{"track": "#track_ID=1", "codecs": "mp4a.40.2"}]}]})
    samples = tools.timed_chain(tone, "Stage tone (mono PCM)", frame_samples * 4, 2,
                                {"componentType": FLOAT, "count": frame_samples, "type": "SCALAR"},
                                tracks=[0], update_rate=sample_rate / frame_samples, header_bytes=32)
    source = {"id": 0, "type": "Object", "targetSampleRate": sample_rate, "accessors": [samples],
              "attenuation": "inverseDistance", "attenuationParameters": [6.0, 1.0], "referenceDistance": 0.5,
              "reverbFeed": [0], "reverbFeedGain": [-3.0]}
    speaker = tools.cube("StageSpeaker", 0.25, translation=[-0.8, 1.1, -1.5],
                         extensions={extension: {"sources": [source]}})
    gltf["nodes"][named_node(gltf, "StageAnchor")]["children"].append(speaker)
    gltf["nodes"][named_node(gltf, "ViewerAnchor")]["extensions"][extension] = {"listener": {"id": 0}}
    gltf["extensions"][extension] = {"reverbs": [
        {"id": 0, "predelay": 0.08, "properties": [{"frequency": 440, "RT60": 0.9, "DSR": 0.5}]},
    ]}
    actions = scene_interactivity(gltf)["actions"]
    for action in actions:
        if action["type"] == ACTION_MEDIA:
            action["media"] = tone


VARIANTS["audio"] = build_audio


def build_ycbcr(gltf, _tools):
    extension = "MPEG_sampler_YCbCr"
    gltf["extensionsUsed"].append(extension)
    gltf["samplers"][0]["extensions"] = {extension: {"ycbcrModel": 2, "ycbcrRange": 1}}
    texture = gltf["textures"][0]["extensions"]["MPEG_texture_video"]
    texture["format"] = "VK_FORMAT_G8_B8_R8_3PLANE_420_UNORM"
    count = VIDEO_W * VIDEO_H * 3 // 2
    accessor = gltf["accessors"][texture["accessor"]]
    accessor.update(name="hello_xr screen video (decoded YCbCr 4:2:0)", count=count, type="SCALAR")
    accessor.pop("normalized")
    view = gltf["bufferViews"][accessor["bufferView"]]
    view["byteLength"] = count
    gltf["buffers"][view["buffer"]]["byteLength"] = 3 * count


VARIANTS["ycbcr"] = build_ycbcr


def build_ycbcr_nv12(gltf, tools):
    build_ycbcr(gltf, tools)
    texture = gltf["textures"][0]["extensions"]["MPEG_texture_video"]
    texture["format"] = "VK_FORMAT_G8_B8R8_2PLANE_420_UNORM_KHR"


VARIANTS["ycbcr_nv12"] = build_ycbcr_nv12


def build_ycbcr_bt601(gltf, tools):
    build_ycbcr(gltf, tools)
    gltf["samplers"][0]["extensions"]["MPEG_sampler_YCbCr"].update(ycbcrModel=3, ycbcrRange=0)
    gltf["extensions"]["MPEG_media"]["media"][1]["alternatives"][0]["uri"] = "hello_xr_screen_bt601.mp4"


VARIANTS["ycbcr_bt601"] = build_ycbcr_bt601


def stage_demo(gltf, tools, placement):
    nodes = {node["name"]: index for index, node in enumerate(gltf["nodes"])}
    for name, position in placement.items():
        gltf["nodes"][nodes[name]]["translation"] = position
    stage = nodes["StageAnchor"]
    gltf["extensions"]["MPEG_anchor"]["anchors"][0]["requiresAnchoring"] = False
    camera = tools.add(gltf.setdefault("cameras", []), {
        "type": "perspective", "perspective": {"yfov": 0.8, "znear": 0.05, "zfar": 30},
    })
    gltf["scenes"][0]["nodes"].append(tools.node(name="DemoCamera", camera=camera, translation=[0, 1.25, 1.3]))
    return nodes, gltf["nodes"][stage]["children"]


def timed_media(gltf, variant):
    from gltf_mpeg_media.chain import Packager
    from gltf_mpeg_media.probe import probe

    filename = f"hello_xr_{variant}.mp4"
    packager = Packager(gltf)
    media = packager.add_media([probe(str(Path(__file__).with_name(filename)), uri=filename)],
                               name=f"hello_xr {variant}", autoplay=True, loop=True)
    return packager, media


def build_animation_timing(gltf, tools):
    from gltf_mpeg_media.timeline import load

    positions = {"StageLeft": [-0.32, 1.25, -1.6], "StageRight": [0.32, 1.25, -1.6]}
    nodes, _ = stage_demo(gltf, tools, positions)
    time = tools.vec_accessor([(0,), (0.5,), (1,)], "f", "SCALAR", target=None, minmax=True)
    rotations = tools.vec_accessor([quat_y(angle) for angle in (0, math.pi, 2 * math.pi)], "4f", "VEC4", target=None)
    gltf["animations"] = [{
        "name": f"{name} spin", "samplers": [{"input": time, "output": rotations}],
        "channels": [{"sampler": 0, "target": {"node": nodes[name], "path": "rotation"}}],
    } for name in positions]
    packager, media = timed_media(gltf, "animation_timing")
    track, = load(Path(__file__).with_name("hello_xr_animation_timing.timeline.json"))
    packager.bind_animation_timing(media, count=track.max_sample_size, track=0)


VARIANTS["animation_timing"] = build_animation_timing


def build_lights(gltf, tools):
    positions = {"StageLeft": [-0.38, 1.15, -1.6], "Stage": [0, 1.15, -1.6],
                 "StageRight": [0.38, 1.15, -1.6]}
    nodes, stage = stage_demo(gltf, tools, positions)
    cube = gltf["meshes"][0]["primitives"][0]
    attributes = {key: value for key, value in cube["attributes"].items() if key != "COLOR_0"}
    for name, metallic, roughness in (("StageLeft", 0, 0.8), ("Stage", 0, 0.45), ("StageRight", 1, 0.14)):
        material = tools.add(gltf["materials"], {"name": name, "pbrMetallicRoughness": {
            "baseColorFactor": [0.8, 0.8, 0.8, 1], "metallicFactor": metallic, "roughnessFactor": roughness,
        }})
        gltf["nodes"][nodes[name]]["mesh"] = tools.add(gltf["meshes"], {
            "primitives": [{"attributes": attributes, "material": material}],
        })

    khr = "KHR_lights_punctual"
    gltf["extensionsUsed"].append(khr)
    gltf["extensions"][khr] = {"lights": [
        {"name": "Stage point", "type": "point", "intensity": 6, "range": 4},
        {"name": "Stage spot", "type": "spot", "intensity": 8, "range": 4,
         "spot": {"innerConeAngle": 0.2, "outerConeAngle": 0.6}},
    ]}
    stage.append(tools.node(name="StagePoint", translation=[-0.45, 1.4, -0.75],
                            extensions={khr: {"light": 0}}))
    stage.append(tools.node(name="StageSpot", translation=[0.35, 1.2, -0.65],
                            extensions={khr: {"light": 1}}))

    sky = tools.add(gltf["images"], {"uri": "hello_xr_sky.png", "mimeType": "image/png"})
    texture = tools.add(gltf["textures"], {"name": "Stage environment", "source": sky})
    package, media = timed_media(gltf, "lights")
    punctual = package.bind_light_punctual(1, color=(media, 0), intensity=(media, 1),
                                          range_=(media, 2), update_rate=1)
    # The development player reads the single flat punctual-light entry.
    gltf["extensions"]["MPEG_lights_punctual"] = punctual
    package.bind_light_texture_based([texture], (media, 5), intensity=(media, 3), rotation=(media, 4),
                                     projection="EQUIRECTANGULAR", update_rate=1)


VARIANTS["lights"] = build_lights


def build_viewport(gltf, tools):
    stage_demo(gltf, tools, {"StageLeft": [-0.38, 1.15, -1.6], "Stage": [0, 1.15, -1.6],
                             "StageRight": [0.38, 1.15, -1.6]})
    package, media = timed_media(gltf, "viewport")
    viewport = package.bind_viewport_recommended(name="Stage inspection", type_="perspective",
                                                  translation=(media, 0), rotation=(media, 1),
                                                  parameters=(media, 2), update_rate=1)
    gltf["scenes"][0]["extensions"]["MPEG_viewport_recommended"] = {"viewports": [viewport]}


VARIANTS["viewport"] = build_viewport


def build_mesh_linking(gltf, tools):
    extension = "MPEG_mesh_linking"
    gltf["extensionsUsed"].append(extension)
    stage_demo(gltf, tools, {"StageLeft": [-0.55, 1.15, -1.6]})
    joint = tools.node(name="ShadowJoint")
    skin = tools.add(gltf.setdefault("skins", []), {"joints": [joint], "skeleton": joint})

    vertices, _, _ = cube_mesh_data()
    cube = gltf["meshes"][0]["primitives"][0]
    positioned = [(0.35 * x - 0.1, 0.35 * y + 1.25, 0.35 * z - 1.8) for x, y, z in vertices]
    position = tools.vec_accessor(positioned, "3f", "VEC3", minmax=True)
    joints = tools.vec_accessor([(0, 0, 0, 0)] * len(vertices), "4B", "VEC4", component_type=UNSIGNED_BYTE)
    weights = tools.vec_accessor([(1, 0, 0, 0)] * len(vertices), "4f", "VEC4")
    shadow = tools.add(gltf["meshes"], {"name": "ShadowCube", "primitives": [{
        **cube, "attributes": {**cube["attributes"], "POSITION": position, "JOINTS_0": joints, "WEIGHTS_0": weights},
    }]})
    shadow_node = tools.node(name="SkinnedShadow", mesh=shadow, skin=skin)

    # Keep part of the skinned cube visible beside the dependent cube as it moves.
    offset = tools.vec_accessor([(x + 0.21, y, z + 0.02) for x, y, z in positioned], "3f", "VEC3", minmax=True)
    attributes = {"POSITION": offset, "NORMAL": cube["attributes"]["NORMAL"]}
    yellow = tools.add(gltf["materials"], {"name": "LinkedGold", "pbrMetallicRoughness": {
        "baseColorFactor": [1, 0.65, 0.1, 1],
    }, "extensions": {"KHR_materials_unlit": {}}})
    dependent = tools.node(name="DependentCube", mesh=len(gltf["meshes"]))
    gltf["scenes"][0]["nodes"].extend([joint, shadow_node, dependent])

    times = tools.vec_accessor([(0,), (1,), (2,), (3,)], "f", "SCALAR", target=None, minmax=True)
    translations = tools.vec_accessor([(0, 0, 0), (0, 0.28, 0), (0, -0.175, 0), (0, 0, 0)],
                                      "3f", "VEC3", target=None)
    gltf["animations"] = [{"name": "Shadow bob", "samplers": [{"input": times, "output": translations}],
                           "channels": [{"sampler": 0, "target": {"node": joint, "path": "translation"}}]}]

    package, media = timed_media(gltf, "mesh_linking")
    correspondence = package.bind_metadata(media, len(vertices), track=0, component_type="UNSIGNED_BYTE",
                                           update_rate=1, label="Shadow triangle correspondence")
    pose = package.bind_metadata(media, 1, track=1, component_type="FLOAT", accessor_type="MAT4",
                                 update_rate=1, label="Shadow joint link pose")
    tools.add(gltf["meshes"], {"name": "DependentCube", "primitives": [
        {"attributes": attributes, "material": yellow},
    ], "extensions": {extension: {"mesh": shadow, "correspondence": correspondence, "pose": pose}}})


VARIANTS["mesh_linking"] = build_mesh_linking


def build_dynamic(gltf, tools):
    from gltf_mpeg_media.chain import Packager
    from gltf_mpeg_media.model import METADATA, MediaInfo, TrackInfo

    scene = gltf["scenes"][0]
    cube = gltf["meshes"][0]["primitives"][0]
    attributes = {key: value for key, value in cube["attributes"].items() if key != "COLOR_0"}
    meshes = gltf["meshes"]
    materials = {}
    for name, color in (("Probe", [1, 0.1, 0.1, 1]), ("Indicator", [0.1, 0.8, 0.25, 1]),
                        ("Active", [1, 1, 1, 1]), ("Interrupted", [0.55, 0.55, 0.55, 1]),
                        ("Added", [1, 0.75, 0.1, 1])):
        materials[name] = tools.add(gltf["materials"], {"name": name, "pbrMetallicRoughness": {
            "baseColorFactor": color,
        }, "extensions": {"KHR_materials_unlit": {}}})
    for name, position in (("Probe", [-0.62, 1.25, -1.6]), ("Indicator", [0.28, 1.25, -1.6])):
        mesh = tools.add(meshes, {"name": name, "primitives": [
            {"attributes": attributes, "material": materials[name]},
        ]})
        scene["nodes"].append(tools.node(name=name, mesh=mesh, scale=[0.2] * 3, translation=position))
    tools.add(meshes, {"name": "Added", "primitives": [{"attributes": attributes, "material": materials["Added"]}]})
    camera = tools.add(gltf.setdefault("cameras", []), {
        "type": "perspective", "perspective": {"yfov": 0.8, "znear": 0.05, "zfar": 30},
    })
    scene["nodes"].append(tools.node(name="DynamicCamera", camera=camera, translation=[0, 1.25, 1.3]))

    probe, indicator = (next(i for i, node in enumerate(gltf["nodes"]) if node.get("name") == name)
                        for name in ("Probe", "Indicator"))
    interactivity = scene["extensions"]["MPEG_scene_interactivity"]
    trigger = tools.add(interactivity["triggers"], {"type": 1, "nodes": [indicator], "referenceNode": probe,
                                                   "distanceUpperLimit": 0.3})
    active = tools.add(interactivity["actions"], {"type": 6, "nodes": [indicator], "material": materials["Active"]})
    interrupt = tools.add(interactivity["actions"], {"type": 6, "nodes": [indicator],
                                                    "material": materials["Interrupted"]})
    tools.behavior(trigger, [active], 2, interruptAction=interrupt)

    package = Packager(gltf)
    info = MediaInfo(uri="hello_xr_dynamic.mp4", mime_type="application/mp4",
                     tracks=[TrackInfo(METADATA, "1", "#track_ID=1", "mett")])
    media = package.add_media([info], name="Stage scene updates", autoplay=True)
    package.bind_scene_dynamic(media)


VARIANTS["dynamic"] = build_dynamic


def build(pulse_size, variant=None):
    # --- Binary data in buffer 0 (static geometry), with views and accessors ---
    blob = bytearray()
    buffers = [None]  # buffer 0 filled in at the end
    views, accessors = [], []

    def static_view(data, target):
        while len(blob) % 4:
            blob.append(0)
        views.append({"buffer": 0, "byteOffset": len(blob), "byteLength": len(data)})
        if target is not None:
            views[-1]["target"] = target
        blob.extend(data)
        return len(views) - 1

    def accessor(**kw):
        accessors.append(kw)
        return len(accessors) - 1

    def vec_accessor(rows, fmt, type_, target=ARRAY_BUFFER, minmax=False, component_type=FLOAT):
        v = static_view(b"".join(struct.pack("<" + fmt, *r) for r in rows), target)
        kw = {}
        if minmax:
            kw = {"min": [min(r[i] for r in rows) for i in range(len(rows[0]))],
                  "max": [max(r[i] for r in rows) for i in range(len(rows[0]))]}
        return accessor(bufferView=v, componentType=component_type, count=len(rows), type=type_, **kw)

    def timed_chain(media, name, frame_bytes, frames, accessor_kw, tracks=None, update_rate=None, header_bytes=0):
        """MPEG_media[media] -> circular buffer -> bufferView (one frame) -> timed accessor."""
        circ = {"media": media, "count": frames}
        if tracks is not None:
            circ["tracks"] = tracks
        buffers.append({"byteLength": frames * (frame_bytes + header_bytes),
                        "extensions": {"MPEG_buffer_circular": circ}})
        view = {"buffer": len(buffers) - 1, "byteLength": frame_bytes}
        views.append(view)
        view_index = len(views) - 1
        timed = {"immutable": True}  # no timed accessor information header
        if update_rate is not None:
            timed["suggestedUpdateRate"] = update_rate
        if header_bytes:
            view["byteOffset"] = header_bytes
            views.append({"buffer": view["buffer"], "byteLength": header_bytes})
            timed["bufferView"] = len(views) - 1
        return accessor(name=name, bufferView=view_index, extensions={"MPEG_accessor_timed": timed},
                        **accessor_kw)

    cpos, cnrm, ccol = cube_mesh_data()
    cube_attrs = {"POSITION": vec_accessor(cpos, "3f", "VEC3", minmax=True),
                  "NORMAL": vec_accessor(cnrm, "3f", "VEC3"),
                  "COLOR_0": vec_accessor(ccol, "3f", "VEC3")}
    qpos, quv, qidx = quad_mesh_data(SCREEN_W, SCREEN_H)
    quad_attrs = {"POSITION": vec_accessor(qpos, "3f", "VEC3", minmax=True),
                  "TEXCOORD_0": vec_accessor(quv, "2f", "VEC2")}
    quad_indices = accessor(bufferView=static_view(struct.pack(f"<{len(qidx)}H", *qidx), ELEMENT_ARRAY_BUFFER),
                            componentType=UNSIGNED_SHORT, count=len(qidx), type="SCALAR")

    # --- Media ---
    PULSE_MEDIA, VIDEO_MEDIA = 0, 1
    media = [
        {"name": "hello_xr grab pulse",
         "autoplay": False,  # played by ACTION_HAPTIC, not at load (G.3 processing model)
         "loop": False,
         "alternatives": [{"mimeType": PULSE_MIME, "uri": PULSE_FILE}]},
        {"name": "hello_xr screen video",
         "autoplay": False,  # "may be controlled by ... interactivity" only when false (Table 4)
         "loop": True,
         "alternatives": [{"mimeType": "video/mp4", "uri": VIDEO_FILE,
                           "tracks": [{"track": VIDEO_TRACK, "codecs": VIDEO_CODECS}]}]},
    ]
    # Haptic: the accessor exposes the HMPG bytes; MPEG_haptic.hapticObjects[0].accessors[0].
    pulse_accessor = timed_chain(PULSE_MEDIA, "hello_xr grab pulse (HMPG bytes)", pulse_size, 2,
                                 {"componentType": UNSIGNED_BYTE, "count": pulse_size, "type": "SCALAR"})
    PULSE_OBJECT = 0
    # Video: one decoded frame = VIDEO_W x VIDEO_H RGB pixels, 8 bits per component, normalized.
    video_accessor = timed_chain(VIDEO_MEDIA, "hello_xr screen video (decoded RGB frames)",
                                 VIDEO_W * VIDEO_H * 3, 3,
                                 {"componentType": UNSIGNED_BYTE, "normalized": True,
                                  "count": VIDEO_W * VIDEO_H, "type": "VEC3"},
                                 tracks=[0], update_rate=float(VIDEO_FPS))

    # --- Nodes ---
    nodes = []

    def node(**kw):
        nodes.append(kw)
        return len(nodes) - 1

    def cube(name, scale, **kw):
        return node(name=name, mesh=0, scale=[scale] * 3, **kw)

    # Root-level cube: the LOCAL space is the glTF scene origin.
    local = cube("Local", WORLD_CUBE)

    # STAGE space: one anchor on the floor trackable, the five stage cubes and the screen under it.
    screen = node(name="VideoScreen", mesh=1, translation=SCREEN_POS)
    stage_children = [
        cube("Stage", WORLD_CUBE),
        cube("StageLeft", WORLD_CUBE, translation=[-2.0, 0.0, -2.0]),
        cube("StageRight", WORLD_CUBE, translation=[2.0, 0.0, -2.0]),
        cube("StageLeftRotated", WORLD_CUBE, translation=[-2.0, 0.5, -2.0], rotation=quat_y(HELLO_XR_ANGLE)),
        cube("StageRightRotated", WORLD_CUBE, translation=[2.0, 0.5, -2.0], rotation=quat_y(-HELLO_XR_ANGLE)),
        screen,
    ]
    stage = node(name="StageAnchor", children=stage_children, extensions={"MPEG_anchor": {"anchor": 0}})

    # VIEW space: head-locked, 2 m in front of the viewer.
    view_cube = cube("ViewFront", WORLD_CUBE, translation=[0.0, 0.0, -2.0])
    view = node(name="ViewerAnchor", children=[view_cube], extensions={"MPEG_anchor": {"anchor": 1}})

    # Hands: a 10 cm cube on each grip pose.
    left_cube = cube("LeftHandCube", HAND_CUBE)
    left = node(name="LeftHandAnchor", children=[left_cube], extensions={"MPEG_anchor": {"anchor": 2}})
    right_cube = cube("RightHandCube", HAND_CUBE)
    right = node(name="RightHandAnchor", children=[right_cube], extensions={"MPEG_anchor": {"anchor": 3}})

    trackables = [
        {"type": TRACKABLE_FLOOR},
        {"type": TRACKABLE_VIEWER},
        {"type": TRACKABLE_CONTROLLER, "path": "/user/hand/left/input/grip/pose"},
        {"type": TRACKABLE_CONTROLLER, "path": "/user/hand/right/input/grip/pose"},
    ]
    # hello_xr only draws a cube when its space is located, hence requiresAnchoring.
    anchors = [{"trackable": i, "requiresAnchoring": True} for i in range(len(trackables))]

    # --- Interactivity ---
    triggers, actions, behaviors = [], [], []

    def add(lst, item):
        lst.append(item)
        return len(lst) - 1

    def behavior(trigger, acts, activation, control=SEQUENTIAL, *, expression=None, **properties):
        # '#n' = index n in the scene triggers array (see spec-defects: the reference is ambiguous).
        trigger_indices = [trigger] if isinstance(trigger, int) else trigger
        behaviors.append({"triggers": trigger_indices, "actions": acts,
                          "triggersCombinationControl": f"#{trigger}" if expression is None else expression,
                          "triggersActivationControl": activation, "actionsControl": control, **properties})

    # Squeeze shrinks the hand cube and pulses the controller; release restores it.
    for side, target, body in (("left", left_cube, BODY_HAND_LEFT), ("right", right_cube, BODY_HAND_RIGHT)):
        t = add(triggers, {"type": TRIGGER_USER_INPUT,
                           "userInputDescription": f"/user/hand/{side}/input/squeeze/value",
                           "nodes": [target]})
        squeeze = add(actions, {"type": ACTION_TRANSFORM, "nodes": [target],
                                "transform": scale_matrix(HAND_CUBE * HAND_SQUEEZED)})
        # Property names follow the text (Tables 44-45, camelCase); the Annex A schemas use
        # snake_case and can't validate any instance (defect 23090-9).
        pulse = add(actions, {"type": ACTION_HAPTIC, "hapticActionNodes": [{
            "node": target,
            "hapticObject": PULSE_OBJECT,
            "actionLocation": body,
            "hapticActionMedias": [{
                "mediaIndex": 0,  # index in hapticObjects[PULSE_OBJECT].accessors (23090-10)
                "perceptionIndices": [0],
                "hapticModality": [HAPTIC_MODALITY_VIBROTACTILE],
                "hapticControl": HAPTIC_PLAY,
                "loop": False}]}]})
        release = add(actions, {"type": ACTION_TRANSFORM, "nodes": [target], "transform": scale_matrix(HAND_CUBE)})
        behavior(t, [squeeze, pulse], TRIGGER_ACTIVATE_EACH_ENTER, PARALLEL)
        behavior(t, [release], TRIGGER_ACTIVATE_EACH_EXIT)

    # Right-hand A plays the video, B pauses it. A button press concerns no node, so these
    # triggers have no `nodes` (optional for TRIGGER_USER_INPUT).
    for button, control in (("a", MEDIA_PLAY), ("b", MEDIA_PAUSE)):
        t = add(triggers, {"type": TRIGGER_USER_INPUT, "userInputDescription": f"/user/hand/right/input/{button}/click"})
        behavior(t, [add(actions, {"type": ACTION_MEDIA, "media": VIDEO_MEDIA, "mediaControl": control})],
                 TRIGGER_ACTIVATE_EACH_ENTER)

    gltf = {
        "asset": {"version": "2.0", "generator": "make_hello_xr_gltf.py (Electric Maple)",
                  "extras": {"source": "OpenXR hello_xr scene", "spec": "ISO/IEC 23090-14:2025"}},
        "extensionsUsed": ["MPEG_anchor", "MPEG_scene_interactivity", "MPEG_media", "MPEG_buffer_circular",
                           "MPEG_accessor_timed", "MPEG_haptic", "MPEG_texture_video", "KHR_materials_unlit"],
        "extensions": {
            "MPEG_anchor": {"trackables": trackables, "anchors": anchors},
            "MPEG_media": {"media": media},
            "MPEG_haptic": {"hapticObjects": [{"accessors": [pulse_accessor]}]},
        },
        "scene": 0,
        "scenes": [{"name": "hello_xr", "nodes": [local, stage, view, left, right],
                    "extensions": {"MPEG_scene_interactivity": {
                        "triggers": triggers, "actions": actions, "behaviors": behaviors}}}],
        "nodes": nodes,
        "meshes": [
            {"name": "Cube", "primitives": [{"attributes": cube_attrs, "material": 0, "mode": 4}]},
            {"name": "Screen", "primitives": [{"attributes": quad_attrs, "indices": quad_indices,
                                               "material": 1, "mode": 4}]},
        ],
        "materials": [
            {"name": "VertexColorUnlit",
             "pbrMetallicRoughness": {"baseColorFactor": [1, 1, 1, 1], "metallicFactor": 0.0, "roughnessFactor": 1.0},
             "extensions": {"KHR_materials_unlit": {}}},
            {"name": "VideoScreenUnlit",
             "pbrMetallicRoughness": {"baseColorTexture": {"index": 0}, "metallicFactor": 0.0, "roughnessFactor": 1.0},
             "extensions": {"KHR_materials_unlit": {}}},
        ],
        "textures": [{"name": "VideoScreen", "sampler": 0, "source": 0,  # source = poster (fallback)
                      "extensions": {"MPEG_texture_video": {"accessor": video_accessor, "width": VIDEO_W,
                                                            "height": VIDEO_H, "format": "RGB"}}}],
        "images": [{"name": "VideoScreenPoster", "uri": VIDEO_POSTER, "mimeType": "image/png"}],
        "samplers": [{"magFilter": LINEAR, "minFilter": LINEAR, "wrapS": CLAMP_TO_EDGE, "wrapT": CLAMP_TO_EDGE}],
        "accessors": accessors,
        "bufferViews": views,
        "buffers": buffers,
    }
    if variant is not None:
        gltf["scenes"][0]["name"] = f"hello_xr_{variant}"
        VARIANTS[variant](gltf, SceneTools(add, behavior, cube, node, timed_chain, vec_accessor))
    buffers[0] = {"byteLength": len(blob),
                  "uri": "data:application/octet-stream;base64," + base64.b64encode(bytes(blob)).decode()}
    return gltf


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Generate the hello_xr reference scene or a variant.")
    parser.add_argument("--variant", choices=sorted(VARIANTS) if VARIANTS else None, metavar="NAME")
    parser.add_argument("output", nargs="?")
    args = parser.parse_args()
    if args.variant is not None and args.variant not in VARIANTS:
        parser.error(f"unknown variant: {args.variant}")
    default_name = "hello_xr" if args.variant is None else f"hello_xr_{args.variant}"
    out = args.output or f"{default_name}.gltf"
    pulse = os.path.join(os.path.dirname(os.path.abspath(out)), PULSE_FILE)
    with open(out, "w") as f:
        json.dump(build(os.path.getsize(pulse), args.variant), f, indent=2)
        f.write("\n")
    print(f"wrote {out}")
