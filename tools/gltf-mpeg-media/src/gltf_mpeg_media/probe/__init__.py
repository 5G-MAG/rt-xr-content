from pathlib import PurePosixPath
from urllib.parse import urlparse

from ..model import ProbeError
from .mp4box import probe_mp4
from .mpd import probe_mpd

MP4_SUFFIXES = {".mp4", ".m4v", ".m4a", ".mov", ".cmfv", ".cmfa"}


def is_dash(location):
    return PurePosixPath(urlparse(location).path).suffix.lower() == ".mpd"


def probe(location, uri=None, mp4box="MP4Box", dash_profiles=False):
    """Probe a local MP4 file, or a local / remote MPD.

    `location` is where the media is read from, `uri` is what gets written in the glTF.
    """
    uri = uri or location
    if is_dash(location):
        return probe_mpd(location, uri, profiles=dash_profiles)
    if location.startswith(("http://", "https://")):
        raise ProbeError(f"{location}: remote MP4 is not supported, download it or use a DASH manifest")
    if PurePosixPath(location).suffix.lower() not in MP4_SUFFIXES:
        raise ProbeError(f"{location}: unsupported media type (expected .mp4 or .mpd)")
    return probe_mp4(location, uri, mp4box=mp4box)
