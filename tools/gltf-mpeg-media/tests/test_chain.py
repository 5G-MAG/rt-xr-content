import copy

import pytest

from gltf_mpeg_media import gltf as G
from gltf_mpeg_media.chain import Packager, strip
from gltf_mpeg_media.header import FLOAT, UNSIGNED_BYTE, header_size
from gltf_mpeg_media.model import AUDIO, VIDEO, MediaInfo, ProbeError, TrackInfo


def scene():
    return {
        "asset": {"version": "2.0"},
        "extensionsUsed": ["MPEG_anchor"],
        "scene": 0,
        "scenes": [{"nodes": [0, 1]}],
        "nodes": [{"name": "Screen", "mesh": 0},
                  {"name": "Speaker", "extensions": {"MPEG_anchor": {"anchor": 0}}}],
        "meshes": [{"primitives": [{"attributes": {"POSITION": 0}, "material": 0}]}],
        "materials": [{"name": "Screen", "pbrMetallicRoughness": {"baseColorTexture": {"index": 0, "texCoord": 0}}}],
        "textures": [{"sampler": 0, "source": 0}],
        "images": [{"uri": "poster.png", "mimeType": "image/png"}],
        "samplers": [{"magFilter": 9729, "minFilter": 9729}],
        "accessors": [{"bufferView": 0, "componentType": FLOAT, "count": 3, "type": "VEC3"}],
        "bufferViews": [{"buffer": 0, "byteLength": 36}],
        "buffers": [{"uri": "scene.bin", "byteLength": 36}],
    }


def mp4(uri="av.mp4", w=640, h=360, fps=24.0, ids=("201", "101")):
    return MediaInfo(uri=uri, mime_type="video/mp4", tracks=[
        TrackInfo(VIDEO, ids[0], f"#track_ID={ids[0]}", "avc1.42C01E", width=w, height=h, fps=fps),
        TrackInfo(AUDIO, ids[1], f"#track_ID={ids[1]}", "mp4a.40.2", sample_rate=48000, channels=1),
    ])


def dash(uri="manifest.mpd", w=1280, h=720):
    return MediaInfo(uri=uri, mime_type="application/dash+xml", tracks=[
        TrackInfo(VIDEO, "1", "#track=1", "avc1.640028", width=w, height=h, fps=30.0),
        TrackInfo(AUDIO, "2", "#track=2", "mp4a.40.2", sample_rate=48000, channels=1),
    ])


def test_header_sizes():
    # matches the 32-byte headers produced for audio by the existing exporter
    assert header_size(FLOAT, "SCALAR") == 32
    assert header_size(UNSIGNED_BYTE, "VEC3") == 30
    assert header_size(FLOAT, "SCALAR", immutable=False) == 38


def test_combined_media_video_and_audio():
    g = scene()
    p = Packager(g, count=3, required=True)
    m = p.add_media([mp4()], name="bbb", loop=True)
    tex = p.bind_video(m, "Screen")
    p.bind_audio(m, "Speaker")

    media = g["extensions"]["MPEG_media"]["media"]
    assert media == [{"name": "bbb", "autoplay": True, "loop": True, "alternatives": [{
        "uri": "av.mp4", "mimeType": "video/mp4",
        "tracks": [{"track": "#track_ID=201", "codecs": "avc1.42C01E"},
                   {"track": "#track_ID=101", "codecs": "mp4a.40.2"}]}]}]

    # the material's only texture is reused in place, image and sampler kept as fallback
    assert tex == 0
    assert g["materials"][0]["pbrMetallicRoughness"]["baseColorTexture"] == {"index": 0, "texCoord": 0}
    texture = g["textures"][0]
    assert texture["source"] == 0 and texture["sampler"] == 0
    video = texture["extensions"]["MPEG_texture_video"]
    assert video == {"accessor": 1, "width": 640, "height": 360, "format": "RGB"}

    va = g["accessors"][video["accessor"]]
    assert (va["componentType"], va["type"], va["count"]) == (UNSIGNED_BYTE, "VEC3", 640 * 360)
    assert va["extensions"]["MPEG_accessor_timed"] == {"immutable": True, "suggestedUpdateRate": 24.0}
    vview = g["bufferViews"][va["bufferView"]]
    assert vview["byteLength"] == 640 * 360 * 3
    vbuf = g["buffers"][vview["buffer"]]
    assert vbuf["byteLength"] == 640 * 360 * 3 * 3
    assert vbuf["extensions"]["MPEG_buffer_circular"] == {"count": 3, "media": 0, "tracks": [0]}
    assert "uri" not in vbuf

    (source,) = g["nodes"][1]["extensions"]["MPEG_audio_spatial"]["sources"]
    assert source["id"] == 0 and source["type"] == "Object" and source["targetSampleRate"] == 48000
    aa = g["accessors"][source["accessors"][0]]
    assert (aa["componentType"], aa["type"], aa["count"]) == (FLOAT, "SCALAR", 1024)
    timed = aa["extensions"]["MPEG_accessor_timed"]
    assert timed["suggestedUpdateRate"] == 46.875
    header = g["bufferViews"][timed["bufferView"]]
    data = g["bufferViews"][aa["bufferView"]]
    assert header["buffer"] == data["buffer"]
    assert (header["byteOffset"], header["byteLength"]) == (0, 32)
    assert (data["byteOffset"], data["byteLength"]) == (32, 4096)
    abuf = g["buffers"][data["buffer"]]
    assert abuf["byteLength"] == (32 + 4096) * 3
    assert abuf["extensions"]["MPEG_buffer_circular"]["tracks"] == [1]

    # unrelated extensions preserved, chain extensions declared
    assert g["nodes"][1]["extensions"]["MPEG_anchor"] == {"anchor": 0}
    for name in (G.MPEG_MEDIA, G.MPEG_BUFFER_CIRCULAR, G.MPEG_ACCESSOR_TIMED, G.MPEG_TEXTURE_VIDEO,
                 G.MPEG_AUDIO_SPATIAL):
        assert name in g["extensionsUsed"] and name in g["extensionsRequired"]
    assert "MPEG_anchor" not in g["extensionsRequired"]


def test_video_header_is_aligned():
    g = scene()
    p = Packager(g)
    p.bind_video(p.add_media([mp4()]), "Screen", fmt="RGBA", header=True)
    a = g["accessors"][-1]
    assert a["type"] == "VEC4"
    data = g["bufferViews"][a["bufferView"]]
    header = g["bufferViews"][a["extensions"]["MPEG_accessor_timed"]["bufferView"]]
    assert header["byteLength"] == header_size(UNSIGNED_BYTE, "VEC4")
    assert data["byteOffset"] % 4 == 0 and data["byteOffset"] >= header["byteLength"]


def test_shared_texture_is_copied():
    g = scene()
    g["materials"].append({"name": "Other", "emissiveTexture": {"index": 0}})
    p = Packager(g)
    tex = p.bind_video(p.add_media([mp4()]), "Screen")
    assert tex == 1
    assert "extensions" not in g["textures"][0]
    assert g["textures"][1]["source"] == 0


def test_emissive_slot_sets_factor():
    g = scene()
    p = Packager(g)
    tex = p.bind_video(p.add_media([mp4()]), "Screen", slot="emissiveTexture")
    assert g["materials"][0]["emissiveTexture"] == {"index": tex}
    assert g["materials"][0]["emissiveFactor"] == [1.0, 1.0, 1.0]


def test_alternatives_use_max_dimensions():
    g = scene()
    p = Packager(g)
    m = p.add_media([dash(w=1920, h=1080), mp4()])
    p.bind_video(m, "Screen")
    video = g["textures"][0]["extensions"]["MPEG_texture_video"]
    assert (video["width"], video["height"]) == (1920, 1080)
    assert len(g["extensions"]["MPEG_media"]["media"][0]["alternatives"]) == 2


def test_alternatives_must_agree_on_track_kind():
    g = scene()
    p = Packager(g)
    audio_first = MediaInfo("b.mp4", "video/mp4", list(reversed(mp4().tracks)))
    m = p.add_media([mp4(), audio_first])
    with pytest.raises(ProbeError):
        p.bind_video(m, "Screen")


def test_audio_source_ids_do_not_collide():
    g = scene()
    g["nodes"][1]["extensions"]["MPEG_audio_spatial"] = {"sources": [{"id": 4, "type": "Object",
                                                                      "targetSampleRate": 48000, "accessors": []}]}
    p = Packager(g)
    assert p.bind_audio(p.add_media([mp4()]), "Speaker") == 5


def test_media_validation():
    p = Packager(scene())
    with pytest.raises(ValueError):
        p.add_media([mp4()], autoplay=True, start_time=1.0)
    with pytest.raises(ValueError):
        p.add_media([mp4()], autoplay=False, autoplay_group=0)
    with pytest.raises(G.GltfError):
        p.bind_video(p.add_media([mp4()]), "Missing")
    with pytest.raises(ValueError):
        Packager(scene(), count=1)


def test_strip_roundtrip():
    original = scene()
    g = copy.deepcopy(original)
    p = Packager(g, required=True)
    m = p.add_media([mp4()])
    p.bind_video(m, "Screen")
    p.bind_audio(m, "Speaker")
    strip(g)
    assert g == original


def test_strip_reindexes_and_removes_sourceless_video_textures():
    g = scene()
    p = Packager(g)
    p.bind_audio(p.add_media([mp4()]), "Speaker")
    # an extra non-media accessor appended after the chain must be re-indexed
    g["accessors"].append({"bufferView": 0, "componentType": FLOAT, "count": 3, "type": "VEC3"})
    g["meshes"][0]["primitives"][0]["attributes"]["NORMAL"] = len(g["accessors"]) - 1
    g["materials"].append({"name": "TV", "pbrMetallicRoughness": {"baseColorTexture": {"index": 1}}})
    g["textures"].append({"extensions": {"MPEG_texture_video": {"accessor": 1, "width": 2, "height": 2}}})
    strip(g)
    assert len(g["accessors"]) == 2
    assert g["meshes"][0]["primitives"][0]["attributes"] == {"POSITION": 0, "NORMAL": 1}
    assert len(g["textures"]) == 1
    assert g["materials"][1] == {"name": "TV", "pbrMetallicRoughness": {}}
    assert len(g["buffers"]) == 1 and len(g["bufferViews"]) == 1
    assert g["extensionsUsed"] == ["MPEG_anchor"]


# -- timed metadata ------------------------------------------------------------------

def meta_mp4(uri="anim.mp4", entries=("glat",)):
    from gltf_mpeg_media.model import METADATA
    return MediaInfo(uri=uri, mime_type="application/mp4", tracks=[
        TrackInfo(METADATA, str(i + 1), f"#track_ID={i + 1}", cc) for i, cc in enumerate(entries)])


def test_animation_timing_on_default_scene():
    g = scene()
    p = Packager(g, count=3)
    m = p.add_media([meta_mp4()], name="anim", loop=True)
    accessor = p.bind_animation_timing(m, count=49)

    assert g["scenes"][0]["extensions"]["MPEG_animation_timing"] == {"accessor": accessor}
    a = g["accessors"][accessor]
    assert (a["componentType"], a["type"], a["count"]) == (5120, "SCALAR", 49)
    timed = a["extensions"]["MPEG_accessor_timed"]
    # header view at offset 0, data after it (aligned): MAF detects the header from the data offset
    header = g["bufferViews"][timed["bufferView"]]
    data = g["bufferViews"][a["bufferView"]]
    assert header["byteOffset"] == 0 and header["byteLength"] == header_size(5120, "SCALAR") == 26
    assert data["byteOffset"] == 28 and data["byteLength"] == 49
    buffer = g["buffers"][data["buffer"]]
    assert buffer["byteLength"] == (28 + 49) * 3
    assert buffer["extensions"]["MPEG_buffer_circular"] == {"count": 3, "media": m, "tracks": [0]}
    assert g["extensions"]["MPEG_media"]["media"][m]["alternatives"][0]["mimeType"] == "application/mp4"
    assert "MPEG_animation_timing" in g["extensionsUsed"]


def test_animation_timing_selects_track_and_checks_entry():
    g = scene()
    p = Packager(g)
    m = p.add_media([meta_mp4(entries=("mett", "glat"))])
    # explicitly, or by default (the first metadata track), the mett track is refused
    for track in (0, None):
        with pytest.raises(ProbeError, match="needs a 'glat' track"):
            p.bind_animation_timing(m, count=17, track=track)
    accessor = p.bind_animation_timing(m, count=17, track=1)
    circular = g["buffers"][g["bufferViews"][g["accessors"][accessor]["bufferView"]]["buffer"]]
    assert circular["extensions"]["MPEG_buffer_circular"]["tracks"] == [1]


def test_metadata_requires_count():
    p = Packager(scene())
    m = p.add_media([meta_mp4()])
    with pytest.raises(ValueError, match="count"):
        p.bind_metadata(m, None)


def test_strip_removes_animation_timing():
    original = scene()
    g = copy.deepcopy(original)
    p = Packager(g)
    p.bind_animation_timing(p.add_media([meta_mp4()]), count=17)
    strip(g)
    assert g == original


# -- MPEG_lights_punctual ------------------------------------------------------------------

def lit_scene():
    g = scene()
    g["extensions"] = {"KHR_lights_punctual": {"lights": [{"name": "lamp", "type": "point", "intensity": 3},
                                                          {"name": "spot", "type": "spot", "spot": {}}]}}
    g["extensionsUsed"].append("KHR_lights_punctual")
    return g


def test_light_punctual_entries_follow_the_schema():
    g = lit_scene()
    p = Packager(g)
    m = p.add_media([meta_mp4(entries=("tacc", "tacc", "tacc"))], loop=True)
    lamp = p.bind_light_punctual("lamp", color=(m, 0))
    spot = p.bind_light_punctual(1, nature="UNSPECIFIED", intensity=(m, 1), range_=(m, 2))
    p.bind_light_punctual("lamp", nature="PHYSICAL")  # constant values only

    lights = g["extensions"]["MPEG_lights_punctual"]["lights"]
    assert lights[0] == lamp and lights[1] == spot
    assert lights[2] == {"light": 0, "nature": "PHYSICAL"}
    assert set(lamp) == {"light", "nature", "color_accessor"} and lamp["nature"] == "VIRTUAL"
    color = g["accessors"][lamp["color_accessor"]]
    assert (color["componentType"], color["type"], color["count"]) == (FLOAT, "VEC3", 1)
    for key in ("intensity_accessor", "range_accessor"):
        a = g["accessors"][spot[key]]
        assert (a["componentType"], a["type"], a["count"]) == (FLOAT, "SCALAR", 1)
    tracks = [g["buffers"][g["bufferViews"][g["accessors"][e[k]]["bufferView"]]["buffer"]]
              ["extensions"]["MPEG_buffer_circular"]["tracks"]
              for e, k in ((lamp, "color_accessor"), (spot, "intensity_accessor"), (spot, "range_accessor"))]
    assert tracks == [[0], [1], [2]]
    assert "MPEG_lights_punctual" in g["extensionsUsed"]


def test_light_punctual_errors():
    p = Packager(lit_scene())
    with pytest.raises(ValueError, match="nature"):
        p.bind_light_punctual(0, nature="SUN")
    with pytest.raises(ValueError, match="no light 5"):
        p.bind_light_punctual(5)
    with pytest.raises(ValueError, match="0 match"):
        p.bind_light_punctual("moon")


def test_strip_removes_lights_punctual_and_reindexes():
    original = lit_scene()
    g = copy.deepcopy(original)
    p = Packager(g)
    m = p.add_media([meta_mp4(entries=("tacc",))])
    entry = p.bind_light_punctual("lamp", color=(m, 0))
    # index remapping (G.remove) sees the light's accessors
    assert (entry, "color_accessor") in [(c, k) for c, k in G.references(g, "accessors")]
    strip(g)
    assert g == original


# -- MPEG_lights_texture_based -------------------------------------------------------------

def video_only_mp4(uri="sky.mp4", w=1024, h=512, fps=10.0):
    return MediaInfo(uri=uri, mime_type="video/mp4", tracks=[
        TrackInfo(VIDEO, "1", "#track_ID=1", "avc1.640028", width=w, height=h, fps=fps)])


def test_video_texture_without_material():
    g = scene()
    p = Packager(g)
    m = p.add_media([video_only_mp4()], loop=True)
    tex = p.bind_video(m, None, name="sky")
    t = g["textures"][tex]
    assert t["name"] == "sky" and "source" not in t
    assert t["extensions"]["MPEG_texture_video"]["width"] == 1024
    # no material uses it, the Screen material keeps its texture
    assert g["materials"][0]["pbrMetallicRoughness"]["baseColorTexture"]["index"] == 0


def test_light_texture_based_entry_and_scene_list():
    g = scene()
    p = Packager(g, count=3)
    sky = p.add_media([video_only_mp4()], loop=True)
    tex = p.bind_video(sky, None, name="sky")
    values = p.add_media([meta_mp4(uri="values.mp4", entries=("tacc", "tacc", "tacc"))], loop=True)
    light = p.bind_light_texture_based(["sky"], (values, 2), intensity=(values, 0), rotation=(values, 1),
                                       name="sky light", nature="VIRTUAL")

    ext = g["extensions"]["MPEG_lights_texture_based"]
    entry = ext["lights"][light]
    assert light == 0 and entry["specularImages"] == [tex]
    assert set(entry) == {"name", "nature", "rotationAccessor", "intensityAccessor", "irradianceAccessor",
                          "specularImages"}
    shapes = {k: (g["accessors"][entry[k]]["componentType"], g["accessors"][entry[k]]["type"],
                  g["accessors"][entry[k]]["count"])
              for k in ("rotationAccessor", "intensityAccessor", "irradianceAccessor")}
    assert shapes == {"rotationAccessor": (FLOAT, "VEC4", 1), "intensityAccessor": (FLOAT, "SCALAR", 1),
                      "irradianceAccessor": (FLOAT, "VEC3", 9)}
    assert g["scenes"][0]["extensions"]["MPEG_lights_texture_based"] == {"light": [0]}
    assert "MPEG_lights_texture_based" in g["extensionsUsed"]
    # index remapping sees the light's accessors and textures
    assert (entry, "irradianceAccessor") in list(G.references(g, "accessors"))
    assert (entry["specularImages"], 0) in list(G.references(g, "textures"))


def test_light_texture_based_errors():
    g = scene()
    p = Packager(g)
    m = p.add_media([meta_mp4(entries=("tacc",))])
    with pytest.raises(ValueError, match="mandatory"):
        p.bind_light_texture_based([0], None)
    with pytest.raises(ValueError, match="1 or 6"):
        p.bind_light_texture_based([0, 0], (m, 0))
    with pytest.raises(ValueError, match="CUBEMAP"):
        p.bind_light_texture_based([0] * 6, (m, 0))
    with pytest.raises(ValueError, match="projection"):
        p.bind_light_texture_based([0], (m, 0), projection="FISHEYE")
    with pytest.raises(ValueError, match="does not exist"):
        p.bind_light_texture_based([4], (m, 0))


def test_strip_removes_lights_texture_based():
    original = scene()
    g = copy.deepcopy(original)
    p = Packager(g)
    sky = p.add_media([video_only_mp4()])
    tex = p.bind_video(sky, None)
    values = p.add_media([meta_mp4(uri="values.mp4", entries=("tacc",))])
    p.bind_light_texture_based([tex], (values, 0))
    strip(g)
    assert g == original


# -- MPEG_scene_dynamic -------------------------------------------------------------------

def test_scene_dynamic_references_the_mett_track():
    original = scene()
    g = copy.deepcopy(original)
    p = Packager(g)
    m = p.add_media([meta_mp4(uri="updates.mp4", entries=("mett",))], loop=True)
    ext = p.bind_scene_dynamic(m)
    assert g["scenes"][0]["extensions"]["MPEG_scene_dynamic"] == ext == {"media": m}
    assert not g.get("buffers", [])[1:] and len(g["accessors"]) == 1  # no buffer or accessor added
    assert "MPEG_scene_dynamic" in g["extensionsUsed"]
    with pytest.raises(ValueError, match="already has"):
        p.bind_scene_dynamic(m)
    strip(g)
    assert g == original


# -- MPEG_viewport_recommended -------------------------------------------------------------

def test_viewport_recommended_on_scene():
    g = scene()
    p = Packager(g)
    m = p.add_media([meta_mp4(entries=("tacc", "tacc", "tacc"))], loop=True)
    vp = p.bind_viewport_recommended(name="orbit", type_="perspective", translation=(m, 0), rotation=(m, 1),
                                     parameters=(m, 2))
    assert g["scenes"][0]["extensions"]["MPEG_viewport_recommended"] == vp
    assert vp["name"] == "orbit" and vp["type"] == "perspective"
    shapes = {k: (g["accessors"][vp[k]]["componentType"], g["accessors"][vp[k]]["type"], g["accessors"][vp[k]]["count"])
              for k in ("translation", "rotation", "parameters")}
    assert shapes == {"translation": (FLOAT, "VEC3", 1), "rotation": (FLOAT, "VEC4", 1), "parameters": (FLOAT, "VEC4", 1)}
    assert "MPEG_viewport_recommended" in g["extensionsUsed"]


def test_viewport_recommended_errors_and_strip():
    original = scene()
    g = copy.deepcopy(original)
    p = Packager(g)
    m = p.add_media([meta_mp4(entries=("tacc",))])
    with pytest.raises(ValueError, match="at least one"):
        p.bind_viewport_recommended()
    with pytest.raises(ValueError, match="camera type"):
        p.bind_viewport_recommended(type_="fisheye", translation=(m, 0))
    vp = p.bind_viewport_recommended(translation=(m, 0))
    assert (vp, "translation") in [(c, k) for c, k in G.references(g, "accessors")]
    strip(g)
    assert g == original


def test_scene_dynamic_track_selection():
    p = Packager(scene())
    m = p.add_media([meta_mp4(entries=("glat", "mett"))])
    with pytest.raises(ProbeError, match="needs a 'mett' track"):
        p.bind_scene_dynamic(m)  # the first metadata track is glat
    assert p.bind_scene_dynamic(m, track=1) == {"media": m, "track": 1}
