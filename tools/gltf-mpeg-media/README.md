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
```

## Install

You need Python 3.9 or later, plus [GPAC](https://gpac.io). The tool uses `MP4Box` to probe MP4 files and `gpac` to extract poster frames.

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
         "attenuation": "inverseDistance", "referenceDistance": 1.0}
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
- video: `material`, `track`, `format`, `slot`, `header`, `poster`, `width`, `height`, `fps`
- audio: `node`, `track`, `frameSamples`, `header`, `sampleRate`, `attenuation`, `attenuationParameters`, `referenceDistance`, `pregain`

## What gets probed

**MP4**, from `MP4Box -info`:
- Only video (`vide`) and audio (`soun`) tracks are listed. MPEG-4 Systems tracks such as OD and BIFS are skipped.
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
