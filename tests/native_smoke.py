"""Exercise the installed GTK/WebKit stack with a new store and no provider traffic."""

from pathlib import Path
import subprocess, sys, tempfile, threading, os

app = (
    Path(sys.argv[1]).resolve()
    if len(sys.argv) > 1
    else Path(__file__).resolve().parents[1]
)
sys.path.insert(0, str(app))
with tempfile.TemporaryDirectory() as folder:
    for k in list(os.environ):
        if k.startswith("STUDIO_"):
            del os.environ[k]
    os.environ["STUDIO_HOME"] = folder
    import studio

    with studio.Studio(0) as srv:
        t = threading.Thread(target=srv.serve_forever, daemon=True)
        t.start()
        try:
            result = subprocess.run(
                [sys.executable, "-B", str(app / "native_window.py"), "--smoke"],
                input=f"http://127.0.0.1:{srv.server_port}/#{srv.clip_key}\n",
                text=True,
                capture_output=True,
                timeout=48,
            )
            assert result.returncode == 0 and "PASS native" in result.stdout, (
                "Native workspace did not load"
            )
            print(result.stdout.strip(), studio.BUILD)
        finally:
            srv.shutdown()
            t.join()
