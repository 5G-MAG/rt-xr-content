"""Timeline files: the timed metadata tracks to package into one MP4, as JSON.

{
  "timescale": 1000,                      # default timescale of the tracks
  "tracks": [
    {"type": "glat", "id": 1, "duration": 60.0,
     "samples": [{"t": 0.0, "events": [{"index": 0, "state": "play", "speed": 1.0}]},
                 {"t": 5.0, "applyToAll": true, "events": [{"index": 0, "state": "pause"}]}]},
    {"type": "mett", "samples": [{"t": 0.0, "gltf": {...}}, {"t": 2.0, "patch": [...]}]},
    {"type": "vcor", "precision": 2, "samples": [{"t": 0.0, "faceIndices": [0, 1, 1]}]},
    {"type": "post", "nodes": [4, 7], "morphTargets": 1,
     "samples": [{"t": 0.0, "matrices": [[...16...], [...16...]], "weights": [0.5]}]},
    {"type": "float", "fourcc": "xxxx", "samples": [{"t": 0.0, "values": [1.0, 0.5, 0.0]}]}
  ]
}

`t` is in seconds. A sample lasts until the next one; the last one until `duration` (seconds, end of the track),
or one second when `duration` is absent. `id` defaults to the position of the track, from 1.
"""

import json
from dataclasses import dataclass, field
from typing import Dict, List, Optional

from . import samples as S

DEFAULT_TIMESCALE = 1000


class TimelineError(ValueError):
    pass


@dataclass
class Sample:
    time: float          # seconds
    data: bytes
    sync: bool = True


@dataclass
class Track:
    fourcc: str                              # sample entry type
    id: int
    timescale: int = DEFAULT_TIMESCALE
    samples: List[Sample] = field(default_factory=list)
    config: Optional[bytes] = None           # sample entry fields after data_reference_index
    props: Dict[str, str] = field(default_factory=dict)   # extra GPAC PID properties (e.g. meta:mime)
    duration: Optional[float] = None         # seconds, end of the last sample

    @property
    def max_sample_size(self):
        return max((len(s.data) for s in self.samples), default=0)

    def durations(self):
        """Duration of each sample, in timescale units."""
        ticks = [round(s.time * self.timescale) for s in self.samples]
        end = round(self.duration * self.timescale) if self.duration is not None else (ticks[-1] + self.timescale if ticks else 0)
        out = []
        for i, t in enumerate(ticks):
            nxt = ticks[i + 1] if i + 1 < len(ticks) else end
            if nxt <= t:
                raise TimelineError(f"track {self.id} ({self.fourcc}): sample {i} at {self.samples[i].time}s "
                                    f"does not end after it starts (next sample or duration)")
            out.append(nxt - t)
        return out


def _glat(t, spec):
    data = []
    for s in spec["samples"]:
        data.append(Sample(float(s["t"]), S.glat_sample(s["events"], s.get("applyToAll", False))))
    t.samples = data


def _mett(t, spec):
    t.props["meta:mime"] = S.METT_MIME
    for i, s in enumerate(spec["samples"]):
        if ("gltf" in s) == ("patch" in s):
            raise TimelineError(f"mett sample {i}: give exactly one of 'gltf' (document) or 'patch' (JSON patch)")
        data, sync = S.mett_sample(s["gltf"] if "gltf" in s else s["patch"])
        t.samples.append(Sample(float(s["t"]), data, sync))
    if t.samples and not t.samples[0].sync:
        raise TimelineError("mett: the first sample shall be a glTF document ('gltf'), patches apply to it")


def _vcor(t, spec):
    precision = int(spec["precision"])
    t.config = S.vcor_entry_config(precision)
    for s in spec["samples"]:
        t.samples.append(Sample(float(s["t"]), S.vcor_sample(s["faceIndices"], precision)))


def _post(t, spec):
    nodes = list(spec["nodes"])
    morph = int(spec.get("morphTargets", 0))
    t.config = S.post_entry_config(nodes, morph)
    for i, s in enumerate(spec["samples"]):
        matrices, weights = s["matrices"], s.get("weights", [])
        if len(matrices) != len(nodes) or len(weights) != morph:
            raise TimelineError(f"post sample {i}: needs {len(nodes)} matrices and {morph} weights")
        t.samples.append(Sample(float(s["t"]), S.post_sample(matrices, weights)))


def _float(t, spec):
    for s in spec["samples"]:
        t.samples.append(Sample(float(s["t"]), S.float_sample(s["values"])))


BUILDERS = {S.GLAT: _glat, S.METT: _mett, S.VCOR: _vcor, S.POST: _post, "float": _float}


def parse(doc):
    timescale = int(doc.get("timescale", DEFAULT_TIMESCALE))
    tracks = []
    for position, spec in enumerate(doc.get("tracks", []), start=1):
        kind = spec.get("type")
        if kind not in BUILDERS:
            raise TimelineError(f"track {position}: unknown type '{kind}' (expected one of {', '.join(BUILDERS)})")
        if kind == "float" and "fourcc" not in spec:
            raise TimelineError(f"track {position} (float): 'fourcc' is required (the sample entry type the player expects)")
        fourcc = spec.get("fourcc", kind)
        if len(fourcc.encode("ascii")) != 4:
            raise TimelineError(f"track {position}: sample entry type '{fourcc}' is not a 4CC")
        t = Track(fourcc=fourcc, id=int(spec.get("id", position)),
                  timescale=int(spec.get("timescale", timescale)), duration=spec.get("duration"))
        try:
            BUILDERS[kind](t, spec)
        except (KeyError, TypeError) as e:
            raise TimelineError(f"track {position} ({kind}): missing or invalid field {e}")
        if not t.samples:
            raise TimelineError(f"track {position} ({kind}): no samples")
        if any(b.time < a.time for a, b in zip(t.samples, t.samples[1:])):
            raise TimelineError(f"track {position} ({kind}): samples are not in time order")
        t.durations()  # validates the timing
        tracks.append(t)
    if not tracks:
        raise TimelineError("the timeline has no tracks")
    ids = [t.id for t in tracks]
    if len(set(ids)) != len(ids):
        raise TimelineError(f"track ids are not unique: {ids}")
    return tracks


def load(path):
    with open(path, "r", encoding="utf-8") as f:
        return parse(json.load(f))
