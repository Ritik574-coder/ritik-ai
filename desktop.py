"""Single-instance desktop handoff through an owner-checked Linux socket."""

import errno
import hashlib
import os
import re
import socket
import struct
import threading
import time
import subprocess
import sys
import webbrowser
from contextlib import contextmanager
from pathlib import Path


def open_window(url):
    if os.environ.get("RITIK_WINDOW") == "browser":
        return webbrowser.open(url)
    with subprocess.Popen(
        [sys.executable, "-B", str(Path(__file__).with_name("native_window.py"))],
        stdin=subprocess.PIPE,
    ) as child:
        child.communicate((url + "\n").encode())
        return child.returncode == 0


def fingerprint(assets):
    digest = hashlib.sha256()
    base = Path(__file__).resolve().parent
    for name in sorted(assets):
        digest.update(name.encode())
        digest.update(assets[name][0])
    for pattern in ("*.py", "*.sql", "catalog.json"):
        for path in sorted(base.glob(pattern)):
            digest.update(path.name.encode())
            digest.update(path.read_bytes())
    return digest.hexdigest()[:20]


def endpoint(root, build):
    # Build-specific addresses let users finish drafts on a prior release.
    # Abstract sockets vanish when their process exits, even after a crash.
    signature = hashlib.sha256()
    signature.update(os.fsencode(root.resolve()))
    signature.update(build.encode())
    for key, value in sorted(os.environ.items()):
        if key.startswith("STUDIO_") and key != "STUDIO_HOME":
            signature.update(os.fsencode(key + "=" + value + "\0"))
            if key.endswith(("_FILE", "_ARCHIVE")) and value:
                info = Path(value).stat()
                signature.update(
                    str(
                        (info.st_dev, info.st_ino, info.st_mtime_ns, info.st_mode)
                    ).encode()
                )
    return "\0ritik-studio-" + str(os.getuid()) + "-" + signature.hexdigest()


def same_owner(connection):
    creds = connection.getsockopt(
        socket.SOL_SOCKET, socket.SO_PEERCRED, struct.calcsize("3i")
    )
    return struct.unpack("3i", creds)[1] == os.getuid()


def attach(root, build, launch):
    name = endpoint(root, build)
    for attempt in range(5):
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as client:
            client.settimeout(6)
            try:
                client.connect(name)
            except (ConnectionRefusedError, FileNotFoundError):
                listener = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
                try:
                    listener.bind(name)
                    listener.listen(4)
                    return listener
                except OSError as error:
                    listener.close()
                    if error.errno != errno.EADDRINUSE:
                        raise
                    time.sleep(0.05 * (attempt + 1))
                    continue
            if not same_owner(client):
                raise RuntimeError("Desktop session belongs to a different user.")
            client.sendall(b"open" if launch else b"address")
            with client.makefile("rb") as stream:
                info = stream.readline(256).decode("ascii").strip()
            if not re.fullmatch(
                r"http://127\.0\.0\.1:[0-9]{1,5}/(?:#[a-zA-Z0-9_-]{32,64})?", info
            ):
                raise RuntimeError("Invalid local desktop response.")
            print("Ritik AI:", info.split("#")[0], flush=True)
            if launch:
                open_window(info)
            return None
    raise RuntimeError("Another local launch is in progress. Try again.")


def listen(listener, server, url):
    def serve():
        while True:
            try:
                conn, _ = listener.accept()
            except OSError:
                return
            with conn:
                try:
                    if not same_owner(conn):
                        continue
                    conn.settimeout(2)
                    request = conn.recv(16)
                    if request not in (b"open", b"address"):
                        continue
                    server.touch()
                    fragment = "#" + server.clip_key if request == b"open" else ""
                    conn.sendall((url + fragment + "\n").encode("ascii"))
                except OSError:
                    pass

    threading.Thread(target=serve, daemon=True, name="studio-desktop").start()


@contextmanager
def guard(root, protected):
    """Hold a directory lock for the lifetime of this interactive session."""
    import fcntl

    import store

    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    handle = os.open(root, os.O_RDONLY | os.O_DIRECTORY)
    try:
        try:
            fcntl.flock(
                handle, (fcntl.LOCK_EX if protected else fcntl.LOCK_SH) | fcntl.LOCK_NB
            )
        except BlockingIOError:
            raise SystemExit(
                "Close the other Studio session before changing authentication."
            ) from None
        with store.database() as db:
            if protected:
                db.execute("INSERT OR IGNORE INTO metadata VALUES('ownerRequired','1')")
            elif db.execute(
                "SELECT 1 FROM metadata WHERE key='ownerRequired'"
            ).fetchone():
                raise SystemExit(
                    "Owner authentication is required for this data folder. Set STUDIO_PASSWORD_FILE or unlock STUDIO_CONFIG_ARCHIVE."
                )
        yield
    finally:
        os.close(handle)
