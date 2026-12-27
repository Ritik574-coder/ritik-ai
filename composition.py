"""Local image timeline with libass overlays. No face animation or network access."""

import re
import tempfile
from pathlib import Path
from typing import Protocol

import media
import store


class Renderer(Protocol):
    def __call__(self, data: dict) -> bytes: ...


RATIOS = {
    "16:9": (1280, 720),
    "9:16": (720, 1280),
    "1:1": (900, 900),
    "4:5": (720, 900),
}
BACKGROUNDS = {
    "Midnight": "11142B",
    "Graphite": "202329",
    "Pearl": "E7E6ED",
    "Ocean": "073B4A",
}


def stamp(t):
    ticks = round(t * 100)
    return f"{ticks // 360000}:{ticks // 6000 % 60:02}:{ticks // 100 % 60:02}.{ticks % 100:02}"


def overlays(d, w, h, duration):
    lines = [
        f"""[Script Info]
ScriptType: v4.00+
PlayResX: {w}
PlayResY: {h}
WrapStyle: 0
[V4+ Styles]
Format: Name,Fontname,Fontsize,PrimaryColour,SecondaryColour,OutlineColour,BackColour,Bold,Italic,Underline,StrikeOut,ScaleX,ScaleY,Spacing,Angle,BorderStyle,Outline,Shadow,Alignment,MarginL,MarginR,MarginV,Encoding
Style: Main,Noto Sans,38,&H00FFFFFF,&H00000000,&H80101022,&H90111122,-1,0,0,0,100,100,0,0,1,2,1,2,45,45,50,1
[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text"""
    ]

    def text(value, start, end, style):
        if not value:
            return
        safe = re.sub(r"[{}\\\x00-\x1f]", " ", str(value))[:600]
        if 0 <= start < end and start < duration:
            lines.append(
                f"Dialogue: 0,{stamp(start)},{stamp(min(duration, end))},Main,,0,0,0,,{{{style}}}{safe}"
            )

    text(d.get("brand"), 0, duration, r"\an9\fs26")
    text(d.get("title"), 0, duration, r"\an8\fs44\fad(450,280)")
    edge = min(duration / 3, 2)
    text(d.get("intro"), 0, edge, r"\an5\fs55\fad(250,250)")
    text(d.get("outro"), duration - edge, duration, r"\an5\fs55\fad(250,250)")
    for row in d.get("captions", [])[:1500]:
        start, end = (
            media.number(row["start"], 0, 86400),
            media.number(row["end"], 0, 86400),
        )
        if end <= start:
            raise media.MediaError("Check your subtitle timings.")
        text(row["text"], start, end, r"\fad(70,70)")
    return "\n".join(lines) + "\n"


def slideshow(d):
    audio = d["audio"]
    duration = media.samples(audio) / 24000
    images = d["images"]
    if not 1 <= len(images) <= 12 or not len(images) * 0.25 <= duration <= 600:
        raise media.MediaError(
            "Use 1–12 images and up to 10 minutes of audio. Allow at least 0.25 s per scene."
        )
    w, h = RATIOS[d["ratio"]]
    bg = BACKGROUNDS[d["background"]]
    weights = d.get("weights") or [1] * len(images)
    if not isinstance(weights, list) or len(weights) != len(images):
        raise ValueError
    weights = [media.number(w, 0.1, 100) for w in weights]
    args = []
    filters = []
    for i, name in enumerate(images):
        each = duration * weights[i] / sum(weights)
        if each < 0.25:
            raise media.MediaError("Each scene needs at least 0.25 seconds.")
        path = store.asset(name)
        if path.suffix != ".jpg" or not path.is_file():
            raise media.MediaError("Choose a local image.")
        args += ["-loop", "1", "-framerate", "24", "-t", f"{each:.6f}", "-i", path]
        chain = f"[{i}:v]scale={w}:{h}:force_original_aspect_ratio=decrease,pad={w}:{h}:(ow-iw)/2:(oh-ih)/2:color=0x{bg},setsar=1,format=yuv420p"
        if d.get("fade"):
            f = min(0.32, each / 4)
            chain += f",fade=in:d={f},fade=out:st={each - f}:d={f}"
        filters.append(chain + f"[v{i}]")
    args += ["-i", store.asset(audio)]
    with tempfile.TemporaryDirectory() as folder:
        Path(folder, "titles.ass").write_text(
            overlays(d, w, h, duration), encoding="utf-8"
        )
        filters.append(
            "".join(f"[v{i}]" for i in range(len(images)))
            + f"concat=n={len(images)}:v=1:a=0,ass=titles.ass[out]"
        )
        args += [
            "-filter_complex",
            ";".join(filters),
            "-map",
            "[out]",
            "-map",
            f"{len(images)}:a",
            "-t",
            str(duration),
            "-c:v",
            "libx264",
            "-preset",
            "veryfast",
            "-crf",
            "22",
            "-pix_fmt",
            "yuv420p",
            "-c:a",
            "aac",
            "-b:a",
            "128k",
            "-movflags",
            "+faststart",
        ]
        return media.run(args, "mp4", work=folder, persist=d.get("_persist") is True)


RENDERERS: dict[str, Renderer] = {"slideshow": slideshow}


def movie_input(path):
    return [
        "-protocol_whitelist",
        "file",
        "-f",
        "mov",
        "-enable_drefs",
        "0",
        "-i",
        str(path),
    ]


def inspect_clip(raw=None, source=None):
    """Validate an MP4 by decoding a frame. Keep diagnostic text out of responses."""
    import subprocess

    if not media.FF:
        raise media.MediaError("Install FFmpeg to import video.")
    if source is None and raw[4:8] != b"ftyp":
        raise media.MediaError("Choose an MP4 video, preferably H.264.")
    with media.LOCK, tempfile.TemporaryDirectory() as folder:
        path = source or Path(folder) / "clip.mp4"
        if source is None:
            path.write_bytes(raw)
        else:
            with path.open("rb") as stream:
                if stream.read(8)[4:] != b"ftyp":
                    raise media.MediaError("Choose an MP4 video.")
        try:
            with (
                tempfile.TemporaryFile() as output,
                tempfile.TemporaryFile() as diagnostics,
            ):
                subprocess.run(
                    **media.media_guard.launch(
                        [
                            str(media.FF),
                            "-nostdin",
                            "-hide_banner",
                            "-threads",
                            "2",
                            *movie_input(path),
                            "-map",
                            "0:V:0",
                            "-frames:v",
                            "1",
                            "-vf",
                            "scale=16:16",
                            "-pix_fmt",
                            "rgb24",
                            "-f",
                            "rawvideo",
                            "pipe:1",
                        ]
                    ),
                    stdin=subprocess.DEVNULL,
                    stdout=output,
                    stderr=diagnostics,
                    timeout=30,
                    check=True,
                )
                output.seek(0)
                diagnostics.seek(0)
                frame = output.read(16 * 16 * 3 + 1)
                log = diagnostics.read(1024 * 1024)
        except (OSError, subprocess.SubprocessError):
            raise media.MediaError(
                "Cannot read this video. Try an H.264 MP4 with a playable video track."
            )
        match = re.search(rb"\n  Duration: (\d+):(\d+):([\d.]+)", log)
        if not match or len(frame) != 16 * 16 * 3:
            raise media.MediaError("This MP4 has no playable video or duration.")
        h, m, s = map(float, match.groups())
        duration = h * 3600 + m * 60 + s
        if not 0.25 <= duration <= 600:
            raise media.MediaError("Choose an MP4 between 0.25 seconds and 10 minutes.")
        return {"duration": duration}


def clip(d):
    """Trim one existing MP4 and optionally replace its soundtrack."""
    path = store.asset(d["file"])
    if path.suffix != ".mp4" or not path.is_file():
        raise media.MediaError("Import an MP4 first.")
    start = media.number(d["start"], 0, 600)
    end = media.number(d["end"], 0, 600)
    duration = end - start
    if duration < 0.25:
        raise media.MediaError("The end must be at least 0.25 seconds after the start.")
    w, h = RATIOS[d["ratio"]]
    bg = BACKGROUNDS[d["background"]]
    args = ["-ss", str(start), *movie_input(path)]
    sound = ["-map", "0:a:0?"]
    if d.get("audio"):
        media.samples(d["audio"])
        args += ["-i", store.asset(d["audio"])]
        sound = ["-map", "1:a:0", "-af", "apad"]
    graph = f"scale={w}:{h}:force_original_aspect_ratio=decrease,pad={w}:{h}:(ow-iw)/2:(oh-ih)/2:color=0x{bg},setsar=1,fps=24,format=yuv420p"
    if d.get("fade"):
        f = min(0.32, duration / 4)
        graph += f",fade=in:d={f},fade=out:st={duration - f}:d={f}"
    with tempfile.TemporaryDirectory() as folder:
        Path(folder, "titles.ass").write_text(
            overlays(d, w, h, duration), encoding="utf-8"
        )
        return media.run(
            [
                *args,
                "-map",
                "0:V:0",
                *sound,
                "-vf",
                graph + ",ass=titles.ass",
                "-map_chapters",
                "-1",
                "-t",
                str(duration),
                "-c:v",
                "libx264",
                "-preset",
                "veryfast",
                "-crf",
                "22",
                "-c:a",
                "aac",
                "-b:a",
                "128k",
                "-movflags",
                "+faststart",
            ],
            "mp4",
            work=folder,
            persist=d.get("_persist") is True,
        )


RENDERERS["clip"] = clip
