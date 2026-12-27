"""Reproducible, isolated latency and resource smoke measurements."""

import json, os, resource, statistics, sys, tempfile, time, subprocess
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import store, workspace, discovery, studio


def measure():
    with tempfile.TemporaryDirectory() as tmp:
        store.ROOT = Path(tmp)
        started = time.perf_counter()
        subprocess.run(
            [sys.executable, "-B", "studio.py", "--migrate"],
            env={**os.environ, "STUDIO_HOME": tmp},
            check=True,
            stdout=subprocess.DEVNULL,
        )
        migration = (time.perf_counter() - started) * 1000
        workspace.command(
            dict(
                op="batch",
                items=[
                    dict(
                        kind="task",
                        title=f"Task {i}",
                        body="Record a quality rule",
                        estimate=20,
                    )
                    for i in range(250)
                ],
            )
        )
        discovery.command(dict(op="list"))
        out = {}
        for command, args in [
            (workspace.command, dict(op="read")),
            (
                workspace.command,
                dict(op="read", cursor=workspace.command(dict(op="read"))["cursor"]),
            ),
            (workspace.command, dict(op="search", term="quality")),
            (discovery.command, dict(op="list", term="AI")),
        ]:
            cpu = time.process_time()
            times = []
            for _ in range(30):
                start = time.perf_counter()
                buf = json.dumps(command(args)).encode()
                times.append((time.perf_counter() - start) * 1000)
            out["incremental" if "cursor" in args else args["op"]] = dict(
                cpu_ms_total=round((time.process_time() - cpu) * 1000, 1),
                median_ms=round(statistics.median(times), 2),
                p95_ms=round(sorted(times)[28], 2),
                response_bytes=len(buf),
            )
        scripts = {
            path: len(studio.COMPRESSED.get(path, b))
            for path, (b, kind) in studio.ASSETS.items()
            if path.endswith(".js")
        }
        initial = [
            "/" + s + ".js"
            for s in "app core icons sound player projects provider workspace planning".split()
        ]
        return dict(
            migrate_and_python_startup_ms=round(migration, 2),
            peak_python_rss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
            js_gzip_initial=sum(scripts[k] for k in initial),
            js_gzip_all=sum(scripts.values()),
            js_raw_all=sum(len(studio.ASSETS[k][0]) for k in scripts),
            db_bytes=(store.ROOT / "studio.db").stat().st_size,
            commands=out,
        )


if __name__ == "__main__":
    print(json.dumps(measure(), indent=2))
