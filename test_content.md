# Test content for the XR Unity Player
This repository provides test content for the XR Player.

Additional information can be found at: https://5g-mag.github.io/Getting-Started/pages/xr-media-integration-in-5g/

# Available content

See individual directories for detailed information.

## Reference assets for testing

### Assets to testing INTERACTIVITY

<table>
<tr>
<th>Asset</th>
<th>Directory</th>
</tr>
<tr>
<td width="300px">
<img href="geometry" src="geometry/metadata/UseCase_01-variant3-geometry.jpg"  alt="geometry"/>
</td>
<td>
Click <a href="geometry"><b>here</a></b> to access the directory which contains <b>solid geometries</b> and variants<br>
</td>
<tr>
</table>

### Assets to testing ANCHORING

<table>
<tr>
<th>Asset</th>
<th>Directory</th>
</tr>
<tr>
<td width="300px">
<img href="anchoring" src="anchoring/metadata/anchorTest_viewer_n.jpg"  alt="anchoring"/>
</td>
<td>
Click <a href="anchoring"><b>here</a></b> to access the directory which contains <b>solid geometries</b> and variants<br>
</td>
<tr>
</table>

### Assets to testing MEDIA

<table>
<tr>
<th>Asset</th>
<th>Directory</th>
</tr>
<tr>
<td width="300px">
<img href="TV" src="TV/metadata/scene.jpg"  alt="TV"/>
</td>
<td>
Click <a href="TV"><b>here</a></b> to access the directory which contains <b>a model of a TV set</b><br>
</td>
<tr>
<tr>
<td width="300px">
<img href="video" src="video/metadata/scene.jpg"  alt="video"/>
</td>
<td>
Click <a href="video"><b>here</a></b> to access the directory which contains models to <b>integrate audiovisual textures</b><br>
</td>
<tr>
</table>

### Assets to testing ANIMATION TIMING

<table>
<tr>
<th>Asset</th>
<th>Directory</th>
</tr>
<tr>
<td width="300px">
<img href="animation_timing" src="animation_timing/metadata/animation_timing.jpg"  alt="animation_timing"/>
</td>
<td>
Click <a href="animation_timing"><b>here</a></b> to access the directory which contains scenes whose <b>animations are controlled by a timed metadata track</b> (MPEG_animation_timing), with the expected result of each sample<br>
</td>
<tr>
</table>

### Assets to testing LIGHTS

<table>
<tr>
<th>Asset</th>
<th>Directory</th>
</tr>
<tr>
<td width="300px">
<img href="lights_punctual" src="lights_punctual/metadata/lights_punctual.jpg"  alt="lights_punctual"/>
</td>
<td>
Click <a href="lights_punctual"><b>here</a></b> to access the directory which contains scenes whose <b>punctual lights change over time</b> (MPEG_lights_punctual: timed color, intensity and range)<br>
</td>
<tr>
</table>

### Assets to testing IMAGE-BASED LIGHTS

<table>
<tr>
<th>Asset</th>
<th>Directory</th>
</tr>
<tr>
<td width="300px">
<img href="lights_texture_based" src="lights_texture_based/metadata/lights_texture_based.jpg"  alt="lights_texture_based"/>
</td>
<td>
Click <a href="lights_texture_based"><b>here</a></b> to access the directory which contains scenes lit by an <b>image-based light that changes over time</b> (MPEG_lights_texture_based: video specular image, timed intensity, rotation and irradiance)<br>
</td>
<tr>
</table>

### Assets to testing RECOMMENDED VIEWPORT

<table>
<tr>
<th>Asset</th>
<th>Directory</th>
</tr>
<tr>
<td width="300px">
<img href="viewport_recommended" src="viewport_recommended/metadata/viewport_recommended.jpg"  alt="viewport_recommended"/>
</td>
<td>
Click <a href="viewport_recommended"><b>here</a></b> to access the directory which contains scenes whose <b>camera follows a timed recommended viewport</b> (MPEG_viewport_recommended: timed translation, rotation and camera parameters)<br>
</td>
<tr>
</table>

### Assets to testing SCENE UPDATES

<table>
<tr>
<th>Asset</th>
<th>Directory</th>
</tr>
<tr>
<td width="300px">
<img href="scene_dynamic" src="scene_dynamic/metadata/scene_dynamic.jpg"  alt="scene_dynamic"/>
</td>
<td>
Click <a href="scene_dynamic"><b>here</a></b> to access the directory which contains a scene <b>updated over time by a track of glTF documents and JSON patches</b> (MPEG_scene_dynamic)<br>
</td>
<tr>
</table>

## Media configurations

The scenes that use the MPEG media extensions (`MPEG_media`, `MPEG_buffer_circular`, `MPEG_accessor_timed`, `MPEG_texture_video`, `MPEG_audio_spatial`, `MPEG_animation_timing`, `MPEG_lights_punctual`, `MPEG_lights_texture_based`, `MPEG_viewport_recommended`, `MPEG_scene_dynamic`) cover these media configurations. There is one row per `MPEG_media` entry. The six `ar-video-plane` scenes share the same media configuration and differ only in anchoring.

Last checked: 2026-11-03.

| Scene | Media | Container | Tracks in the media | Buffers fed (track selection) | Timed accessor header | Consumers | Autoplay / loop | Playback started by |
|---|---|---|---|---|---|---|---|---|
| `TV/scene` | 0 `bbb_360p_48k.mp4` | MP4 | video + audio muxed (+ OD/BIFS) | 2 (explicit `#track_ID=201/101`) | audio: yes (32 B), video: no | video texture, Speaker | on / on | autoplay |
| `TV/scene_ycbcr` | 0 `bbb_360p_48k.mp4` | MP4 | video + audio muxed (+ OD/BIFS) | 2 (explicit, YCbCr 4:2:0 texture) | audio: yes, video: no | video texture, Speaker | on / on | autoplay |
| `TV/scene_ycbcr_44k` | 0 `bbb_360p_44k.mp4` | MP4 | video + audio muxed (+ OD/BIFS), audio AAC 44.1 kHz | 2 (explicit, YCbCr 4:2:0 texture) | audio: yes, video: no | video texture, Speaker (`targetSampleRate` 44100) | on / on | autoplay |
| `video/scene-av-combined` | 0 `bbb_360p_48k.mp4` | MP4 | video + audio muxed (+ OD/BIFS) | 2 (explicit `#track_ID=201/101`) | audio: yes, video: no | video texture, Speaker | on / on | autoplay |
| `video/scene-av-independant` | 0 `bbb.aac.mp4` | MP4 | audio | 1 (auto) | yes | Speaker | on / on | autoplay |
| | 1 `bbb.avc.mp4` | MP4 | video | 1 (auto) | no | video texture | on / on | autoplay |
| `video/scene-av-audio-no-header` | 0 `bbb.aac.mp4` | MP4 | audio | 1 (auto) | no | Speaker | on / on | autoplay |
| | 1 `bbb.avc.mp4` | MP4 | video | 1 (auto) | no | video texture | on / on | autoplay |
| `video/scene` | 0 `bbb.avc.mp4` | MP4 | video | 1 (auto) | no | video texture | on / on | autoplay |
| `video/scene-video-header` | 0 `bbb.avc.mp4` | MP4 | video | 1 (auto) | yes (30 B, picture at byte 30) | video texture | on / on | autoplay |
| `video/scene-video-header-aligned` | 0 `bbb.avc.mp4` | MP4 | video | 1 (auto) | yes (30 B, picture at byte 32) | video texture | on / on | autoplay |
| `studio_apartment` | 0 `bbb.avc.mp4` | MP4 | video | 1 (auto) | no | video texture | on / on | autoplay |
| | 1 `bbb.aac.mp4` | MP4 | audio | 1 (auto) | yes | Speaker | on / on | autoplay |
| `ar-video-plane/*` (6 scenes) | 0 `ccma_1080p30_avc_2000kbps.mp4` | MP4 | video (1080p30) | 1 (auto) | no | video texture | on / on | autoplay; 5 of the 6 wait for the anchor |
| | 1 `ccma_aac_4800_mono_fltp.mp4` | MP4 | audio | 1 (auto) | yes | Speaker | on / on | autoplay |
| `gravity` | 0, 1, 2 `pong.mp4` (same file 3×) | MP4 | audio | 1 each (auto) | yes | one speaker each | off / off | action: play when that sphere collides with the floor |
| `geometry/UseCase_01-variant3` | 0 `Sound01.mp3` | MP3 | audio | 1 (`count` 3) | yes | Sphere_Gray | off / on | action: collision, play after a 3 s delay, then pause |
| `geometry/UseCase_02-variant3` | 0 `Sound01.mp3` | MP3 | audio | 1 (`count` 5) | yes | Cone | off / off | never (no action) |
| | 1 `Sound02.mp3` (44.1 kHz, resampled to 48 kHz) | MP3 | audio | 1 (`count` 5) | yes | Cone.001 | off / off | never (no action) |
| | 2 `Sound03.mp3` | MP3 | audio | 1 (`count` 5) | yes | Cone.002 | off / off | action: play when the Cylinder becomes visible |
| `geometry/UseCase_03-variant1` | 0, 1, 2 `Sound01/02/03.mp3` | MP3 | audio | 1 each (`count` 5) | yes | Cone, Cone.001, Cone.002 | off / on | action: play and stop on proximity |
| `geometry/UseCase_03-variant3` | 0, 1, 2 `Sound01/02/03.mp3` | MP3 | audio | 1 each (`count` 5) | yes | Cone, Cone.001, Cone.002 | off / off | never (no action) |
| `animation_timing/animation_timing_basic` | 0 `animation_timing_basic.mp4` | MP4 | timed metadata (`glat`) | 1 (track 0) | yes | MPEG_animation_timing (scene) | on / on | autoplay |
| `animation_timing/animation_timing` | 0 `animation_timing.mp4` | MP4 | timed metadata (`glat`) | 1 (track 0) | yes | MPEG_animation_timing (scene) | on / on | autoplay |
| `lights_punctual/lights_punctual` | 0 `lights_punctual.mp4` | MP4 | 3 timed metadata (`tacc`) | 3, one per track (tracks 0, 1, 2) | yes | MPEG_lights_punctual: lamp color, spot intensity and range | on / on | autoplay |
| `lights_punctual/lights_punctual_flat` | 0 `lights_punctual.mp4` | MP4 | 3 timed metadata (`tacc`) | 1 (track 0) | yes | MPEG_lights_punctual: lamp color | on / on | autoplay |
| `lights_texture_based/lights_texture_based` | 0 `lights_texture_based_sky.mp4` | MP4 | video (1024x512, 10 fps) | 1 (auto) | no | video texture: the specular image of MPEG_lights_texture_based (no material) | on / on | autoplay |
| | 1 `lights_texture_based.mp4` | MP4 | 3 timed metadata (`tacc`) | 3, one per track (tracks 0, 1, 2) | yes | MPEG_lights_texture_based: intensity, rotation, irradiance | on / on | autoplay |
| `lights_texture_based/lights_texture_based_still` | 0 `lights_texture_based_still.mp4` | MP4 | timed metadata (`tacc`) | 1 (track 0) | yes | MPEG_lights_texture_based: irradiance | on / on | autoplay |
| `viewport_recommended/viewport_recommended` | 0 `viewport_recommended.mp4` | MP4 | 4 timed metadata (`tacc`) | 3, one per track (tracks 0, 1, 2) | yes | MPEG_viewport_recommended: translation, rotation, perspective parameters | on / on | autoplay |
| `viewport_recommended/viewport_recommended_ortho` | 0 `viewport_recommended.mp4` | MP4 | 4 timed metadata (`tacc`) | 3, one per track (tracks 0, 1, 3) | yes | MPEG_viewport_recommended: translation, rotation, orthographic parameters | on / on | autoplay |
| `viewport_recommended/viewport_recommended_pose` | 0 `viewport_recommended.mp4` | MP4 | 4 timed metadata (`tacc`) | 2, one per track (tracks 0, 1) | yes | MPEG_viewport_recommended: translation, rotation | on / on | autoplay |
| `viewport_recommended/viewport_recommended_type_mismatch` | 0 `viewport_recommended.mp4` | MP4 | 4 timed metadata (`tacc`) | 3, one per track (tracks 0, 1, 2) | yes | MPEG_viewport_recommended: translation, rotation, perspective parameters | on / on | autoplay |
| `scene_dynamic` | 0 `scene_dynamic.mp4` | MP4 | timed metadata (`mett`) | none: read by the Presentation Engine | n/a | MPEG_scene_dynamic (scene) | on / on | autoplay |
| `scene_dynamic/scene_dynamic_interactivity` | 0 `scene_dynamic_interactivity.mp4` | MP4 | timed metadata (`mett`) | none: read by the Presentation Engine | n/a | MPEG_scene_dynamic (scene), with MPEG_scene_interactivity | on / off | autoplay |

Notes:
- "auto" means the buffer has no `tracks`: the media pipeline picks the media's track of the matching kind.
- All timed accessors are immutable. The audio headers are 32 bytes, and the audio data starts right after them. The video header of an RGB accessor is 30 bytes.
- `video/scene-video-header-aligned` checks that the player takes the position of the picture from the header: the media pipeline stores it at byte 30, the bufferView says 32.
- Five media never play: media 0 and 1 of `UseCase_02-variant3`, and all three of `UseCase_03-variant3`. They have no autoplay, no `startTime` and no action that plays them.

Not covered by any scene:
- MPEG-DASH or HLS sources, and remote URLs.
- More than one alternative per media.
- One media used by several buffers or consumers. The player's media pipeline does not support it.
- Mutable timed accessors (`immutable: false`). The player does not support them.
- More than one timed accessor in a buffer, such as multichannel audio.
- `autoplayGroup`, `startTime` and a non-zero `startTimeOffset`.
- `MEDIA_RESUME`, and pausing a video.

# Questions or Comments

If you have any questions, please submit an issue.

### Hello XR extension variants

| Scene | Demonstrates |
|---|---|
| [hello_xr_inputs](hello_xr/hello_xr_inputs.gltf) | Controller inputs, six activation modes, Boolean trigger combinations, priority, and delay. |
| [hello_xr_triggers](hello_xr/hello_xr_triggers.gltf) | Scene and node collision, proximity and visibility, with animation and controller manipulation. |
| [hello_xr_anchors](hello_xr/hello_xr_anchors.gltf) | Floor footprint, unscaled and scaled alignment, optional viewer anchoring, and anchor actions. |
| [hello_xr_haptics](hello_xr/hello_xr_haptics.gltf) | Haptic actions from controller input and spatial triggers, with a haptic-material cube and autoplay. |
| [hello_xr_audio](hello_xr/hello_xr_audio.gltf) | Mono AAC stage source with inverse-distance attenuation, a VIEW listener and root-level reverb. |
| [hello_xr_ycbcr](hello_xr/hello_xr_ycbcr.gltf) | A three-plane 4:2:0 video texture using the BT.709 narrow-range sampler. |
| [hello_xr_ycbcr_nv12](hello_xr/hello_xr_ycbcr_nv12.gltf) | A two-plane NV12 video texture using the BT.709 narrow-range sampler. |
| [hello_xr_ycbcr_bt601](hello_xr/hello_xr_ycbcr_bt601.gltf) | A three-plane 4:2:0 video texture using the BT.601 full-range sampler and a matching H.264 encode. |
| [hello_xr_animation_timing](hello_xr/hello_xr_animation_timing.gltf) | Two stage cubes driven by an eight-second loop of glat animation-timing samples. |
| [hello_xr_lights](hello_xr/hello_xr_lights.gltf) | A timed spot light, a static point light and an equirectangular environment over the stage. |
| [hello_xr_viewport](hello_xr/hello_xr_viewport.gltf) | Timed camera translation, yaw, field of view and clipping on an eight-second loop. |
| [hello_xr_mesh_linking](hello_xr/hello_xr_mesh_linking.gltf) | An animated skinned shadow cube and a dependent cube linked by vcor triangle indices and a post link pose. |
| [hello_xr_dynamic](hello_xr/hello_xr_dynamic.gltf) | A mett track adds, moves and removes nodes, and interrupts an active proximity behavior. |
