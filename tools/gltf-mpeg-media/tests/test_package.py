"""End-to-end muxing through the GPAC Python bindings. Skipped when GPAC is not available.

Set GPAC_PATH to a GPAC source tree built in place (or an install prefix) to choose the build.
"""

import json
import shutil
import subprocess

import pytest

from gltf_mpeg_media import samples as S
from gltf_mpeg_media import timeline as T
from gltf_mpeg_media.model import METADATA
from gltf_mpeg_media.probe.mp4box import parse_info

gpac_mux = pytest.importorskip("gltf_mpeg_media.package.gpac_mux")

try:
    gpac_mux.load_libgpac()
except gpac_mux.GpacUnavailable as e:
    pytest.skip(f"GPAC Python bindings not available: {e}", allow_module_level=True)

TIMELINE = {"tracks": [
    {"type": "glat", "duration": 6, "samples": [
        {"t": 0, "events": [{"index": 0, "state": "play"}]},
        {"t": 2, "events": [{"index": 0, "state": "loop", "speed": -1.5, "startFrame": 2, "endFrame": 10,
                             "channels": [{"weight": 255, "channel": 0}]}]},
        {"t": 4, "applyToAll": True, "events": [{"index": 0, "state": "pause"}]}]},
    {"type": "mett", "samples": [
        {"t": 0, "gltf": {"asset": {"version": "2.0"}}},
        {"t": 1, "patch": [{"op": "add", "path": "/nodes", "value": []}]}]},
    {"type": "vcor", "precision": 2, "samples": [{"t": 0, "faceIndices": [0, 1, 2]}]},
    {"type": "post", "nodes": [4, 7], "samples": [{"t": 0, "matrices": [[1.0] * 16, [2.0] * 16]}]},
]}


@pytest.fixture(scope="module")
def muxed(tmp_path_factory):
    out = tmp_path_factory.mktemp("mux") / "meta.mp4"
    tracks = T.parse(TIMELINE)
    gpac_mux.mux(tracks, out)
    return out, tracks


def _mp4box_info(path):
    exe = shutil.which("MP4Box")
    if exe is None:
        pytest.skip("MP4Box not found")
    return subprocess.run([exe, "-info", str(path)], stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                          text=True).stdout


def _sample_entries(data, fourccs):
    """Bytes of each sample entry after data_reference_index, up to its first child box."""
    out = {}
    for cc in fourccs:
        i = data.find(cc.encode())
        size = int.from_bytes(data[i - 4:i], "big")
        out[cc] = data[i + 12:i - 4 + size]
    return out


def test_tracks_and_sample_entries(muxed):
    out, _ = muxed
    tracks = parse_info(_mp4box_info(out))
    assert [(t.kind, t.codecs) for t in tracks] == [
        (METADATA, "glat"), (METADATA, "mett"), (METADATA, "vcor"), (METADATA, "post")]
    entries = _sample_entries(out.read_bytes(), ["vcor", "post", "mett"])
    # the entry fields come first; GPAC may add a 'btrt' box after them
    assert entries["vcor"].startswith(S.vcor_entry_config(2))
    assert entries["post"].startswith(S.post_entry_config([4, 7], 0))
    # TextMetaDataSampleEntry: content_encoding (empty), then mime_format
    assert entries["mett"].startswith(b"\x00" + S.METT_MIME.encode() + b"\x00")


def test_samples_round_trip(muxed):
    """Packets as libav (the demuxer of the player's media pipeline) reads them."""
    out, tracks = muxed
    exe = shutil.which("ffprobe")
    if exe is None:
        pytest.skip("ffprobe not found")
    p = subprocess.run([exe, "-v", "error", "-show_entries", "stream=codec_type,codec_tag_string",
                        "-show_entries", "packet=stream_index,pts_time,data", "-show_data", "-of", "json", str(out)],
                       stdout=subprocess.PIPE, text=True, check=True)
    probe = json.loads(p.stdout)
    assert [(s["codec_type"], s["codec_tag_string"]) for s in probe["streams"]] == [
        ("data", "glat"), ("data", "mett"), ("data", "vcor"), ("data", "post")]
    for index, track in enumerate(tracks):
        packets = [k for k in probe["packets"] if k["stream_index"] == index]
        assert [float(k["pts_time"]) for k in packets] == [s.time for s in track.samples]
        assert [_hexdump(k["data"]) for k in packets] == [s.data for s in track.samples]
    glat = [_hexdump(k["data"]) for k in probe["packets"] if k["stream_index"] == 0]
    assert S.parse_glat_sample(glat[2]) == (True, [{"index": 0, "speed": 1.0, "state": 3, "order": 0,
                                                    "channels": []}])


def _hexdump(dump):
    # ffprobe: "00000000: 0001 0203 ...  ascii" per line of 16 bytes
    return b"".join(bytes.fromhex(line.split(":", 1)[1][:40].replace(" ", "")) for line in dump.strip().splitlines())


def test_output_does_not_depend_on_when_it_is_made(tmp_path, monkeypatch):
    import time
    monkeypatch.delenv("SOURCE_DATE_EPOCH", raising=False)
    tracks = T.parse(TIMELINE)
    first, second = tmp_path / "a.mp4", tmp_path / "b.mp4"
    gpac_mux.mux(tracks, first)
    time.sleep(1.1)
    gpac_mux.mux(tracks, second)
    assert first.read_bytes() == second.read_bytes()
    gpac_mux.mux(tracks, second, date=1765411200)  # 2025-12-11
    assert first.read_bytes() != second.read_bytes()
