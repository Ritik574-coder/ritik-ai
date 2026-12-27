# Baseline audit • 25 December 2026

Scope covers the Python modules, site, tests, documents, desktop entry, shell launcher, runtime layout and read-only storage inventory. Git resolves to a parent home repository. No Git operations are needed for rollback. The private checkpoint in `backups/pre-workspace-20261225` contains a source archive, SQLite online backup, working media and verified SHA256SUMS. The original database passed quick_check with four documents, 30 snapshots and 142 usage records. No user content was used as a fixture.

|Existing surface|Classification|Evidence and limits|
|---|---|---|
|Dashboard, project browser, shortcuts|Functional locally|Static module registry, real usage and documents. Dashboard is creative-only.|
|Project autosave, restore, backup|Functional locally|Optimistic revisions, 30 snapshots, tested reopen. Single tab, 75 MB portable media cap.|
|Text to Speech, Voice Cloning, Voice Library, Generation History|Partially functional|Local preview, recording, WAV selection, dictionary, queues, versions, consent and mocked contracts. Live Sarvam and microphone unverified.|
|Audio Editor and player|Functional locally|Chrome trim, mix, transfer, Python export and Node sound checks. Mono 24 kHz working files.|
|AI Script Assistant, Interview Studio|Partially functional|Local extraction and practice, metered text needs account. No OCR.|
|Speech to Text, Translation|Partially functional|Editable subtitles and exports, provider adapters tested offline.|
|Podcast Studio|Partially functional|Local tracks and mix, remote dialogue uses reviewed speech.|
|Video Studio|Functional locally|Slideshow, captions, four ratios, MP4 trim and audio replacement tested. Last render is volatile.|
|Usage & Cost, Settings|Partially functional|SQLite estimates and budget, tab key or optional OS keyring. Billing and desktop keyring unverified.|
|Launcher and deployment|Functional locally|Shim test passed. Loopback HTTP, no multi-user authentication or production server.|
|Planning, data engineering, directory, learning and automation|Incomplete|Absent in baseline.|

No broken route was observed in the targeted baseline. Untested controls remain unverified. The only simulated provider is in tests. No embedded production key was evident in the source review. Private stores, runtime and backups are ignored. See docs/DEVELOPMENT.md and docs/API.md for the original file and provider maps.

## Prioritized technical debt

1. Preserve the database and media, keep local-only access, enforce provider limits at the server including legacy callers, protect workspace references during cleanup. Never resume paid requests automatically.
2. Separate new routes from the creative draft selection, add migrations and transactional scheduling. Existing startup imports every specialist and loads complete creative documents, ledger and file stats.
3. Persist render history, reduce large binary allocations and bound input parsing. The existing FFmpeg semaphore serializes rendering but HTTP threads and exported blobs consume memory.
4. Add real directory provenance, worker recovery, accessible small-screen views, reproducible testing and measured performance. Shared hosting requires a separate authentication and isolation review.

## 26 December extension

The sidebar entry **Chat** opens workspace conversations. The earlier planning and retrieval panel remains under Workspace planner. [Capabilities and limits](docs/CHAT.md) distinguish unauthenticated public metadata lookup, local sample diagnostics and model-backed responses.
