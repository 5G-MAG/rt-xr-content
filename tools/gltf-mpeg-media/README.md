# gltf-mpeg-media

This tool packages MP4 and MPEG-DASH media into an existing glTF scene, for example one exported from Blender. It uses the MPEG-I Scene Description extensions (ISO/IEC 23090-14).

It probes the media, then builds the whole chain:

```
MPEG_media.media[m]                         uri, mimeType, tracks[{track, codecs}]
  <- buffers[b]      MPEG_buffer_circular   {media: m, tracks: [t], count}         (no uri)
  <- bufferViews     [timed accessor header] + frame data
  <- accessors[a]    MPEG_accessor_timed    {immutable, suggestedUpdateRate[, bufferView: header]}
  <- textures[x]     MPEG_texture_video     {accessor: a, width, height, format}   -> material slot
   | nodes[n]        MPEG_audio_spatial     sources[{accessors: [a], ...}]
   | scenes[s]       MPEG_animation_timing  {accessor: a}                          ('glat' track)
   | (file)          MPEG_lights_punctual   lights[{light, nature, color_accessor: a, ...}]   ('tacc' tracks)
   | (file)          MPEG_lights_texture_based lights[{irradianceAccessor: a, ..., specularImages: [x]}]  ('tacc' tracks)
   | scenes[s]       MPEG_viewport_recommended {translation: a, rotation: a, parameters: a}    ('tacc' tracks)
MPEG_media.media[m] <- scenes[s] MPEG_scene_dynamic {media: m, track: t}       ('mett' track, no buffer)
```

It also packages timed metadata tracks (ISO/IEC 23090-14 clause 7) into MP4: see [Timed metadata](#timed-metadata).

## Install

You need Python 3.9 or later, plus [GPAC](https://gpac.io). The tool uses `MP4Box` to probe MP4 files, `gpac` to extract poster frames, and the GPAC Python bindings to package timed metadata (see [GPAC Python bindings](#gpac-python-bindings)).

```sh
pip install -e tools/gltf-mpeg-media        # add [test] for pytest
```

## Usage

```sh
# inspect the tracks of a file or manifest
gltf-mpeg-media probe TV/bbb_360p_48k.mp4
gltf-mpeg-media probe https://example.com/live/manifest.mpd

# separate video and audio files
gltf-mpeg-media add scene.gltf -o scene.gltf \
    --video ccma_1080p30_avc_2000kbps.mp4 --material Screen \
    --audio ccma_aac_4800_mono_fltp.mp4 --node Speaker --loop

# one MP4 (or MPD) carrying both video and audio: one MPEG_media entry, two circular buffers
gltf-mpeg-media add scene.gltf -o scene.gltf \
    --video bbb_360p_48k.mp4 --material tv_glass_ekran \
    --audio bbb_360p_48k.mp4 --node Speaker

# mux timed metadata tracks (e.g. animation timing) into an MP4
gltf-mpeg-media package anim.timeline.json -o anim.mp4

# remove all MPEG media objects, e.g. to re-package a Blender MPEG exporter output
gltf-mpeg-media strip scene.gltf -o clean.gltf
```

Paths given on the command line are relative to the current directory. In the glTF they are written relative to the output file. URLs (`http(s)://…`) are written as given.

Main options of `add`:

| Option | Default | |
|---|---|---|
| `--video-track`, `--audio-track` | first track of that kind | Index into the media's track list, as printed by `probe` |
| `--format` | `RGB` | `MPEG_texture_video.format`. Sets the accessor type (RGB→VEC3, RGBA→VEC4, …) |
| `--slot` | `baseColorTexture` | Or `emissiveTexture` (sets `emissiveFactor` to 1 when absent) |
| `--poster` | | Fallback image path, or `auto` to extract the first video frame (local MP4 only) |
| `--video-header` | off | Adds a timed accessor header bufferView to the video buffer |
| `--frame-samples` | 1024 | Audio samples per buffer frame. The update rate is `sampleRate / frameSamples` |
| `--count` | 2 | `MPEG_buffer_circular.count` |
| `--autoplay/--loop` | autoplay, no loop | |
| `--required` | off | Also lists the extensions in `extensionsRequired` |
| `--normalized` | off | Sets `normalized` on the video accessors |
| `--dash-profiles` | off | Adds `;profiles="<MPD@profiles>"` to the DASH mimeType |

If the material slot already has a texture, that texture's image and sampler become the fallback `source` for players without video support. The texture is modified in place when this material slot is its only user, and copied otherwise.

### Spec file

Use a JSON spec for several media items, several alternatives, or extra options:

```json
{
  "count": 2,
  "required": true,
  "media": [
    {
      "name": "movie",
      "alternatives": ["https://cdn.example.com/movie/manifest.mpd", "movie.mp4"],
      "autoplay": true,
      "loop": true,
      "bindings": [
        {"type": "video", "material": "Screen", "format": "RGB", "poster": "movie.png"},
        {"type": "audio", "node": "Speaker", "frameSamples": 1024,
         "attenuation": "linearDistance", "referenceDistance": 1.0}
      ]
    }
  ]
}
```

```sh
gltf-mpeg-media add scene.gltf -o out.gltf --spec media.json
```

Paths in a spec file are relative to the spec file. When a media item has several alternatives, the selected track index must be a track of the same kind in every alternative, as ISO/IEC 23090-14 5.2.3 requires. The texture `width` and `height` are the maximum across alternatives.

Media item keys: `name`, `uri` or `alternatives`, `autoplay`, `autoplayGroup`, `loop`, `controls`, `startTime`, `startTimeOffset`, `endTimeOffset`.

Binding keys:
- video: `material`, `track`, `format`, `slot`, `header`, `poster`, `width`, `height`, `fps`, `name`. Without `material`, the video texture is not assigned to a material (for example the specular image of `lightTextureBased`), and `name` names it.
- audio: `node`, `track`, `frameSamples`, `header`, `sampleRate`, `attenuation`, `attenuationParameters`, `referenceDistance`, `pregain`
- animationTiming: `count` (required), `scene` (index or name, default: the default scene), `track`, `header` (default on), `updateRate`
- lightPunctual: `light` (index or name of a `KHR_lights_punctual` light), `nature` (`PHYSICAL`, `VIRTUAL`, `PHYSICAL_VIRTUAL`, `UNSPECIFIED`; default `VIRTUAL`), and the track index of each timed attribute: `color` (FLOAT VEC3), `intensity` and `range` (FLOAT SCALAR). It adds the light to the `lights` array of `MPEG_lights_punctual` (JSON schema A.16), with one timed accessor and circular buffer per attribute. Without any track, the light keeps its KHR values.
- lightTextureBased: `specularImages` (1 or 6 texture indices or names, e.g. a video texture of an earlier media item), the track index of each timed attribute: `irradiance` (required; 27 floats per sample, 9 RGB coefficients, FLOAT VEC3), `intensity` (FLOAT SCALAR), `rotation` (FLOAT VEC4, a unit quaternion), and `scene` (index or name, default: the default scene), `name`, `nature`, `position`, `projection` (`EQUIRECTANGULAR` or `CUBEMAP`). It adds the light to the `lights` array of `MPEG_lights_texture_based` and lists it in the scene-level extension.
- viewportRecommended: `scene` (index or name, default: the default scene), `name`, `cameraType` (`perspective` or `orthographic`, written as the extension's `type`), and the track index of each timed attribute: `translation` (FLOAT VEC3), `rotation` (FLOAT VEC4, a unit quaternion), `parameters` (FLOAT VEC4: aspectRatio, yfov, zfar, znear for a perspective camera; xmag, ymag, zfar, znear for an orthographic one). At least one is needed.
- sceneDynamic: `scene` (index or name, default: the default scene) and `track` (index of a `mett` track in the media, default: the first metadata track). It adds `MPEG_scene_dynamic` (`media`, and `track` when the media has several tracks). No buffer or accessor: the Presentation Engine reads the scene updates.
- metadata: `count` (required), `track`, `componentType` (default `BYTE`), `accessorType` (default `SCALAR`), `header` (default on), `updateRate`. It creates the timed accessor only, for extensions the tool does not set up yet.

## Timed metadata

The `package` command muxes timed metadata tracks into an MP4 from a timeline JSON file:

| Track type | Sample entry | Clause | Used by |
|---|---|---|---|
| `glat` | `glat` | 7.6 | `MPEG_animation_timing` |
| `mett` | `mett`, mime `model/gltf+json` | 7.2 | `MPEG_scene_dynamic` |
| `vcor` | `vcor` with `precision` | 7.4 | `MPEG_mesh_linking` (correspondence) |
| `post` | `post` with node list and morph target count | 7.5 | `MPEG_mesh_linking` (pose, weights) |
| `float` | `tacc`, or the 4CC given as `fourcc` | none | Big-endian floats for the accessors the spec gives no carriage for (`MPEG_viewport_recommended`, `MPEG_lights_punctual`, `MPEG_lights_texture_based`). `tacc` is a convention of the XR player's media pipeline (rt-xr-maf-native), not part of ISO/IEC 23090-14 |

```json
{
  "timescale": 1000,
  "tracks": [
    {"type": "glat", "duration": 20, "samples": [
      {"t": 0, "events": [{"index": 0, "state": "play", "speed": 1.0}]},
      {"t": 5, "events": [{"index": 0, "state": "loop", "startFrame": 2, "endFrame": 10,
                           "channels": [{"weight": 255, "channel": 0}]}]},
      {"t": 12, "applyToAll": true, "events": [{"index": 0, "state": "pause"}]}]},
    {"type": "mett", "samples": [
      {"t": 0, "gltf": {"asset": {"version": "2.0"}}},
      {"t": 2, "patch": [{"op": "add", "path": "/nodes/-", "value": {"name": "n"}}]}]},
    {"type": "vcor", "precision": 2, "samples": [{"t": 0, "faceIndices": [0, 1, 1]}]},
    {"type": "post", "nodes": [4, 7], "morphTargets": 1,
     "samples": [{"t": 0, "matrices": [[1,0,0,0, 0,1,0,0, 0,0,1,0, 0,0,0,1], [1,0,0,0, 0,1,0,0, 0,0,1,0, 0,0,0,1]],
                  "weights": [0.5]}]}
  ]
}
```

- `t` is in seconds. A sample lasts until the next one, and the last one until `duration` (the end of the track, in seconds), or one second when `duration` is absent.
- `glat` event keys: `index` (glTF animation), `state` (`play`, `stop_at_initial`, `stop_at_final`, `pause`, `restart`, `update`, `loop`, `loop_relative`, or a number), `speed` (stored as 16.16 fixed point), `startFrame` and `endFrame` (`loop` only), `order`, `channels`.
- A `mett` track starts with a glTF document (`gltf`, a sync sample), followed by JSON patches (`patch`).

```sh
gltf-mpeg-media package anim.timeline.json -o anim.mp4 --gpac ~/code/gpac
```

The command prints each track's index in the MP4 and its largest sample (`maxSampleSize`). The `count` of an `animationTiming` or `metadata` binding must be at least that size, in accessor elements (bytes for `glat`):

```json
{"media": [{"name": "anim", "uri": "anim.mp4", "loop": true,
            "bindings": [{"type": "animationTiming", "track": 0, "count": 64}]}]}
```

A media item with only metadata tracks gets the MIME type `application/mp4`.

### GPAC Python bindings

`package` uses the GPAC Python bindings (`libgpac`), which come with GPAC: `share/python` in a source tree, or `share/gpac/python` in an install. Use `--gpac` (or `GPAC_PATH`) to point to a GPAC source tree built in place or an install prefix. Without it, the tool uses an importable `libgpac` module, then the Homebrew install. The library is loaded from that location, whatever `DYLD_LIBRARY_PATH` says.

Use a Python that can load `libgpac`. On macOS, Xcode's `python3` cannot; Homebrew's can.

Notes:
- The sample entry type is passed to GPAC as the codec ID. GPAC writes an unknown codec ID as a generic sample entry with that 4CC, and the decoder configuration as the entry fields. `mett` is written by GPAC natively.
- The output is reproducible. The movie, track and media headers get a fixed date: `SOURCE_DATE_EPOCH`, or 1970-01-01 when it is not set. Rerunning on an unchanged timeline gives the same file.
- The optional `GLTFPatchConfigBox` of `mett` (7.2.2) is not written.
- `MP4Box -info` reports "Unknown box type glat in parent stsd" for the generic entries. This is informative only.

## What gets probed

**MP4**, from `MP4Box -info`:
- Video (`vide`), audio (`soun`) and timed metadata (`meta`) tracks are listed. MPEG-4 Systems tracks such as OD and BIFS are skipped. For a metadata track, `codecs` is the sample entry type (e.g. `glat`).
- The track selector is `#track_ID=<tkhd track_ID>`.
- `codecs` is the RFC 6381 string reported by GPAC.
- The frame rate comes from the CFR rate or samples / duration, which also works for fragmented files.

**DASH**, from the MPD (local file or URL):
- Only the first Period is probed. Each video or audio AdaptationSet becomes one track.
- The track selector is `#track=<AdaptationSet@id>`. When `@id` is missing (GPAC's dasher does not set it), the AdaptationSet's position is used and a warning is printed.
- `codecs` comes from the AdaptationSet. If absent, the Representations' codecs are comma-separated.
- Width and height are the maximum across Representations.
- The frame rate comes from `frameRate`, with fractions supported. The sample rate comes from `audioSamplingRate`.

## Buffer layout

For each bound track:
- **Data bufferView:** `count × size(componentType) × components` bytes. Video is `UNSIGNED_BYTE`, `width × height` elements. Audio is `FLOAT SCALAR`, `frameSamples` elements.
- **Header bufferView** (optional for video, on by default for audio): holds the timed accessor information header of ISO/IEC 23090-14 Table 8. It is 32 bytes for an immutable FLOAT SCALAR accessor. The frame data starts at the next 4-byte boundary.
- **Buffer byteLength:** `(header + data) × count`. The circular buffer always holds `count` frames, as the validator checks.

## Validation

The output has been checked with the 5G-MAG glTF-Validator fork (branch `feature/scene-validator`), which needs a Dart 2.x SDK:

```sh
dart run bin/gltf_validator.dart -o out.gltf
```

That validator does not check `MPEG_audio_spatial` yet.

## Open points

- The DASH track selector (`#track=`) follows the FDAM1 example (ISO/IEC 23090-14 Annex F). It has not been checked against the MPD anchor definition in ISO/IEC 23009-1 Annex C. Change `probe/mpd.py:fragment_for` if needed.
- `.glb` input and output is not supported.
- YCbCr video formats (`MPEG_sampler_YCbCr`) are not supported.
