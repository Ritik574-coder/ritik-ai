"""Generate a delivery line by line and measure a complete two-file scan."""

import json
from pathlib import Path
import resource
import sys
import tempfile
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from test_quality_stream import StreamChecks
import quality_stream


def main():
    case = StreamChecks()
    case.setUp()
    try:
        with tempfile.TemporaryFile() as packet:
            packet.write(b"key\n")
            for n in range(100000):
                packet.write(f"key-{n}\n".encode())
            refsize = packet.tell()
            packet.write(b"code,qty\n")
            for n in range(100000):
                packet.write(f"key-{n},{n % 10000}\n".encode())
            packet.write(b"late-orphan,999\n")
            size = packet.tell()
            packet.seek(0)
            data = dict(
                case.data,
                reference=dict(
                    bytes=refsize, ext="csv", source=["code"], target=["key"]
                ),
            )
            session = quality_stream.Session(data["request"])
            started = time.monotonic()
            cpu = time.process_time()
            baseline = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
            run = quality_stream.scan(packet, data, size, session)
            report = case.read(**run)["result"]
            assert (
                report["rows"] == 100001
                and report["relationship"]["matched"] == 100000
                and report["relationship"]["unmatched"] == 1
            )
            print(
                json.dumps(
                    dict(
                        bytes=size,
                        rows=report["rows"],
                        reference=report["relationship"]["referenceRows"],
                        matched=report["relationship"]["matched"],
                        unmatched=report["relationship"]["unmatched"],
                        wall_seconds=round(time.monotonic() - started, 3),
                        cpu_seconds=round(time.process_time() - cpu, 3),
                        prior_peak_kib=baseline,
                        peak_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
                    ),
                    indent=2,
                )
            )
    finally:
        case.doCleanups()


if __name__ == "__main__":
    main()
