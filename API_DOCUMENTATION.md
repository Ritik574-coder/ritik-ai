# Local API

Use the printed numeric loopback host and port. The normal POST contract requires the exact Origin, matching Host, X-Voice-Studio header set to 1, one Content-Length and no Transfer-Encoding. JSON bodies are limited to 5 MB. Optional owner authentication applies to application and media requests. The local webhook has a separate bearer-only contract. Health is unauthenticated. Responses are non-cacheable.

|Route|Behavior|
|---|---|
|GET /api/health|Build fingerprint, media protocol, configured mediaPolicy and renderer availability. This liveness check does not launch a decoder.|
|GET /media/{digest.extension}|Allowed local media with single byte ranges.|
|GET /chat|Studio shell with Chat selected.|
|POST /api/chat|Workspace-scoped JSON operations described below. Maximum request size 200,000 bytes.|
|POST /api/work|JSON command with op, space ID default 1 and operation fields below.|
|POST /api/profile|Binary sample with X-Format csv, json, jsonl or parquet. X-Truncated set to 1 for partial text. Parquet accepts opening magic followed by footer and trailer.|
|POST /api/reconcile|Two transient text samples with column names, optional numeric comparison and target. Returns counts only.|
|POST /api/repository|Review a public GitHub owner/repository URL with confirmed=true. Returns bounded public metadata. Limited to ten checks per minute.|
|POST /api/catalog|Operations list, favorite, visit, edit, manage, frequency and sync. List supports page, category, role, term and mode. Sync invokes a fixed GitHub source.|
|POST /api/render|submit takes a request UUID and local renderer config. status and cancel take that ID. list returns 30 recent jobs. Use preset with a UUID and config to save a render template, presets to list or forget with an ID to remove one.|
|POST /api/calendar-auth and GET /oauth/calendar|User-approved Google desktop sign-in and one-time state-checked callback.|
|POST /api/webhook|Optional loopback server-to-server input. Bearer secret, no browser Origin, under 4 KiB, JSON with space, stable event ID and title.|
|POST /api/deliver|Review one waiting execution by space and ID. Explicit boolean approve sends once or discards.|
|POST /api/local-write|Approved, configured local model, bounded prompt and timeout.|
|POST /api/state, save, delete, versions, cleanup|Original documents, revisions and storage management.|
|POST /api/ingest, clip, convert, restore-media, resume, mp3, process, merge, video, source|Original audio, document and video processing, with 100 MB maximum media requests. Source also requires the private launcher capability.|
|POST /api/voices, create, speech, stt, translate, write, forget|Sarvam and local keyring operations. See [provider contract](docs/API.md).|

## Planning commands

Event metadata supports span (Timed or All day), location, lead in whole minutes, repeat (once, daily, weekly or monthly), interval, repeatCount or repeatUntil, skipDates and monthMode (clamp or skip). See the [calendar guide](docs/CALENDAR.md) for limits and supported interchange.

Read takes optional from and to ISO dates. A task occurrence has a `marker` of `start`, `due` or `block`. A start or deadline is a point with equal `at` and `end` timestamps. If both endpoints fall on one local day, one block covers both times. A task can appear twice in a multi-day window, so use the item ID and marker together when rendering it. Event occurrences retain their prior contract. Schedules and reminders still use the task deadline. Save an edited task with the current `id`, `rev` and changed `start`, `due` or `deps` fields. Null clears a date. A dependency array replaces the previous links in the same transaction.

The scheduling service also handles overdue proposals. The suggest operation takes an overdue record id and rev. It returns start, due and minutes without changing the task. Reschedule takes the same id and rev plus both proposed timestamps. Availability is checked in the write transaction. Trends returns observations with a date, zone, sample time and overdue count, plus tracked seconds today, in the last seven calendar days and this month. Search takes term. Space takes name, zone, hours and optional new. Save accepts item and optional template titles. Batch accepts up to 500 items. Existing records require id and rev. Unspecified fields are preserved on partial updates. Dates accept local ISO input or numeric UTC seconds. Versions, duplicate and delete use id. Delete also requires a current revision and prior archive. Timer starts Pomodoro, Countdown or Stopwatch, or accepts stop. The import operation takes ICS text and an optional project ID. It returns the count added. The ics operation accepts an optional project ID and returns text. The move-occurrence operation requires id, rev, at in UTC seconds and target as a workspace date in YYYY-MM-DD format. It returns the new event ID and atomically excludes the original date. Seen marks notifications read. Run takes an enabled workflow ID and a unique token. Assets lists local file metadata. The approve-render and discard operations take a pending execution ID. Execution-status checks queued IDs. Approval is transactional and cannot be replayed. A reviewed calendar import can pass its execution ID to calendar-auth.

```json
{"op":"save","space":1,"item":{"kind":"task","title":"Review data dictionary","priority":"High","due":"2027-01-05T10:30","meta":{"lead":15,"repeat":"weekly"}}}
```

Validation failures return 400, missing authorization 401 or 403, conflicts 409 and throttling 429. On a stale revision reload current data before reapplying edits. Do not replay metered calls after ambiguous responses.

## Context and workflow review

The work operation retrieve takes a term, uses SQLite FTS5 snippets and filters archived records. POST /api/local-rank accepts a configured model, confirmed=true and texts containing the query and up to 12 reviewed excerpts of at most 1,600 characters each. It returns ranked zero-based excerpt indices. POST /api/local-write is a separate reviewed request. Neither local endpoint selects a cloud fallback. The render preset API uses the same renderer configuration as submit. Presets never initiate an encode until a workflow request is approved.

The cover operation on /api/work links an existing MP4 file to a JPEG image or unlinks it with a null image. Both must be local digest names. The source image is captured by the browser only after an explicit click. Large work and catalog JSON responses can use negotiated gzip.

## Versioned dataset checks

Use POST /api/work with a workspace space and a dataset id. The dataset and its owning project must be active in that workspace. See the [quality guide](docs/DATA_ENGINEERING.md) for sample bounds and interpretation.

- `quality` returns the current contract and up to 30 historical run summaries. Include run to read the full report and the contract revision used by that run.
- `quality-save` requires the dataset rev, latest rule revision (0 for the first registration), completeness, freshness_hours, reject_extra and columns in profile order. Each column includes name, expected, required, distinct_values and optional lower_bound and upper_bound as decimal strings. The operation creates a new revision in one transaction.
- `quality-run` requires rev, revision, a fresh request UUID, ext, text, modified in Unix milliseconds and a boolean truncated flag. It returns a run identifier. Repeating the request UUID for the same active revision returns that run while it remains in history. Use a fresh UUID for every different input. Rows stay transient. Result labels can include source field names.

Full-file scans use `POST /api/quality-scan` with an octet-stream body. Supply X-Quality-Header with the UTF-8 byte length of the leading JSON metadata (up to 8192). Include space, id, rev, revision, request UUID, modified in milliseconds and ext (csv or jsonl). Optional reference has bytes, ext, source and target. The last two are ordered arrays of one to three field names. Append raw reference bytes first, then the delivery. Total file bytes are limited to 128 MiB. Use one fresh request UUID per delivery. Use `POST /api/quality-progress` with the same request and optional stop boolean for progress or cancellation. All calls require the normal local owner and origin checks.

Stale revisions are rejected. Validation is limited to allowlisted types and comparisons. No SQL, regular expression or script supplied by the caller is evaluated.

## Chat operations

Use `op` and `space` with the normal local POST contract. `list` accepts zero-based page and optional term for 30 threads. `history` accepts chat UUID and optional exclusive before turn ID for the latest 20 turns. `rename` and `delete` require the current rev, plus title or confirmed=true respectively.

`providers` returns the service catalog, selected provider and saved model revisions. `save-provider` accepts provider, model and key. To change an existing model, send its revision and leave the key blank. Replacing a key also requires replace=true. `delete-provider` needs the matching revision and confirmed=true. Use a saved handle of the form `saved:<revision>` for reviewed calls. Voice credential removal also needs confirmed=true and the current Sarvam revision. No saved key is returned by the inventory.

`connect` takes provider and key and returns an opaque handle. Treat the handle as a secret. `disconnect` invalidates it. `models` lists local Ollama tags. Never log request bodies. `search` accepts confirmed=true, mode, one Web search query or two to three distinct Deep research queries in queries, plus an optional Brave handle in brave. Up to six search operations per minute are allowed. A nonempty result includes a short-lived ticket bound to workspace and mode. `save-search` takes that ticket, mode, question, request UUID, confirmed=true and optional chat and rev.

`preview` accepts mode, question, provider, model, limit (integer from 256 through 10000, initial UI value 8000), history boolean, optional chat and rev, and ticket for search. It returns messages, estimate, included history count and review digest. After the user reviews the payload, `send` adds review, fresh request UUID, confirmed=true and provider handle when required. Sarvam also needs a creative project UUID and can use its existing credentials. Ollama uses loopback. A receipt prevents double submission. Do not automatically repeat an uncertain call.

## Incremental planning reads

Retain the last `cursor` from a successful work read and pass it back for the same active space. When incremental is true, merge items and sessions by ID and remove entries named by removedItems and removedSessions. Replace derived lists, including calendar occurrences, on every read. Otherwise replace the entire snapshot. Missing, expired, restarted and mismatched cursors recover with a full snapshot.
