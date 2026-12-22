<p align="center">
  <img src=".github/banner.svg" width="100%" alt="Reference Tools · XR/3D Scenes with MPEG-I Scene Description: XR/3D Scenes and Test Content">
</p>

<p align="center">
  Reference glTF scenes for demonstrating and testing the
  <a href="https://github.com/5G-MAG/rt-xr-unity-player">XR Unity Player</a>.
</p>

<p align="center">
  <img alt="Status" src="https://img.shields.io/endpoint?url=https%3A%2F%2Fwww.5g-mag.com%2Fbadges%2Fstatus%2Frt-xr-content.json">
  <a href="https://github.com/5G-MAG/rt-xr-content/releases"><img alt="Version"
    src="https://img.shields.io/github/v/release/5G-MAG/rt-xr-content?label=Version"></a>
  <a href="LICENSE"><img alt="License: multiple, per asset"
    src="https://img.shields.io/badge/License-Multiple%2C%20per%20asset-blue"></a>
</p>

<p align="center">
  <a href="https://www.5g-mag.com/reference-tools/xr/">Project page</a> &nbsp;&middot;&nbsp;
  <a href="https://github.com/5G-MAG/rt-xr-content/issues">Issues</a> &nbsp;&middot;&nbsp;
  <a href="https://www.5g-mag.com/contributing">Contributing</a>
</p>

<table>
<tr>
<td width="50%"><a href="hello_xr"><img src="hello_xr/metadata/screenshot.jpg"
  alt="The hello_xr scene over passthrough: a video screen, cubes anchored to the floor and to the viewer, and a cube on the right controller"></a></td>
<td width="50%"><img src=".github/images/quest-video-texture.jpg"
  alt="A video texture playing on a screen anchored in the room, over passthrough"></td>
</tr>
<tr>
<td><sub><a href="hello_xr"><b>hello_xr</b></a>: a video texture, cubes anchored to the floor, the viewer and the
  controllers, and interactivity driving haptics and playback</sub></td>
<td><sub>A video texture on a screen anchored in the room</sub></td>
</tr>
</table>

<p align="center">
  <a href="studio_apartment"><img src="studio_apartment/metadata/studio_apartment.png" height="90" alt="studio_apartment"></a>
  <a href="awards"><img src="awards/metadata/scene.jpg" height="90" alt="awards"></a>
  <a href="furnitures"><img src="furnitures/metadata/scene.png" height="90" alt="furnitures"></a>
  <a href="anchoring"><img src="anchoring/metadata/anchorTest_viewer_n.jpg" height="90" alt="anchoring"></a>
  <a href="TV"><img src="TV/metadata/scene.jpg" height="90" alt="TV"></a>
  <a href="video"><img src="video/metadata/scene.jpg" height="90" alt="video"></a>
  <a href="geometry"><img src="geometry/metadata/UseCase_01-variant3-geometry.jpg" height="90" alt="geometry"></a>
  <a href="gravity"><img src="gravity/metadata/screenshot.jpg" height="90" alt="gravity"></a>
  <a href="ar-video-plane"><img src="ar-video-plane/metadata/screenshot.jpg" height="90" alt="ar-video-plane"></a><br>
  <sub>Top: the XR Unity Player on a Meta Quest 3. Each thumbnail opens its asset directory.</sub>
</p>

---

## At a glance

|  |  |
|---|---|
| **Part of** | [XR/3D Scenes with MPEG-I Scene Description](https://www.5g-mag.com/reference-tools/xr/), alongside [rt-xr-blender-exporter](https://github.com/5G-MAG/rt-xr-blender-exporter), [rt-xr-gITFast](https://github.com/5G-MAG/rt-xr-gITFast), [rt-xr-maf-native](https://github.com/5G-MAG/rt-xr-maf-native), [rt-xr-unity-player](https://github.com/5G-MAG/rt-xr-unity-player) |
| **Specification** | ISO/IEC 23090-14:2025, MPEG-I Scene Description (second edition) |
| **Player support** | [MPEG extensions implementation status](https://github.com/5G-MAG/rt-xr-unity-player/blob/development/docs/mpeg-extensions-status.md) of the XR Unity Player |

## Introduction

This repository holds glTF scenes that use the MPEG-I Scene Description glTF extensions, for
demonstrations and tests with the [XR Unity Player](https://github.com/5G-MAG/rt-xr-unity-player).
Each asset has its own directory with its glTF files, media and a README; most also have a `metadata/`
directory recording ownership, licence and a screenshot. The media, tracks and start behaviour of each
media scene are listed in [test_content.md](test_content.md#media-configurations).

More documentation is on the [project page](https://www.5g-mag.com/reference-tools/xr/).

## MPEG extensions covered

The scenes that use each extension of ISO/IEC 23090-14. What the player does with each extension, property
by property, is in the player's
[implementation status](https://github.com/5G-MAG/rt-xr-unity-player/blob/development/docs/mpeg-extensions-status.md).

| Extension | Clause | Scenes |
|---|---|---|
| `MPEG_media` | 5.2.1 | [hello_xr](hello_xr), [studio_apartment](studio_apartment), [TV](TV), [video](video), [ar-video-plane](ar-video-plane), [geometry](geometry), [gravity](gravity) |
| `MPEG_accessor_timed` | 5.2.2 | same as `MPEG_media` |
| `MPEG_buffer_circular` | 5.2.3 | same as `MPEG_media` |
| `MPEG_scene_dynamic` | 5.2.4 | 🚧 in progress: [#61](https://github.com/5G-MAG/rt-xr-content/pull/61) |
| `MPEG_texture_video` | 5.3.1 | [hello_xr](hello_xr), [studio_apartment](studio_apartment), [TV](TV), [video](video), [ar-video-plane](ar-video-plane) |
| `MPEG_audio_spatial` | 5.4.1 | [studio_apartment](studio_apartment), [TV](TV), [video](video), [ar-video-plane](ar-video-plane), [geometry](geometry), [gravity](gravity) |
| `MPEG_viewport_recommended` | 5.5.1 | 🚧 in progress: [#58](https://github.com/5G-MAG/rt-xr-content/pull/58) |
| `MPEG_animation_timing` | 5.5.2 | 🚧 in progress: [#56](https://github.com/5G-MAG/rt-xr-content/pull/56) |
| `MPEG_anchor` | 8.1.1 | [hello_xr](hello_xr), [awards](awards), [furnitures](furnitures), [anchoring](anchoring), [ar-video-plane](ar-video-plane) |
| `MPEG_scene_interactivity` | 8.2 | [hello_xr](hello_xr), [furnitures](furnitures), [anchoring](anchoring) (`anchorTest_floor_n_a`), [geometry](geometry), [gravity](gravity) |
| `MPEG_node_interactivity` | 8.2 | [geometry](geometry) (`UseCase_02`), [gravity](gravity) |
| `MPEG_lights_texture_based` | 8.4.2.1 | 🚧 in progress: [#62](https://github.com/5G-MAG/rt-xr-content/pull/62) |
| `MPEG_lights_punctual` | 8.4.2.2 | 🚧 in progress: [#57](https://github.com/5G-MAG/rt-xr-content/pull/57) |
| `MPEG_sampler_YCbCr` | G.2 | [TV](TV) (`scene_ycbcr`, `scene_ycbcr_44k`) |
| `MPEG_haptic` | G.3.2 | [hello_xr](hello_xr) |

🚧 marks reference content in an open pull request. No scene uses `MPEG_mesh_linking`, `MPEG_node_avatar`,
`MPEG_primitive_V3C` or `MPEG_haptic_material` yet.

## Downloading

[Git LFS](https://git-lfs.com/) must be installed to clone the repository properly:

```
git lfs install
git clone https://github.com/5G-MAG/rt-xr-content.git
```

## Pushing scenes to a device

`push` of [rtxrcontent.py](rtxrcontent.py) copies content directories to the XR Unity Player on an Android device
over `adb`, and `config` writes the list of scenes the player shows. Set-up and usage are in [scripts.md](scripts.md):
```
./rtxrcontent.py push hello_xr awards
./rtxrcontent.py config hello_xr awards
```

## Contributing

Contributions are welcome. How to raise an issue, fork the repository and open a pull request, and
the Contributor License Agreement required before code can be merged, are described at
<https://www.5g-mag.com/contributing>.

Open pull requests against the `development` branch. Every contributed model must meet these rules:

- It passes the glTF-Validator (see [Validating glTF assets](#validating-gltf-assets)).
- It provides its own metadata and a screenshot.
- Its metadata includes correct and complete legal information (ownership, copyright and licence).
- Its directory has a README. The `gen-readme` command of [rtxrcontent.py](rtxrcontent.py) (set-up in
  [scripts.md](scripts.md)) drafts one from the metadata files; the README can then be extended, for
  example with usage or a longer description.

The metadata file has this JSON format:
```
{
    "version": 2,
    "legal": [
        {
            "owner": "",
            "year": "",
            "license": "",
            "licenseUrl": "",
            "what": ""
        }
    ],
    "tags": [],
    "screenshot": "metadata/screenshot.jpg",
    "name": "",
    "path": "",
    "summary": ""
}
```

- **version**: every metadata file in the repository sets it (2; 1 in `studio_apartment`). `rtxrcontent.py` does not read it, and `gen-metadata` writes it only if the template file passed to it contains it.
- **path**: relative to the glTF file.
- **tags**: curated. The tags in use are "testing" and "demo".

### Validating glTF assets

[tools/validate-gltf.sh](tools/validate-gltf.sh) runs the
[5G-MAG glTF-Validator](https://github.com/5G-MAG/glTF-Validator/tree/feature/scene-validator-extensions). Its
`feature/scene-validator-extensions` branch checks the glTF 2.0 rules and the JSON of the MPEG extensions of
ISO/IEC 23090-14:2025; it does not read the media they reference. Build the validator with a Dart 2.19 SDK
(it does not build with Dart 3):
```
git clone -b feature/scene-validator-extensions https://github.com/5G-MAG/glTF-Validator.git
cd glTF-Validator && dart pub get && dart compile exe bin/gltf_validator.dart -o gltf_validator
```
Put `gltf_validator` on the `PATH`, or set `GLTF_VALIDATOR=/path/to/gltf_validator`. Then:
```
tools/validate-gltf.sh                  # all tracked .gltf and .glb files
tools/validate-gltf.sh furnitures TV    # files, or the .gltf and .glb files under directories
tools/validate-gltf.sh --staged         # staged .gltf and .glb files
tools/validate-gltf.sh -a awards        # print warnings, infos and hints too
```
The script prints the errors, and exits with 1 if an asset has errors (warnings do not fail it), or
with 2 if the validator is not found. It writes no `.report.json` files.

To validate the staged assets before each commit, enable the hook in [.githooks](.githooks):
```
git config core.hooksPath .githooks
```
`git commit --no-verify` skips it once.

The [glTF validation](.github/workflows/validate-gltf.yml) workflow runs the script on GitHub Actions:
- on each pull request into `development`, on the top-level directories the pull request changes (all assets if
  it changes the script or the workflow);
- by hand on all assets (Actions > glTF validation > Run workflow).

On draft pull requests, the workflow builds `feature/scene-validator-extensions`, for the full MPEG checks.
Otherwise it builds the [`feature/scene-validator`](https://github.com/5G-MAG/glTF-Validator/tree/feature/scene-validator)
branch, which checks only `MPEG_media`, `MPEG_accessor_timed`, `MPEG_buffer_circular`, `MPEG_texture_video`,
`MPEG_sampler_YCbCr` and `MPEG_primitive_V3C`, until the specification defects that make reference scenes fail
are resolved:
[MPEGGroup/Scene-Description#59](https://github.com/MPEGGroup/Scene-Description/issues/59) and
[#60](https://github.com/MPEGGroup/Scene-Description/issues/60).
The repository variables `GLTF_VALIDATOR_BRANCH_DRAFT` and `GLTF_VALIDATOR_BRANCH` (Settings > Secrets and
variables > Actions > Variables) override these two branches.

Limitations:
- `--staged` validates the files of the working tree, not their staged content.
- `--staged` only selects `.gltf` and `.glb` files: a change to a `.bin` file or a texture alone does not
  trigger a validation.
- The workflow pulls the `.bin`, `.glb`, `.png` and `.jpg` LFS files, not the videos and `.blend` files: the
  validator does not read the media referenced by `MPEG_media`.
- `feature/scene-validator-extensions` checks the MPEG property names of the Annex A schemas. Where they differ
  from the text tables of ISO/IEC 23090-14, the scenes follow the text, and the validator reports errors on them
  (for example the `hapticActionMedias` of [hello_xr](hello_xr)).

## License

The repository contains content under different licences, listed per folder in [LICENSE](LICENSE):
5G-MAG Public License v1.0 for the `anchoring`, `geometry`, `gravity` and `hello_xr` scenes
([LICENSE-5G-MAG-PL-1.0](LICENSE-5G-MAG-PL-1.0)), Creative Commons licences for the third-party
scenes, and `ar-video-plane` courtesy of CCMA. Each asset with a `metadata/` directory also records its
ownership, copyright and licence in the `legal` entry of its JSON files; check it before reusing an
asset.
