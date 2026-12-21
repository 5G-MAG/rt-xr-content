"""Build the MPEG-I Scene Description media chain (ISO/IEC 23090-14):

    MPEG_media.media[m]
      <- buffers[b]      MPEG_buffer_circular {media: m, tracks: [t], count}
      <- bufferViews     [timed accessor header] + frame data, per buffer frame
      <- accessors[a]    MPEG_accessor_timed {immutable, suggestedUpdateRate[, bufferView: header]}
      <- textures[x]     MPEG_texture_video {accessor: a, width, height, format}
       | nodes[n]        MPEG_audio_spatial.sources[] {accessors: [a], ...}
       | scenes[s]       MPEG_animation_timing {accessor: a}        (timed metadata track 'glat')
       | (file)          MPEG_lights_punctual.lights[] {light, nature, color_accessor: a, ...}   (tracks 'tacc')
       | (file)          MPEG_lights_texture_based.lights[] {irradianceAccessor: a, ..., specularImages: [x]}
                         (tracks 'tacc'; the scene lists the light)
       | scenes[s]       MPEG_viewport_recommended {translation: a, rotation: a, parameters: a}  (tracks 'tacc')
    MPEG_media.media[m] <- scenes[s] MPEG_scene_dynamic {media: m, track: t}  (track 'mett', no buffer)
"""

import logging

from . import gltf as G
from .header import (BYTE, FLOAT, SHORT, UNSIGNED_BYTE, UNSIGNED_INT, UNSIGNED_SHORT, element_size,
                     header_size)
from .model import AUDIO, METADATA, VIDEO, ProbeError

DEFAULT_UPDATE_RATE = 25.0

VIDEO_FORMATS = {
    "RED": "SCALAR",
    "GREEN": "SCALAR",
    "BLUE": "SCALAR",
    "DEPTH_COMPONENT": "SCALAR",
    "RG": "VEC2",
    "RGB": "VEC3",
    "BGR": "VEC3",
    "RGBA": "VEC4",
    "BGRA": "VEC4",
}

TEXTURE_SLOTS = ("baseColorTexture", "emissiveTexture")

# Table 58 and JSON schema A.16
LIGHT_NATURES = ("PHYSICAL", "VIRTUAL", "PHYSICAL_VIRTUAL", "UNSPECIFIED")

# Table 56
LIGHT_PROJECTIONS = ("EQUIRECTANGULAR", "CUBEMAP")

COMPONENT_TYPES = {
    "BYTE": BYTE,
    "UNSIGNED_BYTE": UNSIGNED_BYTE,
    "SHORT": SHORT,
    "UNSIGNED_SHORT": UNSIGNED_SHORT,
    "UNSIGNED_INT": UNSIGNED_INT,
    "FLOAT": FLOAT,
}

LINEAR = 9729


def _align(n, a=4):
    return (n + a - 1) // a * a


class Packager:
    def __init__(self, gltf, count=2, required=False, normalized=False):
        if count < 2:
            raise ValueError("circular buffer count must be >= 2")
        self.gltf = gltf
        self.count = count
        self.required = required
        self.normalized = normalized
        # media index -> list of MediaInfo (one per alternative)
        self.media_info = {}

    def _use(self, name):
        G.use_extension(self.gltf, name, self.required)

    # -- media ---------------------------------------------------------------

    def add_media(self, alternatives, name=None, autoplay=True, loop=False, autoplay_group=None,
                  start_time=None, start_time_offset=None, end_time_offset=None, controls=None):
        if not alternatives:
            raise ValueError("at least one alternative is required")
        if autoplay and start_time is not None:
            raise ValueError("startTime shall not be present when autoplay is true")
        if autoplay_group is not None and not autoplay:
            raise ValueError("autoplayGroup requires autoplay")
        item = {}
        if name:
            item["name"] = name
        for key, value in (("startTime", start_time), ("startTimeOffset", start_time_offset),
                           ("endTimeOffset", end_time_offset), ("autoplayGroup", autoplay_group),
                           ("controls", controls)):
            if value is not None:
                item[key] = value
        item["autoplay"] = bool(autoplay)
        item["loop"] = bool(loop)
        item["alternatives"] = [a.to_alternative() for a in alternatives]

        exts = self.gltf.setdefault("extensions", {})
        media = exts.setdefault(G.MPEG_MEDIA, {}).setdefault("media", [])
        media.append(item)
        self._use(G.MPEG_MEDIA)
        index = len(media) - 1
        self.media_info[index] = list(alternatives)
        return index

    def _select_track(self, media_index, kind, track_index):
        """Pick a track index valid in every alternative; return (index, [TrackInfo per alternative])."""
        alternatives = self.media_info[media_index]
        index, _ = alternatives[0].track(kind, track_index)
        tracks = []
        for alt in alternatives:
            try:
                _, t = alt.track(kind, index)
            except ProbeError as e:
                raise ProbeError(f"track {index} must be a {kind} track in every alternative: {e}")
            tracks.append(t)
        return index, tracks

    # -- buffer / bufferView / accessor ---------------------------------------

    def _timed_accessor(self, media_index, track_index, component_type, accessor_type, count,
                        update_rate, with_header, label):
        data_size = element_size(component_type, accessor_type) * count
        hdr_size = header_size(component_type, accessor_type) if with_header else 0
        data_offset = _align(hdr_size) if with_header else 0
        frame_size = data_offset + data_size

        buffer = G.append(self.gltf, "buffers", {
            "name": f"{label}.buffer",
            "byteLength": frame_size * self.count,
            "extensions": {G.MPEG_BUFFER_CIRCULAR: {
                "count": self.count,
                "media": media_index,
                "tracks": [track_index],
            }},
        })
        self._use(G.MPEG_BUFFER_CIRCULAR)

        timed = {"immutable": True, "suggestedUpdateRate": update_rate}
        if with_header:
            timed["bufferView"] = G.append(self.gltf, "bufferViews", {
                "name": f"{label}.header",
                "buffer": buffer,
                "byteOffset": 0,
                "byteLength": hdr_size,
            })
        data_view = G.append(self.gltf, "bufferViews", {
            "name": f"{label}.frame",
            "buffer": buffer,
            "byteOffset": data_offset,
            "byteLength": data_size,
        })
        accessor = G.append(self.gltf, "accessors", {
            "name": label,
            "bufferView": data_view,
            "byteOffset": 0,
            "componentType": component_type,
            "normalized": self.normalized if component_type != FLOAT else False,
            "count": count,
            "type": accessor_type,
            "extensions": {G.MPEG_ACCESSOR_TIMED: timed},
        })
        self._use(G.MPEG_ACCESSOR_TIMED)
        return accessor

    # -- video ---------------------------------------------------------------

    def bind_video(self, media_index, material, track=None, slot="baseColorTexture", fmt="RGB",
                   header=False, poster=None, width=None, height=None, fps=None, name=None):
        """Create a video texture for `media_index` and assign it to `material` (name or index).

        With `material` None, the texture is not assigned to a material (e.g. the specular image of
        MPEG_lights_texture_based); `name` names it. Returns the texture index."""
        if fmt not in VIDEO_FORMATS:
            raise ValueError(f"unsupported video format {fmt} (expected one of {', '.join(VIDEO_FORMATS)})")
        if slot not in TEXTURE_SLOTS:
            raise ValueError(f"unsupported texture slot {slot} (expected one of {', '.join(TEXTURE_SLOTS)})")
        mat_index = None if material is None else \
            material if isinstance(material, int) else G.find_by_name(self.gltf, "materials", material)
        track_index, tracks = self._select_track(media_index, VIDEO, track)

        # width / height are the maximum dimensions across alternatives
        width = width or max((t.width or 0) for t in tracks)
        height = height or max((t.height or 0) for t in tracks)
        if not width or not height:
            raise ProbeError("video width/height unknown, pass them explicitly")
        rates = [t.fps for t in tracks if t.fps]
        rate = fps or (max(rates) if rates else None)
        if rate is None:
            logging.warning(f"media {media_index}: frame rate unknown, using {DEFAULT_UPDATE_RATE}")
            rate = DEFAULT_UPDATE_RATE

        accessor_type = VIDEO_FORMATS[fmt]
        label = f"{self._media_label(media_index)}.video"
        accessor = self._timed_accessor(media_index, track_index, UNSIGNED_BYTE, accessor_type,
                                        width * height, rate, header, label)

        if mat_index is None:
            texture = {"name": name or label}
            if poster:
                texture["source"] = G.append(self.gltf, "images", {"uri": poster, "mimeType": _image_mime(poster)})
            texture["sampler"] = self._linear_sampler()
            G.set_ext(texture, G.MPEG_TEXTURE_VIDEO, {"accessor": accessor, "width": width, "height": height,
                                                     "format": fmt})
            self._use(G.MPEG_TEXTURE_VIDEO)
            return G.append(self.gltf, "textures", texture)

        mat = self.gltf["materials"][mat_index]
        holder = mat.setdefault("pbrMetallicRoughness", {}) if slot == "baseColorTexture" else mat
        info = holder.get(slot, {})

        # the existing texture's image and sampler stay as fallback for players without video support:
        # reuse it in place when this slot is its only user, otherwise copy it
        previous = info.get("index")
        if previous is not None and self._texture_users(previous) == 1 \
                and G.ext(self.gltf["textures"][previous], G.MPEG_TEXTURE_VIDEO) is None:
            tex_index = previous
            texture = self.gltf["textures"][previous]
        else:
            texture = {"name": label}
            if previous is not None:
                for key in ("sampler", "source"):
                    if key in self.gltf["textures"][previous]:
                        texture[key] = self.gltf["textures"][previous][key]
            tex_index = G.append(self.gltf, "textures", texture)
        if poster:
            texture["source"] = G.append(self.gltf, "images", {"uri": poster, "mimeType": _image_mime(poster)})
        if "sampler" not in texture:
            texture["sampler"] = G.append(self.gltf, "samplers", {"magFilter": LINEAR, "minFilter": LINEAR})
        G.set_ext(texture, G.MPEG_TEXTURE_VIDEO, {
            "accessor": accessor,
            "width": width,
            "height": height,
            "format": fmt,
        })
        self._use(G.MPEG_TEXTURE_VIDEO)

        info = dict(info)
        info["index"] = tex_index
        holder[slot] = info
        if slot == "emissiveTexture" and "emissiveFactor" not in mat:
            mat["emissiveFactor"] = [1.0, 1.0, 1.0]
        return tex_index

    # -- audio ---------------------------------------------------------------

    def bind_audio(self, media_index, node, track=None, frame_samples=1024, header=True,
                   sample_rate=None, attenuation="linearDistance", attenuation_parameters=None,
                   reference_distance=1.0, pregain=None):
        """Create an MPEG_audio_spatial object source on `node` (name or index) fed by `media_index`."""
        node_index = node if isinstance(node, int) else G.find_by_name(self.gltf, "nodes", node)
        track_index, tracks = self._select_track(media_index, AUDIO, track)
        rates = {t.sample_rate for t in tracks if t.sample_rate}
        if sample_rate is None:
            if len(rates) != 1:
                raise ProbeError(f"media {media_index}: cannot determine a single audio sample rate "
                                 f"({sorted(rates) or 'unknown'}), pass it explicitly")
            sample_rate = rates.pop()
        if any((t.channels or 1) > 1 for t in tracks):
            logging.warning(f"media {media_index}: audio track has more than one channel, "
                            f"MPEG_audio_spatial 'Object' sources are mono")

        label = f"{self._media_label(media_index)}.audio"
        accessor = self._timed_accessor(media_index, track_index, FLOAT, "SCALAR", frame_samples,
                                        sample_rate / frame_samples, header, label)

        source = {
            "id": self._next_audio_source_id(),
            "type": "Object",
            "targetSampleRate": sample_rate,
            "accessors": [accessor],
            "attenuation": attenuation,
            "referenceDistance": reference_distance,
        }
        if attenuation_parameters is not None:
            source["attenuationParameters"] = list(attenuation_parameters)
        if pregain is not None:
            source["pregain"] = pregain

        n = self.gltf["nodes"][node_index]
        spatial = n.setdefault("extensions", {}).setdefault(G.MPEG_AUDIO_SPATIAL, {})
        spatial.setdefault("sources", []).append(source)
        self._use(G.MPEG_AUDIO_SPATIAL)
        return source["id"]

    # -- timed metadata ----------------------------------------------------------

    def bind_metadata(self, media_index, count, track=None, component_type="BYTE", accessor_type="SCALAR",
                      header=True, update_rate=None, label=None):
        """Create a timed accessor fed by a timed metadata track of `media_index`; return its index.

        `count` is the number of accessor elements a buffer frame holds: at least the largest sample of the
        track, in elements (for BYTE SCALAR, its size in bytes). With `header`, each frame carries the timed
        accessor information header, whose `count` gives the size of each sample.
        """
        if component_type not in COMPONENT_TYPES:
            raise ValueError(f"unknown componentType {component_type} (expected one of {', '.join(COMPONENT_TYPES)})")
        if count is None or int(count) < 1:
            raise ValueError("a metadata binding needs 'count': the largest sample of the track, in accessor elements "
                             "(the package command prints it)")
        track_index, _ = self._select_track(media_index, METADATA, track)
        label = label or f"{self._media_label(media_index)}.metadata[{track_index}]"
        return self._timed_accessor(media_index, track_index, COMPONENT_TYPES[component_type], accessor_type,
                                    int(count), update_rate or DEFAULT_UPDATE_RATE, header, label)

    def bind_animation_timing(self, media_index, count, scene=None, track=None, header=True, update_rate=None):
        """MPEG_animation_timing (5.5.2) on `scene` (index, name, or the default scene), fed by a 'glat' track."""
        scene_index = self._scene_index(scene)
        _, tracks = self._select_track(media_index, METADATA, track)
        entries = {t.codecs for t in tracks}
        if entries != {"glat"}:
            raise ProbeError(f"media {media_index}: MPEG_animation_timing needs a 'glat' track, found {sorted(entries)}")
        scene_obj = self.gltf["scenes"][scene_index]
        if G.ext(scene_obj, G.MPEG_ANIMATION_TIMING) is not None:
            raise ValueError(f"scene {scene_index} already has MPEG_animation_timing")
        # 5.5.2.2: the componentType of the accessor shall be BYTE and its type SCALAR
        accessor = self.bind_metadata(media_index, count, track=track, component_type="BYTE",
                                      accessor_type="SCALAR", header=header, update_rate=update_rate,
                                      label=f"{self._media_label(media_index)}.animation_timing")
        G.set_ext(scene_obj, G.MPEG_ANIMATION_TIMING, {"accessor": accessor})
        self._use(G.MPEG_ANIMATION_TIMING)
        return accessor

    def bind_light_punctual(self, light, nature="VIRTUAL", color=None, intensity=None, range_=None, header=True,
                            update_rate=None):
        """Add a light to MPEG_lights_punctual (8.4.2.2), in the lights array of the JSON schema (A.16).

        `light` is the index or name of a KHR_lights_punctual light. `color`, `intensity` and `range_` are each None
        (the KHR value stays constant) or (media index, track index) of a float timed metadata track: FLOAT VEC3 for
        the color, FLOAT SCALAR for the intensity and the range. Each gets its own circular buffer and accessor.
        Returns the light entry.
        """
        if nature not in LIGHT_NATURES:
            raise ValueError(f"unknown nature {nature} (expected one of {', '.join(LIGHT_NATURES)})")
        khr = G.ext(self.gltf, G.KHR_LIGHTS_PUNCTUAL) or {}
        lights = khr.get("lights", [])
        if isinstance(light, str):
            names = [i for i, l in enumerate(lights) if l.get("name") == light]
            if len(names) != 1:
                raise ValueError(f"KHR_lights_punctual light '{light}': {len(names)} match(es)")
            light = names[0]
        if not 0 <= light < len(lights):
            raise ValueError(f"KHR_lights_punctual has no light {light}")
        entry = {"light": light, "nature": nature}
        for key, binding, type_ in (("color_accessor", color, "VEC3"), ("intensity_accessor", intensity, "SCALAR"),
                                    ("range_accessor", range_, "SCALAR")):
            if binding is None:
                continue
            media_index, track = binding
            entry[key] = self.bind_metadata(media_index, 1, track=track, component_type="FLOAT", accessor_type=type_,
                                            header=header, update_rate=update_rate,
                                            label=f"MPEG_lights_punctual.light[{light}].{key}")
        exts = self.gltf.setdefault("extensions", {})
        exts.setdefault(G.MPEG_LIGHTS_PUNCTUAL, {}).setdefault("lights", []).append(entry)
        self._use(G.MPEG_LIGHTS_PUNCTUAL)
        return entry

    def bind_light_texture_based(self, specular_images, irradiance, intensity=None, rotation=None, scene=None,
                                 name=None, nature=None, position=None, projection=None, header=True,
                                 update_rate=None):
        """Add an image-based light to MPEG_lights_texture_based (8.4.2.1) and list it on `scene` (Table 57).

        `specular_images` is a list of 1 or 6 texture indices or names (Table 56): a video texture made with
        `bind_video(..., material=None)`, or a still texture. `irradiance` is (media index, track index) of a float
        track of 27 values per sample (9 RGB coefficients, FLOAT VEC3, 9 elements); it is mandatory. `intensity`
        (FLOAT SCALAR) and `rotation` (FLOAT VEC4, unit quaternion x, y, z, w) are None or (media index, track
        index). `nature` (Table 56 default PHYSICAL) and `projection` (default EQUIRECTANGULAR) are written only when
        given. Returns the index of the light in the lights array.
        """
        textures = self.gltf.get("textures", [])
        images = []
        for t in specular_images:
            index = t if isinstance(t, int) else G.find_by_name(self.gltf, "textures", t)
            if not 0 <= index < len(textures):
                raise ValueError(f"texture {t} does not exist")
            images.append(index)
        if len(images) not in (1, 6):
            raise ValueError("specularImages has 1 or 6 items (Table 56)")
        if projection is not None and projection not in LIGHT_PROJECTIONS:
            raise ValueError(f"unknown projection {projection} (expected one of {', '.join(LIGHT_PROJECTIONS)})")
        if len(images) == 6 and projection != "CUBEMAP":
            raise ValueError("six specular images need the CUBEMAP projection (Table 56)")
        if nature is not None and nature not in LIGHT_NATURES:
            raise ValueError(f"unknown nature {nature} (expected one of {', '.join(LIGHT_NATURES)})")
        if irradiance is None:
            raise ValueError("irradianceAccessor is mandatory (Table 56)")
        if position is not None and len(position) != 3:
            raise ValueError("position has 3 values")
        scene_index = self._scene_index(scene)

        exts = self.gltf.setdefault("extensions", {})
        lights = exts.setdefault(G.MPEG_LIGHTS_TEXTURE_BASED, {}).setdefault("lights", [])
        light_index = len(lights)
        entry = {}
        if name:
            entry["name"] = name
        if nature:
            entry["nature"] = nature
        if position is not None:
            entry["position"] = [float(v) for v in position]
        if projection:
            entry["projection"] = projection
        for key, binding, accessor_type, count in (("rotationAccessor", rotation, "VEC4", 1),
                                                   ("intensityAccessor", intensity, "SCALAR", 1),
                                                   ("irradianceAccessor", irradiance, "VEC3", 9)):
            if binding is None:
                continue
            media_index, track = binding
            entry[key] = self.bind_metadata(media_index, count, track=track, component_type="FLOAT",
                                            accessor_type=accessor_type, header=header, update_rate=update_rate,
                                            label=f"MPEG_lights_texture_based.lights[{light_index}].{key}")
        entry["specularImages"] = images
        lights.append(entry)
        scene_ext = self.gltf["scenes"][scene_index].setdefault("extensions", {})
        scene_ext.setdefault(G.MPEG_LIGHTS_TEXTURE_BASED, {}).setdefault("light", []).append(light_index)
        self._use(G.MPEG_LIGHTS_TEXTURE_BASED)
        return light_index

    def bind_viewport_recommended(self, scene=None, name=None, type_=None, translation=None, rotation=None,
                                  parameters=None, header=True, update_rate=None):
        """MPEG_viewport_recommended (5.5.1) on `scene` (index, name, or the default scene).

        `translation` (FLOAT VEC3), `rotation` (FLOAT VEC4, unit quaternion x, y, z, w) and `parameters` (FLOAT VEC4:
        aspectRatio, yfov, zfar, znear for a perspective camera; xmag, ymag, zfar, znear for an orthographic one) are
        each None or (media index, track index) of a float timed metadata track. `type_` is "perspective" or
        "orthographic"; Table 19 defaults it to perspective. Returns the extension object.
        """
        if type_ is not None and type_ not in ("perspective", "orthographic"):
            raise ValueError(f"unknown camera type {type_} (expected perspective or orthographic)")
        if translation is None and rotation is None and parameters is None:
            raise ValueError("MPEG_viewport_recommended needs at least one of translation, rotation, parameters")
        scene_index = self._scene_index(scene)
        scene_obj = self.gltf["scenes"][scene_index]
        if G.ext(scene_obj, G.MPEG_VIEWPORT_RECOMMENDED) is not None:
            raise ValueError(f"scene {scene_index} already has MPEG_viewport_recommended")
        viewport = {}
        if name:
            viewport["name"] = name
        if type_:
            viewport["type"] = type_
        for key, binding, accessor_type in (("translation", translation, "VEC3"), ("rotation", rotation, "VEC4"),
                                            ("parameters", parameters, "VEC4")):
            if binding is None:
                continue
            media_index, track = binding
            viewport[key] = self.bind_metadata(media_index, 1, track=track, component_type="FLOAT",
                                               accessor_type=accessor_type, header=header, update_rate=update_rate,
                                               label=f"MPEG_viewport_recommended.{key}")
        G.set_ext(scene_obj, G.MPEG_VIEWPORT_RECOMMENDED, viewport)
        self._use(G.MPEG_VIEWPORT_RECOMMENDED)
        return viewport

    def bind_scene_dynamic(self, media_index, scene=None, track=None):
        """MPEG_scene_dynamic (5.2.4) on `scene` (index, name, or the default scene): the scene updates of a 'mett'
        track of `media_index`. The media is processed by the Presentation Engine: no circular buffer or accessor.
        `track` is the index of the track in the media's track list (Table 10); by default the first metadata track,
        and it is written only when the media has several tracks. Returns the extension object."""
        scene_index = self._scene_index(scene)
        track_index, tracks = self._select_track(media_index, METADATA, track)
        entries = {t.codecs for t in tracks}
        if entries != {"mett"}:
            raise ProbeError(f"media {media_index}: MPEG_scene_dynamic needs a 'mett' track, found {sorted(entries)}")
        scene_obj = self.gltf["scenes"][scene_index]
        if G.ext(scene_obj, G.MPEG_SCENE_DYNAMIC) is not None:
            raise ValueError(f"scene {scene_index} already has MPEG_scene_dynamic")
        ext = {"media": media_index}
        if track is not None or len(self.media_info[media_index][0].tracks) > 1:
            ext["track"] = track_index
        G.set_ext(scene_obj, G.MPEG_SCENE_DYNAMIC, ext)
        self._use(G.MPEG_SCENE_DYNAMIC)
        return ext

    def _scene_index(self, scene):
        scenes = self.gltf.get("scenes", [])
        if not scenes:
            raise ValueError("the glTF has no scene")
        if scene is None:
            return self.gltf.get("scene", 0)
        if isinstance(scene, int):
            if not 0 <= scene < len(scenes):
                raise ValueError(f"scene {scene} does not exist")
            return scene
        return G.find_by_name(self.gltf, "scenes", scene)

    def _linear_sampler(self):
        linear = {"magFilter": LINEAR, "minFilter": LINEAR}
        for i, sampler in enumerate(self.gltf.get("samplers", [])):
            if sampler == linear:
                return i
        return G.append(self.gltf, "samplers", linear)

    def _texture_users(self, texture_index):
        return sum(1 for c, k in G.references(self.gltf, "textures") if c[k] == texture_index)

    def _next_audio_source_id(self):
        ids = [s.get("id", -1) for a in G._audio_spatial_holders(self.gltf) for s in a.get("sources", [])]
        return max(ids, default=-1) + 1

    def _media_label(self, media_index):
        item = self.gltf["extensions"][G.MPEG_MEDIA]["media"][media_index]
        return item.get("name") or f"MPEG_media.media[{media_index}]"


def _image_mime(uri):
    lower = uri.lower()
    if lower.endswith((".jpg", ".jpeg")):
        return "image/jpeg"
    if lower.endswith(".webp"):
        return "image/webp"
    return "image/png"


def strip(gltf):
    """Remove every MPEG media chain object, keeping fallback textures and other extensions."""
    for scene in gltf.get("scenes", []):
        G.del_ext(scene, G.MPEG_ANIMATION_TIMING)
        G.del_ext(scene, G.MPEG_SCENE_DYNAMIC)
    G.del_ext(gltf, G.MPEG_LIGHTS_PUNCTUAL)
    G.del_ext(gltf, G.MPEG_LIGHTS_TEXTURE_BASED)
    for scene in gltf.get("scenes", []):
        G.del_ext(scene, G.MPEG_LIGHTS_TEXTURE_BASED)
        G.del_ext(scene, G.MPEG_VIEWPORT_RECOMMENDED)
    for key in ("nodes", "scenes", "cameras"):
        for o in gltf.get(key, []):
            spatial = G.ext(o, G.MPEG_AUDIO_SPATIAL)
            if spatial is None:
                continue
            spatial.pop("sources", None)
            if not spatial:
                G.del_ext(o, G.MPEG_AUDIO_SPATIAL)

    removed_textures = []
    for i, tex in enumerate(gltf.get("textures", [])):
        if G.ext(tex, G.MPEG_TEXTURE_VIDEO) is None:
            continue
        G.del_ext(tex, G.MPEG_TEXTURE_VIDEO)
        if "source" not in tex:
            removed_textures.append(i)
    for i in removed_textures:
        G.remove_texture_refs(gltf, i)
    G.remove(gltf, "textures", removed_textures)

    circular = {i for i, b in enumerate(gltf.get("buffers", [])) if G.ext(b, G.MPEG_BUFFER_CIRCULAR) is not None}
    views = {i for i, v in enumerate(gltf.get("bufferViews", [])) if v.get("buffer") in circular}
    accessors = {i for i, a in enumerate(gltf.get("accessors", []))
                 if G.ext(a, G.MPEG_ACCESSOR_TIMED) is not None or a.get("bufferView") in views}
    G.remove(gltf, "accessors", accessors)
    G.remove(gltf, "bufferViews", views)
    G.remove(gltf, "buffers", circular)

    G.del_ext(gltf, G.MPEG_MEDIA)
    G.prune_extension_lists(gltf, G.CHAIN_EXTENSIONS)
    return gltf
