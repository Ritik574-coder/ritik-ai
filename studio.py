#!/usr/bin/env python3
"""Ritik AI. Loopback UI, local documents and explicit Sarvam requests."""

import argparse
import base64
import binascii
import ctypes as c
import gzip
import http.client
import io
import json
import math
import re
import secrets
import sys
import tempfile
import threading
import time
import wave
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import accounts
import composition
import desktop
import secure_config
from access import Access
import media
import providers
import store
import workspace
import integrations
import renders
import discovery
import sqlite3
import os

request_context = threading.local()
SITE = Path(__file__).resolve().parent / "site"
SOURCE = (
    Path(os.environ["STUDIO_SOURCE_AUDIO"])
    if os.getenv("STUDIO_SOURCE_AUDIO")
    else None
)
STATIC = {
    "/": ("index.html", "text/html; charset=utf-8"),
    "/chat": ("index.html", "text/html; charset=utf-8"),
    "/app.js": ("app.js", "text/javascript"),
    "/sound.js": ("sound.js", "text/javascript"),
    "/style.css": ("style.css", "text/css"),
    "/chat.css": ("chat.css", "text/css"),
    "/mark.svg": ("mark.svg", "image/svg+xml"),
}
for file in SITE.iterdir():
    if file.suffix in (".js", ".woff2"):
        STATIC["/" + file.name] = (
            file.name,
            "text/javascript" if file.suffix == ".js" else "font/woff2",
        )
# Serve one consistent application per process, including the worker. A code
# update on disk must never mix a newer frontend with old provider routes.
ASSETS = {
    url: ((SITE / name).read_bytes(), kind) for url, (name, kind) in STATIC.items()
}
COMPRESSED = {
    p: gzip.compress(data, compresslevel=6, mtime=0)
    for p, (data, kind) in ASSETS.items()
    if kind.startswith("text/") and len(data) > 500
}
BUILD = desktop.fingerprint(ASSETS)
MEDIA_VERSION = 2
LANGS = {
    "en-IN",
    "hi-IN",
    "bn-IN",
    "gu-IN",
    "kn-IN",
    "ml-IN",
    "mr-IN",
    "od-IN",
    "pa-IN",
    "ta-IN",
    "te-IN",
    "as-IN",
}
API_HOST = "api.sarvam.ai"
MAX_AUDIO = 40_000_000


class Problem(Exception):
    def __init__(self, status, message):
        self.status, self.message = status, message
        super().__init__(message)


def require(test, msg="Check the information and try again."):
    if not test:
        raise Problem(400, msg)


def multipart(fields, upload=None):
    boundary = "studio" + secrets.token_hex(20)
    parts = []
    for name, value in fields.items():
        header = (
            f'--{boundary}\r\nContent-Disposition: form-data; name="{name}"\r\n\r\n'
        )
        parts.extend([header.encode(), str(value).encode(), b"\r\n"])
    if upload:
        name, pcm = upload
        header = (
            f'--{boundary}\r\nContent-Disposition: form-data; name="{name}"; filename="reference.wav"\r\n'
            "Content-Type: audio/wav\r\n\r\n"
        )
        parts.extend([header.encode(), pcm, b"\r\n"])
    parts.append(f"--{boundary}--\r\n".encode())
    return "multipart/form-data; boundary=" + boundary, b"".join(parts)


def sarvam(key, path, fields=None, upload=None, as_json=False):
    headers = {"api-subscription-key": key, "Accept": "application/json"}
    body = None
    if as_json:
        headers["Content-Type"] = "application/json"
        body = json.dumps(fields).encode()
    elif fields is not None:
        headers["Content-Type"], body = multipart(fields, upload)
    # Fixed HTTPS destination, system certificate verification, no redirects or retries.
    conn = http.client.HTTPSConnection(
        API_HOST, timeout=getattr(request_context, "timeout", 150)
    )
    try:
        conn.request("GET" if body is None else "POST", path, body, headers)
        response = conn.getresponse()
        status = response.status
        raw = response.read(MAX_AUDIO + 1)
    except (OSError, http.client.HTTPException):
        raise Problem(
            502,
            "Could not reach Sarvam or the connection ended. Check your internet and Sarvam usage before retrying.",
        )
    finally:
        conn.close()
    if not 200 <= status < 300:
        errors = {
            400: "Sarvam rejected the input. Check the voice, language and script.",
            401: "Sarvam did not accept this API key. Check it in Key Management.",
            402: "Sarvam reports insufficient API credits. Check your billing dashboard.",
            403: "Check voice-cloning access and the saved voice limit for your Sarvam workspace.",
            404: "Voice or endpoint unavailable. Refresh your saved voices and check access.",
            413: "This clip is too large. Select a shorter reference.",
            422: "Sarvam could not validate the input. Check the language and choose clear speech from one person with no background music.",
            429: "Sarvam's rate limit was reached. Wait before trying again.",
        }
        msg = errors.get(
            status,
            "Sarvam could not complete the request. Check your account usage before retrying.",
        )
        raise Problem(status if status in errors else 502, f"{msg} (HTTP {status})")
    try:
        data = json.loads(raw)
        if isinstance(data, dict) and data.get("status") not in ("error", "failed"):
            return data
    except (ValueError, RecursionError):
        pass
    raise Problem(
        502,
        "Unrecognised Sarvam response. Check your account before repeating this action.",
    )


def read_wav(data, ref=False):
    try:
        with wave.open(io.BytesIO(data), "rb") as f:
            frames, rate = f.getnframes(), f.getframerate()
            if (
                f.getnchannels() != 1
                or f.getsampwidth() != 2
                or rate != 24000
                or not 0 < frames <= MAX_AUDIO // 2
                or (ref and not 5 * rate <= frames <= 15 * rate)
            ):
                raise ValueError
            pcm = f.readframes(frames)
            if len(pcm) != frames * 2:
                raise ValueError
            return pcm
    except (wave.Error, EOFError, ValueError, OSError, OverflowError):
        raise Problem(
            400, "Expected a 24 kHz mono WAV. For a reference select 5–15 seconds."
        )


def mp3(wav):
    pcm = read_wav(wav)
    try:
        lib = c.CDLL("libmp3lame.so.0")
    except OSError:
        raise Problem(
            503, "MP3 encoding needs libmp3lame0. The WAV download is available."
        )

    def fn(name, args, out=c.c_int):
        f = getattr(lib, "lame_" + name)
        f.argtypes, f.restype = args, out
        return f

    p, i = c.c_void_p, c.c_int
    state = fn("init", [], p)()
    if not state:
        raise Problem(500, "Could not start MP3 encoding. Download WAV instead.")
    try:
        for tag, val in [
            ("num_channels", 1),
            ("in_samplerate", 24000),
            ("out_samplerate", 24000),
            ("mode", 3),
            ("brate", 128),
            ("quality", 2),
            ("bWriteVbrTag", 0),
        ]:
            if fn("set_" + tag, [p, i])(state, val) < 0:
                raise Problem(500, "MP3 encoder configuration failed.")
        if fn("init_params", [p])(state) < 0:
            raise Problem(500, "Could not configure MP3. Download WAV instead.")
        buf = c.create_string_buffer(65536)
        encode = fn("encode_buffer", [p, p, p, i, p, i])
        result = io.BytesIO()
        for pos in range(0, len(pcm), 32768):
            block = pcm[pos : pos + 32768]
            n = encode(state, block, block, len(block) // 2, buf, len(buf))
            if n < 0:
                raise Problem(500, "Encoding failed. Download WAV instead.")
            result.write(buf.raw[:n])
        n = fn("encode_flush", [p, p, i])(state, buf, len(buf))
        if n < 0:
            raise Problem(500, "Could not finish encoding. Download WAV instead.")
        result.write(buf.raw[:n])
        return result.getvalue()
    finally:
        fn("close", [p])(state)


def valid_id(value):
    return isinstance(value, str) and bool(
        re.fullmatch(r"svc-[A-Za-z0-9_-]{1,100}", value)
    )


def decode(value):
    try:
        if isinstance(value, str):
            return base64.b64decode(value, validate=True)
    except (binascii.Error, ValueError):
        pass
    raise Problem(400, "Invalid audio data.")


def handle_api(path, key, data):
    require(
        isinstance(key, str) and re.fullmatch(r"[!-~]{4,512}", key),
        "Enter your Sarvam API key.",
    )
    require(isinstance(data, dict))
    if path == "/api/voices":
        voices = []
        for _ in range(50):
            res = sarvam(key, f"/voices?limit=200&offset={len(voices)}").get("data")
            if not isinstance(res, dict) or not isinstance(res.get("voices"), list):
                raise Problem(502, "Unexpected voice list from Sarvam.")
            rows = res["voices"]
            voices.extend(rows)
            if not rows or len(voices) >= int(res.get("total", len(voices))):
                break
        return {
            "voices": [
                {
                    "id": v["id"],
                    "name": str(v.get("name") or "Unnamed voice")[:100],
                    "language": str(v.get("language") or "")[:8],
                    "status": str(v.get("status") or "")[:24],
                }
                for v in voices
                if isinstance(v, dict) and valid_id(v.get("id"))
            ]
        }
    require(
        data.get("consent") is True,
        "Confirm that you have permission to use this voice.",
    )
    lang = data.get("language")
    require(isinstance(lang, str) and lang in LANGS, "Choose a supported language.")
    clip = data.get("clip")
    if clip is not None:
        clip = decode(clip)
        read_wav(clip, True)
    if path == "/api/create":
        name = data.get("name")
        require(
            clip and isinstance(name, str) and 1 <= len(name.strip()) <= 100,
            "Enter a voice name and select a clip.",
        )
        d = sarvam(
            key,
            "/voices/create",
            {
                "name": name.strip(),
                "language": lang,
                "remove_background_noise": "true" if data.get("denoise") else "false",
            },
            ("file", clip),
        ).get("data")
        if not isinstance(d, dict) or not valid_id(d.get("voice_id")):
            raise Problem(
                502,
                "Save status unclear. Refresh your saved voices before trying again.",
            )
        return {
            "id": d["voice_id"],
            "name": name.strip(),
            "language": lang,
            "status": "saved",
        }
    require(path == "/api/speech")
    script = data.get("text")
    require(
        isinstance(script, str) and 1 <= len(script.strip()) <= 1000,
        "Each speech part must be 1–1,000 characters.",
    )
    pace = data.get("pace", 1)
    require(
        type(pace) in (int, float) and math.isfinite(pace) and 0.5 <= pace <= 2,
        "Invalid speed.",
    )
    voice = data.get("voice")
    require(
        (clip is not None and voice is None) or (clip is None and valid_id(voice)),
        "Choose one reference or saved voice.",
    )
    fields = {
        "text": script.strip(),
        "language_code": lang,
        "pace": pace,
        "output_audio_codec": "wav",
        "speech_sample_rate": 24000,
    }
    if voice:
        fields["voice_id"] = voice
    legacy = not data.get("request")
    if legacy:
        import uuid

        data = {**data, "project": str(uuid.UUID(int=0)), "request": str(uuid.uuid4())}
    if data.get("request"):
        providers.reserve(
            data, "Speech", len(script.strip()) * 0.002, len(script.strip())
        )
    reply = sarvam(key, "/voices/clone", fields, ("ref_audio", clip) if clip else None)
    try:
        audio = decode(reply.get("audio_b64") or reply.get("audio"))
        pcm = read_wav(audio)
    except Problem:
        raise Problem(
            502,
            "The returned speech wasn't a readable 24 kHz mono WAV. Check usage before retrying.",
        )
    if not legacy:
        name = store.put(media.wav(pcm), "wav")
        providers.finish(data, len(pcm) / 48000)
        return {"file": name, "duration": len(pcm) / 48000}
    providers.finish(data, len(pcm) / 48000)
    return pcm


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def setup(self):
        super().setup()
        self.connection.settimeout(45)

    def reply(self, code, content, kind="application/json"):
        if isinstance(content, dict):
            content = json.dumps(content).encode()
        self.send_response(code)
        if (
            code == 401
            and self.server.access.expected
            and not self.server.access.allowed(self.headers.get("Authorization", ""))
        ):
            self.send_header("WWW-Authenticate", 'Basic realm="Private Studio"')
        if code >= 400 or os.getenv("STUDIO_LOG") == "1":
            print(
                json.dumps(
                    dict(
                        event="http", status=code, method=self.command, time=time.time()
                    )
                ),
                flush=True,
            )
        if self.command == "GET" and code == 200 and self.path in COMPRESSED:
            self.send_header("Vary", "Accept-Encoding")
            if "gzip" in [
                part.strip()
                for part in self.headers.get("Accept-Encoding", "").split(",")
            ]:
                self.send_header("Content-Encoding", "gzip")
                content = COMPRESSED[self.path]
        elif (
            code == 200
            and self.command == "POST"
            and self.path in ("/api/work", "/api/catalog")
            and kind == "application/json"
            and 2048 <= len(content) <= 16_000_000
        ):
            self.send_header("Vary", "Accept-Encoding")
            if "gzip" in [
                part.strip()
                for part in self.headers.get("Accept-Encoding", "").split(",")
            ]:
                content = gzip.compress(content, compresslevel=1)
                self.send_header("Content-Encoding", "gzip")
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(content)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Cross-Origin-Resource-Policy", "same-origin")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'none'; script-src 'self'; worker-src 'self'; style-src 'self' 'unsafe-inline'; font-src 'self'; img-src 'self' blob:; connect-src 'self'; media-src 'self' blob:; frame-ancestors 'none'; base-uri 'none'; form-action 'none'",
        )
        self.end_headers()
        self.wfile.write(content)

    def valid_host(self):
        return self.headers.get("Host") == f"127.0.0.1:{self.server.server_port}"

    def authorize(self):
        if self.server.access.allowed(self.headers.get("Authorization", "")):
            return True
        self.reply(
            429 if self.server.access.throttle("login", 12) else 401,
            {"error": "Owner authentication required."},
        )
        return False

    def do_GET(self):
        if self.valid_host() and self.path == "/api/health":
            return self.reply(
                200,
                {
                    "mediaVersion": MEDIA_VERSION,
                    "mediaPolicy": media.media_guard.policy(),
                    "build": BUILD,
                    "ffmpeg": bool(media.FF),
                    "renderers": list(composition.RENDERERS),
                },
            )
        if not self.valid_host():
            return self.reply(404, {"error": "Not found"})
        if not self.authorize():
            return
        if self.path.startswith("/oauth/calendar?"):
            try:
                n = self.server.calendar.callback(self.path)
                return self.reply(
                    200,
                    f"Imported {n} events. Close this tab and refresh Calendar in Studio.".encode(),
                    "text/plain",
                )
            except Exception:
                return self.reply(
                    400,
                    b"Calendar import cancelled or failed. Start again from the studio.",
                    "text/plain",
                )
        if self.path.startswith("/media/"):
            try:
                path = store.asset(self.path[7:])
                if path.is_file():
                    size = path.stat().st_size
                    start, end = 0, size - 1
                    requested = self.headers.get("Range")
                    if requested:
                        match = re.fullmatch(r"bytes=(\d*)-(\d*)", requested)
                        if match and any(match.groups()):
                            first, last = match.groups()
                            start = int(first) if first else max(0, size - int(last))
                            end = min(end, int(last)) if first and last else end
                        else:
                            start = size
                        if start > end:
                            self.send_response(416)
                            self.send_header("Content-Range", f"bytes */{size}")
                            self.end_headers()
                            return
                    self.send_response(206 if requested else 200)
                    self.send_header("Accept-Ranges", "bytes")
                    if requested:
                        self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
                    self.send_header("Content-Type", store.TYPES[path.suffix[1:]])
                    self.send_header("Content-Length", str(end - start + 1))
                    self.send_header("Cache-Control", "no-store")
                    self.send_header("X-Content-Type-Options", "nosniff")
                    self.send_header("Cross-Origin-Resource-Policy", "same-origin")
                    self.end_headers()
                    with path.open("rb") as f:
                        f.seek(start)
                        left = end - start + 1
                        while left:
                            block = f.read(min(left, 262144))
                            if not block:
                                break
                            self.wfile.write(block)
                            left -= len(block)
                    return
            except (BrokenPipeError, ConnectionResetError):
                return
            except (OSError, ValueError):
                pass
        if not self.valid_host() or self.path not in ASSETS:
            return self.reply(404, {"error": "Not found"})
        self.server.touch()
        self.reply(200, *ASSETS[self.path])

    def do_POST(self):
        if (
            self.path == "/api/webhook"
            and self.valid_host()
            and secure_config.configured("STUDIO_INBOUND_TOKEN_FILE")
        ):
            try:
                size = int(self.headers["Content-Length"])
                if (
                    self.headers.get("Transfer-Encoding")
                    or len(self.headers.get_all("Content-Length", [])) != 1
                    or self.headers.get_content_type() != "application/json"
                    or self.headers.get("Origin")
                    or not 0 < size <= 4096
                    or self.server.access.throttle("webhook", 30)
                ):
                    raise ValueError
                return self.reply(
                    200,
                    integrations.incoming(
                        self.headers.get("Authorization", ""),
                        json.loads(self.rfile.read(size)),
                    ),
                )
            except Exception:
                return self.reply(403, {"error": "Webhook rejected."})

        origin = "http://127.0.0.1:" + str(self.server.server_port)
        if (
            not self.valid_host()
            or self.headers.get("Origin") != origin
            or self.headers.get("X-Voice-Studio") != "1"
            or self.headers.get("Transfer-Encoding")
        ):
            return self.reply(403, {"error": "Open the app from its local address."})
        if not self.authorize():
            return
        if self.server.access.throttle("api", 600) or (
            self.path
            in (
                "/api/speech",
                "/api/create",
                "/api/write",
                "/api/translate",
                "/api/stt",
            )
            and self.server.access.throttle("provider", 100)
        ):
            return self.reply(
                429, {"error": "Too many local requests. Wait one minute."}
            )
        self.server.touch()
        try:
            if self.path == "/api/source":
                # Only the private launcher can unlock this one fixed user-selected file.
                if not secrets.compare_digest(
                    self.headers.get("X-Clip-Access", "").encode(),
                    self.server.clip_key.encode(),
                ):
                    raise Problem(403, "Choose the recording from your computer.")
                if (
                    SOURCE is None
                    or not SOURCE.is_file()
                    or SOURCE.stat().st_size > 50_000_000
                ):
                    raise Problem(
                        404, "Configure STUDIO_SOURCE_AUDIO or choose a recording."
                    )
                return self.reply(200, SOURCE.read_bytes(), "audio/mpeg")
            action = self.path.removeprefix("/api/")
            require(self.path.startswith("/api/"))
            require(len(self.headers.get_all("Content-Length", [])) == 1)
            length = int(self.headers.get("Content-Length", "-1"))
            if action == "quality-scan":
                import quality_stream

                require(self.headers.get_content_type() == "application/octet-stream")
                require(len(self.headers.get_all("X-Quality-Header", [])) == 1)
                require(
                    not self.server.access.throttle("quality-scan", 10),
                    "Wait one minute before scanning again.",
                )
                return self.reply(
                    200,
                    quality_stream.upload(
                        self.rfile, length, int(self.headers["X-Quality-Header"])
                    ),
                )
            limit = (
                media.MAX
                if action in ("ingest", "convert", "mp3", "restore-media", "clip")
                else 5_000_000
            )
            require(0 < length <= limit, "Request is empty or too large.")
            if (
                action in ("ingest", "convert", "clip")
                and media.FF
                and self.headers.get("X-Format", "wav") != "jpg"
            ):
                ext = self.headers.get("X-Format", "wav")
                require(
                    ext
                    in (
                        ("wav",)
                        if action in ("ingest", "clip")
                        else ("wav", "flac", "mp3")
                    )
                )
                with tempfile.TemporaryDirectory() as tmp:
                    path = Path(tmp) / "source"
                    with path.open("wb") as out:
                        while length:
                            block = self.rfile.read(min(length, 262144))
                            require(block, "Incomplete media upload.")
                            out.write(block)
                            length -= len(block)
                    if action == "clip":
                        info = composition.inspect_clip(source=path)
                        info.update(store.put_path(path, "mp4"))
                        return self.reply(200, info)
                    content = media.transcode(path, ext)
                if action == "convert":
                    return self.reply(200, content, store.TYPES[ext])
                name = store.put(content, ext)
                return self.reply(
                    200, {"file": name, "duration": media.samples(name) / 24000}
                )
            raw = self.rfile.read(length)
            require(len(raw) == length)
            if self.path == "/api/mp3":
                return self.reply(200, mp3(raw), "audio/mpeg")
            if action == "profile":
                import profiling

                require(length <= 1_000_012)
                return self.reply(
                    200,
                    profiling.profile(
                        raw,
                        self.headers.get("X-Format"),
                        self.headers.get("X-Truncated") == "1",
                    ),
                )
            if action == "resume":
                return self.reply(200, media.resume(raw))
            if action == "clip":
                meta = composition.inspect_clip(raw)
                return self.reply(200, {**meta, "file": store.put(raw, "mp4")})
            if action == "convert":
                ext = self.headers.get("X-Format")
                if ext == "mp3" and not media.FF:
                    return self.reply(200, mp3(raw), "audio/mpeg")
                require(ext in ("mp3", "wav", "flac"))
                return self.reply(200, media.ingest(raw, ext), store.TYPES[ext])
            if action == "ingest":
                ext = self.headers.get("X-Format", "wav")
                require(ext in ("wav", "jpg"))
                if not media.FF and ext == "wav":
                    read_wav(raw)
                    content = raw
                else:
                    content = media.ingest(raw, ext)
                name = store.put(content, ext)
                return self.reply(
                    200,
                    {
                        "file": name,
                        "duration": media.samples(name) / 24000 if ext == "wav" else 0,
                    },
                )
            if action == "restore-media":
                expected = self.headers.get("X-File")
                path = store.asset(expected)
                import hashlib

                require(hashlib.sha256(raw).hexdigest() == path.stem)
                if path.suffix == ".wav":
                    with wave.open(io.BytesIO(raw)) as f:
                        require(
                            (f.getframerate(), f.getnchannels(), f.getsampwidth())
                            == (24000, 1, 2)
                            and f.getnframes() <= 43200000
                        )
                        require(len(f.readframes(f.getnframes())) == 2 * f.getnframes())
                elif path.suffix == ".jpg":
                    media.ingest(raw, "jpg")
                elif path.suffix == ".mp4":
                    composition.inspect_clip(raw)
                else:
                    raise ValueError
                return self.reply(200, {"file": store.put(raw, path.suffix[1:])})
            require(self.headers.get_content_type() == "application/json")
            data = json.loads(raw)
            require(isinstance(data, dict))
            if action == "chat":
                import chat

                op = data.get("op")
                if length > 200000:
                    raise media.MediaError("Shorten the chat request.")
                if (
                    op == "search" and self.server.access.throttle("chat-search", 6)
                ) or (
                    op
                    in ("send", "connect", "models", "save-provider", "delete-provider")
                    and self.server.access.throttle("provider", 100)
                ):
                    return self.reply(
                        429, {"error": "Wait a minute before the next request."}
                    )
                request_context.timeout = 150
                return self.reply(200, chat.command(data, self.headers, sarvam))
            if action == "calendar-auth":
                require(data.get("confirmed") is True)
                return self.reply(
                    200,
                    self.server.calendar.begin(
                        self.server.server_port, data["space"], data.get("execution")
                    ),
                )
            if action == "deliver":
                require(data.get("approve") is None or type(data["approve"]) is bool)
                return self.reply(
                    200,
                    integrations.deliver(
                        int(data["space"]), int(data["id"]), data.get("approve")
                    ),
                )
            if action == "quality-progress":
                import quality_stream

                return self.reply(200, quality_stream.progress(data))
            if action == "reconcile":
                import profiling

                return self.reply(200, profiling.reconcile(data))
            if action == "local-rank":
                return self.reply(200, providers.rank_local(data))
            if action == "local-write":
                return self.reply(200, providers.local_write(data))
            if action == "repository":
                if self.server.access.throttle("repository", 10):
                    return self.reply(
                        429,
                        {"error": "Wait one minute before checking more repositories."},
                    )
                return self.reply(200, discovery.repository(data))
            if action == "catalog":
                return self.reply(200, discovery.command(data))
            if action == "work":
                result = workspace.command(data)
                if data["op"] == "approve-render":
                    renders.wake()
                return self.reply(200, result)
            if action in ("state", "save", "delete", "versions"):
                result = store.query(action, data)
                if action == "state":
                    result["ffmpeg"] = bool(media.FF)
                    result["mediaVersion"] = MEDIA_VERSION
                    result["keyring"] = providers.schema is not None
                    import chat_providers

                    result["accounts"] = dict(
                        hosts=chat_providers.HOSTS, **accounts.inventory()
                    )
                    result["cachedVoices"] = (
                        accounts.voice_list()
                        if result["accounts"]["saved"].get("Sarvam")
                        else []
                    )
                    result["integrations"] = {
                        "embed": os.getenv("STUDIO_OLLAMA_EMBED_MODEL", ""),
                        "google": secure_config.configured("STUDIO_GOOGLE_CLIENT_FILE"),
                        "n8n": secure_config.configured("STUDIO_N8N_URL_FILE"),
                        "incoming": secure_config.configured(
                            "STUDIO_INBOUND_TOKEN_FILE"
                        ),
                    }
                    result["localModel"] = os.getenv("STUDIO_OLLAMA_MODEL", "")
                return self.reply(200, result)
            if action == "cleanup":
                return self.reply(200, store.cleanup(data.get("confirm")))
            if action == "render":
                return self.reply(200, renders.command(data))
            if action == "video":
                data.pop("_persist", None)
                return self.reply(
                    200, composition.RENDERERS[data["renderer"]](data), "video/mp4"
                )
            if action == "merge":
                return self.reply(200, media.merge(data["parts"]))
            if action == "process":
                content, ext = media.process(data)
                if data.get("saveMix") is True:
                    require(ext == "wav" and int(data.get("rate", 24000)) == 24000)
                    name = store.put(content, ext)
                    return self.reply(
                        200, {"file": name, "duration": media.samples(name) / 24000}
                    )
                return self.reply(200, content, store.TYPES[ext])
            if action not in (
                "voices",
                "create",
                "speech",
                "forget",
                *providers.ADAPTERS,
            ):
                raise Problem(
                    404,
                    "Unknown studio operation. Reopen the app from the launcher to load the latest version.",
                )
            if action != "forget":
                with store.database() as db:
                    prefs = db.execute(
                        "SELECT data FROM docs WHERE id='prefs'"
                    ).fetchone()
                    if prefs and json.loads(prefs[0]).get("disabled"):
                        raise Problem(403, "Enable Sarvam in Settings first.")
            key = self.headers.get("X-Sarvam-Key", "")
            request_context.timeout = media.number(
                self.headers.get("X-Timeout", 150), 10, 300
            )
            if action == "forget":
                require(data.get("confirmed") is True, "Confirm removal.")
                accounts.remove("Sarvam", data.get("revision"))
                return self.reply(200, {"removed": True})
            if self.headers.get("X-Keyring") == "read":
                saved_revision = (
                    accounts.inventory()["saved"].get("Sarvam", {}).get("revision")
                )
                key = providers.credential("read")
                require(key, "No accessible Sarvam key in the Ubuntu keyring.")
            require(
                isinstance(key, str) and re.fullmatch(r"[!-~]{4,512}", key),
                "Enter your Sarvam API key.",
            )
            if action in providers.ADAPTERS:
                require(data.get("confirmed") is True)
                return self.reply(200, providers.ADAPTERS[action](data, key, sarvam))
            require(action in ("voices", "create", "speech"))
            result = handle_api(self.path, key, data)
            if action == "voices" and data.get("remember") is True:
                accounts.remember(
                    "Sarvam",
                    "sarvam-105b",
                    key,
                    voice=True,
                    voices=result["voices"],
                    select=False,
                    replace=data.get("replace") is True,
                )
            elif action == "voices" and self.headers.get("X-Keyring") == "read":
                accounts.update_voice_list(result["voices"], saved_revision)
            return self.reply(
                200,
                result,
                "application/octet-stream"
                if isinstance(result, bytes)
                else "application/json",
            )
        except sqlite3.IntegrityError:
            return self.reply(
                409, {"error": "Check for a duplicate name or linked records."}
            )
        except media.MediaError as exc:
            return self.reply(400, {"error": str(exc)})
        except store.Conflict:
            return self.reply(
                409,
                {
                    "error": "This document changed in another tab. Copy your edits and reload before saving."
                },
            )
        except Problem as exc:
            return self.reply(exc.status, {"error": exc.message})
        except (
            ValueError,
            TypeError,
            RecursionError,
            KeyError,
            OverflowError,
            IndexError,
            wave.Error,
            EOFError,
        ):
            return self.reply(400, {"error": "Invalid request or unexpected response."})
        except (BrokenPipeError, ConnectionResetError):
            return
        except Exception:
            return self.reply(
                500,
                {"error": "An unexpected error occurred. Check usage before retrying."},
            )


class Studio(ThreadingHTTPServer):
    def __init__(self, port):
        self.calendar = integrations.Calendar()
        self.access = Access()
        self.slots = threading.BoundedSemaphore(
            max(2, min(int(os.getenv("STUDIO_HTTP_WORKERS", "8")), 32))
        )
        self.clip_key = secrets.token_urlsafe(32)
        self.touch()
        super().__init__(("127.0.0.1", port), Handler)

    def process_request(self, request, client_address):
        self.slots.acquire()
        try:
            super().process_request(request, client_address)
        except BaseException:
            self.slots.release()
            raise

    def process_request_thread(self, request, client_address):
        try:
            super().process_request_thread(request, client_address)
        finally:
            self.slots.release()

    def touch(self):
        self.last = time.monotonic()

    def handle_error(self, request, client_address):
        pass


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--open", action="store_true", help="Open the Ritik AI desktop window"
    )
    parser.add_argument("--port", type=int, default=8794)
    parser.add_argument(
        "--worker", action="store_true", help="Run persistent scheduling without the UI"
    )
    parser.add_argument("--migrate", action="store_true")
    args = parser.parse_args()
    if args.migrate:
        with store.database() as db:
            print("Schema", db.execute("PRAGMA user_version").fetchone()[0])
        return

    def scheduler():
        failures = 0
        while True:
            try:
                workspace.tick()
                renders.wake()
                failures = 0
            except Exception as exc:
                failures = min(failures + 1, 6)
                print(
                    json.dumps(dict(event="scheduler_error", error=type(exc).__name__)),
                    flush=True,
                )
            time.sleep(min(300, 15 * 2**failures))

    if args.worker:
        if os.environ.get("STUDIO_DISCOVERY") == "1":

            def discover():
                while True:
                    for job in ("discover", "verify", "releases"):
                        try:
                            discovery.update(job)
                        except Exception as exc:
                            print(
                                json.dumps(
                                    dict(
                                        event="discovery_error",
                                        error=type(exc).__name__,
                                    )
                                ),
                                flush=True,
                            )
                        time.sleep(60)

            threading.Thread(target=discover, daemon=True).start()
        scheduler()
        return
    listener = desktop.attach(store.ROOT, BUILD, args.open)
    if listener is None:
        return
    with listener:
        secure_config.start()
        run_desktop(args, listener, scheduler)


def run_desktop(args, listener, scheduler):
    try:
        server = Studio(args.port)
    except OSError as e:
        if e.errno != 98:
            raise
        server = Studio(0)
    with server, desktop.guard(store.ROOT, server.access.expected is not None):
        url = f"http://127.0.0.1:{server.server_port}/"
        desktop.listen(listener, server, url)
        threading.Thread(target=scheduler, daemon=True).start()
        print("Ritik AI:", url, flush=True)
        if args.open:
            # The fragment never travels to Sarvam or through HTTP requests.
            threading.Timer(
                0.35, desktop.open_window, args=[url + "#" + server.clip_key]
            ).start()
        server.timeout = 4
        try:
            while (
                os.getenv("STUDIO_KEEP_ALIVE") == "1"
                or time.monotonic() - server.last < 4 * 3600
            ):
                server.handle_request()
                if "chat" in sys.modules:
                    getattr(sys.modules["chat"], "expire", lambda: None)()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
