"""Mux timed metadata tracks into an MP4 with the GPAC Python bindings (libgpac).

A FilterCustom source creates one output PID per track and sends one packet per sample to the mp4mx filter.
- The sample entry type is given as CodecID: mp4mx writes an unknown codec ID as a generic sample entry with
  that 4CC, and DecoderConfig, unwrapped, as the entry fields after data_reference_index.
- 'mett' is written natively by mp4mx (TextMetaDataSampleEntry) from the meta:mime property.

GPAC is located with `gpac_path` (or the GPAC_PATH environment variable): a GPAC source tree built in place
(share/python, bin/gcc/libgpac.*) or an install prefix (share/gpac/python, lib/libgpac.*). Without it, an
importable `libgpac` module is used, then the Homebrew install.
"""

import atexit
import contextlib
import ctypes
import ctypes.util
import io
import logging
import os
import sys
from pathlib import Path

from ..timeline import Track

log = logging.getLogger(__name__)

HOMEBREW_PREFIXES = ("/opt/homebrew/opt/gpac", "/usr/local/opt/gpac")
LIB_NAMES = ("libgpac.dylib", "libgpac.so", "libgpac.dll")

_gpac = None


class GpacUnavailable(RuntimeError):
    pass


def _find(root):
    """(python package dir, library path) of a GPAC source tree or install prefix, or None."""
    root = Path(root)
    for py_dir, lib_dir in ((root / "share" / "python", root / "bin" / "gcc"),
                            (root / "share" / "gpac" / "python", root / "lib")):
        if not (py_dir / "libgpac").is_dir():
            continue
        for name in LIB_NAMES:
            if (lib_dir / name).exists():
                return py_dir, lib_dir / name
    return None


@contextlib.contextmanager
def _libgpac_loaded_from(lib_path):
    """The bindings load libgpac by bare name: redirect that load to `lib_path` while they are imported,
    so the wanted build is used whatever DYLD_LIBRARY_PATH / LD_LIBRARY_PATH say."""
    original = ctypes.cdll.LoadLibrary

    def load(name):
        if lib_path is not None and os.path.basename(str(name)).startswith("libgpac"):
            return original(str(lib_path))
        return original(name)

    ctypes.cdll.LoadLibrary = load
    try:
        yield
    finally:
        ctypes.cdll.LoadLibrary = original


def _import(py_dir, lib_path):
    if py_dir is not None and str(py_dir) not in sys.path:
        sys.path.insert(0, str(py_dir))
    out = io.StringIO()
    # the bindings print their warnings (numpy, ABI version) on stdout at import
    with _libgpac_loaded_from(lib_path), contextlib.redirect_stdout(out):
        import libgpac
    for line in (line.strip() for line in out.getvalue().splitlines()):
        if not line:
            continue
        if "ABI" in line:
            log.warning(f"libgpac: {line}")
        else:
            log.debug(f"libgpac: {line}")
    return libgpac


def load_libgpac(gpac_path=None):
    """Import the GPAC Python bindings once and initialise libgpac. Returns the module."""
    global _gpac
    if _gpac is not None:
        return _gpac
    gpac_path = gpac_path or os.environ.get("GPAC_PATH")
    if gpac_path:
        found = _find(gpac_path)
        if not found:
            raise GpacUnavailable(f"{gpac_path}: no GPAC Python bindings and libgpac found "
                                  f"(expected share/python + bin/gcc, or share/gpac/python + lib)")
        candidates = [found]
    else:
        candidates = []
        # importable as is, only if the bindings will find a library (they call os._exit otherwise)
        if ctypes.util.find_library("gpac"):
            candidates.append((None, None))
        candidates += [f for f in (_find(p) for p in HOMEBREW_PREFIXES) if f]
    for py_dir, lib_path in candidates:
        try:
            gpac = _import(py_dir, lib_path)
            break
        except ImportError:
            continue
    else:
        raise GpacUnavailable("GPAC Python bindings not found: install GPAC (https://gpac.io) "
                              "and pass --gpac <GPAC tree or prefix>, or set GPAC_PATH")
    gpac.init(0)
    atexit.register(gpac.close)
    log.debug(f"using GPAC {gpac.version}")
    _gpac = gpac
    return gpac


def _set_data_prop(gpac, pid, name, data):
    """FilterPid.set_prop does not support data properties: set it through the ctypes layer as
    GF_PROP_CONST_DATA. GPAC does not copy the bytes, the returned buffer must outlive the PID."""
    lib = gpac.libgpac
    buf = ctypes.create_string_buffer(bytes(data), len(data))
    value = lib.PropertyValue()
    value.type = lib.GF_PROP_CONST_DATA
    value.value.data.ptr = ctypes.cast(buf, ctypes.c_void_p)
    value.value.data.size = len(data)
    code = lib._libgpac.gf_props_get_id(name.encode("utf-8"))
    lib._libgpac.gf_filter_pid_set_property(pid._pid, code, ctypes.byref(value))
    return buf


def _copy_into(dst, data):
    """Copy bytes into packet memory: FilterPacket.data is a numpy array when numpy is installed,
    a ctypes POINTER(c_ubyte) otherwise."""
    if not data:
        return
    address = dst.ctypes.data if hasattr(dst, "ctypes") else ctypes.cast(dst, ctypes.c_void_p).value
    ctypes.memmove(address, bytes(data), len(data))


# seconds between 1904-01-01 (ISOBMFF dates) and 1970-01-01 (Unix time)
MP4_EPOCH_OFFSET = 2082844800


def _mp4_time(date):
    if date is None:
        date = int(os.environ.get("SOURCE_DATE_EPOCH", "0"))
    # mp4mx only applies non-zero dates; 1970-01-01 is non-zero in ISOBMFF time
    return int(date) + MP4_EPOCH_OFFSET


def _set_dates(path, mp4_time):
    """Set the creation and modification dates of the movie, track and media headers (mvhd, tkhd, mdhd).

    mp4mx applies the dates it is given to the movie header only; the track and media headers get the current time.
    The output is not fragmented (moov holds every header), and the date fields keep their size.
    """
    data = bytearray(Path(path).read_bytes())

    def boxes(start, end):
        while start + 8 <= end:
            size = int.from_bytes(data[start:start + 4], "big")
            kind = bytes(data[start + 4:start + 8])
            header = 8
            if size == 1:
                size, header = int.from_bytes(data[start + 8:start + 16], "big"), 16
            elif size == 0:
                size = end - start
            if size < header:
                raise RuntimeError(f"{path}: invalid box size at {start}")
            yield kind, start + header, start + size
            start += size

    def set_times(body):
        version = data[body]
        if version == 1:
            data[body + 4:body + 20] = mp4_time.to_bytes(8, "big") * 2
        else:
            data[body + 4:body + 12] = (mp4_time & 0xFFFFFFFF).to_bytes(4, "big") * 2

    def walk(start, end):
        for kind, body, stop in boxes(start, end):
            if kind in (b"mvhd", b"tkhd", b"mdhd"):
                set_times(body)
            elif kind in (b"moov", b"trak", b"mdia"):
                walk(body, stop)

    walk(0, len(data))
    Path(path).write_bytes(bytes(data))


def _fourcc(s):
    return int.from_bytes(s.encode("ascii"), "big")


def _make_source(gpac, session, tracks, mp4_time):
    # SAP types of a packet (GF_FILTER_SAP_*), not exported by the bindings
    sap_1, sap_none = 1, 0

    class MetadataSource(gpac.FilterCustom):
        def __init__(self):
            gpac.FilterCustom.__init__(self, session, "gltf-mpeg-media")
            self.push_cap("StreamType", "Metadata", gpac.GF_CAPS_OUTPUT)
            self.error = None
            self.state = []
            # CodecID given as a string is looked up by codec name: pass the property by code, the 4CC as a number
            codec_id = gpac.libgpac._libgpac.gf_props_get_id(b"CodecID")
            for t in tracks:
                pid = self.new_pid()
                pid.set_prop("StreamType", "Metadata")
                pid.set_prop(codec_id, _fourcc(t.fourcc))
                pid.set_prop("Timescale", t.timescale)
                pid.set_prop("ID", t.id)
                # fixed movie dates (mp4mx keep_utc), so that the same timeline gives the same file
                for name in ("isom:creation_date", "isom:modification_date"):
                    pid.set_prop(name, mp4_time, gpac.GF_PROP_LUINT)
                for k, v in t.props.items():
                    pid.set_prop(k, v)
                keep = _set_data_prop(gpac, pid, "DecoderConfig", t.config) if t.config else None
                self.state.append({"pid": pid, "track": t, "durations": t.durations(), "next": 0,
                                   "done": False, "keep": keep})

        def process(self):
            # an exception escaping a ctypes callback is swallowed and the filter called again: stop instead
            try:
                return self._process()
            except Exception as e:  # noqa: BLE001 - reported to the caller after the session
                self.error = e
                for s in self.state:
                    if not s["done"]:
                        s["pid"].eos = True
                        s["done"] = True
                return -1

        def _process(self):
            for s in self.state:
                if s["done"]:
                    continue
                t, i, pid = s["track"], s["next"], s["pid"]
                if i >= len(t.samples):
                    # reading eos on an output PID is not allowed: keep our own flag
                    pid.eos = True
                    s["done"] = True
                    continue
                if pid.would_block:
                    continue
                sample = t.samples[i]
                pck = pid.new_pck(len(sample.data))
                _copy_into(pck.data, sample.data)
                ts = round(sample.time * t.timescale)
                pck.dts = ts
                pck.cts = ts
                pck.dur = s["durations"][i]
                pck.sap = sap_1 if sample.sync else sap_none
                pck.send()
                s["next"] += 1
            return 0

    return MetadataSource()


def mux(tracks, output, gpac_path=None, logs=None, date=None):
    """Write `tracks` (timeline.Track) to the MP4 file `output`.

    `date` (Unix time) is written as the creation and modification date of the movie. By default it is
    SOURCE_DATE_EPOCH, or 0 (1970-01-01): the output does not depend on when it was made.
    """
    if not tracks:
        raise ValueError("nothing to mux")
    for t in tracks:
        if not isinstance(t, Track):
            raise TypeError("tracks must be timeline.Track objects")
    gpac = load_libgpac(gpac_path)
    if logs:
        gpac.set_logs(logs)
    output = str(output)
    if os.path.exists(output):
        os.remove(output)
    session = gpac.FilterSession()
    try:
        source = _make_source(gpac, session, tracks, _mp4_time(date))
        mp4mx = session.load("mp4mx:keep_utc")
        mp4mx.set_source(source)
        dst = session.load_dst(output)
        dst.set_source(mp4mx)
        # a custom source gets no first process task: post one, its PIDs are set up after it
        source.reschedule(-1)
        session.run()
        error = source.error
        unfinished = [s["track"].id for s in source.state if s["next"] < len(s["track"].samples)]
    finally:
        session.delete()
    if error is not None:
        raise RuntimeError(f"muxing failed: {error!r}") from error
    if unfinished:
        raise RuntimeError(f"muxing stopped before the end of track(s) {unfinished}; rerun with --gpac-logs filter@info")
    if not os.path.exists(output):
        raise RuntimeError(f"GPAC did not write {output}; rerun with --gpac-logs filter@info")
    _set_dates(output, _mp4_time(date))
    return output
