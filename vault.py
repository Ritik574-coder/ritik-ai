"""Stream an existing verified Studio backup through the local GnuPG binary."""

import argparse
import getpass
import os
import shutil
import subprocess
import sys
import tarfile
import tempfile
from contextlib import contextmanager
from pathlib import Path

import maintenance
import store


@contextmanager
def cipher(passphrase, *, source=None, destination=None):
    if not (16 <= len(passphrase) <= 1024) or any(x in passphrase for x in b"\r\n\0"):
        raise ValueError(
            "Use a passphrase between 16 and 1,024 bytes on a single line."
        )
    fd, writer = os.pipe()
    try:
        with os.fdopen(writer, "wb") as stream:
            stream.write(passphrase + b"\n")
        args = [
            "/usr/bin/gpg",
            "--no-options",
            "--batch",
            "--pinentry-mode",
            "loopback",
            "--passphrase-fd",
            str(fd),
            "--no-symkey-cache",
            "--no-auto-key-retrieve",
            "--output",
            "-",
        ]
        args += ["--decrypt"] if source else ["--compress-algo", "none", "--symmetric"]
        child = subprocess.Popen(
            args,
            stdin=source or subprocess.PIPE,
            stdout=destination or subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            pass_fds=(fd,),
        )
    finally:
        os.close(fd)
    try:
        yield child.stdout if source else child.stdin
        if child.stdin:
            child.stdin.close()
        if child.stdout:
            # GnuPG must reach and authenticate the end of the stream.
            while block := child.stdout.read(65536):
                if block.strip(b"\x00"):
                    raise ValueError("Unexpected trailing data.")
            child.stdout.close()
        if child.wait(timeout=120):
            raise ValueError(
                "GnuPG did not verify this operation. Check passphrase and file."
            )
    finally:
        if child.poll() is None:
            child.kill()
        child.wait()
        for stream in (child.stdin, child.stdout):
            if stream and not stream.closed:
                stream.close()


def seal(directory, destination, passphrase):
    files = maintenance.validate(directory)
    if destination.exists() or destination.is_symlink():
        raise FileExistsError("Choose a new encrypted archive path.")
    with tempfile.TemporaryDirectory(dir=destination.parent) as tmp:
        encrypted = Path(tmp) / "archive.gpg"
        with encrypted.open("xb") as output:
            encrypted.chmod(0o600)
            with cipher(passphrase, destination=output) as pipe:
                with tarfile.open(fileobj=pipe, mode="w|") as archive:
                    for name in ["manifest.json", *files]:
                        archive.add(directory / name, arcname=name, recursive=False)
            output.flush()
            os.fsync(output.fileno())
        os.link(encrypted, destination)
    return len(files)


def unseal(source, destination, passphrase):
    if source.is_symlink() or not source.is_file():
        raise ValueError("Choose a local encrypted file.")
    if destination.exists() or destination.is_symlink():
        raise FileExistsError("Restore only into a fresh directory.")
    with maintenance.staged_directory(destination) as stage:
        seen = set()
        with (
            source.open("rb") as encrypted,
            cipher(passphrase, source=encrypted) as pipe,
        ):
            with tarfile.open(fileobj=pipe, mode="r|") as archive:
                for item in archive:
                    name = item.name
                    if name not in {"manifest.json", "studio.db"}:
                        store.asset(name)
                    if (
                        item.type not in (tarfile.REGTYPE, tarfile.AREGTYPE)
                        or item.issparse()
                        or name in seen
                        or item.size < 0
                    ):
                        raise ValueError("Invalid backup member.")
                    if item.size > shutil.disk_usage(stage).free - 16 * 1024**2:
                        raise ValueError("Insufficient space to recover this backup.")
                    seen.add(name)
                    with (
                        archive.extractfile(item) as src,
                        (stage / name).open("xb") as dest,
                    ):
                        shutil.copyfileobj(src, dest, 256 * 1024)
        files = maintenance.validate(stage)
        if seen != {"manifest.json", *files}:
            raise ValueError("Unlisted files in backup.")
    return len(files)


if __name__ == "__main__":
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("op", choices=["seal", "unseal"])
    parser.add_argument("source", type=Path)
    parser.add_argument("destination", type=Path)
    args = parser.parse_args()
    if not sys.stdin.isatty():
        parser.error("Run from a private interactive terminal.")
    password = getpass.getpass("Local backup passphrase: ").encode()
    if (
        args.op == "seal"
        and password != getpass.getpass("Repeat passphrase: ").encode()
    ):
        parser.error("Passphrases differ.")
    try:
        count = (seal if args.op == "seal" else unseal)(
            args.source, args.destination, password
        )
    except (OSError, ValueError, tarfile.TarError, subprocess.SubprocessError):
        parser.error(
            "Backup operation failed. Check the paths, GnuPG installation, available space and passphrase."
        )
    print("Completed", args.op, "for", count, "verified files.")
