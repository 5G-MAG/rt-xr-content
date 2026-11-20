import json
from pathlib import Path

from click.testing import CliRunner

from gltf_mpeg_media import cli as cli_module
from gltf_mpeg_media.cli import cli

from .test_chain import mp4, scene


def write_scene(path):
    path.write_text(json.dumps(scene()))


def test_add_with_flags_shares_combined_media(tmp_path, monkeypatch):
    calls = []

    def fake_probe(location, uri=None, **kwargs):
        calls.append((location, uri))
        return mp4(uri=uri)

    monkeypatch.setattr(cli_module, "probe", fake_probe)
    (tmp_path / "media").mkdir()
    (tmp_path / "out").mkdir()
    write_scene(tmp_path / "in.gltf")
    monkeypatch.chdir(tmp_path)

    r = CliRunner().invoke(cli, ["add", "in.gltf", "-o", "out/scene.gltf",
                                 "--video", "media/av.mp4", "--material", "Screen",
                                 "--audio", "media/av.mp4", "--node", "Speaker", "--loop"])
    assert r.exit_code == 0, r.output
    g = json.loads((tmp_path / "out" / "scene.gltf").read_text())
    media = g["extensions"]["MPEG_media"]["media"]
    assert len(media) == 1
    assert media[0]["loop"] is True
    assert media[0]["alternatives"][0]["uri"] == "../media/av.mp4"
    assert calls == [(str(tmp_path / "media" / "av.mp4"), "../media/av.mp4")]


def test_add_with_spec(tmp_path, monkeypatch):
    monkeypatch.setattr(cli_module, "probe", lambda location, uri=None, **kw: mp4(uri=uri))
    write_scene(tmp_path / "in.gltf")
    spec = {"count": 4, "media": [{"name": "movie", "alternatives": ["https://cdn.example/x.mpd", "x.mp4"],
                                   "bindings": [{"type": "video", "material": "Screen", "format": "RGBA"},
                                                {"type": "audio", "node": "Speaker", "frameSamples": 2048}]}]}
    (tmp_path / "spec.json").write_text(json.dumps(spec))
    r = CliRunner().invoke(cli, ["add", str(tmp_path / "in.gltf"), "-o", str(tmp_path / "out.gltf"),
                                 "--spec", str(tmp_path / "spec.json")])
    assert r.exit_code == 0, r.output
    g = json.loads((tmp_path / "out.gltf").read_text())
    alts = g["extensions"]["MPEG_media"]["media"][0]["alternatives"]
    assert [a["uri"] for a in alts] == ["https://cdn.example/x.mpd", "x.mp4"]
    assert g["buffers"][-1]["extensions"]["MPEG_buffer_circular"]["count"] == 4
    assert g["accessors"][-1]["count"] == 2048


def test_add_requires_binding_target(tmp_path):
    write_scene(tmp_path / "in.gltf")
    r = CliRunner().invoke(cli, ["add", str(tmp_path / "in.gltf"), "-o", str(tmp_path / "o.gltf"),
                                 "--video", "x.mp4"])
    assert r.exit_code != 0
    assert "--material" in r.output


def test_strip(tmp_path, monkeypatch):
    monkeypatch.setattr(cli_module, "probe", lambda location, uri=None, **kw: mp4(uri=uri))
    write_scene(tmp_path / "in.gltf")
    runner = CliRunner()
    runner.invoke(cli, ["add", str(tmp_path / "in.gltf"), "-o", str(tmp_path / "p.gltf"),
                        "--audio", "x.mp4", "--node", "Speaker"])
    r = runner.invoke(cli, ["strip", str(tmp_path / "p.gltf"), "-o", str(tmp_path / "s.gltf")])
    assert r.exit_code == 0, r.output
    assert json.loads((tmp_path / "s.gltf").read_text()) == scene()
