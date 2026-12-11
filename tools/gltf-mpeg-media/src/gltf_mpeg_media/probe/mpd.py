"""Probe MPEG-DASH manifests (MPD)."""

import logging
import urllib.request
import xml.etree.ElementTree as ET

from ..model import AUDIO, VIDEO, MediaInfo, ProbeError, TrackInfo

NS = {"mpd": "urn:mpeg:dash:schema:mpd:2011"}
DASH_MIME = "application/dash+xml"
CHANNEL_CONFIG_23003 = "urn:mpeg:dash:23003:3:audio_channel_configuration:2011"


def fragment_for(adaptation_set_id):
    """MPEG_media track selector for a DASH AdaptationSet (MPD anchor, ISO/IEC 23009-1 Annex C)."""
    return f"#track={adaptation_set_id}"


def _kind(aset, reps):
    candidates = [aset.get("contentType"), aset.get("mimeType")] + [r.get("mimeType") for r in reps]
    for c in candidates:
        if c and c.startswith("video"):
            return VIDEO
        if c and c.startswith("audio"):
            return AUDIO
    return None


def _frame_rate(value):
    if not value:
        return None
    if "/" in value:
        num, den = value.split("/", 1)
        return round(int(num) / int(den), 3)
    return round(float(value), 3)


def _first(attr, *elements):
    for e in elements:
        v = e.get(attr)
        if v:
            return v
    return None


def _max_int(attr, reps, fallback=None):
    values = [int(r.get(attr)) for r in reps if r.get(attr)]
    if values:
        return max(values)
    return int(fallback) if fallback else None


def _channels(aset, reps):
    for e in [aset] + reps:
        for acc in e.findall("mpd:AudioChannelConfiguration", NS):
            value = acc.get("value", "")
            if acc.get("schemeIdUri") == CHANNEL_CONFIG_23003 and value.isdigit():
                return int(value)
    return None


def parse_mpd(xml_text, uri, profiles=False):
    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError as e:
        raise ProbeError(f"{uri}: invalid MPD: {e}")
    periods = root.findall("mpd:Period", NS)
    if not periods:
        raise ProbeError(f"{uri}: MPD has no Period")
    if len(periods) > 1:
        logging.warning(f"{uri}: MPD has {len(periods)} Periods, only the first one is probed")

    tracks = []
    for pos, aset in enumerate(periods[0].findall("mpd:AdaptationSet", NS)):
        reps = aset.findall("mpd:Representation", NS)
        kind = _kind(aset, reps)
        if kind is None:
            continue
        aset_id = aset.get("id")
        if aset_id is None:
            aset_id = str(pos)
            logging.warning(f"{uri}: AdaptationSet #{pos} has no @id, using its position '{aset_id}' "
                            f"as track selector; set AdaptationSet@id in the MPD so players can resolve it")
        codecs = aset.get("codecs")
        if not codecs:
            unique = list(dict.fromkeys(r.get("codecs") for r in reps if r.get("codecs")))
            codecs = ",".join(unique)
        if not codecs:
            raise ProbeError(f"{uri}: AdaptationSet {aset_id} has no @codecs")
        t = TrackInfo(kind=kind, id=aset_id, fragment=fragment_for(aset_id), codecs=codecs)
        if kind == VIDEO:
            t.width = _max_int("width", reps, aset.get("maxWidth") or aset.get("width"))
            t.height = _max_int("height", reps, aset.get("maxHeight") or aset.get("height"))
            rates = [_frame_rate(r.get("frameRate")) for r in reps if r.get("frameRate")]
            t.fps = max(rates) if rates else _frame_rate(aset.get("frameRate") or aset.get("maxFrameRate"))
        else:
            sr = _first("audioSamplingRate", *reps, aset)
            t.sample_rate = int(sr.split()[0]) if sr else None
            t.channels = _channels(aset, reps)
        tracks.append(t)

    if not tracks:
        raise ProbeError(f"{uri}: no audio or video AdaptationSet found")
    mime = DASH_MIME
    if profiles and root.get("profiles"):
        mime = f'{DASH_MIME};profiles="{root.get("profiles")}"'
    return MediaInfo(uri=uri, mime_type=mime, tracks=tracks)


def read_mpd(location):
    if location.startswith(("http://", "https://")):
        with urllib.request.urlopen(location, timeout=30) as r:
            return r.read()
    with open(location, "rb") as f:
        return f.read()


def probe_mpd(location, uri, profiles=False):
    return parse_mpd(read_mpd(location), uri, profiles=profiles)
