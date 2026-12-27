# Local performance measurements

26 December 2026 · Linux x86-64 · Python 3.12 · CPU-only path. The host reported 7,025,856 KiB of physical RAM. Workloads ran alongside other activity. These are one-machine measurements, not minimum hardware guarantees.

## Ubuntu 1.2 schedule update

The [new benchmark](docs/verification/schedule-benchmark.json) measured 48,194 compressed bytes across the nine initial JavaScript modules and 173,058 across all JavaScript. The schedule module loads on demand and adds 6,129 compressed bytes on first use. A fresh Python process and migration took 469.72 ms. Peak Python RSS was 35,296 KiB. The full and incremental reads had medians of 7.49 and 2.71 ms respectively across 30 local calls. These results are from a separate run on the same computer. Timing varies with host load.

## Earlier 1.1 startup and transfer

|Measurement|Observed|
|---|---:|
|Python subprocess plus first migration|1,011 ms|
|Chrome navigation start to visible Command Center, empty test installation|794 ms|
|Initial JavaScript encoded bodies, nine modules|48,104 bytes|
|All JavaScript compressed separately|166,839 bytes|
|All JavaScript uncompressed|480,621 bytes|
|Listed initial resource bodies, including font and API responses|86,399 bytes|
|Chrome reported used JavaScript heap at the initial sample|3,448,512 bytes|
|Peak benchmark Python process resident set|36,392 KiB|
|SQLite file with 250 tasks and 335 tools|888,832 bytes|

Initial JavaScript is below the requested 300 KB threshold. Resource timing excludes HTTP headers and the top-level navigation document. The two mark.svg entries are counted as reported. The heap sample excludes native allocations and browser processes. The migration test is a separate subprocess. The Python peak excludes Chrome, media subprocesses, the migration subprocess and optional models. Neither number is a total system memory measurement.

## Local database service

The [benchmark](tests/benchmark.py) uses fresh storage, a 250-task batch and the directory seed. Each timed command includes connection setup, SQL, application logic and JSON serialization. It runs 30 times. The 29th ordered observation supplies p95. CPU is aggregate process time across those 30 calls.

|Operation|Median ms|p95 ms|Total CPU ms|Last JSON bytes|
|---|---:|---:|---:|---:|
|Workspace read|17.25|28.97|520.9|98,187|
|Incremental read without edits|7.19|14.07|214.1|7,156|
|Indexed search|4.29|4.86|127.2|951|
|Catalog page|19.64|45.02|526.6|21,672|

Repeat with `python3 -B tests/benchmark.py` from the app root. See [raw results](docs/verification/benchmark.json) and [Chrome resource timing](docs/verification/browser.txt). No before/after speedup is inferred.

## Resource limits and further work

- Browser modules load on demand. The catalog is paged on the server. Four task views page at 80 items. The media library pages its list in the browser. Active render monitoring stops after completion. The timer display runs only when relevant. Core workflows do not require an external API.
- The scheduler sleeps between checks. HTTP workers are bounded. One local video queue is shared via a file lock. Encoding, browser audio buffers, optional models and PDF extraction can exceed the small benchmark footprint.
- File sampling reads at most 500 text rows from 1 MB, or a limited Parquet footer. MP4 ingest and playback support disk-backed input and byte ranges. Large portable backups and some audio transforms still allocate whole buffers.
- An initial read, workspace change or stale cursor still loads complete planning records. Later reads return changed items and sessions with current supporting lists. Chat loads 30 thread summaries and 20 turns at a time. The initial creative state includes all drafts. Full counts and catalog substring search should be re-measured with large libraries. Additional server pagination, large-collection rendering, physical 4 GB testing, sustained CPU measurements and long-running storage growth checks remain open.

## Larger loopback check

A [separate real HTTP run](docs/verification/load.json) created 2,000 short tasks under a 384 MiB address-space limit for the Python process. The peak resident set was 44,976 KiB. The database occupied 2,084,864 bytes. The test compared decoded full reads for equality and checked that incremental reads included exactly zero or one modified task. The task descriptions compress well. A single observation per variant cannot establish general latency.

|Request|Encoding|Response bytes|Wall ms|Process CPU ms|
|---|---|---:|---:|---:|
|Full|identity|801,329|218.87|162.07|
|Full|gzip|22,610|163.79|135.33|
|No change|gzip|577|18.51|14.95|
|One task edited|gzip|810|21.96|15.48|

Reproduce on Linux with `python3 -B tests/load_workspace.py`. The limit applies to the Python test process only. Chrome, an actual 4 GB machine and large multimedia jobs were outside this check. Dynamic response compression is limited to successful work and catalog JSON between 2 KB and 16 MB when gzip is accepted.

## Constrained Chrome and media exercise

Five isolated browser suites completed in one temporary user service with a 3 GiB memory limit, zero swap allowance and a two-CPU quota. The [cgroup counters](docs/verification/memory-limit.json) showed a peak of 622,555,136 bytes (593.7 MiB), no memory-limit events and no out-of-memory kills. This includes the test harness, its browser and local server descendants. It excludes the desktop, unrelated processes and separately managed services. The [resource timing](docs/verification/browser.txt) came from this run. The cgroup is a constrained workload on this host. Results cannot predict a full desktop under heavy memory pressure.

With QA packages installed in tests/node_modules, a Linux cgroup v2 user manager and Node on the operator's PATH, run from the app directory.

```bash
systemd-run --user --quiet --wait --pipe --collect --working-directory="$PWD" \
  --property=MemoryMax=3G --property=MemorySwapMax=0 --property=CPUQuota=200% \
  --property=RuntimeMaxSec=1350 --setenv=PATH="$PATH" /usr/bin/python3 -B tests/limited.py
```

## Local streaming validation

A [generated 100,001-row delivery](docs/verification/stream-benchmark.json) matched 100,000 reference rows and caught the final unmatched key. The two files contained 2,466,709 bytes. The scan took 16.947 seconds wall time and 16.547 seconds CPU. Peak Python RSS rose from 29,744 to 31,792 KiB. Run `python3 -B tests/stream_benchmark.py` for this synthetic case. It includes indexing, evaluation and result storage, excluding the browser and network upload. This does not establish maximum-capacity throughput.

## Background scheduler on the real clock

A [75-second observation](docs/verification/worker-clock.json) used a separate worker on disposable storage without a browser, model, render or discovery calls. Four deadlines spaced across several polling intervals produced exactly four notifications. The worker recorded them 0.813, 8.844, 7.867 and 7.889 seconds after the intended times. These are inbox insertion timestamps. No desktop notification or external delivery was measured.

After the first insertion, process counters advanced by 0.03 CPU seconds over 75.001 wall seconds (0.04% of one core). The high-water resident set stayed at 36,888 KiB and the main SQLite file stayed at 262,144 bytes. CPU accounting has kernel tick resolution. This short observation does not establish long-term resource behavior. Reproduce with `python3 -B tests/worker_observation.py --seconds 75`. Longer runs accept up to seven days and use the same four initial deadlines.

A [second observation](docs/verification/event-clock.json) tested four task deadlines and four finite event schedules over 180 seconds. All eight appeared once. The longest inbox delay was 8.693 seconds. The worker used 0.06 CPU seconds after the first notice. Peak resident memory was 37,176 KiB and the database stayed at 270,336 bytes. Run `python3 -B tests/worker_observation.py --seconds 180` to repeat this check.

## Worker restart and restore under writes

The [240.19-second observation](docs/verification/storage-observation.json) started with 500 backlog tasks, scheduled 13 task and event reminders, made 120 additional note writes and held 4 MiB of synthetic media bytes. The worker restarted after a six-second gap over one deadline. All 13 reminders were recorded once. Delivery lag was 0.409 to 14.512 seconds. Four independent backup and restore checks took 0.194 to 0.390 seconds each, including integrity checks. The database went from 684,032 to 790,528 bytes. The two worker lifetimes used a combined 0.70 CPU seconds with a sampled high-water mark of 37,556 KiB. The parent test process and other desktop processes are excluded. This short exercise did not test concurrent media replacement, multi-day operation or network discovery.
