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

| Player | Result |
|---|---|
| XR Unity Player v1.2.0-rc1, rt-xr-gITFast `rt-xr/development` | The updates are applied. Nodes added by an update are rendered but not found by index: the `XRTEST state` lines leave out the yellow cube, and the red cube after the sync sample at 15 s ([rt-xr-unity-player#174](https://github.com/5G-MAG/rt-xr-unity-player/issues/174)). |
| With [rt-xr-gITFast#27](https://github.com/5G-MAG/rt-xr-gITFast/pull/27) | Supported. |

Tested on Android (Xiaomi 2201116SG) with `rt-xr/development` plus rt-xr-gITFast#27:
- Every sample is applied at its media time, with its sync flag, including after the media loops.
- The cubes move, appear, stack, turn and disappear as in the timeline.
- At 17 s the player reports `1 update command(s) for nodes that are not in the active scene were discarded`.

```sh
adb shell am start -S -n com.fivegmag.rtxrplayer/com.unity3d.player.UnityPlayerActivity --es xrtest "'scene_dynamic.gltf|scenecam|until=25'"
adb logcat -d -s Unity | grep "XRTEST scene update"
```

The player applies node transforms, hierarchy changes, and added and removed nodes in place. An added node gets its transform and mesh only. The updates here stay within that. The other limits of the in-place update are tracked in [rt-xr-unity-player#175](https://github.com/5G-MAG/rt-xr-unity-player/issues/175).

### Extensions used

- MPEG_scene_dynamic
- MPEG_media
- KHR_materials_unlit

### Screenshot

![scene_dynamic](metadata/scene_dynamic.jpg)

### Legal

&#169; 2026, MotionSpell, <a alt="license" href="https://www.5g-mag.com/license">5G-MAG Public License</a>

  - Everything: scene, scene update track and script

## scene_dynamic_interactivity

### Summary

Reference scene for `MPEG_scene_dynamic` together with `MPEG_scene_interactivity` (ISO/IEC 23090-14:2025, 5.2.4 and 8.2.3): what happens to the behaviors of a scene when a scene update arrives. `scene_dynamic_interactivity.gltf` holds:
- a floor (a static collider, through `MPEG_node_interactivity`), a small grey cube, a red cube, a green and a blue cube, and a camera;
- proximity triggers between the red cube (the reference node) and the green or the blue cube, and `ACTION_SET_MATERIAL` actions;
- a yellow cube mesh and a white material that no node uses at first.

`MPEG_scene_dynamic` points to `scene_dynamic_interactivity.mp4`, a `mett` track: a sync sample at 0 s with the document of the file, then JSON Patches (`update_mode` 0). The updates move the red cube, which drives the triggers, and add or remove behaviors, so that each case of the scene update flow of 8.2.3 (Figure 13) happens once, at a known time:
- an on-going behavior that an update removes: its interrupt action is processed, then it stops;
- an on-going behavior with a pending delay that is still defined after an update: it continues, and its delayed action runs once;
- a behavior added by an update fires;
- an update deletes a node in the middle of the `nodes` array: the client updates the references (5.2.4), those of the interactivity included, and the later updates are written in the new numbering;
- a node added by an update, with a node-level collision trigger and gravity, takes part in a collision trigger.

No user input is needed. The media plays once: the material changes made by the actions are not part of the document, so a loop would not start from the original look.

### Timeline

| t (s) | Sample | Expected |
|---|---|---|
| 0 | sync sample: glTF document (6 nodes) | the original scene (sync sample: the document of the file). Behavior 0: the blue cube turns yellow 3 s after the red cube comes near it. Behavior 1: the green cube is white while the red cube is near it |
| 2 | patch: replace `/nodes/2/translation` | the red cube moves next to the green cube: behavior 1 is on-going, the green cube turns white |
| 5 | patch: remove `/scenes/0/extensions/MPEG_scene_interactivity/behaviors/1` | the update removes behavior 1 while it is on-going: its interrupt action turns the green cube grey, then it stops (Figure 13); behavior 0, not on-going, is built again from the new document |
| 7 | patch: replace `/nodes/2/translation` | the red cube moves next to the blue cube: behavior 0 launches its action, delayed by 3 s |
| 8 | patch: add `/scenes/0/extensions/MPEG_scene_interactivity/actions/-`; add `/scenes/0/extensions/MPEG_scene_interactivity/behaviors/-` | an update adds behavior 1 (the red cube is white while it is near the blue one): it fires, the red cube turns white. Behavior 0 is on-going (its delay is pending) and still defined: it continues |
| 10 | (no sample) | behavior 0's delayed action runs once: the blue cube turns yellow |
| 11 | patch: replace `/nodes/2/translation` | the red cube moves away |
| 12 | patch: remove `/scenes/0/nodes/1`; remove `/nodes/1` | the small grey cube, node 1, is deleted: the nodes after it are renumbered, and the client updates the references, those of the interactivity included (5.2.4) |
| 14 | patch: add `/scenes/0/extensions/MPEG_scene_interactivity/actions/-`; add `/scenes/0/extensions/MPEG_scene_interactivity/behaviors/-`; replace `/nodes/1/translation` | written in the new numbering (red 1, green 2): behavior 2 makes the green cube green again while the red cube is near it, and the red cube moves next to it |
| 16 | patch: add `/nodes/-`; add `/scenes/0/nodes/-`; add `/scenes/0/extensions/MPEG_scene_interactivity/triggers/-`; add `/scenes/0/extensions/MPEG_scene_interactivity/actions/-`; add `/scenes/0/extensions/MPEG_scene_interactivity/behaviors/-` | a yellow cube (new node 5, node-level collision with gravity) appears above the floor and falls; when it lands, the collision trigger between the floor and it fires behavior 3: the floor turns white. Behavior 2 is on-going and still defined: it continues |

### Consistency of the updates

Every update leaves a consistent scene graph (5.2.4). The grey cube is removed from the scene's root nodes in the same patch that deletes it, and no interactivity object references it. `make_scene_dynamic_interactivity.py` applies every patch, renumbers the node references as the client does (scene roots, children, and the node references of `MPEG_scene_interactivity` and `MPEG_node_interactivity`), and checks every node, material, trigger and action reference of each resulting document.

The timeline does not depend on what a behavior that is not on-going remembers across an update (for example whether its trigger was already entered), never leaves a reference to a deleted node, and never changes a trigger or action that an unchanged behavior references.

### Files

- `scene_dynamic_interactivity.gltf`, `scene_dynamic_interactivity.bin`: the scene.
- `scene_dynamic_interactivity.mp4`: the `mett` track, made with GPAC.
- `scene_dynamic_interactivity.timeline.json`: the samples of the track.
- `make_scene_dynamic_interactivity.py`: generates all of the above (it uses the geometry helpers of `make_scene_dynamic.py`).

```sh
python3 make_scene_dynamic_interactivity.py --gpac <GPAC source tree or install prefix>
python3 make_scene_dynamic_interactivity.py --table   # print the timeline above
```

### Player diagnostics

With the XR Unity Player test harness, the player logs one line per update that changes the interactivity, and one line when a behavior launches its actions:

```sh
adb shell am start -S -n com.fivegmag.rtxrplayer/com.unity3d.player.UnityPlayerActivity --es xrtest "'scene_dynamic_interactivity.gltf|scenecam|until=25'"
adb logcat -d -s Unity | grep -E "XRTEST (interactivity update|behavior|action)"
```

Expected (the media time of each update; the launch lines show the scene time, about 1 s later):
- 2 s: `behavior launched Behavior - 1` (the green cube turns white).
- 5 s: `behavior 1 is on-going and no more defined by the update`, then `interactivity update ... kept=0 interrupted=1 built=1 disposed=2` (the green cube turns grey).
- 7 s: `behavior launched Behavior - 0`.
- 8 s: `behavior 0 is on-going and still defined by the update`, `interactivity update ... kept=1 interrupted=0 built=1 disposed=0`, then `behavior launched Behavior - 1` (the red cube turns white).
- 10 s: one `action ... runs after its delay` (the blue cube turns yellow).
- 11 s: `behavior 1 is on-going and still defined by the update` (the red cube is still near the blue one when the update arrives; the update only moves it away, so no interactivity is rebuilt).
- 12 s: no interactivity line: the deletion only renumbers the nodes.
- 14 s: `interactivity update ... kept=0 interrupted=0 built=3 disposed=2`, then `behavior launched Behavior - 2` (the green cube turns green).
- 16 s: `behavior 2 is on-going and still defined by the update`, `interactivity update ... kept=1 interrupted=0 built=3 disposed=2`, then, when the yellow cube lands, `behavior launched Behavior - 3` (the floor turns white).

Tested on Android (Xiaomi 2201116SG) with rt-xr-gITFast `rt-xr/development` plus [rt-xr-gITFast#27](https://github.com/5G-MAG/rt-xr-gITFast/pull/27): two runs gave exactly these lines, with no exception and no limit warning. The screenshot below is taken at 22 s.

Without #27 (XR Unity Player v1.2.0-rc1, `rt-xr/development`), this scene is not supported: the update at 8 s fails with an exception and is lost, and the behaviors added at 8 s, 14 s and 16 s never fire ([rt-xr-unity-player#174](https://github.com/5G-MAG/rt-xr-unity-player/issues/174)).

### Screenshot

![scene_dynamic_interactivity](metadata/scene_dynamic_interactivity.jpg)

### Extensions used

- MPEG_scene_dynamic
- MPEG_scene_interactivity
- MPEG_node_interactivity
- MPEG_media
- KHR_materials_unlit

### Legal

&#169; 2026, MotionSpell, <a alt="license" href="https://www.5g-mag.com/license">5G-MAG Public License</a>

  - Everything: scene, scene update track and script
