# Changes

## 26 December 2026 — Ubuntu 1.2.0-1

- Added a date grid with draggable and resizable task bars, milestone markers, visible dependency links and overlap warnings. Dates and dependencies can be reviewed together before saving.
- Replaced the timeline summary with a chronological agenda grouped by local date. Calendar now includes start-only tasks and same-day task blocks. Moving either end of a multi-day task in Calendar shifts both dates.
- Added browser tests for mobile layouts, schedule persistence, cycle rejection and daylight saving changes, plus a native WebKit save check. Android retains the 1.1 Chat and Notebook client.

## 26 December 2026 — Ubuntu package 1.1.0-2

- Normalized Ubuntu package permissions and release timestamps. Tested identical builds with two time zones and permission masks.
- Added staged backup, restore and encrypted extraction with no-overwrite publication. Missing linked media and inconsistent backup manifests now fail verification.
- Added a private recovery drill to compare old records and media across two database opens and an isolated worker and storage exercise.

## 26 December 2026 — Ritik AI 1.1.0

- Introduced multi-file import, file drop, Markdown preview, per-file error feedback, a compact planner and a new desktop launcher ID.
- Added a locally bundled Markdown renderer, flow and quiz interactions, code copy, answer export and an adjustable 8,000-token default with a 10,000-token ceiling.
- Added streaming local CSV and JSONL validation with composite reference checks, cancellation, recovery on conflict, history and JSON reports.
- Updated the Android test app and Ubuntu package. Device and provider acceptance remain open.

## 26 December 2026 — Ritik AI

- Renamed the application, replaced the subtitle with a compact app mark and refreshed the workspace, search, Chat and phone layouts. Added a native GTK window and Debian package.
- Added persistent, searchable provider profiles and shared Sarvam voice list restoration. The temporary mode remains optional.
- Built a standalone Android Chat and Notebook test APK and an unsigned app bundle. Production signing, Android device acceptance and store review remain open.

## 26 December 2026 — Chat and workspace refresh

- Added [Chat](docs/CHAT.md), local conversation history, reviewed AI requests, citations, search-only saves, editable data engineering context and links to planning. Existing creative and planning tools remain available.
- Added session connections for Sarvam, Gemini, Groq, DeepSeek and optional Brave search, plus installed local Ollama models. No keys are bundled.
- Added incremental planning refresh, cross-tab change notifications and stale cursor recovery. Updated the verification workflow, release checks and load test.

## 25 December 2026 — personal workspace release candidate

- Preserved Ritik AI Creative Studio, the original launcher, creative projects, shared voice library, media and reviewed Sarvam flows. Added a private pre-change source and data checkpoint.
- Added Command Center, workspace switching, project templates, linked tasks, board and schedule views, focus tracking, reminders, activity, versions, automation, notes, learning, research, files and analytics. Added indexed workspace search and an optional local context-ranking adapter.
- Added bounded local profiling and reconciliation, data catalog, modeling and pipeline plans, dependency views and manual run records. No arbitrary code or cloud job runner is enabled.
- Added a 335-entry public repository catalog with provenance, local suggestions, review, incremental updates, availability checks and dated releases.
- Added disk-backed local video jobs, cancellation, progress, restart recovery, saved presets and review before queued workflow renders. Added selectable frame thumbnails, public repository metadata, key suggestions, scheduled course outlines, reviewed task proposals, scene weights, audio pitch and read-only Calendar import. Added optional approved n8n delivery and authenticated loopback events.
- Added schema versions 1–3, owner authentication option, request limits, local-only adapters, recovery utilities, structured logs, test automation and an optional user service. The earlier legacy media runtime remains available on the original machine.
- Added desktop server reuse, an owner requirement retained across restores, encrypted backup and configuration options, visual Markdown editing, reviewed assistant failover and conflict-checked work scheduling. Analytics now stores daily observations and accounts for sessions across midnight.
- Added project phase planning and bulk assignment, phase time and completion totals, task paging, reusable sample validation, schema revisions, JSON reports and exportable lineage with impact tracing. Rejected ambiguous duplicate JSON field names and non-finite JSON numbers.
- Restricted FFmpeg, JPEG and PNG decoding, and PDF text extraction on Linux. Added per-job file access, socket restrictions, child resource limits and isolated regression fixtures.
- Added all-day and timed event exchange, repeat intervals and limits, exclusions, routine drafts and individual occurrence moves. Fixed project-scoped calendar import and preserved the reminder cursor on edits.
- Fixed stale media assets, new-task parent defaults, returning from local render jobs with stale status, deleted task identity reuse, and MP3 and FLAC encoding compatibility with the selected FFmpeg build.

Review [current scope](IMPLEMENTATION_STATUS.md) and [verification](TEST_REPORT.md) before upgrading. Preserve an independent backup. A rollback requires matching source and data versions.

## 24 December 2026 — creative studio baseline

See the [historical report](docs/REPORT.md) for the original creative workspaces, desktop launcher and existing media workflows.
