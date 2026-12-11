import json
import struct

import pytest

from gltf_mpeg_media import samples as S
from gltf_mpeg_media import timeline as T


# -- glat (7.6.3.2) -------------------------------------------------------------

def test_glat_single_event_bytes():
    # flags, num_events | index, speed 16.16, state | order_id, num_channels
    assert S.glat_sample([{"index": 2, "state": "pause", "speed": 1.0}]) == bytes.fromhex(
        "00" "0001"
        "00000002" "00010000" "03"
        "00" "00000000")


def test_glat_loop_carries_frames_and_channels():
    data = S.glat_sample([{"index": 0, "state": "loop", "speed": -1.5, "startFrame": 2, "endFrame": 10,
                           "order": 1, "channels": [{"weight": 255, "channel": 0}, {"weight": 128, "channel": 3}]}])
    assert data == bytes.fromhex(
        "00" "0001"
        "00000000" "fffe8000" "06"
        "00000002" "0000000a"
        "01" "00000002"
        "ff" "00000000"
        "80" "00000003")


def test_glat_apply_to_all_flag_and_round_trip():
    events = [{"index": 0, "state": "stop_at_initial", "speed": 0.5}]
    data = S.glat_sample(events, apply_to_all=True)
    assert data[0] == 0x80
    apply_to_all, parsed = S.parse_glat_sample(data)
    assert apply_to_all is True
    assert parsed == [{"index": 0, "speed": 0.5, "state": 1, "order": 0, "channels": []}]


def test_glat_rejects_invalid_input():
    with pytest.raises(ValueError, match="exactly one event"):
        S.glat_sample([{"index": 0, "state": 0}, {"index": 1, "state": 0}], apply_to_all=True)
    with pytest.raises(ValueError, match="unknown animation state"):
        S.glat_sample([{"index": 0, "state": "jump"}])
    with pytest.raises(ValueError, match="out of range"):
        S.glat_sample([{"index": 0, "state": 64}])


def test_glat_states_match_table_26():
    assert list(S.ANIMATION_STATES.values()) == list(range(8))


# -- other sample formats --------------------------------------------------------

def test_mett_document_is_sync_patch_is_not():
    doc, sync = S.mett_sample({"asset": {"version": "2.0"}})
    assert sync is True and json.loads(doc) == {"asset": {"version": "2.0"}}
    _, sync = S.mett_sample([{"op": "remove", "path": "/nodes/0"}])
    assert sync is False


def test_vcor_entry_and_sample():
    assert S.vcor_entry_config(1) == b"\x20"
    assert S.vcor_entry_config(4) == b"\x80"
    assert S.vcor_sample([0, 1, 258], 2) == bytes.fromhex("00000003" "0000" "0001" "0102")
    with pytest.raises(ValueError):
        S.vcor_sample([256], 1)
    with pytest.raises(ValueError):
        S.vcor_entry_config(5)


def test_post_entry_and_sample():
    assert S.post_entry_config([4, 7], 1) == bytes.fromhex("0002" "00000004" "00000007" "0001")
    ident = [1.0, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1]
    data = S.post_sample([ident], [0.25])
    assert len(data) == 17 * 4
    assert struct.unpack(">17f", data) == tuple(ident + [0.25])


def test_float_sample_is_big_endian():
    assert S.float_sample([1.0, -2.0]) == bytes.fromhex("3f800000" "c0000000")


# -- timeline -----------------------------------------------------------------------

def test_timeline_builds_tracks_and_durations():
    tracks = T.parse({"tracks": [
        {"type": "glat", "duration": 10, "samples": [
            {"t": 0, "events": [{"index": 0, "state": "play"}]},
            {"t": 4.5, "events": [{"index": 0, "state": "pause"}]}]},
        {"type": "mett", "id": 7, "timescale": 90000, "samples": [
            {"t": 0, "gltf": {"asset": {"version": "2.0"}}},
            {"t": 1, "patch": [{"op": "add", "path": "/nodes", "value": []}]}]},
        {"type": "post", "nodes": [3], "samples": [{"t": 0, "matrices": [[0.0] * 16]}]},
    ]})
    glat, mett, post = tracks
    assert (glat.fourcc, glat.id, glat.timescale) == ("glat", 1, 1000)
    assert glat.durations() == [4500, 5500]
    assert glat.max_sample_size == 17
    assert (mett.id, mett.props) == (7, {"meta:mime": "model/gltf+json"})
    assert [s.sync for s in mett.samples] == [True, False]
    assert mett.durations() == [90000, 90000]  # the last sample lasts one second without duration
    assert post.config == bytes.fromhex("0001" "00000003" "0000")


@pytest.mark.parametrize("doc, message", [
    ({"tracks": []}, "no tracks"),
    ({"tracks": [{"type": "xyz", "samples": []}]}, "unknown type"),
    ({"tracks": [{"type": "glat", "samples": []}]}, "no samples"),
    ({"tracks": [{"type": "mett", "samples": [{"t": 0, "patch": []}]}]}, "first sample"),
    ({"tracks": [{"type": "float", "fourcc": "toolong", "samples": [{"t": 0, "values": [1]}]}]}, "not a 4CC"),
    ({"tracks": [{"type": "glat", "duration": 1, "samples": [
        {"t": 0, "events": []}, {"t": 2, "events": []}]}]}, "does not end after it starts"),
    ({"tracks": [{"type": "glat", "samples": [{"t": 2, "events": []}, {"t": 1, "events": []}]}]}, "time order"),
    ({"tracks": [{"type": "post", "nodes": [1], "samples": [{"t": 0, "matrices": []}]}]}, "needs 1 matrices"),
    ({"tracks": [{"type": "glat", "id": 1, "samples": [{"t": 0, "events": []}]},
                 {"type": "glat", "id": 1, "samples": [{"t": 0, "events": []}]}]}, "not unique"),
])
def test_timeline_errors(doc, message):
    with pytest.raises(T.TimelineError, match=message):
        T.parse(doc)


def test_float_track_defaults_to_tacc():
    (track,) = T.parse({"tracks": [{"type": "float", "samples": [{"t": 0, "values": [1.0, 2.0, 3.0]}]}]})
    assert track.fourcc == S.TACC == "tacc"
    assert track.samples[0].data == S.float_sample([1.0, 2.0, 3.0])
