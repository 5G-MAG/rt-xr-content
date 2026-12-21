
## hello_xr

### Summary
The scene of the OpenXR `hello_xr` sample (OpenXR-SDK-Source, `src/tests/hello_xr`) as glTF 2.0 with MPEG extensions (ISO/IEC 23090-14:2025):

- 25 cm cubes in the reference spaces of `hello_xr`: STAGE spaces as `MPEG_anchor` floor trackables, the VIEW space as a viewer trackable, LOCAL as the scene origin.
- A 10 cm cube on each hand (controller trackables). Squeezing scales it down and back up (`MPEG_scene_interactivity` user input triggers and transform actions) and plays a haptic pulse (`MPEG_haptic`, `hello_xr_pulse.hmpg`).
- Not in `hello_xr`: a video screen on the stage (`MPEG_texture_video`, `hello_xr_screen.mp4`, H.264 640x360 30 fps, looped). The right hand A button plays it, B pauses it. Its texture falls back to `hello_xr_screen_poster.png`.


The media have no `controls` on purpose: interactivity plays the haptic pulse and plays and pauses the video.

`make_hello_xr_gltf.py` generates `hello_xr.gltf`; its docstring describes the mapping of each `hello_xr` element to the MPEG extensions. `hello_xr_pulse.hjif` is the source of `hello_xr_pulse.hmpg` (ISO/IEC 23090-31, made with the MPEG Haptics reference encoder).

```
python3 make_hello_xr_gltf.py hello_xr.gltf
```


### Extensions used

- MPEG_anchor
- MPEG_scene_interactivity
- MPEG_media
- MPEG_buffer_circular
- MPEG_accessor_timed
- MPEG_haptic
- MPEG_texture_video
- KHR_materials_unlit

## hello_xr_animation_timing

### Summary

Two stage cubes driven by an eight-second loop of glat animation-timing samples.

Generate with `python3 make_hello_xr_gltf.py --variant animation_timing` from `hello_xr/`.

### Extensions used

- MPEG_anchor
- MPEG_scene_interactivity
- MPEG_media
- MPEG_buffer_circular
- MPEG_accessor_timed
- MPEG_haptic
- MPEG_texture_video
- KHR_materials_unlit
- MPEG_animation_timing

### Expected behavior

| Input | Result |
|---|---|
| 0–2 s | Both cubes spin at different speeds. |
| 2–4 s | Both pause. |
| 4–6 s | The left cube reverses; the right cube spins forward. |
| 6–8 s | Both reset to the initial pose. |

Repackage with `gltf-mpeg-media package hello_xr_animation_timing.timeline.json -o hello_xr_animation_timing.mp4` before regenerating the glTF. Use the `gltf-mpeg-media` environment for the generator.

## hello_xr_lights

### Summary

A timed spot light, a static point light and an equirectangular environment over the stage.

Generate with `python3 make_hello_xr_gltf.py --variant lights` from `hello_xr/`.

### Extensions used

- MPEG_anchor
- MPEG_scene_interactivity
- MPEG_media
- MPEG_buffer_circular
- MPEG_accessor_timed
- MPEG_haptic
- MPEG_texture_video
- KHR_materials_unlit
- KHR_lights_punctual
- MPEG_lights_punctual
- MPEG_lights_texture_based

### Expected behavior

| Input | Result |
|---|---|
| 0–8 s, repeating | The spot cycles through warm, blue, green and warm-white colors and changes brightness and reach every two seconds. The point light stays constant. |
| Watch the sky and the metallic cube | Environment intensity and yaw change together every two seconds. |

Repackage with `gltf-mpeg-media package hello_xr_lights.timeline.json -o hello_xr_lights.mp4` before regenerating the glTF. The equirectangular image `hello_xr_sky.png` is a copy of `lights_texture_based_still.png`; its axis markers are described in the `lights_texture_based` README. The irradiance accessor is constant.

The development player reads one timed punctual light per scene. Timed lighting needs the [timed metadata player fix](https://github.com/5G-MAG/rt-xr-gITFast/pull/24) and [timed accessor carriage in MAF](https://github.com/5G-MAG/rt-xr-maf-native/pull/40).

## hello_xr_viewport

### Summary

Timed camera translation, yaw, field of view and clipping on an eight-second loop.

Generate with `python3 make_hello_xr_gltf.py --variant viewport` from `hello_xr/`.

### Extensions used

- MPEG_anchor
- MPEG_scene_interactivity
- MPEG_media
- MPEG_buffer_circular
- MPEG_accessor_timed
- MPEG_haptic
- MPEG_texture_video
- KHR_materials_unlit
- MPEG_viewport_recommended

### Expected behavior

| Input | Result |
|---|---|
| 0–2 s | The camera frames the stage from the center. |
| 2–6 s | It moves left, then right, and zooms toward the stage. |
| 6–8 s | It returns to the center; the far clip plane cuts out the screen. |

Use the recommended viewport in flat or scene-camera mode on a phone or desktop. The headset camera follows the head pose. Repackage with `gltf-mpeg-media package hello_xr_viewport.timeline.json -o hello_xr_viewport.mp4` before regenerating the glTF.

## hello_xr_mesh_linking

### Summary

An animated skinned shadow cube and a dependent cube linked by vcor triangle indices and a post link pose.

Generate with `python3 make_hello_xr_gltf.py --variant mesh_linking` from `hello_xr/`.

### Extensions used

- MPEG_anchor
- MPEG_scene_interactivity
- MPEG_media
- MPEG_buffer_circular
- MPEG_accessor_timed
- MPEG_haptic
- MPEG_texture_video
- KHR_materials_unlit
- MPEG_mesh_linking

### Expected behavior

| Input | Result |
|---|---|
| Play the scene’s Shadow bob clip | The colored skinned cube moves up and down. Its gold dependent cube follows, while the stage reference cube stays put. |
| Inspect the metadata | The vcor sample supplies 36 face indices in dependent vertex order. The post sample supplies the shadow joint’s identity link pose. |

Repackage with `gltf-mpeg-media package hello_xr_mesh_linking.timeline.json -o hello_xr_mesh_linking.mp4` before regenerating the glTF. The `post` timeline lists `ShadowJoint` by its glTF node index.
