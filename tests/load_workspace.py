"""Isolated Linux loopback load sample with a constrained process address space."""

import gzip, http.client, json, resource, sys, tempfile, threading, time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import store, studio, workspace


def run():
    resource.setrlimit(
        resource.RLIMIT_AS,
        (384 * 1024 * 1024, resource.getrlimit(resource.RLIMIT_AS)[1]),
    )
    with tempfile.TemporaryDirectory() as tmp:
        store.ROOT = Path(tmp)
        begin = time.monotonic()
        for start in range(0, 2000, 250):
            items = [
                dict(
                    kind="task",
                    title=f"Load check {i}",
                    body=f"Check batch {i} in staging before publication.",
                    estimate=30,
                )
                for i in range(start, start + 250)
            ]
            workspace.command(dict(op="batch", items=items))
        seed_ms = (time.monotonic() - begin) * 1000
        with studio.Studio(0) as server:
            t = threading.Thread(target=server.serve_forever, daemon=True)
            t.start()
            try:
                results = {}
                for label in ["identity", "gzip", "no_change", "one_edit"]:
                    encoding = "identity" if label == "identity" else "gzip"
                    body = dict(op="read")
                    if label in ("no_change", "one_edit"):
                        body["cursor"] = baseline["cursor"]
                    if label == "one_edit":
                        item = baseline["items"][0]
                        workspace.command(
                            dict(op="save", item=dict(item, title="Revised task"))
                        )
                    client = http.client.HTTPConnection(
                        "127.0.0.1", server.server_port, timeout=45
                    )
                    try:
                        begin = time.monotonic()
                        cpu = time.process_time()
                        client.request(
                            "POST",
                            "/api/work",
                            json.dumps(body),
                            {
                                "Accept-Encoding": encoding,
                                "Origin": f"http://127.0.0.1:{server.server_port}",
                                "X-Voice-Studio": "1",
                                "Content-Type": "application/json",
                            },
                        )
                        response = client.getresponse()
                        encoded = response.read()
                        assert response.status == 200
                        actual = response.getheader("Content-Encoding", "identity")
                        raw = gzip.decompress(encoded) if actual == "gzip" else encoded
                        content = json.loads(raw)
                        if label in ("identity", "gzip"):
                            assert actual == encoding and len(content["items"]) == 2000
                            if label == "identity":
                                baseline = content
                            else:
                                assert content == baseline
                        else:
                            assert content["incremental"]
                            assert len(content["items"]) == int(label == "one_edit")
                            if label == "one_edit":
                                assert content["items"][0]["title"] == "Revised task"
                        results[label] = dict(
                            encoding=actual,
                            bytes=len(encoded),
                            elapsed_ms=round((time.monotonic() - begin) * 1000, 2),
                            cpu_ms=round((time.process_time() - cpu) * 1000, 2),
                        )
                    finally:
                        client.close()
                return dict(
                    tasks=2000,
                    python_address_space_mib=384,
                    seed_ms=round(seed_ms, 2),
                    peak_rss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
                    db_bytes=(store.ROOT / "studio.db").stat().st_size,
                    loopback=results,
                )
            finally:
                server.shutdown()
                t.join()


if __name__ == "__main__":
    print(json.dumps(run(), indent=2))
