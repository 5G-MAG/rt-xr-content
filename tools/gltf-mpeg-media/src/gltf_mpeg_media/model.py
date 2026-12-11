from dataclasses import dataclass, field, asdict
from typing import List, Optional

VIDEO = "video"
AUDIO = "audio"
METADATA = "metadata"   # timed metadata track ('meta' handler), e.g. glat / mett / vcor / post


class ProbeError(Exception):
    pass


@dataclass
class TrackInfo:
    kind: str                       # VIDEO | AUDIO | METADATA
    id: str                         # ISOBMFF track_ID, or DASH AdaptationSet@id
    fragment: str                   # URL fragment selecting the track (MPEG_media track.track)
    codecs: str                     # RFC 6381 codecs parameter
    width: Optional[int] = None
    height: Optional[int] = None
    fps: Optional[float] = None
    sample_rate: Optional[int] = None
    channels: Optional[int] = None


@dataclass
class MediaInfo:
    uri: str
    mime_type: str
    tracks: List[TrackInfo] = field(default_factory=list)

    def track(self, kind, index=None):
        """Return (index, track): the track at `index`, or the first one of `kind`."""
        if index is not None:
            if not 0 <= index < len(self.tracks):
                raise ProbeError(f"{self.uri}: track index {index} out of range ({len(self.tracks)} tracks)")
            t = self.tracks[index]
            if t.kind != kind:
                raise ProbeError(f"{self.uri}: track {index} is {t.kind}, expected {kind}")
            return index, t
        for i, t in enumerate(self.tracks):
            if t.kind == kind:
                return i, t
        raise ProbeError(f"{self.uri}: no {kind} track found")

    def to_alternative(self):
        return {
            "uri": self.uri,
            "mimeType": self.mime_type,
            "tracks": [{"track": t.fragment, "codecs": t.codecs} for t in self.tracks],
        }

    def to_dict(self):
        return asdict(self)
