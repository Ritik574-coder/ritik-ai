# Database and migrations

The default data root is `.studio`. Set an absolute STUDIO_HOME for another installation. The root contains studio.db, media named by SHA-256 and extension, a worker lock and occasional temporary files. Run `python3 -B studio.py --migrate` with the target environment. First access also migrates. SQLite FTS5 is required.

Version 0 is the original installation. Version 1 adds [schema.sql](schema.sql). Version 2 adds [render-schema.sql](render-schema.sql). Version 3 adds [workflow-schema.sql](workflow-schema.sql), video presets, workflow completion triggers and a high-water mark for deleted item identifiers. The additive [quality extension](quality-schema.sql) sets qualitySchema to 1 in metadata without changing the base version. It creates separate validation tables. The [calendar extension](event-schema.sql) adds event_jobs and sets eventSchema to 1. Both extensions are idempotent. All scripts have transactions and create-if-missing guards. Migration replay was tested on disposable copies. The supported rollback restores an earlier directory and matching source, never a destructive in-place downgrade.

|Tables|Contract|
|---|---|
|chats, chat_turns|[Chat schema](chat-schema.sql). Workspace-scoped UUID thread, title, revision and update time. Ordered turns contain question, answer, mode, model, optional output count, timestamp and JSON evidence. Deleting a thread cascades to its turns.|
|chat_receipts|Request UUID, workspace, thread ID, start and status. Completed and unconfirmed records remain after thread deletion to prevent replay. Provider credentials and prompts are excluded.|
|sync_log|[Refresh schema](sync-schema.sql). Triggers record changed item, dependency owner and session IDs. The log retains 8,192 changes plus up to 127 before pruning. A boot-specific cursor and persistent store identifier protect against stale clients.|
|metadata connection entries|A connection key holds the provider model ID and random revision. preferredChatProvider records the selected service. voiceList caches sanitized voice IDs, names, language and status for restart. Provider API keys remain in Secret Service.|
|docs, snapshots|Original projects, settings, voices and takes. Optimistic revisions and up to 30 previous creative project snapshots.|
|usage|Unique request receipts, costs, status, lengths and times. Unconfirmed calls still consume local budget.|
|spaces|Unique names, IANA zone and working-hour interval. One Linux owner.|
|items|Project, task, milestone, bug, decision, risk, note, study, habit, goal, event, research, source, repository, dataset, pipeline, stage, run and rule records. Indexed by space, kind, parent, project and due time. Title, status, priority, timestamps, estimate, body, revision and bounded JSON metadata.|
|edges, searchItems|Unique dependent and prerequisite pairs. Recursive checks reject cycles. FTS5 covers title, body and labels.|
|activity|Snapshot per saved revision, latest 50 per item. Permanent deletion also removes these versions.|
|schedules, notices|One current schedule per item. Next instant, zone, cadence, day anchor and lead time. Unique notification token and read state.|
|event_jobs|One row per saved repeating event, with time zone, lead, indexed next deadline, recurrence signature and last processed time. A null next time marks exhaustion. Event deletion cascades. Existing simple schedules stay in schedules until saved.|
|sessions|Start, optional target, end and task. A partial unique index enforces one running timer per space.|
|executions|Rule reference, unique trigger token, timestamp, outcome and summary. The UI shows the last 100.|
|render_presets, render_reviews|Saved local video inputs, execution references and approved job identity. Deleting a preset clears its reference. Existing renders retain their copies.|
|assets, renders|Export files and persistent render requests. A digest can represent repeated identical output. Render records retain job identity.|
|tools, metadata|Unique names, URLs and repository IDs, provenance, tags, status, favorites and views. Seed version, update preferences, video-to-JPEG cover links, ownerRequired marker and up to 90 local daily overdue observations per space under trend:{space}. No owner password is stored in the database.|
|quality_contracts, quality_columns|Per-dataset revision, dataset revision at registration, freshness and completeness targets, extra-column policy and ordered field rules. Rules include type, required, uniqueness and numeric bounds. Up to 30 recent revisions plus older revisions referenced by retained runs.|
|quality_runs|Unique request UUID, dataset and rule revision, timestamp and aggregate results. Full scans record the scope, byte count, format and optional key mapping and reconciliation totals in the result JSON. Older results without the full marker are samples. The last 100 per dataset are retained. The UI shows the newest 30. Dataset deletion cascades to rules and reports.|
|sources, discovery|Per-job cursor, next run, retry counter, run timestamps and outcomes.|

The model deliberately shares item columns across planning and specialist records. Column dictionaries, manual pipeline results, learning attributes, creative associations and citations are metadata. They are not a normalized warehouse catalog. Physical deletion of a referenced item is restricted. Existing assets, preferences, usage and voice profiles are installation-wide. Use the full backup procedure for complete recovery.
