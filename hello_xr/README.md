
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

## hello_xr_dynamic

### Summary

A mett track adds, moves and removes nodes, and interrupts an active proximity behavior.

Generate with `python3 make_hello_xr_gltf.py --variant dynamic` from `hello_xr/`.

### Extensions used

- MPEG_anchor
- MPEG_scene_interactivity
- MPEG_media
- MPEG_buffer_circular
- MPEG_accessor_timed
- MPEG_haptic
- MPEG_texture_video
- KHR_materials_unlit
- MPEG_scene_dynamic

### Expected behavior

| Input | Result |
|---|---|
| 0 s | The sync sample matches the file. The red probe and green indicator are apart. |
| 2 s | The probe moves within range; the indicator turns white. |
| 4 s | The update removes the still-active behavior. Its interrupt action turns the indicator gray. |
| 6 s / 8 s | An extra yellow cube appears, then is removed. |

From `hello_xr/`, generate the glTF with the `gltf-mpeg-media` environment, then run `python3 make_hello_xr_dynamic_media.py` with GPAC configured. Playback requires player support for interactivity across scene updates ([rt-xr-gITFast integration](https://github.com/5G-MAG/rt-xr-gITFast/pull/27)).
