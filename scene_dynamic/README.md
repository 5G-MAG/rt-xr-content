## scene_dynamic

### Summary

Reference scene for `MPEG_scene_dynamic` (ISO/IEC 23090-14:2025, 5.2.4 and 7.2). `scene_dynamic.gltf` holds:
- a floor, a red, a green and a blue cube, and a camera;
- a yellow cube mesh that no node uses at first.

`MPEG_scene_dynamic` on the scene points to `scene_dynamic.mp4`, a timed metadata track with the sample entry `mett` (`mime_format` `model/gltf+json`). Its samples are scene updates:
- **sync samples** hold a complete glTF document;
- **the other samples** hold a JSON Patch (RFC 6902), applied to the document produced by the previous sample (`update_mode` 0, the default when the sample entry has no `glTC` box).

The media loops every 20 s. The sample at 0 s is the document of `scene_dynamic.gltf` itself, so every loop starts from the original scene.

### Timeline

| t (s) | Sample | Expected |
|---|---|---|
| 0 | sync sample: glTF document (5 nodes) | the original scene: red, green and blue cubes in a row (sync sample: the document of the file) |
| 3 | patch: replace `/nodes/1/translation` | the red cube moves to the front |
| 5 | patch: add `/nodes/-`; add `/scenes/0/nodes/-` | a yellow cube appears in front of the green one (new node 5, with a mesh of the file) |
| 7 | patch: remove `/scenes/0/nodes/2`; add `/nodes/3/children`; replace `/nodes/2/translation` | the green cube jumps onto the blue one: it becomes a child of the blue cube |
| 9 | patch: add `/nodes/3/rotation` | the blue cube turns by 45 degrees, and the green cube on top of it turns with it |
| 11 | patch: remove `/scenes/0/nodes/1` | the red cube disappears: it is no longer in the scene (the node stays in the document) |
| 13 | patch: remove `/scenes/0/nodes/3`; remove `/nodes/5` | the yellow cube disappears: node 5, the last node, is deleted |
| 15 | sync sample: glTF document (6 nodes) | a new complete document: the four cubes in a diagonal line, the green one back on the floor |
| 17 | patch: replace `/nodes/9/translation`; replace `/nodes/2/translation` | the green cube moves forward; the command for node 9, which does not exist, is discarded |

### Consistency of the updates

5.2.4 requires the scene graph to stay consistent after each update. The patches here never leave a dangling node index:
- a node is removed from the scene before it is deleted;
- only the last node of the `nodes` array is deleted, so no index moves;
- a node that becomes a child is removed from the scene's root nodes in the same patch.

`make_scene_dynamic.py` applies every patch itself, discarding commands for nodes that are not in the document as 5.2.4 says, and checks each resulting document before writing the track.

### Files

- `scene_dynamic.gltf`, `scene_dynamic.bin`: the scene. The geometry is in the `.bin`, so that the documents carried in the sync samples stay small (about 5 KB).
- `scene_dynamic.mp4`: the `mett` track, made with GPAC.
- `scene_dynamic.timeline.json`: the samples of the track, in the timeline format of [gltf-mpeg-media](../tools/gltf-mpeg-media/README.md#timed-metadata).
- `make_scene_dynamic.py`: generates all of the above. The sync sample at 0 s is the scene document, so the script describes the media before muxing it, and checks after muxing that the MP4 matches that description.

```sh
python3 make_scene_dynamic.py --gpac <GPAC source tree or install prefix>
python3 make_scene_dynamic.py --table   # print the timeline above
```

### Player support

Tested on Android with the XR Unity Player 1.2.0 and the rt-xr-gITFast timed metadata fix (`fix/timed-metadata-scene-transform`):
- Every sample is applied at its media time, with its sync flag, including after the media loops.
- The cubes move, appear, stack, turn and disappear as in the timeline.
- At 17 s the player reports `1 update command(s) for nodes that are not in the active scene were discarded`.

The player applies node transforms, hierarchy changes, and added and removed nodes in place. An added node gets its transform and mesh only. The updates here stay within that.

```sh
adb shell am start -S -n com.fivegmag.rtxrplayer/com.unity3d.player.UnityPlayerActivity --es xrtest "'scene_dynamic.gltf|scenecam|until=25'"
adb logcat -d -s Unity | grep "XRTEST scene update"
```

The `XRTEST state` lines list only the nodes loaded with the file. The cubes created by an update (yellow, and red again after the sync sample at 15 s) are rendered but not listed.

### Extensions used

- MPEG_scene_dynamic
- MPEG_media
- KHR_materials_unlit

### Screenshot

![scene_dynamic](metadata/scene_dynamic.jpg)

### Legal

&#169; 2026, MotionSpell, <a alt="license" href="https://www.5g-mag.com/license">5G-MAG Public License</a>

  - Everything: scene, scene update track and script
