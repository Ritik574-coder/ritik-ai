"""Bounded local media transforms. Never interpolate user paths or filter strings."""

import io
import math
import shutil
import subprocess
import tempfile
import threading
import wave
from pathlib import Path

import store
import media_guard
import sys

LOCAL = Path(__file__).resolve().parent / ".runtime"
if (LOCAL / "imaging" / "PIL").is_dir():
    sys.path.insert(0, str(LOCAL / "imaging"))

FF = (
    shutil.which("ffmpeg")
    or (
        (LOCAL / "media91/bin/ffmpeg")
        if (LOCAL / "media91/bin/ffmpeg").is_file()
        else None
    )
    or next(
        Path(__file__).parent.glob(".runtime/imageio_ffmpeg/binaries/ffmpeg-*"), None
    )
)
context = threading.local()
LOCK = threading.BoundedSemaphore(1)
MAX = 100_000_000


class MediaError(Exception):
    pass


def number(value, low, high):
    n = float(value)
    if not math.isfinite(n) or not low <= n <= high:
        raise MediaError(f"Expected a number between {low} and {high}.")
    return n


def run(args, ext, raw=None, work=None, persist=False):
    if not FF:
        raise MediaError("Install FFmpeg for this operation.")
    with LOCK, tempfile.TemporaryDirectory(dir=work) as folder:
        out = Path(folder) / ("result." + ext)
        try:
            cmd = [
                str(FF),
                "-nostdin",
                "-v",
                "error",
                "-filter_threads",
                "1",
                "-filter_complex_threads",
                "1",
                "-threads",
                "2",
                *map(str, args),
                "-map_metadata",
                "-1",
                "-threads",
                "2",
                "-fs",
                str(MAX + 1),
                *(["-frame_size", "4096"] if ext == "flac" else []),
                *(["-sample_fmt", "s16p"] if ext == "mp3" else []),
                str(out),
            ]
            if persist and getattr(context, "render", None):
                import renders

                idx = len(cmd) - 1 - cmd[::-1].index("-t")
                renders.encode(cmd, work, folder, context.render, float(cmd[idx + 1]))
            else:
                subprocess.run(
                    **media_guard.launch(
                        cmd,
                        output=folder,
                        subtitles=Path(work, "titles.ass") if work else None,
                    ),
                    input=raw,
                    stdin=subprocess.DEVNULL if raw is None else None,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    cwd=work,
                    check=True,
                    timeout=600 if ext == "mp4" else 100,
                )
        except (OSError, subprocess.SubprocessError):
            raise MediaError(
                "Could not process this media. Check its format, size and audio track."
            )
        if not out.exists() or not 0 < out.stat().st_size < MAX:
            raise MediaError("Empty or oversized output. Choose a shorter selection.")
        if persist:
            return store.put_path(out, ext)
        return out.read_bytes()


def wav(pcm):
    out = io.BytesIO()
    with wave.open(out, "wb") as f:
        f.setparams((1, 2, 24000, 0, "NONE", "PCM"))
        f.writeframes(pcm)
    return out.getvalue()


def samples(name):
    path = store.asset(name)
    if path.suffix != ".wav" or not path.is_file():
        raise MediaError("Choose an available local WAV.")
    with wave.open(str(path)) as f:
        if (f.getframerate(), f.getnchannels(), f.getsampwidth()) != (24000, 1, 2):
            raise MediaError("Import the audio first.")
        return f.getnframes()


def ingest(raw, ext="wav"):
    if ext not in ("wav", "mp3", "flac", "jpg"):
        raise ValueError
    if ext == "jpg":
        if not raw.startswith((b"\xff\xd8\xff", b"\x89PNG\r\n\x1a\n")):
            raise MediaError("Choose a JPEG or PNG image.")
        try:
            with tempfile.TemporaryFile() as output:
                subprocess.run(
                    **media_guard.launch(["@image"]),
                    input=raw,
                    stdout=output,
                    stderr=subprocess.DEVNULL,
                    timeout=30,
                    check=True,
                )
                output.seek(0)
                data = output.read(16_000_001)
                if not data.startswith(b"\xff\xd8\xff") or len(data) > 16_000_000:
                    raise MediaError("Invalid image.")
                return data
        except (OSError, subprocess.SubprocessError):
            raise MediaError(
                "Choose a valid JPEG or PNG under 24 megapixels. Check media isolation if this persists."
            ) from None
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "input"
        path.write_bytes(raw)
        return transcode(path, ext)


def transcode(path, ext):
    # A seekable file handles MP4s with an index at the end.
    args = [
        "-protocol_whitelist",
        "file",
        "-format_whitelist",
        "wav,mp3,flac,ogg,matroska,webm,mov,mp4,m4a,3gp,3g2,mj2,aac",
        "-i",
        path,
        "-map",
        "0:a:0",
        "-t",
        "1801",
        "-ac",
        "1",
        "-ar",
        "24000",
    ]
    result = run(args, ext)
    if ext == "wav" and len(result) > 1800 * 48000 + 4096:
        raise MediaError("Audio exceeds the 30 minute limit.")
    return result


def render_timeline(edits, path):
    """Assemble precise source sample ranges on disk, without an upload round trip."""
    if not isinstance(edits, list) or not 1 <= len(edits) <= 1000:
        raise MediaError("Choose between 1 and 1,000 timeline clips.")
    total = 0
    with wave.open(str(path), "wb") as target:
        target.setparams((1, 2, 24000, 0, "NONE", "PCM"))
        for edit in edits:
            remaining, at = edit["n"], edit["at"]
            if type(remaining) != int or remaining <= 0 or type(at) != int or at < 0:
                raise MediaError("Invalid clip selection.")
            total += remaining
            if total > 1800 * 24000:
                raise MediaError("The audio timeline exceeds 30 minutes.")
            name = edit.get("file")
            if not name:
                while remaining:
                    n = min(remaining, 32768)
                    target.writeframesraw(bytes(n * 2))
                    remaining -= n
                continue
            if at + remaining > samples(name):
                raise MediaError("A selection extends past the end of its source.")
            with wave.open(str(store.asset(name))) as src:
                src.setpos(at)
                while remaining:
                    n = min(remaining, 32768)
                    block = src.readframes(n)
                    if len(block) != n * 2:
                        raise MediaError("Incomplete source file.")
                    target.writeframesraw(block)
                    remaining -= n
    return total / 24000


def process(d):
    if "edits" in d:
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "timeline.wav"
            duration = render_timeline(d["edits"], path)
            return apply_effects(d, path, duration)
    name = d["file"]
    return apply_effects(d, store.asset(name), samples(name) / 24000)


def apply_effects(d, path, duration):
    if duration / number(d.get("speed", 1), 0.5, 2) > 1800:
        raise MediaError(
            "Slowing this clip would exceed 30 minutes. Trim the selection first."
        )
    args = ["-i", path]
    chain = []
    pitch = number(d.get("pitch", 0), -12, 12)
    if pitch:
        factor = 2 ** (pitch / 12)
        chain += [
            f"asetrate={round(24000 * factor)}",
            "aresample=24000",
            f"atempo={1 / factor}",
        ]
    if d.get("denoise"):
        chain.append("afftdn=nf=-30")
    if d.get("silence"):
        chain.append(
            "silenceremove=start_periods=1:start_duration=0.04:start_threshold=-45dB:stop_periods=-1:stop_duration=0.45:stop_threshold=-45dB:stop_silence=0.12"
        )
    for knob in ("bass", "treble"):
        chain.append(knob + "=g=" + str(number(d.get(knob, 0), -15, 15)))
    if d.get("compress"):
        chain.append("acompressor=threshold=0.15:ratio=3:attack=10:release=180")
    chain.append("atempo=" + str(number(d.get("speed", 1), 0.5, 2)))
    if d.get("normalize"):
        chain.append("loudnorm=I=-16:TP=-1.5:LRA=11")
    for side in ("in", "out"):
        length = number(d.get(side, 0), 0, 30)
        if length:
            chain.append(
                f"afade=t={side[0]}:d={length}:st={0 if side == 'in' else max(0, duration - length)}"
            )
    chain.extend(
        [
            "volume=" + str(number(d.get("gain", 1), 0, 4)),
        ]
    )
    graph = "[0:a]" + ",".join(chain)
    if d.get("bed"):
        samples(d["bed"])
        args += ["-stream_loop", "-1", "-i", store.asset(d["bed"])]
        graph += f"[main];[1:a]volume={number(d.get('music', 0.15), 0, 2)}[bed];[main][bed]amix=inputs=2:duration=first:normalize=0,alimiter=limit=.96"
    ext = d.get("format", "wav")
    rate = int(d.get("rate", 24000))
    if ext not in ("wav", "mp3", "flac") or rate not in (16000, 24000, 44100, 48000):
        raise ValueError
    result = run(
        [*args, "-filter_complex", graph, "-ac", "1", "-ar", rate, "-t", 1800], ext
    )
    if ext == "wav":
        with wave.open(io.BytesIO(result)) as f:
            if not f.getnframes():
                raise MediaError("No audio remains. Try turning off silence removal.")
    return result, ext


def resume(raw):
    import zipfile
    from xml.etree import ElementTree

    if len(raw) > 5000000:
        raise MediaError("Use a resume under 5 MB.")
    try:
        if raw.startswith(b"%PDF"):
            with tempfile.TemporaryFile() as output:
                subprocess.run(
                    **media_guard.launch(
                        ["pdftotext", "-f", "1", "-l", "20", "-", "-"]
                    ),
                    input=raw,
                    stdout=output,
                    stderr=subprocess.DEVNULL,
                    timeout=15,
                    check=True,
                )
                output.seek(0)
                text = output.read(160008).decode(errors="replace")
        elif raw.startswith(b"PK"):
            with zipfile.ZipFile(io.BytesIO(raw)) as archive:
                info = archive.getinfo("word/document.xml")
                if info.file_size > 5000000:
                    raise ValueError
                xml = archive.read(info)
                if b"<!DOCTYPE" in xml.upper():
                    raise ValueError
                root = ElementTree.fromstring(xml)
                text = "\n".join(
                    "".join(x.itertext()) for x in root.iter() if x.tag.endswith("}p")
                )
        else:
            text = raw.decode("utf-8-sig")
            if any(ord(c) < 32 and c not in "\r\n\t" for c in text):
                raise ValueError
    except (
        OSError,
        subprocess.SubprocessError,
        ValueError,
        KeyError,
        zipfile.BadZipFile,
        ElementTree.ParseError,
    ):
        raise MediaError(
            "Choose a readable PDF, DOCX or UTF-8 text file. PDF requires pdftotext."
        )
    if not text.strip():
        raise MediaError("No text found. Paste the text from a scanned resume.")
    return {"text": text[:40000], "truncated": len(text) > 40000}


def merge(parts):
    """Copy validated PCM in blocks and keep section originals available."""
    if not isinstance(parts, list) or not 1 <= len(parts) <= 300:
        raise MediaError("Choose between 1 and 300 sections.")
    total = 0
    with io.BytesIO() as buf:
        with wave.open(buf, "wb") as out:
            out.setparams((1, 2, 24000, 0, "NONE", "PCM"))
            for p in parts:
                n = samples(p["file"])
                pause = round(number(p.get("pause", 0), 0, 5) * 24000)
                total += n + pause
                if total > 1800 * 24000:
                    raise MediaError(
                        "Merge exceeds 30 minutes. Download the individual sections."
                    )
                out.writeframesraw(bytes(pause * 2))
                with wave.open(str(store.asset(p["file"]))) as src:
                    while block := src.readframes(32768):
                        out.writeframesraw(block)
        return {"file": store.put(buf.getvalue(), "wav"), "duration": total / 24000}
