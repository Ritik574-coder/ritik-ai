"""Run only in a disposable DBus login and temporary home."""

import os, sys, subprocess, tempfile, secrets
from pathlib import Path

root = Path(__file__).resolve().parents[1]
if __name__ == "__main__" and len(sys.argv) == 1:
    with tempfile.TemporaryDirectory() as d:
        env = {k: v for k, v in os.environ.items() if k in ["PATH", "LANG"]}
        env.update(
            HOME=d,
            XDG_RUNTIME_DIR=d,
            XDG_DATA_HOME=d + "/data",
            STUDIO_HOME=d + "/store",
            PYTHONPATH=str(root),
            RITIK_ISOLATED="1",
        )
        subprocess.run(
            ["dbus-run-session", "--", sys.executable, "-B", __file__, "start"],
            env=env,
            check=True,
            timeout=45,
        )
elif __name__ == "__main__":
    assert os.environ["RITIK_ISOLATED"] == "1" and os.environ["HOME"].startswith(
        "/tmp/"
    )
    if sys.argv[1] == "start":
        subprocess.run(
            ["gnome-keyring-daemon", "--unlock", "--components=secrets"],
            input=secrets.token_bytes(22).hex().encode(),
            stdout=subprocess.DEVNULL,
            check=True,
        )
        for op in ("save", "reopen", "remove", "empty"):
            subprocess.run([sys.executable, "-B", __file__, op], check=True, timeout=8)
        print(
            "PASS private Ubuntu keyring: restart, lookup, key replacement protection and deletion"
        )
    else:
        import accounts, store

        op = sys.argv[1]
        for name in ("Sarvam", "NVIDIA", "Gemini", "Brave", "OpenRouter"):
            key = "test-only-" + name
            if op == "save":
                accounts.remember(name, "fixture-model", key)
            elif op == "empty":
                assert name not in accounts.inventory()[
                    "saved"
                ] and not accounts.credential("read", name)
            else:
                row = accounts.inventory()["saved"][name]
                if op == "reopen":
                    assert accounts.read(name, row["revision"]) == key
                    assert key.encode() not in (store.ROOT / "studio.db").read_bytes()
                    try:
                        accounts.remember(
                            name, "new", "other", previous=row["revision"]
                        )
                    except accounts.media.MediaError:
                        pass
                    else:
                        raise AssertionError("unconfirmed replacement")
                else:
                    accounts.remove(name, row["revision"])
