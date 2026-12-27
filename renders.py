"""One durable local render queue per data directory. Never enqueue network calls."""

import fcntl
import json
import re
import subprocess
import threading
import time
from pathlib import Path

import composition
import media
import store

lock = threading.Lock()


def command(d):
    op = d["op"]
    with store.database() as db:
        if op == "presets":
            return dict(
                rows=[
                    dict(r)
                    for r in db.execute(
                        "SELECT id,name AS title,created FROM render_presets ORDER BY created DESC"
                    )
                ]
            )
        if op == "list":
            return dict(
                rows=[
                    dict(r)
                    for r in db.execute(
                        "SELECT id,state,progress,changed,name,file,error FROM renders ORDER BY created DESC LIMIT 30"
                    )
                ]
            )
        key = d["id"]
        if not re.fullmatch("[0-9a-f-]{36}", key):
            raise ValueError
        if op == "forget":
            db.execute("DELETE FROM render_presets WHERE id=?", (key,))
            return {}
        if op in ("submit", "preset"):
            data = d["config"]
            if data["renderer"] not in composition.RENDERERS or not re.fullmatch(
                "[0-9a-f-]{36}", data["project"]
            ):
                raise ValueError
            db.execute("BEGIN IMMEDIATE")
            if op == "preset":
                label = str(data["name"]).strip()[:120]
                if not label or len(json.dumps(data)) > 300000:
                    raise media.MediaError(
                        "Choose a preset name and a smaller scene list."
                    )
                db.execute(
                    "INSERT INTO render_presets VALUES(?,?,?,?)",
                    (key, label, json.dumps(data, allow_nan=False), time.time()),
                )
                return dict(id=key)
            if db.execute("SELECT 1 FROM renders WHERE id=?", (key,)).fetchone():
                return dict(
                    db.execute(
                        "SELECT id,state,progress,error,file,size FROM renders WHERE id=?",
                        (key,),
                    ).fetchone()
                )
            if (
                db.execute(
                    "SELECT count(*) FROM renders WHERE state IN ('Queued','Rendering')"
                ).fetchone()[0]
                >= 8
            ):
                raise media.MediaError("Wait for a local render to finish.")
            now = time.time()
            db.execute(
                "INSERT OR IGNORE INTO renders(id,state,config,name,created,changed) VALUES(?,'Queued',?,?,?,?)",
                (
                    key,
                    json.dumps(data, allow_nan=False),
                    str(data["name"])[:180],
                    now,
                    now,
                ),
            )
        elif op == "cancel":
            db.execute(
                "UPDATE renders SET state='Cancelled',changed=? WHERE id=? AND state IN ('Queued','Rendering')",
                (time.time(), key),
            )
        elif op != "status":
            raise ValueError
        row = db.execute(
            "SELECT id,state,progress,error,file,size FROM renders WHERE id=?", (key,)
        ).fetchone()
        if not row:
            raise ValueError
    if op == "submit":
        wake()
    return dict(row)


def wake():
    if lock.locked():
        return
    with store.database() as db:
        if not db.execute(
            "SELECT 1 FROM renders WHERE state IN ('Queued','Rendering') LIMIT 1"
        ).fetchone():
            return
    threading.Thread(target=drain, daemon=True).start()


def drain():
    if not lock.acquire(False):
        return
    try:
        with (store.ROOT / "render.lock").open("a") as lease:
            try:
                fcntl.flock(lease, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                return
            while True:
                with store.database() as db:
                    db.execute("BEGIN IMMEDIATE")
                    db.execute(
                        "UPDATE renders SET state='Failed',error='Interrupted twice. Review settings and render again.' WHERE state='Rendering' AND attempts>=2"
                    )
                    r = db.execute(
                        "SELECT * FROM renders WHERE state IN ('Queued','Rendering') ORDER BY created LIMIT 1"
                    ).fetchone()
                    if not r:
                        return
                    db.execute(
                        "UPDATE renders SET state='Rendering',attempts=attempts+1,changed=?,progress=0 WHERE id=?",
                        (time.time(), r["id"]),
                    )
                try:
                    config = json.loads(r["config"])
                    media.context.render = r["id"]
                    result = composition.RENDERERS[config["renderer"]](
                        {**config, "_persist": True}
                    )
                    with store.database() as db:
                        now = time.time()
                        changed = db.execute(
                            "UPDATE renders SET state='Ready',file=?,size=?,changed=?,progress=100,config='{}' WHERE id=? AND state='Rendering'",
                            (result["file"], result["size"], now, r["id"]),
                        ).rowcount
                        if changed:
                            db.execute(
                                "INSERT OR REPLACE INTO assets VALUES(?,?,?,?,?)",
                                (
                                    result["file"],
                                    now,
                                    r["name"],
                                    config["project"],
                                    "Video export",
                                ),
                            )
                except Exception as e:
                    message = (
                        str(e)
                        if isinstance(e, media.MediaError)
                        else "Check the media and render settings."
                    )
                    with store.database() as db:
                        db.execute(
                            "UPDATE renders SET state='Failed',changed=?,error=? WHERE id=? AND state='Rendering'",
                            (time.time(), message, r["id"]),
                        )
                finally:
                    media.context.render = None
    finally:
        lock.release()


def encode(cmd, work, folder, key, duration):
    """Read FFmpeg's output time and stop the child on cancellation or timeout."""
    path = Path(folder) / "progress"
    cmd[1:1] = ["-progress", str(path)]
    deadline = time.monotonic() + 600
    child = subprocess.Popen(
        **media.media_guard.launch(
            cmd, output=folder, subtitles=Path(work, "titles.ass") if work else None
        ),
        cwd=work,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    try:
        while True:
            try:
                rc = child.wait(timeout=0.7)
                if rc:
                    raise media.MediaError("The encoder could not render these inputs.")
                return
            except subprocess.TimeoutExpired:
                pass
            if time.monotonic() >= deadline:
                raise media.MediaError("Render timed out after 10 minutes.")
            times = re.findall(
                r"out_time_us=(\d+)", path.read_text()[-4096:] if path.exists() else ""
            )
            percent = min(99, int(int(times[-1]) / 10000 / duration)) if times else 0
            with store.database() as db:
                if not db.execute(
                    "UPDATE renders SET progress=?,changed=? WHERE id=? AND state='Rendering'",
                    (percent, time.time(), key),
                ).rowcount:
                    raise media.MediaError("Render cancelled.")
    finally:
        if child.poll() is None:
            child.kill()
            child.wait()
