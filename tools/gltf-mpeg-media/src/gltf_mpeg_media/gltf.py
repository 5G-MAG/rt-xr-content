"""Minimal raw-dict glTF editing helpers.

The document is kept as plain JSON so extensions this tool does not know about
(MPEG_anchor, MPEG_node_interactivity, ...) are preserved untouched.
"""

import json

MPEG_MEDIA = "MPEG_media"
MPEG_BUFFER_CIRCULAR = "MPEG_buffer_circular"
MPEG_ACCESSOR_TIMED = "MPEG_accessor_timed"
MPEG_TEXTURE_VIDEO = "MPEG_texture_video"
MPEG_AUDIO_SPATIAL = "MPEG_audio_spatial"
MPEG_ANIMATION_TIMING = "MPEG_animation_timing"
MPEG_LIGHTS_PUNCTUAL = "MPEG_lights_punctual"
MPEG_LIGHTS_TEXTURE_BASED = "MPEG_lights_texture_based"
MPEG_VIEWPORT_RECOMMENDED = "MPEG_viewport_recommended"
MPEG_SCENE_DYNAMIC = "MPEG_scene_dynamic"
KHR_LIGHTS_PUNCTUAL = "KHR_lights_punctual"

CHAIN_EXTENSIONS = [MPEG_MEDIA, MPEG_BUFFER_CIRCULAR, MPEG_ACCESSOR_TIMED, MPEG_TEXTURE_VIDEO, MPEG_AUDIO_SPATIAL,
                    MPEG_ANIMATION_TIMING, MPEG_LIGHTS_PUNCTUAL, MPEG_LIGHTS_TEXTURE_BASED, MPEG_VIEWPORT_RECOMMENDED,
                    MPEG_SCENE_DYNAMIC]


class GltfError(Exception):
    pass


def load(path):
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def save(gltf, path):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(gltf, f, indent=2)
        f.write("\n")


def append(gltf, key, obj):
    items = gltf.setdefault(key, [])
    items.append(obj)
    return len(items) - 1


def ext(obj, name):
    return obj.get("extensions", {}).get(name)


def set_ext(obj, name, value):
    obj.setdefault("extensions", {})[name] = value


def del_ext(obj, name):
    exts = obj.get("extensions")
    if exts and name in exts:
        del exts[name]
        if not exts:
            del obj["extensions"]


def find_by_name(gltf, key, name):
    matches = [i for i, o in enumerate(gltf.get(key, [])) if o.get("name") == name]
    if not matches:
        available = sorted({o.get("name") for o in gltf.get(key, []) if o.get("name")})
        raise GltfError(f"no {key[:-1]} named '{name}' (available: {', '.join(available) or 'none'})")
    if len(matches) > 1:
        raise GltfError(f"{len(matches)} {key} are named '{name}', names must be unique")
    return matches[0]


def use_extension(gltf, name, required=False):
    used = gltf.setdefault("extensionsUsed", [])
    if name not in used:
        used.append(name)
    if required:
        req = gltf.setdefault("extensionsRequired", [])
        if name not in req:
            req.append(name)


def _walk_extensions(obj, found):
    if isinstance(obj, dict):
        for k, v in obj.items():
            if k == "extensions" and isinstance(v, dict):
                found.update(v.keys())
            _walk_extensions(v, found)
    elif isinstance(obj, list):
        for v in obj:
            _walk_extensions(v, found)


def prune_extension_lists(gltf, names):
    """Drop `names` from extensionsUsed/Required when no object uses them anymore."""
    present = set()
    _walk_extensions(gltf, present)
    for key in ("extensionsUsed", "extensionsRequired"):
        if key in gltf:
            gltf[key] = [e for e in gltf[key] if e in present or e not in names]
            if not gltf[key]:
                del gltf[key]


# ---------------------------------------------------------------------------
# reference traversal, used to re-index after removing objects
# ---------------------------------------------------------------------------

def _audio_spatial_holders(gltf):
    for key in ("nodes", "scenes", "cameras"):
        for o in gltf.get(key, []):
            a = ext(o, MPEG_AUDIO_SPATIAL)
            if a:
                yield a


# MPEG_viewport_recommended (5.5.1, Table 19): its timed accessors
VIEWPORT_ACCESSORS = ("translation", "rotation", "parameters")

# MPEG_lights_punctual (8.4.2.2): the timed accessors of a light
LIGHT_ACCESSORS = ("color_accessor", "intensity_accessor", "range_accessor")

# MPEG_lights_texture_based (8.4.2.1, Table 56): the timed accessors of a light
TEXTURE_LIGHT_ACCESSORS = ("rotationAccessor", "intensityAccessor", "irradianceAccessor")


def _texture_lights(gltf):
    e = ext(gltf, MPEG_LIGHTS_TEXTURE_BASED)
    return e.get("lights", []) if e else []


def _punctual_lights(gltf):
    """The lights of MPEG_lights_punctual: the items of its lights array (JSON schema A.16), or the extension
    object itself in the flat form of Table 58."""
    e = ext(gltf, MPEG_LIGHTS_PUNCTUAL)
    if not e:
        return
    if "light" in e:
        yield e
    yield from e.get("lights", [])


def references(gltf, kind):
    """Yield (container, key) pairs where container[key] is an index into gltf[kind]."""
    if kind == "buffers":
        for bv in gltf.get("bufferViews", []):
            yield bv, "buffer"
    elif kind == "bufferViews":
        for a in gltf.get("accessors", []):
            if "bufferView" in a:
                yield a, "bufferView"
            for part in ("indices", "values"):
                p = a.get("sparse", {}).get(part)
                if p and "bufferView" in p:
                    yield p, "bufferView"
            timed = ext(a, MPEG_ACCESSOR_TIMED)
            if timed and "bufferView" in timed:
                yield timed, "bufferView"
        for img in gltf.get("images", []):
            if "bufferView" in img:
                yield img, "bufferView"
    elif kind == "accessors":
        for mesh in gltf.get("meshes", []):
            for prim in mesh.get("primitives", []):
                for attr in prim.get("attributes", {}):
                    yield prim["attributes"], attr
                if "indices" in prim:
                    yield prim, "indices"
                for target in prim.get("targets", []):
                    for attr in target:
                        yield target, attr
        for anim in gltf.get("animations", []):
            for s in anim.get("samplers", []):
                yield s, "input"
                yield s, "output"
        for skin in gltf.get("skins", []):
            if "inverseBindMatrices" in skin:
                yield skin, "inverseBindMatrices"
        for tex in gltf.get("textures", []):
            video = ext(tex, MPEG_TEXTURE_VIDEO)
            if video and "accessor" in video:
                yield video, "accessor"
        for a in _audio_spatial_holders(gltf):
            for src in a.get("sources", []):
                for i in range(len(src.get("accessors", []))):
                    yield src["accessors"], i
        for scene in gltf.get("scenes", []):
            timing = ext(scene, MPEG_ANIMATION_TIMING)
            if timing and "accessor" in timing:
                yield timing, "accessor"
        for scene in gltf.get("scenes", []):
            viewport = ext(scene, MPEG_VIEWPORT_RECOMMENDED)
            for key in VIEWPORT_ACCESSORS:
                if viewport and key in viewport:
                    yield viewport, key
        for light in _punctual_lights(gltf):
            for key in LIGHT_ACCESSORS:
                if key in light:
                    yield light, key
        for light in _texture_lights(gltf):
            for key in TEXTURE_LIGHT_ACCESSORS:
                if key in light:
                    yield light, key
    elif kind == "textures":
        for m in gltf.get("materials", []):
            yield from _texture_infos(m)
        for light in _texture_lights(gltf):
            for i in range(len(light.get("specularImages", []))):
                yield light["specularImages"], i
    else:
        raise ValueError(kind)


def _texture_infos(obj):
    if isinstance(obj, dict):
        for k, v in obj.items():
            if k.endswith("Texture") and isinstance(v, dict) and "index" in v:
                yield v, "index"
            else:
                yield from _texture_infos(v)
    elif isinstance(obj, list):
        for v in obj:
            yield from _texture_infos(v)


def remove(gltf, kind, indices):
    """Remove gltf[kind][i] for i in `indices` and re-index every reference.

    Raises GltfError if a remaining object still references a removed one.
    """
    indices = set(indices)
    if not indices:
        return
    items = gltf.get(kind, [])
    mapping, n = {}, 0
    for i in range(len(items)):
        if i not in indices:
            mapping[i] = n
            n += 1
    refs = list(references(gltf, kind))
    for container, key in refs:
        if container[key] in indices:
            raise GltfError(f"cannot remove {kind}[{container[key]}]: still referenced")
    for container, key in refs:
        container[key] = mapping[container[key]]
    gltf[kind] = [o for i, o in enumerate(items) if i not in indices]
    if not gltf[kind]:
        del gltf[kind]


def remove_texture_refs(gltf, texture_index):
    """Remove material texture slots pointing at `texture_index`."""
    def walk(obj):
        if isinstance(obj, dict):
            for k in list(obj.keys()):
                v = obj[k]
                if k.endswith("Texture") and isinstance(v, dict) and v.get("index") == texture_index:
                    del obj[k]
                else:
                    walk(v)
        elif isinstance(obj, list):
            for v in obj:
                walk(v)
    for m in gltf.get("materials", []):
        walk(m)
