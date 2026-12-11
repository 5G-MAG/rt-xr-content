## viewport_recommended

### Summary

Reference scenes for `MPEG_viewport_recommended` (ISO/IEC 23090-14:2025, 5.5.1). A ring of eight coloured pillars stands around a white block. The scene object carries `MPEG_viewport_recommended`, which drives the camera node of the scene with timed values (Table 19):

| Accessor | Type | Timed value |
|---|---|---|
| `translation` | FLOAT VEC3 | The camera orbits the ring once every 20 s, 5.5 m from the centre, 2.4 m high. |
| `rotation` | FLOAT VEC4, unit quaternion | The camera looks at the centre of the ring. |
| `parameters` | FLOAT VEC4 | Perspective `(aspectRatio, yfov, zfar, znear)` or orthographic `(xmag, ymag, zfar, znear)`. The view zooms in from 5 s to 8 s; `zfar` comes down to 5.9 m from 14 s to 16 s, which clips the far pillars. |

| Scene | Content |
|---|---|
| `viewport_recommended.gltf` | Perspective camera: translation, rotation and perspective parameters. |
| `viewport_recommended_ortho.gltf` | Orthographic camera: translation, rotation and orthographic parameters. |
| `viewport_recommended_pose.gltf` | Perspective camera: translation and rotation only. The camera keeps the parameters of its glTF camera object. |
| `viewport_recommended_type_mismatch.gltf` | Perspective camera, but the extension says `"orthographic"`. Table 19 ties the meaning of the parameters to the type of the camera object, so a player should use the camera object type. |

### Expected result

`viewport_recommended.mp4` holds four timed metadata tracks (translation, rotation, perspective parameters, orthographic parameters), with 30 samples per second. The media loops every 20 s.

| t (s) | Timed value | Expected |
|---|---|---|
| 0-20 | translation, rotation | the camera orbits the ring once, anticlockwise seen from above, always looking at the white block; at 0 s it is in front (+Z), at 5 s on the right (+X), at 10 s behind, at 15 s on the left |
| 5-8 | parameters | the view zooms in on the block and back out (perspective yfov 0.8 to 0.35 rad; orthographic ymag 1.6 m to 0.7 m) |
| 14-16 | parameters | zfar is 5.9 m: the pillars on the far side of the ring disappear, the near ones and the block stay |
| 0-20 | (pose scene) | the camera orbits as above, with the yfov of its glTF camera object |
| load | (type mismatch scene) | a warning that the extension type differs from the camera object type; the perspective parameters are applied |

### Carriage of the timed values

ISO/IEC 23090-14 defines no carriage for these accessors (5.5.1.3 NOTE). The tracks use the `tacc` sample entry, a convention of the XR player's media pipeline ([rt-xr-maf-native](https://github.com/5G-MAG/rt-xr-maf-native), "Timed metadata tracks" in its README):
- Each sample holds a whole number of accessor elements: big-endian floats, one element here.
- Each accessor has its own circular buffer and track, with a timed accessor information header.

Other players will not read these tracks. A proposal to standardise this carriage is being prepared for MPEG.

The extension is on the scene object, as 5.5.1.1 requires. Each scene lists all four tracks in `MPEG_media`; a scene uses three of them, or two for the pose scene.

### Files

- `<scene>.gltf`: the glTF scenes, with their buffers embedded.
- `viewport_recommended.mp4`: the four `tacc` tracks, made with GPAC.
- `viewport_recommended.timeline.json`: the samples of the tracks, in the timeline format of [gltf-mpeg-media](../tools/gltf-mpeg-media/README.md#timed-metadata).
- `make_viewport_recommended.py`: generates all of the above. The timed values are functions of time, defined in the script.

```sh
python3 make_viewport_recommended.py --gpac <GPAC source tree or install prefix>
python3 make_viewport_recommended.py --table   # print the table above
```

### Player support

Tested on Android with the XR Unity Player 1.2.0, using rt-xr-maf-native with `tacc` support (branch `feature/timed-accessor-carriage`) and the rt-xr-gITFast timed metadata fix. In `scenecam` mode the player's camera follows the recommended viewport:
- In the main scene the camera orbits, zooms in, and clips the far pillars at the expected times.
- The orthographic scene uses its orthographic parameters.
- The pose scene receives translation and rotation only.
- The type mismatch scene logs `the type of the extension ('orthographic') differs from the type of the camera object ('perspective'), the camera object type is used`.

The player also logs two harmless messages:
- `failed to map track '<n>' to buffer` for each track of the media that the scene does not use.
- `more than 64 samples queued, the oldest is dropped` once per accessor. The player reads only the latest value of these accessors.

```sh
adb shell am start -S -n com.fivegmag.rtxrplayer/com.unity3d.player.UnityPlayerActivity --es xrtest "'viewport_recommended.gltf|scenecam|until=25'"
adb logcat -d -s Unity | grep "XRTEST state"    # cam= gives the camera position
```

### Extensions used

- MPEG_viewport_recommended
- MPEG_media
- MPEG_buffer_circular
- MPEG_accessor_timed
- KHR_materials_unlit

### Screenshots

![viewport_recommended](metadata/viewport_recommended.jpg)
![viewport_recommended_ortho](metadata/viewport_recommended_ortho.jpg)
![viewport_recommended_pose](metadata/viewport_recommended_pose.jpg)
![viewport_recommended_type_mismatch](metadata/viewport_recommended_type_mismatch.jpg)

### Legal

&#169; 2026, MotionSpell, <a alt="license" href="https://www.5g-mag.com/license">5G-MAG Public License</a>

  - Everything: scenes, timed metadata tracks and script
