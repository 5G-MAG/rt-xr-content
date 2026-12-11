## lights_punctual

### Summary

Reference scenes for `MPEG_lights_punctual` (ISO/IEC 23090-14:2025, 8.4.2.2): timed color, intensity and range of `KHR_lights_punctual` lights. A floor, a back wall, two white spheres and a box are lit by four lights:

| KHR light | Type | MPEG_lights_punctual | Timed values |
|---|---|---|---|
| 0 `lamp` | point, left | `nature` VIRTUAL | `color_accessor` (FLOAT VEC3) |
| 1 `spot` | spot, aimed at the right sphere | `nature` UNSPECIFIED | `intensity_accessor` and `range_accessor` (FLOAT SCALAR) |
| 2 `rim` | point, behind, blue | `nature` PHYSICAL_VIRTUAL | none: its KHR values stay constant |
| 3 `fill` | directional, dim | none (control) | none |

| Scene | Content |
|---|---|
| `lights_punctual.gltf` | The three MPEG lights in the shape of the JSON schema (A.16), a `lights` array. Timed values from `lights_punctual.mp4`. |
| `lights_punctual_flat.gltf` | The lamp only, in the flat shape of Table 58 (the members of one light directly in the extension), fed by the same color track. |
| `lights_punctual_static.gltf` | The three MPEG lights with no accessor and no media: every light keeps its KHR values. |

### Timed values

`lights_punctual.mp4` holds three timed metadata tracks (color, intensity, range), with 10 samples per second. The media loops every 20 s.

| t (s) | Light | Timed value | Expected |
|---|---|---|---|
| 0-20 | lamp | color | the left sphere and the floor around it turn red, yellow, green, cyan, blue, magenta (one turn every 10 s, so twice per loop) |
| 0-12, 14-20 | spot | intensity | the spot on the right pulses from dim to bright every 4 s |
| 12-14 | spot | intensity | the spot is off |
| 0-20 | spot | range | the spot fades out at its range: weak at 0 s (range 2 m, short of the sphere), strongest at 10 s (7 m), then weaker again |
| 0-20 | rim | none | constant blue rim light from behind (MPEG entry without accessor) |
| 0-20 | fill | none | constant dim white light from the front (no MPEG entry) |

### Carriage of the timed values

ISO/IEC 23090-14 defines no carriage for these accessors. The tracks use the `tacc` sample entry, a convention of the XR player's media pipeline ([rt-xr-maf-native](https://github.com/5G-MAG/rt-xr-maf-native), "Timed metadata tracks" in its README):
- Each sample holds a whole number of accessor elements: big-endian floats, one VEC3 or one SCALAR here.
- Each accessor has its own circular buffer and track, with a timed accessor information header.

Other players will not read these tracks.

### Two shapes of MPEG_lights_punctual

In the second edition of ISO/IEC 23090-14, Table 58 and the JSON schema (A.16) disagree:
- **Table 58** lists `light`, `nature` and the accessors directly in the file-level extension, so there is one light per file, with `nature` as a number (PHYSICAL = 0 …).
- **The schema** wraps them in a `lights` array, with `nature` as a string (`"PHYSICAL"` …).

Amendment 1 (FDAM, WG 03 N01800) settles it in favour of the schema: Table 58 becomes a `lights` array, and the light is defined in a new Table 67.

The main scene follows that shape. `lights_punctual_flat.gltf` keeps the second-edition Table 58 shape, for players and content that predate the amendment. All scenes write `nature` as a string, as the schema does. The XR player reads both shapes from the rt-xr-gITFast branch `feature/lights-punctual-array` on. Before it, the player reads only the flat shape.

### Files

- `<scene>.gltf`: the glTF scenes, with their buffers embedded.
- `lights_punctual.mp4`: the three `tacc` tracks, made with GPAC.
- `lights_punctual.timeline.json`: the samples of the tracks, in the timeline format of [gltf-mpeg-media](../tools/gltf-mpeg-media/README.md#timed-metadata).
- `make_lights_punctual.py`: generates all of the above. The timed values are functions of time, defined in the script.

```sh
python3 make_lights_punctual.py --gpac <GPAC source tree or install prefix>
python3 make_lights_punctual.py --table   # print the table above
```

### Player support

Tested on Android with the XR Unity Player 1.2.0, using rt-xr-maf-native with `tacc` support (branch `feature/timed-accessor-carriage`) and rt-xr-gITFast `feature/lights-punctual-array`:
- In the main scene, every sample of the three tracks is published at its media time, and the light changes are visible.
- The flat scene feeds the lamp only.
- The static scene publishes nothing and keeps the KHR values.

```sh
adb shell am start -S -n com.fivegmag.rtxrplayer/com.unity3d.player.UnityPlayerActivity --es xrtest "'lights_punctual.gltf|scenecam|until=25'"
adb logcat -d -s Unity | grep "XRTEST timed publish"
```

### Extensions used

- KHR_lights_punctual
- MPEG_lights_punctual
- MPEG_media, MPEG_buffer_circular, MPEG_accessor_timed (`lights_punctual.gltf`, `lights_punctual_flat.gltf`)

### Screenshots

![lights_punctual](metadata/lights_punctual.jpg)
![lights_punctual_flat](metadata/lights_punctual_flat.jpg)
![lights_punctual_static](metadata/lights_punctual_static.jpg)

### Legal

&#169; 2026, MotionSpell, <a alt="license" href="https://www.5g-mag.com/license">5G-MAG Public License</a>

  - Everything: scenes, timed metadata tracks and script
