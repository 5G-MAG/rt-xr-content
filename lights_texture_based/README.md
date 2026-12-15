## lights_texture_based

### Summary

Reference scenes for `MPEG_lights_texture_based` (ISO/IEC 23090-14:2025, 8.4.2.1): an image-based light whose specular image, intensity, rotation and irradiance vary over time. Three spheres float in a column in front of the camera, and the image-based light is the only light of the scene:

| Sphere | Material | Shows |
|---|---|---|
| `mirror` (top) | metallic, roughness 0.05 | a sharp reflection of the specular image |
| `satin` (middle) | metallic, roughness 0.45 | a blurred reflection |
| `matte` (bottom) | white dielectric, roughness 1 | mostly the diffuse light |

| Scene | Content |
|---|---|
| `lights_texture_based.gltf` | The specular image is a video texture (`lights_texture_based_sky.mp4`). Timed intensity, rotation and irradiance from `lights_texture_based.mp4`. |
| `lights_texture_based_still.gltf` | The specular image is a still image (`lights_texture_based_still.png`, the first frame of the video). Only the irradiance accessor, which Table 56 makes mandatory, is given (`lights_texture_based_still.mp4`, constant). |

The light is a glTF file level and a scene level extension (Tables 55 and 57): one item in the `lights` array, `nature` VIRTUAL, no `position` (the light is global), the default projection (EQUIRECTANGULAR), and one specular image.

### Specular image

An equirectangular sky, 1024 x 512, made with ffmpeg:
- upper half: the sky, blue at 0 s, dusk (purple at the top, orange at the horizon) at 10 s, back to blue at 20 s;
- lower half: a dark checkered ground;
- on the horizon, one coloured marker per axis: red towards -Z, green towards +X, blue towards +Z, yellow towards -X. A white sun sits above the horizon between -Z and +X.

The direction of a pixel, in glTF coordinates (+Y up), is given by `u = 0.5 + atan2(z, x) / (2 pi)` and `v = acos(y) / pi`, with `v = 0` at the top of the image. The camera looks towards -Z: before any rotation, the red marker is straight ahead.

The video has 10 frames per second and loops every 20 s.

### Timed values

`lights_texture_based.mp4` holds three timed metadata tracks, with 5 samples per second. The media loops every 20 s.

| Track | Accessor | Values |
|---|---|---|
| 1 | `intensityAccessor`, FLOAT SCALAR | 1.0; 2.0 from 6 s to 8 s; 0.25 from 12 s to 14 s |
| 2 | `rotationAccessor`, FLOAT VEC4 (unit quaternion x, y, z, w) | one turn about +Y every 20 s |
| 3 | `irradianceAccessor`, FLOAT VEC3, 9 elements (27 floats) | the coefficients of the video frame at the same time |

Expected result of `lights_texture_based.gltf`:

| t (s) | Value | Expected |
|---|---|---|
| 0 | sky | day: blue sky, the red marker straight ahead of the camera, the white sun above it to the right |
| 0-20 | sky | the sky turns to dusk (purple at the top, orange at the horizon) at 10 s and back to day at 20 s |
| 0-20 | rotation | the sky, its markers and the reflections turn once about the vertical axis |
| 6-8 | intensity | the reflections and the background are twice as bright |
| 12-14 | intensity | the reflections and the background are dark (a quarter of the intensity) |
| 0-20 | spheres | the mirror sphere shows the sky and the ground sharply, the satin sphere blurred, the matte sphere takes the average colour of the sky |

`lights_texture_based_still.gltf` shows the day sky at all times, with no rotation and an intensity of 1.0.

### Irradiance coefficients

Each sample holds 27 floats: 9 coefficients of 3 components, in RGB order, from low to high order (`[r0, g0, b0, r1, g1, b1, ...]`, Table 56). The coefficients are those of the real spherical harmonics up to l = 2, in the order (l, m) = (0, 0), (1, -1), (1, 0), (1, 1), (2, -2), (2, -1), (2, 0), (2, 1), (2, 2), with the basis

```
Y00  = 0.282095          Y1-1 = 0.488603 y        Y10 = 0.488603 z         Y11 = 0.488603 x
Y2-2 = 1.092548 x y      Y2-1 = 1.092548 y z      Y20 = 0.315392 (3 z^2 - 1)
Y21  = 1.092548 x z      Y22  = 0.546274 (x^2 - y^2)
```

evaluated in glTF coordinates. Each coefficient is the projection of the linear radiance of the specular image (sRGB decoded, before rotation and intensity), convolved with the clamped cosine: `E_lm = A_l L_lm`, with `A_0 = pi`, `A_1 = 2 pi / 3` and `A_2 = pi / 4`. The irradiance in direction `n` is `sum(E_lm Y_lm(n))`, and a Lambertian surface of albedo `a` reflects `a E(n) / pi`. The script computes them from the decoded video frames, at 64 x 32.

### Carriage of the timed values

ISO/IEC 23090-14 defines no carriage for these accessors. The tracks use the `tacc` sample entry, a convention of the XR player's media pipeline ([rt-xr-maf-native](https://github.com/5G-MAG/rt-xr-maf-native), "Timed metadata tracks" in its README):
- Each sample holds a whole number of accessor elements, as big-endian floats: one SCALAR, one VEC4, or nine VEC3.
- Each accessor has its own circular buffer and track, with a timed accessor information header.

Other players will not read these tracks.

### Files

- `<scene>.gltf`: the glTF scenes, with their buffers embedded.
- `lights_texture_based_sky.mp4`: the specular image, H.264, made with ffmpeg.
- `lights_texture_based_still.png`: the first frame of the video.
- `lights_texture_based.mp4`, `lights_texture_based_still.mp4`: the `tacc` tracks, made with GPAC.
- `<media>.timeline.json`: the samples of the tracks, in the timeline format of [gltf-mpeg-media](../tools/gltf-mpeg-media/README.md#timed-metadata).
- `make_lights_texture_based.py`: generates all of the above.

```sh
python3 make_lights_texture_based.py --gpac <GPAC source tree or install prefix>
python3 make_lights_texture_based.py --table   # print the expected result above
```

### Player support

| Player | Result |
|---|---|
| XR Unity Player v1.2.0-rc1, rt-xr-gITFast `rt-xr/development` | Not supported. The video specular image plays, but the timed values never arrive: the media carrying them stops with a pipeline error ([rt-xr-gITFast#24](https://github.com/5G-MAG/rt-xr-gITFast/pull/24)). The app then lights the scene with its own fill light, ambient colour and reflection map, which replace the image-based light, and clears the background to a solid colour: the sky is not shown, and the metallic spheres reflect a grey studio gradient ([rt-xr-unity-player#143](https://github.com/5G-MAG/rt-xr-unity-player/issues/143)). |
| With rt-xr-gITFast#24 | The timed values are published at their media times (111 samples of each accessor in 22 s, the irradiance as 9 VEC3). The rendering is unchanged, for the reasons above. |

Tested on Android (Xiaomi 2201116SG, `scenecam` mode) with rt-xr-gITFast#24, [rt-xr-gITFast#28](https://github.com/5G-MAG/rt-xr-gITFast/pull/28) and [rt-xr-unity-player#177](https://github.com/5G-MAG/rt-xr-unity-player/pull/177), which fix [rt-xr-unity-player#143](https://github.com/5G-MAG/rt-xr-unity-player/issues/143):
- The sky goes from day to dusk and back, turns once in 20 s, is twice as bright from 6 s to 8 s and dark from 12 s to 14 s, in the background and in the reflections.
- The mirror sphere reflects the sky and the ground sharply, the satin sphere blurred, and the matte sphere takes the colour of the sky (blue by day, orange at dusk).
- The XR player maps the equirectangular image a quarter turn from the layout above: without rotation, the camera sees the yellow marker ahead and the green one behind.
- The irradiance coefficients are read but not applied: the ambient light comes from the skybox.

```sh
adb shell am start -S -n com.fivegmag.rtxrplayer/com.unity3d.player.UnityPlayerActivity --es xrtest "'lights_texture_based.gltf|scenecam|until=25'"
adb logcat -d -s Unity | grep -E "XRTEST timed publish|MPEG_lights_texture_based"
```

### Extensions used

- MPEG_lights_texture_based
- MPEG_media, MPEG_buffer_circular, MPEG_accessor_timed
- MPEG_texture_video (`lights_texture_based.gltf`)

### Screenshots

![lights_texture_based](metadata/lights_texture_based.jpg)
![lights_texture_based_still](metadata/lights_texture_based_still.jpg)

The first one is taken at 10 s (dusk, the sky turned by half a turn), with the player changes above.

### Legal

&#169; 2026, MotionSpell, <a alt="license" href="https://www.5g-mag.com/license">5G-MAG Public License</a>

  - Everything: scenes, specular images, timed metadata tracks and script
