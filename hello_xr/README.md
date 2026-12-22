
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

## hello_xr_inputs

### Summary

Controller inputs, six activation modes, Boolean trigger combinations, priority, and delay.

Generate with `python3 make_hello_xr_gltf.py --variant inputs` from `hello_xr/`.

### Extensions used

- MPEG_anchor
- MPEG_scene_interactivity
- MPEG_media
- MPEG_buffer_circular
- MPEG_accessor_timed
- MPEG_haptic
- MPEG_texture_video
- KHR_materials_unlit

### Expected behavior

| Input | Result |
|---|---|
| Right trigger value | The first press turns its cube green; release turns it gray. |
| Right trigger touch | The first release turns its cube gray; subsequent touches turn it green. |
| Right stick X/Y, click or touch | The corresponding cube changes color while active. |
| Left menu, X or Y | The corresponding cube turns green on press and gray on release. Menu has a 0.3 s delay. |
| One squeeze, without right trigger | The combination cube turns green. |
| Both squeezes | The combination cube turns blue, taking priority over green. |

## hello_xr_triggers

### Summary

Scene and node collision, proximity and visibility, with animation and controller manipulation.

Generate with `python3 make_hello_xr_gltf.py --variant triggers` from `hello_xr/`.

### Extensions used

- MPEG_anchor
- MPEG_scene_interactivity
- MPEG_media
- MPEG_buffer_circular
- MPEG_accessor_timed
- MPEG_haptic
- MPEG_texture_video
- KHR_materials_unlit
- MPEG_node_interactivity

### Expected behavior

| Input | Result |
|---|---|
| Bring the left grip into the world volume at the left stage target’s default position | The stage target changes material. The volume stays in world space if the floor anchor is moved. |
| Touch the left stage target with the right grip | The right grip cube changes material. |
| Bring the right grip near the stage cube on the right | The cube plays a spin clip. |
| Move the VIEW cube into or out of the fixed scene camera’s frustum | The marker is enabled or disabled. |
| Hold the right trigger | The center cube follows the controller pose; left X issues BLOCK. |
| Scene update interrupts manipulation | The BLOCK interrupt is declared here; the dynamic variant demonstrates it. |

## hello_xr_anchors

### Summary

Floor footprint, unscaled and scaled alignment, optional viewer anchoring, and anchor actions.

Generate with `python3 make_hello_xr_gltf.py --variant anchors` from `hello_xr/`.

### Extensions used

- MPEG_anchor
- MPEG_scene_interactivity
- MPEG_media
- MPEG_buffer_circular
- MPEG_accessor_timed
- MPEG_haptic
- MPEG_texture_video
- KHR_materials_unlit

### Expected behavior

| Input | Result |
|---|---|
| Place or resize the floor | The unscaled anchor needs a 1.0 × 0.8 m footprint and keeps its scale; the second floor anchor follows changes in available size. |
| Track the stage for the first time | The screen starts playing. |
| Move your head or controllers | The VIEW cube does not require tracking to be visible. The aim paths resolve to grip poses in this player; palm paths also resolve to grips. |
| Track a horizontal plane | The small Plane cube appears. On Quest this resolves to the floor. |

## hello_xr_haptics

### Summary

Haptic actions from controller input and spatial triggers, with a haptic-material cube and autoplay.

Generate with `python3 make_hello_xr_gltf.py --variant haptics` from `hello_xr/`.

### Extensions used

- MPEG_anchor
- MPEG_scene_interactivity
- MPEG_media
- MPEG_buffer_circular
- MPEG_accessor_timed
- MPEG_haptic
- MPEG_texture_video
- KHR_materials_unlit
- MPEG_haptic_material

### Expected behavior

| Input | Result |
|---|---|
| Load the scene | The autoplay haptic media requests a default pulse. |
| Left X / left Y | Start a looping left-controller pulse / stop the pulse with washout. |
| Touch the left stage cube with the left grip | Request a default pulse using the cube’s haptic-material binding. |
| Bring the right grip near the right stage cube | Request a right-controller pulse via the second haptic object. |
| Move the VIEW cube into the fixed camera’s frustum | Request a right-controller pulse. |

Both haptic objects reuse `hello_xr_pulse.hmpg`. These checks exercise the player’s default-pulse path; payload decoding and texture sampling are not needed.

## hello_xr_audio

### Summary

Mono AAC stage source with inverse-distance attenuation, a VIEW listener and root-level reverb.

Generate with `python3 make_hello_xr_gltf.py --variant audio` from `hello_xr/`.

### Extensions used

- MPEG_anchor
- MPEG_scene_interactivity
- MPEG_media
- MPEG_buffer_circular
- MPEG_accessor_timed
- MPEG_haptic
- MPEG_texture_video
- KHR_materials_unlit
- MPEG_audio_spatial

### Expected behavior

| Input | Result |
|---|---|
| Press right A | The 440 Hz loop plays from the stage cube. |
| Move toward or away from the speaker | The dry level changes with distance; binaural spatialization needs a spatializer plugin. |
| Press right B | The tone pauses; the reverb tail decays. |

Recreate the media with `ffmpeg -f lavfi -i sine=frequency=440:sample_rate=48000:duration=2 -af volume=0.4 -c:a aac -b:a 64k -movflags +faststart hello_xr_tone.mp4`.

## hello_xr_ycbcr

### Summary

A three-plane 4:2:0 video texture using the BT.709 narrow-range sampler.

Generate with `python3 make_hello_xr_gltf.py --variant ycbcr` from `hello_xr/`.

### Extensions used

- MPEG_anchor
- MPEG_scene_interactivity
- MPEG_media
- MPEG_buffer_circular
- MPEG_accessor_timed
- MPEG_haptic
- MPEG_texture_video
- KHR_materials_unlit
- MPEG_sampler_YCbCr

### Expected behavior

| Input | Result |
|---|---|
| Right A / right B | Play / pause the shared screen MP4 through the three-plane decoder output. |

## hello_xr_ycbcr_nv12

### Summary

A two-plane NV12 video texture using the BT.709 narrow-range sampler.

Generate with `python3 make_hello_xr_gltf.py --variant ycbcr_nv12` from `hello_xr/`.

### Extensions used

- MPEG_anchor
- MPEG_scene_interactivity
- MPEG_media
- MPEG_buffer_circular
- MPEG_accessor_timed
- MPEG_haptic
- MPEG_texture_video
- KHR_materials_unlit
- MPEG_sampler_YCbCr

### Expected behavior

| Input | Result |
|---|---|
| Right A / right B | Play / pause the same screen MP4 through the two-plane decoder output. Its colors should match the three-plane variant. |

## hello_xr_ycbcr_bt601

### Summary

A three-plane 4:2:0 video texture using the BT.601 full-range sampler and a matching H.264 encode.

Generate with `python3 make_hello_xr_gltf.py --variant ycbcr_bt601` from `hello_xr/`.

### Extensions used

- MPEG_anchor
- MPEG_scene_interactivity
- MPEG_media
- MPEG_buffer_circular
- MPEG_accessor_timed
- MPEG_haptic
- MPEG_texture_video
- KHR_materials_unlit
- MPEG_sampler_YCbCr

### Expected behavior

| Input | Result |
|---|---|
| Right A / right B | Play / pause the full-range screen encode. Compare the black and white levels and colors with the BT.709 scenes. |

Recreate the media with `ffmpeg -i hello_xr_screen.mp4 -vf scale=in_color_matrix=bt709:out_color_matrix=bt601:in_range=tv:out_range=pc -c:v libx264 -profile:v baseline -level:v 3.0 -pix_fmt yuv420p -colorspace smpte170m -color_primaries smpte170m -color_trc smpte170m -color_range pc -movflags +faststart -an hello_xr_screen_bt601.mp4`.
