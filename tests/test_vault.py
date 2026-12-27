import os
import secrets
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import maintenance
import store
import vault


@unittest.skipUnless(Path("/usr/bin/gpg").exists(), "GnuPG unavailable")
class Vault(unittest.TestCase):
    def test_encrypted_roundtrip(self):
        folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        gnupg = folder / "gpg"
        gnupg.mkdir(mode=0o700)
        self.enterContext(patch.dict(os.environ, GNUPGHOME=str(gnupg)))
        if shutil.which("gpgconf"):
            self.addCleanup(
                subprocess.run,
                ["gpgconf", "--homedir", str(gnupg), "--kill", "gpg-agent"],
                check=False,
            )
        self.enterContext(patch.object(store, "ROOT", folder / "store"))
        data = secrets.token_bytes(64)
        media = store.put(data, "wav")
        store.query(
            "save", dict(id="prefs", rev=0, data={"name": "Disposable workspace"})
        )
        archive = folder / "copy.gpg"
        backup = folder / "backup"
        maintenance.backup(backup)
        pw = secrets.token_urlsafe(32).encode()
        self.assertEqual(vault.seal(backup, archive, pw), 2)
        self.assertNotIn(data, archive.read_bytes())
        self.assertEqual(archive.stat().st_mode & 0o777, 0o600)
        with self.assertRaises(FileExistsError):
            vault.seal(backup, archive, pw)
        self.assertEqual(vault.unseal(archive, folder / "restored", pw), 2)
        self.assertEqual((folder / "restored" / media).read_bytes(), data)
        with self.assertRaises(FileExistsError):
            vault.unseal(archive, folder / "restored", pw)
        with self.assertRaises((ValueError, vault.tarfile.TarError)):
            vault.unseal(archive, folder / "wrong", pw + b"no")
        self.assertFalse((folder / "wrong").exists())
        damaged = bytearray(archive.read_bytes())
        damaged[-1] ^= 1
        archive.write_bytes(damaged)
        with self.assertRaises((ValueError, vault.tarfile.TarError)):
            vault.unseal(archive, folder / "bad", pw)
        self.assertFalse((folder / "bad").exists())

    def test_sealed_configuration(self):
        import base64

        import access
        import integrations
        import secure_config

        folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        home = folder / "gpg"
        home.mkdir(mode=0o700)
        self.enterContext(patch.dict(os.environ, GNUPGHOME=str(home)))
        if shutil.which("gpgconf"):
            self.addCleanup(
                subprocess.run,
                ["gpgconf", "--homedir", str(home), "--kill", "gpg-agent"],
                check=False,
            )
        self.enterContext(patch.dict(secure_config._loaded, {}, clear=True))
        for key in secure_config.NAMES:
            os.environ.pop(key, None)
        path = folder / "settings.gpg"
        owner = secrets.token_urlsafe(32).encode()
        token = secrets.token_urlsafe(36).encode()
        password = secrets.token_urlsafe(32).encode()
        source = folder / "owner"
        source.write_bytes(owner)
        source.chmod(0o600)
        hook = folder / "token"
        hook.write_bytes(token)
        hook.chmod(0o600)
        with patch.dict(
            os.environ,
            STUDIO_PASSWORD_FILE=str(source),
            STUDIO_INBOUND_TOKEN_FILE=str(hook),
        ):
            self.assertEqual(secure_config.create(path, password), 2)
            with self.assertRaises(ValueError):
                secure_config.unlock(path, password)
        self.assertNotIn(owner, path.read_bytes())
        with self.assertRaises(ValueError):
            secure_config.unlock(path, password + b"x")
        self.assertFalse(secure_config.configured("STUDIO_PASSWORD_FILE"))
        secure_config.unlock(path, password)
        self.assertEqual(integrations.private_file("STUDIO_INBOUND_TOKEN_FILE"), token)
        instance = access.Access()
        self.assertFalse(instance.allowed(""))
        self.assertTrue(
            instance.allowed("Basic " + base64.b64encode(b"studio:" + owner).decode())
        )
        self.assertNotIn("STUDIO_PASSWORD_FILE", os.environ)


class Protection(unittest.TestCase):
    def test_owner_requirement_follows_data(self):
        import desktop

        folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.object(store, "ROOT", folder / "store"))
        with desktop.guard(store.ROOT, False):
            with self.assertRaises(SystemExit), desktop.guard(store.ROOT, True):
                self.fail("Session lock bypass")
        with desktop.guard(store.ROOT, True):
            with self.assertRaises(SystemExit), desktop.guard(store.ROOT, False):
                self.fail("Session lock bypass")
        with self.assertRaises(SystemExit), desktop.guard(store.ROOT, False):
            self.fail("Launch with missing owner configuration")
        maintenance.backup(folder / "backup")
        maintenance.restore(folder / "backup", folder / "restored")
        with patch.object(store, "ROOT", folder / "restored"):
            with self.assertRaises(SystemExit), desktop.guard(store.ROOT, False):
                self.fail("Restored workspace lost owner requirement")
            with desktop.guard(store.ROOT, True):
                pass


@unittest.skipUnless(Path("/usr/bin/gpg").exists(), "GnuPG unavailable")
class LockedLaunch(unittest.TestCase):
    def test_private_terminal_and_http(self):
        import base64
        import http.client
        import pty
        import re
        import select
        import sys
        import time

        import secure_config

        folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        home = folder / "gpg"
        home.mkdir(mode=0o700)
        env = {k: v for k, v in os.environ.items() if not k.startswith("STUDIO_")}
        env.update(STUDIO_HOME=str(folder / "db"), GNUPGHOME=str(home))
        if shutil.which("gpgconf"):
            self.addCleanup(
                subprocess.run,
                ["gpgconf", "--homedir", str(home), "--kill", "gpg-agent"],
                check=False,
            )
        owner = secrets.token_urlsafe(32).encode()
        password = secrets.token_urlsafe(32).encode()
        path = folder / "settings.gpg"
        credential = folder / "private"
        credential.write_bytes(owner)
        credential.chmod(0o600)
        with patch.dict(
            os.environ, dict(env, STUDIO_PASSWORD_FILE=str(credential)), clear=True
        ):
            secure_config.create(path, password)
        args = [
            sys.executable,
            "-B",
            str(Path(__file__).resolve().parents[1] / "studio.py"),
            "--port",
            "0",
        ]
        master, slave = pty.openpty()
        self.addCleanup(os.close, master)
        self.addCleanup(os.close, slave)
        app = subprocess.Popen(
            args,
            stdin=slave,
            stdout=slave,
            stderr=slave,
            env=dict(env, STUDIO_CONFIG_ARCHIVE=str(path)),
            start_new_session=True,
        )

        def until(marker):
            seen = b""
            deadline = time.monotonic() + 15
            while marker not in seen:
                if time.monotonic() >= deadline or app.poll() is not None:
                    self.fail("Private launcher did not reach a required step")
                if select.select([master], [], [], 0.2)[0]:
                    seen += os.read(master, 4096)
            self.assertTrue(
                password not in seen and owner not in seen, "Credential echoed"
            )
            return seen

        try:
            until(b"passphrase: ")
            os.write(master, password + b"\n")
            line = until(b"Ritik AI: ")
            port = int(re.search(rb"127\.0\.0\.1:(\d+)/", line)[1])
            for headers, expected in [
                ({}, 401),
                (
                    {
                        "Authorization": "Basic "
                        + base64.b64encode(b"studio:" + owner).decode()
                    },
                    200,
                ),
            ]:
                conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
                try:
                    conn.request("GET", "/", headers=headers)
                    resp = conn.getresponse()
                    self.assertEqual(resp.status, expected)
                    self.assertTrue(owner not in resp.read())
                finally:
                    conn.close()
        finally:
            app.terminate()
            app.wait(timeout=5)
        result = subprocess.run(args, env=env, capture_output=True, timeout=10)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn(b"Owner authentication is required", result.stderr)
