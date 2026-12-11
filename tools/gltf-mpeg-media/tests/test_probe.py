import shutil
import subprocess
from pathlib import Path

import pytest

from gltf_mpeg_media.model import AUDIO, METADATA, VIDEO, ProbeError
from gltf_mpeg_media.probe import probe
from gltf_mpeg_media.probe.mp4box import parse_info
from gltf_mpeg_media.probe.mpd import parse_mpd

DATA = Path(__file__).parent / "data"


def info(name):
    return (DATA / name).read_text()


# -- MP4Box -------------------------------------------------------------------

def test_mp4_combined_skips_systems_tracks():
    tracks = parse_info(info("bbb_combined.info.txt"))
    assert [(t.kind, t.id, t.codecs) for t in tracks] == [
        (VIDEO, "201", "avc1.42C01E"),
        (AUDIO, "101", "mp4a.40.2"),
    ]
    video, audio = tracks
    assert video.fragment == "#track_ID=201"
    assert (video.width, video.height, video.fps) == (640, 360, 24.0)
    assert (audio.sample_rate, audio.channels) == (48000, 1)


def test_mp4_timed_metadata_tracks():
    tracks = parse_info(info("metadata_tracks.info.txt"))
    assert [(t.kind, t.id, t.codecs, t.fragment) for t in tracks] == [
        (METADATA, "1", "glat", "#track_ID=1"),
        (METADATA, "2", "mett", "#track_ID=2"),
        (METADATA, "3", "vcor", "#track_ID=3"),
        (METADATA, "4", "post", "#track_ID=4"),
    ]


def test_mp4_metadata_only_mime(monkeypatch):
    from gltf_mpeg_media.probe import mp4box
    monkeypatch.setattr(mp4box, "run_info", lambda path, mp4box="MP4Box": info("metadata_tracks.info.txt"))
    assert mp4box.probe_mp4("x.mp4", "x.mp4").mime_type == "application/mp4"


def test_mp4_fragmented_frame_rate():
    (video,) = parse_info(info("ccma_fragmented.info.txt"))
    assert (video.width, video.height) == (1920, 1080)
    assert video.codecs == "avc1.4D4028"
    assert video.fps == 30.0


def test_mp4_audio_only():
    (audio,) = parse_info(info("ccma_audio.info.txt"))
    assert audio.kind == AUDIO
    assert audio.sample_rate == 48000


@pytest.mark.skipif(not (shutil.which("gpac") and shutil.which("MP4Box")), reason="GPAC not installed")
def test_probe_generated_mp4(tmp_path):
    out = tmp_path / "gen.mp4"
    subprocess.run(["gpac", "avgen:dur=1", "enc:c=avc", "enc:c=aac", "-o", str(out)],
                   check=True, capture_output=True)
    media = probe(str(out), uri="gen.mp4")
    assert media.mime_type == "video/mp4"
    assert {t.kind for t in media.tracks} == {VIDEO, AUDIO}
    video = media.track(VIDEO)[1]
    assert video.codecs.startswith("avc1.")
    assert video.width and video.height and video.fps


def test_unsupported_location():
    with pytest.raises(ProbeError):
        probe("clip.webm")
    with pytest.raises(ProbeError):
        probe("https://example.com/clip.mp4")


# -- MPD ----------------------------------------------------------------------

MPD = """<?xml version="1.0"?>
<MPD xmlns="urn:mpeg:dash:schema:mpd:2011" type="static" profiles="urn:mpeg:dash:profile:isoff-live:2011">
 <Period>
  <AdaptationSet id="1" contentType="video" mimeType="video/mp4">
   <Representation id="v0" codecs="avc1.640028" width="1920" height="1080" frameRate="30000/1001"/>
   <Representation id="v1" codecs="avc1.64001F" width="1280" height="720" frameRate="30000/1001"/>
  </AdaptationSet>
  <AdaptationSet id="2" mimeType="audio/mp4" codecs="mp4a.40.2" audioSamplingRate="48000">
   <AudioChannelConfiguration schemeIdUri="urn:mpeg:dash:23003:3:audio_channel_configuration:2011" value="2"/>
   <Representation id="a0" bandwidth="128000"/>
  </AdaptationSet>
  <AdaptationSet id="3" mimeType="application/mp4" codecs="stpp">
   <Representation id="t0"/>
  </AdaptationSet>
 </Period>
</MPD>"""


def test_mpd_tracks():
    media = parse_mpd(MPD, "manifest.mpd")
    assert media.mime_type == "application/dash+xml"
    video, audio = media.tracks
    assert video.fragment == "#track=1"
    assert video.codecs == "avc1.640028,avc1.64001F"
    assert (video.width, video.height) == (1920, 1080)
    assert video.fps == 29.97
    assert audio.fragment == "#track=2"
    assert (audio.codecs, audio.sample_rate, audio.channels) == ("mp4a.40.2", 48000, 2)


def test_mpd_profiles_in_mime_type():
    media = parse_mpd(MPD, "manifest.mpd", profiles=True)
    assert media.mime_type == 'application/dash+xml;profiles="urn:mpeg:dash:profile:isoff-live:2011"'


def test_mpd_without_adaptation_set_id_uses_position(caplog):
    xml = MPD.replace(' id="1"', "").replace(' id="2"', "")
    media = parse_mpd(xml, "manifest.mpd")
    assert [t.fragment for t in media.tracks] == ["#track=0", "#track=1"]
    assert "has no @id" in caplog.text


def test_mpd_errors():
    with pytest.raises(ProbeError):
        parse_mpd("<MPD", "bad.mpd")
    with pytest.raises(ProbeError):
        parse_mpd('<MPD xmlns="urn:mpeg:dash:schema:mpd:2011"/>', "empty.mpd")
