# Implementation and verification report

> Historical creative-studio baseline. See the [current status](../IMPLEMENTATION_STATUS.md), [architecture](../ARCHITECTURE.md) and [test report](../TEST_REPORT.md) for the expanded workspace.

24 December 2026 · Ubuntu local installation

## Summary

The application now exposes 15 workspaces in one responsive interface. It retains the existing Python server, Sarvam voice integration, local recording shortcut, speech templates, Unicode-aware splitting and MP3 fallback. The original installed desktop entry pointed at an older copy. Both the project entry and the installed Ubuntu entry now point at this installation. A verified [pre-change archive](../backups/voice-studio-original.tar.gz) and [old menu entry](../backups/installed-original.desktop) are available.

### Implementation status

| Area | Working locally or with mocked provider responses | Limits and remaining work |
| --- | --- | --- |
| Shell, dashboard and library | Real project, voice, take and usage data. Collapsible navigation, command palette, light and dark themes, favorites, active task dialog, player, seeking, volume, WAV, MP3 and FLAC. | The dashboard ribbon is decorative. The player uses measured peaks, with waveform decoding skipped over 65 MB. Layout choices cover sidebar, theme and quick actions. No draggable docking system. |
| Speech | Selected text, individual paragraphs, sequential batch generation, versions, comparison, section downloads, local pause insertion, editable dictionary, templates, undo, redo and autosave. Queue checkpoints survive refresh with saved references. | Up to 60,000 input characters after substitutions, 300 parts and 30 minutes per merged output. An overlong merge requires individual downloads. Use a persistent voice for recovery. No unsupported emotion or pitch controls. The provider was mocked. |
| Cloning | File drop, private launcher shortcut, browser microphone, zoom, adjustable boundaries, selection preview and download, local tags, multiple references, favorites, cloud voice listing and creation. | 5–15 seconds selected from a 5-second to 10-minute reference, under 50 MB. RMS, a quiet-window estimate, clipping, silence and automatic clip suggestion are level measurements. They do not verify identity or intelligibility. Cloud-only voices without a local reference or prior take have no preview. Local removal does not delete cloud assets. |
| Editing | Frame-based cut, copy, paste, trim, split, append, insert silence, undo and redo. Local FFmpeg silencing filters, EQ, gain, fades, denoising, normalization, compression, speed and selection export. | One editable mono track plus one looping music bed with independent gain. No arbitrary track offsets, automation lanes or stereo preservation. The 24 kHz working copy limits original fidelity even when exporting at 48 kHz. Preview before export, especially with large gain and silence removal. |
| Projects | SQLite autosave, folder labels, rename, duplicate, search, star, revision restore, portable backup/import and cleanup of unreferenced files after one day. | Local device storage, single-editor workflow, no synchronization. The portable file contains the current project and its take media. Global reference voices and older revisions require a full storage backup. |
| Script and interview | Writing modes, style and timing controls, Optimize for Voice, text-to-speech transfer, resume text extraction, keyword comparison, prompted answers, local questions, recording, transcript filler counts and a text report. | AI output needs human review. No certification of claims, semantic skill scoring or OCR. PDF extraction uses up to 20 pages, document import up to 5 MB and 40,000 extracted characters. Filler detection uses an English phrase list. |
| Transcription and translation | Audio or video input, local audio extraction, automatic or selected language, editable segment times, search, TXT/SRT/VTT, narration and translation handoff. | Fixed 28-second request boundaries can split words. Section times are used when provider timestamps are absent. Stop after a section, with completed text retained. No batch diarization or automatic resumption. Translation is limited to 2,000 characters and does not carry timecodes across. |
| Podcast | Three speaker assignments, line-based dialogue, episode templates, pauses, intro and outro, user-supplied music, clip-level balancing, preview and combined export. | Simple sequential timeline. Level matching is approximate. No AI-generated music. |
| Video | Single MP4 import, trimming and soundtrack replacement, one to 12 JPEG or PNG scenes, uploaded or generated narration, ordering, four backgrounds, fades, animated titles, intro and outro text, watermark, subtitle editing, rendered timeline preview and H.264/AAC MP4. | Equal scene lengths and titles over the first and last scenes. Up to 10 minutes, 24 fps and 100 MB output. Preview requires rendering. No lip synchronization, facial animation, AI avatars or generative video. See [hardware and licensing assessment](DEVELOPMENT.md#optional-face-animation-assessment). |
| Providers and spending | Sarvam settings, timeout, enable switch, session key, opt-in Ubuntu keyring integration, writing model choice, voice-list test, explicit submission review, estimated budget gate, request ledger and project breakdown. | Sarvam is the only wired provider. Voice registration is unpriced. No confirmed provider balance, billing synchronization or live entitlement checks. Limits apply to estimated usage in the current studio UI. See [API notes](API.md). |

## Media repair

A browser was receiving newer JavaScript from a Python process launched before the new modules existed. On port 8794 the encoder worker returned HTTP 404 and a local render was incorrectly routed to credential validation. A verified idle server restart restored the local routes. The repaired process serves a consistent asset snapshot. Local exports were checked on that same port with silent test material. A separate no-key browser test exercised a processed audio preview, direct transfer to narration, image slideshow export, MP4 reimport, seeking, trimming, audio replacement and project reload. The saved working timeline was also rendered locally into memory as a read-only check. Its source and project metadata were left in place.

## What was tested

The original application passed 11 Python tests and its JavaScript sound checks before edits. The final [recorded test output](test-results.txt) covers the expanded suite. No live speech, transcription, translation, chat or cloud voice creation was requested. No personal recordings were used as fixtures.

- **20 Python tests passed.** These include loopback routing and access checks, MIME form fields, Unicode, WAV validation, MP3, fixed-host transport failures and lack of automatic retry, SQLite restart and conflict handling, duplicate request IDs, budget reservation, malformed media, resume text and DOCX import, and mocked provider contracts.
- **Media exports passed.** FFmpeg created WAV, MP3 and FLAC from silent test material. Two-scene MP4s with text and captions were decoded at 1280×720, 720×1280, 900×900 and 720×900. Checks inspected dimensions, H.264 and AAC and re-extracted audio. These checks establish file structure and decoding. They do not assess perceived voice or mix quality.
- **Node sound checks passed.** Unicode splitting, selection bounds, WAV headers and joins were checked.
- **Chrome integration suite passed.** Ctrl+K navigation, draft reload, consent denial, local reference creation, a three-part mocked synthesis paused and reloaded before resume, section counts, selection playback, split, copy, paste, undo, MP3 download, browser MediaRecorder with silent virtual input, mocked writing, keyword comparison, interview drafting, transcript editing workflow, SRT, translation, dialogue generation, mix, rendered MP4 metadata and download, backup import and key exclusion, and an over-budget block. All 15 workspaces fit the measured main content width at 1366×768 and 390×844. Desktop screenshots use 1440×900. These are targeted flows, not exhaustive coverage of every action or assistive technology.
- **Launcher checks passed.** Desktop entry validation and equality with the installed file were checked. The shell launcher served the document and invoked a temporary browser shim with a private loopback URL. A real graphical menu launch, physical microphone, external source drive, keyring unlock and provider account were not exercised.

## Screenshots

All captures use an isolated test workspace. The mobile capture contains test projects and silent takes.

| Workspace | Dark | Light |
| --- | --- | --- |
| Dashboard | [Dark](screenshots/dashboard-dark.png) | [Light](screenshots/dashboard-light.png) |
| Speech | [Dark](screenshots/speech-dark.png) | [Light](screenshots/speech-light.png) |
| Cloning | [Dark](screenshots/cloning-dark.png) | [Light](screenshots/cloning-light.png) |
| Editor | [Dark](screenshots/editor-dark.png) | [Light](screenshots/editor-light.png) |
| Video | [Dark](screenshots/video-dark.png) | [Light](screenshots/video-light.png) |

[Phone layout](screenshots/mobile.png)

## Next milestones

1. With separate approval, verify a minimal consented live take, provider-specific access, billed usage, transcription accuracy and speaker quality. Check keyring behavior on an unlocked desktop session.
2. Improve long-session storage with paged history and streamed backup archives. Add per-scene timing, richer track placement and stereo workflows. Measure memory on lengthy real-world projects.
3. Add timestamp-preserving translation and speech-aware transcription boundaries. Expand interview keyword controls and keyboard accessibility testing.
4. Evaluate a licensed animation checkpoint on suitable hardware before enabling a renderer. Keep cost, rights and media transfer reviews explicit.

