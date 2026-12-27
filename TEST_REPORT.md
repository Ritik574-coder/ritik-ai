# Verification report

26 December 2026 · Ubuntu personal installation · isolated test stores and synthetic media

## Ubuntu 1.2 scheduling

All seven [workspace sync checks](tests/test_sync.py) passed, including a full versus incremental comparison for start-only, due-only, same-day and multi-day tasks. [Schedule browser coverage](tests/schedule-ui.cjs) exercised linking and cycle rejection, invalid dates, conflict warnings, cancellation, resizing, Timeline edits, Calendar dragging, cross-view persistence, a 90-entry timeline and a daylight saving gap. Sampled axe checks covered desktop, the editor and 360-pixel layouts. An earlier run found name and label mismatches and a hidden sidebar in the phone test. Both were corrected before the passing run.

The extracted Ubuntu package matched 74 code and asset files. Native GTK startup and an offscreen WebKitGTK exercise passed on build `656b2a8a6a9b59634bf1`. The latter saved a date change in Gantt, read it in Timeline and checked Chat Markdown, an interactive question, the 8,000-token default, the multiple-selection control and the planner.

## Ubuntu recovery update

The first recovery build ran 115 Python tests in 50.088 seconds. The follow-up adds a separate regression for podcast, transcription and interview files. The [portable backup test](tests/portable_recovery.py) encrypted a 16 MiB fixture and recovered its exact bytes using two independent temporary GnuPG homes on this computer. [Result](docs/verification/portable-recovery.json). A second physical computer has not been tested. The [packaging test](tests/packaging.py) reproduced the source archive and Debian installer under umasks 022 and 077 with UTC and Asia/Kolkata on the same host. It checks ownership and permissions on every packaged path.

The [pre-sync](docs/verification/recovery-before-sync.json) and [pre-1.1](docs/verification/recovery-11.json) checkpoints each restored 134 media files plus SQLite. Two openings preserved the original data in 23 and 27 application tables respectively. The older checkpoint added three expected migration keys. Ten [backup regression tests](tests/test_backup_integrity.py) passed, including interrupted copy and retry, a disappearing historical clip, duplicate manifest keys, concurrent destination creation and original three-table restore. The [worker drill](docs/verification/storage-observation.json) verified four checkpoints, 120 writes and 13 reminders through one restart.

The initial 1.1.0-2 build matched 73 application files. APT simulated installation with no removals. Its extracted GTK application opened with temporary data and build `2608cd56676d7237ae85`. The temporary D-Bus session reported file-watch and portal warnings. This check covered startup and the workspace, excluding system installation and portal functions.

## What passed

|Check|Observed result|
|---|---|
|Initial preservation|Source checkpoint, database integrity and SHA-256 manifest verified before workspace changes. 23 baseline Python tests, sound helpers, launcher shim and no-key browser flow passed.|
|1.1.0-1 [Python regression log](docs/verification/python.txt)|106 tests passed in 58.602 seconds. Includes loopback API, access controls, invalid media, FFmpeg, revision conflicts, migrations, graph rollback, recurrence, DST, missed jobs, timer recovery, FTS scope, sampling, webhook replay, approval, discovery recovery and release attribution.|
|Worker test|Two standalone processes were started and stopped across two cycles using one temporary database and overdue work. The report and notifications were deduplicated. A [separate transient user service](docs/verification/service-restart.json) restarted once after a forced failure, produced one report and two distinct notices and was collected. No permanent service was installed. The [calendar simulation](docs/verification/scheduler.json) repeated 860 ticks over 430 simulated days in Asia/Kolkata and America/New_York. A separate [real-clock check](docs/verification/worker-clock.json) observed four of four in-app reminders within nine seconds of their deadlines. A [three-minute mixed queue check](docs/verification/event-clock.json) delivered all four task deadlines and four finite event reminders exactly once. All 888 simulated unique event reminders and 124 weekly reports matched expectations.|
|[Browser suites](docs/verification/browser.txt)|Five Chrome scripts passed. The planning suite exercised a template, parent selection, card drag, alternate views, routine drafts, date-only event drag, repeat exclusions, project-scoped ICS import and export, profiling, catalog sources, relationship review, course scheduling, editable task proposals, escaped rich text, overdue rescheduling, failed local model and separately confirmed fallback, context selection, search, tools, workflows, learning, reviewed writing and reload. A separate interaction in the same suite assigned a phase, filtered the tasks, paged 96 matching rows, registered numeric and uniqueness rules, reviewed failed checks, downloaded JSON, reopened history, traced a dataset to its consumer and exported SVG. The complete route sweep covered 30 routes.|
|Chat and sync|Reviewed and cancelled mock sends, conversation context on and off, history across reload, source search and synthesis with fixtures, deletion, export, Ollama model selection, data profile summaries without raw sample values and cross-tab planning changes. [Desktop](docs/verification/vs-chat.png) and [phone](docs/verification/vs-chat-phone.png).|
|Public lookup|[Two generic queries](docs/verification/chat-public.json) yielded 16 distinct HTTPS results across Wikipedia, Crossref and GitHub. No AI, paid search or private content was used.|
|Migration|[Chat and sync recovery](docs/verification/chat-recovery.json) checked 135 files, compared 24 prior tables on two openings and verified database integrity. The [pre-launch backup](docs/verification/ritik-recovery.json) also restored 135 files with all 33 tables unchanged after two openings.|
|[Decoder isolation](tests/test_media_guard.py)|A synthetic child read its allowed input and wrote to the job directory. Unrelated reads, input edits, symlink input and socket creation were rejected. Parent test settings were absent. Actual JPEG and PNG resizing and PDF text extraction passed. [All four checks](docs/verification/media-service.txt) also passed in a temporary systemd user service with a private temporary directory, read-only system protection and no new privileges.|
|Media browser checks|No-key trim, effects, waveform, slideshow, import, trim, original and replacement audio, saved projects, reviewed preset, MP4 playback and on-demand JPEG thumbnail capture. Original provider tests use mocked speech and text, a virtual silent microphone, pause and resume, consent and budget controls.|
|Accessibility and layout|Sampled axe WCAG A and AA rules on home, board, tools, blank Chat and a populated conversation. No reported violations in the sample. Desktop, phone and populated tablet layouts checked for overflow and page exceptions. This is not a full accessibility certification.|
|Recovery|[Earlier backup](docs/verification/recovery.json) and [newer backup](docs/verification/recovery-v3.json) restored to temporary directories. 135 files verified each. Migrations replayed twice. SQLite integrity passed with no foreign-key violations. Documents, snapshots, usage, spaces, items and sessions matched the source copies. All 134 original working media files matched the later backup by SHA-256. An [additional recovery drill](docs/verification/quality-recovery.json) compared 20 application tables after two migrations, excluding only the new qualitySchema marker. The [calendar restore](docs/verification/calendar-recovery.json) verified 135 files, matched all 134 original media hashes and compared 23 preexisting tables in both directions after two migration passes. Only the new eventSchema marker was excluded. After local startup, all 134 media files matched again. The creative documents, versions, usage, asset entries, planning items, sessions and workspaces matched the backup. Preferences were updated independently before that launch and were left in place.|
|Catalog|[Source reconciliation](docs/verification/catalog-audit.json) matched 335 unique identities. [Live isolated checks](docs/verification/discovery-live.json) found four new candidates, confirmed five public listings and obtained two dated releases. Test due times were advanced. A [separate public metadata lookup](docs/verification/repository-live.json) checked the Data Engineering GitHub adapter. These records were not added to the user's database.|
|Other checks|Node sound splitting, Unicode, clip selection and WAV assembly passed. Repeated shell launches reused one URL and opened the browser shim without printing the private fragment. A synthetic terminal unlocked GnuPG settings. HTTP returned 401 without credentials and 200 with the disposable password. The server refused an unconfigured restart. Wrong passphrases, a damaged encrypted backup and overwrites were rejected. The user service passed systemd-analyze syntax verification. [npm audit](docs/verification/npm-audit.json) reported zero known vulnerabilities in the test-only dependency tree.|
|Desktop launch and account storage|[Extracted .deb](docs/verification/desktop.txt) matched 72 application files. GTK loaded the workspace. A disposable Secret Service restored synthetic keys across processes and cleared them on deletion. [APT simulation](docs/verification/apt-simulation.txt) resolved the system dependencies. The host reported an inotify watch allocation warning during the keyring drill. The assertions still completed.|
|Android|[Package checks](docs/verification/android-build.txt) and [offline asset tests](docs/verification/android-ui.txt) passed. [Phone preview](docs/verification/android-chat.png) uses synthetic data. Real device tests are still required.|
|Interactive Chat|[Native saved reply test](docs/verification/native-chat.txt) confirmed the default 8,000-token setting, headings, a quiz, multiple selection and the new planner in WebKitGTK. Chrome also exercised 10,000 output tokens, rejected 10,001, copied code and downloaded an individual Markdown reply. Offline fixtures only.|
|Mixed files and scans|[Mixed file test](docs/verification/files.txt) included a real local PyArrow test file alongside CSV, JSON, JSONL and an invalid footer. The repeatable suite includes a synthetic footer. Tests covered individual failures, reload, accessibility and an unmatched key beyond row 500. See the [large scan](docs/verification/stream-benchmark.json).|
|Renderer audit|[Pinned npm dependencies](docs/verification/renderer-audit.txt) returned no known advisories in the sampled scan. The bundled renderer matched the locked browser build.|
|Performance|[Measured results](PERFORMANCE_REPORT.md) cover first migration, compressed browser modules, response sizes, resident memory, JS heap and command latency.|

Screenshots use test data. See [dashboard](docs/verification/vs-home.png), [board](docs/verification/vs-board.png), [calendar](docs/verification/vs-calendar.png), [lineage](docs/verification/vs-lineage.png) and [phone](docs/verification/vs-phone.png).

## Reproduce

Use a clean shell without integration variables, the app root, Python 3.12, Node.js 22, the media requirements from [Deployment](DEPLOYMENT.md) and Chrome and GnuPG. Test fixtures override provider calls and create temporary stores. The launcher test starts its own process. Browser tests need permission for loopback and headless Chrome.

```bash
set -eu
export STUDIO_HOME="$(mktemp -d)"
export STUDIO_DISCOVERY=0
export PYTHONPATH="$PWD/.runtime/imaging"
export SCREENSHOTS="$STUDIO_HOME/screens/"
export CHROME="$(command -v google-chrome)"
mkdir -p "$SCREENSHOTS"
npm ci --prefix tests --ignore-scripts
npm audit --prefix tests --audit-level=high
python3 -B -m unittest discover -s tests -v
node tests/test_sound.mjs
python3 -B tests/launcher.py
node tests/workspace-ui.cjs
node tests/schedule-ui.cjs
node tests/chat-ui.cjs
node tests/file-flows.cjs
node tests/media-ui.cjs
node tests/ui.cjs
python3 -B tests/benchmark.py
python3 -B tests/load_workspace.py
python3 -B tests/scheduling_simulation.py
python3 -B tests/worker_observation.py --seconds 75
```

The workspace test also saves five synthetic screenshots under /tmp. The recorded local run resolved the same locked QA packages from temporary storage via NODE_PATH. Do not use a real provider key for these checks.

Use `python3 -B tests/service_smoke.py` only on a Linux host with a running user manager. It creates a transient unit, deliberately interrupts that unit, verifies the restart and cleans up. See the [memory drill](PERFORMANCE_REPORT.md) for running the isolated browser tests with resource limits.

## Issues found and corrected

Restoring the saved Sarvam key originally left the Podcast voice selector empty after a reload. The sanitized list now survives restart. The four-suite repeat included a resumed mocked speech job and the previously failing podcast workflow.

In the first mobile Chat test, returning from Workspace planner left the history drawer covering the composer. The corrected navigation closes the drawer. A regression test now checks that the message box is visible.

The first restricted image run rejected a lazy Pillow codec import. The launcher now initializes codecs before applying filesystem restrictions and before reading image bytes. Both tested image formats subsequently completed inside the restricted child.

During simultaneous browser and backend runs a five-second test client timed out. A late mocked speech call was then attributed to the next test. Each loopback provider test now uses a separate temporary database and mock, joins its request threads before cleanup and closes the client on errors. Browser diagnostics preserve the original exception even when the page is unresponsive. The suites passed sequentially. The renderer workflow check also exposed stale job display, so active jobs now refresh through completion.

## Limits

Live model answers, Brave billing, real Sarvam transactions, individual voice consent, physical recording hardware, the owner’s real credential and provider account, live OAuth, live n8n delivery, actual local models and remote CI were not tested. A successful listing is not an installation test. The accessibility sample, short worker exercise and dependency review do not prove security, performance or usability for all configurations. See [open gates](IMPLEMENTATION_STATUS.md) and [security](SECURITY.md).
