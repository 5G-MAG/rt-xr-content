import json
import logging
import os
import shutil
import subprocess
from pathlib import Path

import click

from . import gltf as G
from .chain import TEXTURE_SLOTS, VIDEO_FORMATS, Packager, strip
from .model import VIDEO, ProbeError
from .probe import is_dash, probe


def is_url(location):
    return location.startswith(("http://", "https://"))


def resolve(location, base_dir, out_dir):
    """Return (probe location, uri written in the glTF, relative to the output file)."""
    if is_url(location):
        return location, location
    path = os.path.abspath(os.path.join(base_dir, location))
    uri = Path(os.path.relpath(path, out_dir)).as_posix()
    return path, uri


def extract_poster(location, track_id, out_dir):
    """Extract the first frame of an MP4 video track as PNG next to the output glTF."""
    gpac = shutil.which("gpac")
    if gpac is None:
        raise ProbeError("gpac not found, cannot extract a poster frame")
    poster = Path(out_dir) / f"{Path(location).stem}.png"
    cmd = [gpac, "-i", f"{location}:tkid={track_id}", "reframer:frames=1", "-o", str(poster)]
    p = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    if p.returncode != 0 or not poster.exists():
        raise ProbeError(f"poster extraction failed:\n{p.stdout}")
    logging.info(f"poster frame written to {poster}")
    return poster.name


def package(doc, spec, base_dir, out_dir, opts):
    packager = Packager(doc, count=spec.get("count", opts["count"]),
                        required=spec.get("required", opts["required"]),
                        normalized=spec.get("normalized", opts["normalized"]))
    for m in spec["media"]:
        locations = m.get("alternatives") or [m["uri"]]
        resolved = [resolve(loc, base_dir, out_dir) for loc in locations]
        infos = [probe(loc, uri, mp4box=opts["mp4box"], dash_profiles=opts["dash_profiles"]) for loc, uri in resolved]
        index = packager.add_media(
            infos,
            name=m.get("name"),
            autoplay=m.get("autoplay", True),
            loop=m.get("loop", False),
            autoplay_group=m.get("autoplayGroup"),
            start_time=m.get("startTime"),
            start_time_offset=m.get("startTimeOffset"),
            end_time_offset=m.get("endTimeOffset"),
            controls=m.get("controls"),
        )
        for b in m.get("bindings", []):
            if b["type"] == "video":
                poster = b.get("poster")
                if poster == "auto":
                    location = resolved[0][0]
                    if is_dash(location) or is_url(location):
                        raise ProbeError("poster 'auto' is only supported for local MP4, pass an image path")
                    _, track = infos[0].track(VIDEO, b.get("track"))
                    poster = extract_poster(location, track.id, out_dir)
                elif poster:
                    poster = resolve(poster, base_dir, out_dir)[1]
                packager.bind_video(index, b.get("material"), track=b.get("track"),
                                    slot=b.get("slot", "baseColorTexture"), fmt=b.get("format", "RGB"),
                                    header=b.get("header", False), poster=poster,
                                    width=b.get("width"), height=b.get("height"), fps=b.get("fps"),
                                    name=b.get("name"))
            elif b["type"] == "audio":
                packager.bind_audio(index, b["node"], track=b.get("track"),
                                    frame_samples=b.get("frameSamples", 1024), header=b.get("header", True),
                                    sample_rate=b.get("sampleRate"),
                                    attenuation=b.get("attenuation", "linearDistance"),
                                    attenuation_parameters=b.get("attenuationParameters"),
                                    reference_distance=b.get("referenceDistance", 1.0),
                                    pregain=b.get("pregain"))
            elif b["type"] == "animationTiming":
                packager.bind_animation_timing(index, b.get("count"), scene=b.get("scene"), track=b.get("track"),
                                               header=b.get("header", True), update_rate=b.get("updateRate"))
            elif b["type"] == "lightPunctual":
                # each timed attribute is a track index of this media item
                packager.bind_light_punctual(
                    b["light"], nature=b.get("nature", "VIRTUAL"),
                    color=(index, b["color"]) if "color" in b else None,
                    intensity=(index, b["intensity"]) if "intensity" in b else None,
                    range_=(index, b["range"]) if "range" in b else None,
                    header=b.get("header", True), update_rate=b.get("updateRate"))
            elif b["type"] == "lightTextureBased":
                # each timed attribute is a track index of this media item; the specular images are textures
                packager.bind_light_texture_based(
                    b["specularImages"], (index, b["irradiance"]),
                    intensity=(index, b["intensity"]) if "intensity" in b else None,
                    rotation=(index, b["rotation"]) if "rotation" in b else None,
                    scene=b.get("scene"), name=b.get("name"), nature=b.get("nature"), position=b.get("position"),
                    projection=b.get("projection"), header=b.get("header", True), update_rate=b.get("updateRate"))
            elif b["type"] == "viewportRecommended":
                # each timed attribute is a track index of this media item
                packager.bind_viewport_recommended(
                    scene=b.get("scene"), name=b.get("name"), type_=b.get("cameraType"),
                    translation=(index, b["translation"]) if "translation" in b else None,
                    rotation=(index, b["rotation"]) if "rotation" in b else None,
                    parameters=(index, b["parameters"]) if "parameters" in b else None,
                    header=b.get("header", True), update_rate=b.get("updateRate"))
            elif b["type"] == "sceneDynamic":
                packager.bind_scene_dynamic(index, scene=b.get("scene"), track=b.get("track"))
            elif b["type"] == "metadata":
                packager.bind_metadata(index, b.get("count"), track=b.get("track"),
                                       component_type=b.get("componentType", "BYTE"),
                                       accessor_type=b.get("accessorType", "SCALAR"),
                                       header=b.get("header", True), update_rate=b.get("updateRate"))
            else:
                raise click.UsageError(f"unknown binding type '{b['type']}' "
                                       "(expected video, audio, animationTiming, lightPunctual, lightTextureBased, "
                                       "viewportRecommended, sceneDynamic or metadata)")
    return doc


def same_source(a, b):
    if is_url(a) or is_url(b):
        return a == b
    return os.path.abspath(a) == os.path.abspath(b)


def spec_from_flags(video, material, video_track, fmt, slot, video_header, poster,
                    audio, node, audio_track, frame_samples, attenuation, reference_distance,
                    autoplay, loop):
    video_binding = {"type": "video", "material": material, "track": video_track, "format": fmt,
                     "slot": slot, "header": video_header, "poster": poster}
    audio_binding = {"type": "audio", "node": node, "track": audio_track, "frameSamples": frame_samples,
                     "attenuation": attenuation, "referenceDistance": reference_distance}
    media = []
    if video:
        media.append({"uri": video, "bindings": [video_binding]})
    if audio:
        if video and same_source(video, audio):
            media[0]["bindings"].append(audio_binding)
        else:
            media.append({"uri": audio, "bindings": [audio_binding]})
    for m in media:
        m.update(autoplay=autoplay, loop=loop)
    return {"media": media}


@click.group()
@click.option("--debug/--no-debug", default=False)
def cli(debug):
    """Package MP4 / MPEG-DASH media into glTF using MPEG-I Scene Description extensions."""
    logging.basicConfig(level=logging.DEBUG if debug else logging.INFO, format="%(levelname)s: %(message)s")


@cli.command("probe")
@click.argument("location")
@click.option("--mp4box", default="MP4Box", show_default=True, help="MP4Box executable")
@click.option("--dash-profiles/--no-dash-profiles", default=False, help="Add MPD@profiles to the DASH mimeType")
def probe_cmd(location, mp4box, dash_profiles):
    """Print the tracks of an MP4 file or DASH manifest, and the matching MPEG_media alternative."""
    try:
        info = probe(location, mp4box=mp4box, dash_profiles=dash_profiles)
    except ProbeError as e:
        raise click.ClickException(str(e))
    click.echo(json.dumps({"tracks": info.to_dict()["tracks"], "alternative": info.to_alternative()}, indent=2))


@cli.command("add")
@click.argument("input", type=click.Path(exists=True, dir_okay=False))
@click.option("-o", "--output", type=click.Path(dir_okay=False), required=True, help="Output .gltf")
@click.option("--spec", type=click.Path(exists=True, dir_okay=False), help="JSON packaging spec (see README)")
@click.option("--video", help="Video source: MP4 file or MPD (path or URL)")
@click.option("--material", help="Material receiving the video texture")
@click.option("--video-track", type=int, help="Video track index in the media (default: first video track)")
@click.option("--format", "fmt", type=click.Choice(list(VIDEO_FORMATS)), default="RGB", show_default=True)
@click.option("--slot", type=click.Choice(TEXTURE_SLOTS), default="baseColorTexture", show_default=True)
@click.option("--video-header/--no-video-header", default=False, show_default=True,
              help="Add a timed accessor header bufferView to the video buffer")
@click.option("--poster", help="Fallback image for the video texture: an image path, or 'auto' to extract the first frame")
@click.option("--audio", help="Audio source: MP4 file or MPD (path or URL), may be the same as --video")
@click.option("--node", help="Node receiving the MPEG_audio_spatial source")
@click.option("--audio-track", type=int, help="Audio track index in the media (default: first audio track)")
@click.option("--frame-samples", type=int, default=1024, show_default=True, help="Audio samples per buffer frame")
@click.option("--attenuation", default="linearDistance", show_default=True)
@click.option("--reference-distance", type=float, default=1.0, show_default=True)
@click.option("--autoplay/--no-autoplay", default=True, show_default=True)
@click.option("--loop/--no-loop", default=False, show_default=True)
@click.option("--count", type=int, default=2, show_default=True, help="Circular buffer frame count")
@click.option("--required/--not-required", default=False, show_default=True,
              help="Also list the extensions in extensionsRequired")
@click.option("--normalized/--not-normalized", default=False, show_default=True,
              help="Set normalized on video accessors")
@click.option("--mp4box", default="MP4Box", show_default=True, help="MP4Box executable")
@click.option("--dash-profiles/--no-dash-profiles", default=False, help="Add MPD@profiles to the DASH mimeType")
def add_cmd(input, output, spec, video, material, video_track, fmt, slot, video_header, poster,
            audio, node, audio_track, frame_samples, attenuation, reference_distance,
            autoplay, loop, count, required, normalized, mp4box, dash_profiles):
    """Add media to INPUT glTF and bind it to materials (video) and nodes (audio)."""
    if spec and (video or audio):
        raise click.UsageError("use either --spec or --video/--audio")
    if not spec and not (video or audio):
        raise click.UsageError("nothing to add: pass --video, --audio or --spec")
    if video and not material:
        raise click.UsageError("--video requires --material")
    if audio and not node:
        raise click.UsageError("--audio requires --node")

    out_dir = os.path.dirname(os.path.abspath(output))
    if spec:
        with open(spec, "r", encoding="utf-8") as f:
            spec_doc = json.load(f)
        base_dir = os.path.dirname(os.path.abspath(spec))
    else:
        spec_doc = spec_from_flags(video, material, video_track, fmt, slot, video_header, poster,
                                   audio, node, audio_track, frame_samples, attenuation, reference_distance,
                                   autoplay, loop)
        base_dir = Path.cwd()

    opts = dict(count=count, required=required, normalized=normalized, mp4box=mp4box, dash_profiles=dash_profiles)
    doc = G.load(input)
    try:
        package(doc, spec_doc, base_dir, out_dir, opts)
    except (ProbeError, G.GltfError, ValueError) as e:
        raise click.ClickException(str(e))
    G.save(doc, output)
    click.echo(f"written {output}")


@cli.command("package")
@click.argument("timeline_file", metavar="TIMELINE", type=click.Path(exists=True, dir_okay=False))
@click.option("-o", "--output", type=click.Path(dir_okay=False), required=True, help="Output .mp4")
@click.option("--gpac", "gpac_path", type=click.Path(exists=True, file_okay=False), envvar="GPAC_PATH",
              help="GPAC source tree built in place, or install prefix (default: $GPAC_PATH, then the system GPAC)")
@click.option("--gpac-logs", help="GPAC log levels, e.g. filter@info:container@debug")
def package_cmd(timeline_file, output, gpac_path, gpac_logs):
    """Mux the timed metadata tracks of a TIMELINE JSON file (see README) into an MP4 file."""
    from . import timeline
    from .package.gpac_mux import GpacUnavailable, mux
    try:
        tracks = timeline.load(timeline_file)
        mux(tracks, output, gpac_path=gpac_path, logs=gpac_logs)
    except (timeline.TimelineError, GpacUnavailable, RuntimeError) as e:
        raise click.ClickException(str(e))
    # what an 'add' binding needs: the track index in the MP4 and the largest sample, in bytes
    summary = [{"track": i, "id": t.id, "sampleEntry": t.fourcc, "samples": len(t.samples),
                "maxSampleSize": t.max_sample_size} for i, t in enumerate(tracks)]
    click.echo(json.dumps({"output": output, "tracks": summary}, indent=2))


@cli.command("strip")
@click.argument("input", type=click.Path(exists=True, dir_okay=False))
@click.option("-o", "--output", type=click.Path(dir_okay=False), required=True, help="Output .gltf")
def strip_cmd(input, output):
    """Remove all MPEG media chain objects from INPUT (e.g. before re-packaging a Blender export)."""
    doc = G.load(input)
    try:
        strip(doc)
    except G.GltfError as e:
        raise click.ClickException(str(e))
    G.save(doc, output)
    click.echo(f"written {output}")


if __name__ == "__main__":
    cli()
