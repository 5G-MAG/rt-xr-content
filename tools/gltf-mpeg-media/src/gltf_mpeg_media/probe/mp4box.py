"""Probe ISOBMFF (MP4) files with GPAC's MP4Box."""

import re
import shutil
import subprocess

from ..model import AUDIO, METADATA, VIDEO, MediaInfo, ProbeError, TrackInfo

HANDLERS = {"vide": VIDEO, "soun": AUDIO, "meta": METADATA}

# RFC 4337: MP4 files without audio or video
METADATA_MIME = "application/mp4"

TRACK_HEADER = re.compile(r"^# Track (\d+) Info - ID (\d+) - TimeScale (\d+)", re.M)
MEDIA_TYPE = re.compile(r"Media Type: (\w+):(\S+)")
CODECS = re.compile(r"RFC6381 Codec Parameters: (\S+)")
VISUAL_SIZE = re.compile(r"Visual Size (\d+) x (\d+)")
SAMPLE_ENTRY_SIZE = re.compile(r"width=(\d+) height=(\d+)")
CFR = re.compile(r"Media Samples: \d+ - CFR ([\d.]+)/sec")
MEDIA_SAMPLES = re.compile(r"Media Samples: (\d+)")
MEDIA_DURATION = re.compile(r"^Media Duration (\d+):(\d+):([\d.]+)", re.M)
FRAGMENTED = re.compile(r"Fragmented track: (\d+) samples - Media Duration (\d+):(\d+):([\d.]+)")
SAMPLE_RATE = re.compile(r"[Ss]ample ?[Rr]ate[ =:]*(\d+)")
CHANNELS = re.compile(r"(\d+) [Cc]hannel")


def fragment_for(track_id):
    """MPEG_media track selector for an ISOBMFF track (ISO/IEC 14496-12, Annex C)."""
    return f"#track_ID={track_id}"


def _seconds(h, m, s):
    return int(h) * 3600 + int(m) * 60 + float(s)


def _fps(block):
    m = CFR.search(block)
    if m:
        return round(float(m.group(1)), 3)
    m = FRAGMENTED.search(block)
    if m:
        samples, duration = int(m.group(1)), _seconds(*m.groups()[1:])
    else:
        s, d = MEDIA_SAMPLES.search(block), MEDIA_DURATION.search(block)
        if not (s and d):
            return None
        samples, duration = int(s.group(1)), _seconds(*d.groups())
    if samples == 0 or duration == 0:
        return None
    return round(samples / duration, 3)


def parse_info(text):
    """Parse `MP4Box -info` output into a list of TrackInfo (video, audio and timed metadata tracks).

    For a timed metadata track, `codecs` is the sample entry type (e.g. glat), as GPAC reports it."""
    tracks = []
    headers = list(TRACK_HEADER.finditer(text))
    for i, h in enumerate(headers):
        end = headers[i + 1].start() if i + 1 < len(headers) else len(text)
        block = text[h.start():end]
        mt = MEDIA_TYPE.search(block)
        if not mt or mt.group(1) not in HANDLERS:
            continue
        kind = HANDLERS[mt.group(1)]
        track_id = h.group(2)
        codecs = CODECS.search(block)
        t = TrackInfo(
            kind=kind,
            id=track_id,
            fragment=fragment_for(track_id),
            codecs=codecs.group(1) if codecs else mt.group(2),
        )
        if kind == VIDEO:
            size = VISUAL_SIZE.search(block) or SAMPLE_ENTRY_SIZE.search(block)
            if size:
                t.width, t.height = int(size.group(1)), int(size.group(2))
            t.fps = _fps(block)
        elif kind == AUDIO:
            sr = SAMPLE_RATE.search(block)
            ch = CHANNELS.search(block)
            t.sample_rate = int(sr.group(1)) if sr else None
            t.channels = int(ch.group(1)) if ch else None
        tracks.append(t)
    return tracks


def run_info(path, mp4box="MP4Box"):
    exe = shutil.which(mp4box)
    if exe is None:
        raise ProbeError(f"MP4Box not found ('{mp4box}'); install GPAC (https://gpac.io) or pass --mp4box")
    p = subprocess.run([exe, "-info", str(path)], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    if p.returncode != 0:
        raise ProbeError(f"MP4Box -info {path} failed:\n{p.stdout}")
    return p.stdout


def probe_mp4(path, uri, mp4box="MP4Box"):
    tracks = parse_info(run_info(path, mp4box))
    if not tracks:
        raise ProbeError(f"{path}: no audio, video or timed metadata track found")
    if any(t.kind == VIDEO for t in tracks):
        mime = "video/mp4"
    elif any(t.kind == AUDIO for t in tracks):
        mime = "audio/mp4"
    else:
        mime = METADATA_MIME
    return MediaInfo(uri=uri, mime_type=mime, tracks=tracks)
