## animation_timing

### Summary

Reference scenes for `MPEG_animation_timing` (ISO/IEC 23090-14:2025, 5.5.2 and 7.6). Coloured cubes carry glTF animations. A timed metadata track (`glat`) controls them, and its samples follow the timeline below.

| Scene | Content |
|---|---|
| `animation_timing_basic.gltf` | Smoke test. Three cubes; loop, pause, play, update, stop_at_final, a reverse loop, a loop over a frame range, and apply_to_all stop_at_initial and restart. 20 s. |
| `animation_timing.gltf` | Every state of Table 26 (play, stop_at_initial, stop_at_final, pause, restart, update, loop, loop_relative), speeds, frame ranges, apply_to_all, order_id, channel weights, and a reserved state. Four cubes. 60 s. |

How the scenes are built:
- Each glTF scene has `MPEG_animation_timing` on its scene. It points to a BYTE SCALAR timed accessor (`MPEG_accessor_timed`) in an `MPEG_buffer_circular` buffer.
- That buffer is fed by the `glat` track of an MP4 file (`MPEG_media`, `application/mp4`, autoplay, looped).
- Each sample is a glTFAnimationSample (7.6.3.2).
- glTF animations play once, so the timelines start them with `loop` to keep them moving.
- The first and last poses of every animation differ, so `stop_at_initial` and `stop_at_final` can be told apart.

Animations: `#0` red cube turns 270° about Y, `#1` green cube rises 0.6 m, `#2` blue cube grows from 0.6 to 1.4 times its size. In `animation_timing.gltf`, `#3` (yellow cube) has three channels: translation (channel 0), rotation (1) and scale (2). Every animation lasts 4 s, with one keyframe per second (frames 0 to 4).

### Timelines

The media loops, so each timeline repeats.

#### animation_timing_basic.gltf (20 s, looping)

| t (s) | Sample | Expected |
|---|---|---|
| 0 | loop #0; loop #1; loop #2 | all three move continuously |
| 5 | pause #0 | red stops a quarter of the way through its turn |
| 7 | play #0; update #1 speed 2 | red resumes, plays to the end of its turn once and stays there; green loops twice as fast |
| 10 | stop_at_final #1; loop #2 speed -1 | green stops at the top; blue loops backwards (shrinks) |
| 13 | loop #0 frames 1-3 | red loops over the 1 s - 3 s part of its turn |
| 16 | apply_to_all stop_at_initial | all three back to their first pose, stopped |
| 18 | apply_to_all restart | all three play once from the beginning |

#### animation_timing.gltf (60 s, looping)

| t (s) | Sample | Expected |
|---|---|---|
| 0 | loop #0; loop #1; loop #2; loop #3 | all four loop over their whole clip |
| 3 | pause #0 | red stops where it is (3/4 of its turn) |
| 5 | play #0 | red resumes, plays to the end of its turn once and stays there |
| 8 | loop #0 speed 2 | red loops twice as fast |
| 10 | loop #0 speed -1 | red loops backwards |
| 12 | stop_at_final #2 | blue stops at its largest size |
| 14 | stop_at_initial #2 | blue stops at its smallest size |
| 16 | restart #2 | blue grows once from the smallest size and stays at the largest |
| 20 | loop #2 frames 1-3 | blue loops between 1 s and 3 s of its clip (sizes 0.8 to 1.2) |
| 22 | update #2 speed 0.5 | blue keeps looping at half speed |
| 24 | loop_relative #1 | green climbs: each pass starts where the previous one ended (0.6 m higher) |
| 30 | stop_at_initial #1 | green back to its first position, stopped |
| 32 | apply_to_all pause | every cube stops where it is |
| 34 | apply_to_all play | every running cube resumes, playing to the end of its clip once |
| 36 | loop #3 weights 255/255/255 | yellow loops with all three channels at full weight |
| 40 | loop #3 weights 255/128/0 | yellow loops with channel weights 255, 128 and 0 (the player applies their mean, 0.5, to the whole animation) |
| 44 | pause #3 order 2; loop #3 speed 2 order 1; loop #0 | lower order_id first: red loops again; yellow loops at speed 2 then pauses, so it ends paused |
| 46 | state 9 #0 | reserved state 9: ignored with a warning, red keeps looping |
| 48 | apply_to_all stop_at_initial | every cube back to its first pose, stopped |
| 52 | apply_to_all restart | every cube plays once from the beginning |
| 56 | apply_to_all stop_at_final | every cube at its last pose, stopped |

### Files

- `<scene>.gltf`: the glTF scene, with its buffers embedded.
- `<scene>.mp4`: the `glat` track, made with GPAC.
- `<scene>.timeline.json`: the samples of the track, in the timeline format of [gltf-mpeg-media](../tools/gltf-mpeg-media/README.md#timed-metadata).
- `make_animation_timing.py`: generates all of the above. The expected result of each sample is defined next to the sample.

```sh
python3 make_animation_timing.py --gpac <GPAC source tree or install prefix>
python3 make_animation_timing.py --table   # print the timelines above
```

It needs the GPAC Python bindings (see the tool's README). The MP4 files are reproducible: the same timeline gives the same file.

### Player support

Tested on Android with the XR Unity Player 1.2.0. The player needs the rt-xr-gITFast fix that lets timed metadata extensions receive their samples (branch `fix/timed-metadata-scene-transform`); without it the extension is ignored. With the fix, every sample is applied at its media time, except for two known gaps in the player:
- `loop_relative` loops like `loop`: the green cube does not climb from pass to pass.
- Channel weights have no visible effect: the yellow cube moves the same way at weights 255/128/0 as at full weight.

To run a scene with the test harness (see the player's `docs/testing.md`):

```sh
adb shell am start -S -n com.fivegmag.rtxrplayer/com.unity3d.player.UnityPlayerActivity --es xrtest "'animation_timing.gltf|scenecam|until=65'"
adb logcat -d -s Unity | grep "XRTEST animation timing apply"
```

The player's Animation card (play/pause button) also drives these animations: pressing it overrides the timed samples until the next one.

### Extensions used

- MPEG_media
- MPEG_buffer_circular
- MPEG_accessor_timed
- MPEG_animation_timing
- KHR_materials_unlit

### Screenshots

![animation_timing](metadata/animation_timing.jpg)
![animation_timing_basic](metadata/animation_timing_basic.jpg)

### Legal

&#169; 2026, MotionSpell, <a alt="license" href="https://www.5g-mag.com/license">5G-MAG Public License</a>

  - Everything: scenes, timed metadata tracks and script
