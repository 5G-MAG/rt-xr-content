# Tests of the adb helper rtxrcontent.py that need no device: subprocess.run is replaced and the commands it receives are recorded.
# Run from the root of the repository: python3 -m pytest tests

import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import rtxrcontent  # noqa: E402


class Recorder:
    def __init__(self, fail_on=None):
        self.calls = []
        self.fail_on = fail_on

    def __call__(self, cmd, **kwargs):
        self.calls.append(list(cmd))
        code = 1 if self.fail_on and self.fail_on in cmd else 0
        return subprocess.CompletedProcess(cmd, code, stdout="", stderr="")


def device_commands(calls):
    # the adb shell command words after "adb shell", e.g. "unzip", "chmod"
    return [c[2] for c in calls if c[:2] == ["adb", "shell"]]


def test_unzip_makes_the_pushed_folder_readable_for_the_app(monkeypatch):
    recorder = Recorder()
    monkeypatch.setattr(subprocess, "run", recorder)
    rtxrcontent.unzip_remote_dir(Path("/storage/emulated/0/Android/data/com.fivegmag.rtxrplayer/files/hello_xr.zip"))
    # remove the old folder, unzip, make it readable, remove the zip
    assert device_commands(recorder.calls) == ["rm", "unzip", "chmod", "rm"]
    chmod = [c for c in recorder.calls if "chmod" in c][0]
    assert chmod == ["adb", "shell", "chmod", "-R", "a+rX", "/storage/emulated/0/Android/data/com.fivegmag.rtxrplayer/files/hello_xr"]


def test_the_zip_is_removed_after_the_folder_was_made_readable(monkeypatch):
    recorder = Recorder()
    monkeypatch.setattr(subprocess, "run", recorder)
    rtxrcontent.unzip_remote_dir(Path("/data/files/scenes.zip"))
    last = recorder.calls[-1]
    assert last == ["adb", "shell", "rm", "/data/files/scenes.zip"]


def test_a_failing_chmod_is_reported(monkeypatch):
    monkeypatch.setattr(subprocess, "run", Recorder(fail_on="chmod"))
    with pytest.raises(subprocess.CalledProcessError):
        rtxrcontent.unzip_remote_dir(Path("/data/files/scenes.zip"))
