# Developer guide

> Historical creative-studio baseline. See the [current status](../IMPLEMENTATION_STATUS.md), [architecture](../ARCHITECTURE.md) and [test report](../TEST_REPORT.md) for the expanded workspace.

## Implementation roadmap and decisions

1. Audit the original Python server, browser modules, MIME encoder, tests and Ubuntu launchers. Capture the original code and installed desktop entry. Retain the tested speech contract, splitting logic and loopback security checks.
2. Build the workspace shell, SQLite revision store, real dashboard, audio player and core audio editing. Verify ordinary local work and interrupted mocked synthesis.
3. Add reviewed text and transcription requests, resume processing, caption formats, usage estimates and budget enforcement. Test error handling without a provider account.
4. Assemble podcasts and local video. Decode the rendered files and inspect browser flows.
5. Isolate experimental rendering, check model suitability, reduce memory use and document remaining limitations.

Python’s HTTP server remains appropriate for one local user. Static ECMAScript modules, CSS variables, native dialogs and Web Audio avoid a frontend build or a second persistent service. SQLite is included with Python. The optional libraries are imported only for their feature. This is a trusted-device application. Never expose it through a public proxy.

## Code map

| Module | Responsibility |
| --- | --- |
| `studio.py` | Localhost binding, strict Host and Origin checks on POST, static files, bounded request routing, WAV validation, original libmp3lame converter, Sarvam HTTPS transport and voice API |
| `store.py` | SQLite transactions and revision checks, portable metadata, content-addressed assets and cleanup |
| `providers.py` | Sarvam writing, transcription and translation adapters, Secret Service, request IDs and estimated spend reservations |
| `media.py` | FFmpeg subprocess serialization, document extraction, image validation, PCM merging and mixing |
| `composition.py` | Fixed renderer registry, slideshow assembly, timing and sanitized ASS subtitle overlays |
| `site/core.js` and `site/app.js` | Workspace state, autosave, UI helpers, actions, keyboard shortcuts, dashboard and project browser |
| `site/provider.js` and `site/projects.js` | Preference dialogs, transfer review, recording, portable backups, take comparisons and cost history |
| `site/voice.js`, `sound.js`, `wave.js`, `encoder.js` and `player.js` | Reference handling, provider queue, PCM utilities, measured waveforms, worker-based WAV encoding, persistent player |
| `site/editor.js`, `writing.js` and `video.js` | Non-destructive clip sequences, AI productivity, podcast mixing and video timeline |

The site bundles a subset of Lucide 1.65.0 icons and the Geist Latin font. Licensing is included in [LICENSE-lucide](../site/LICENSE-lucide) and [LICENSE-geist](../site/LICENSE-geist). System Noto fonts supply Indic glyphs. The optional FFmpeg distribution in `.runtime` is machine-local and ignored by Git. For redistribution check the terms for the exact build and enabled codecs.

## Local media compatibility

The server reads static assets once at startup to prevent newly installed scripts from calling an older backend. The loopback GET endpoint `/api/health` exposes the media protocol version, FFmpeg presence and renderer names. Unknown operations fail before credential handling. Media GET supports single byte ranges for browser seeking. The editor sends bounded source frame ranges to `/api/process`. The server assembles them in a temporary WAV, then renders the requested effects. Saving a mix for video returns a content-addressed 24 kHz WAV. Imported MP4s are validated with FFmpeg and can be included in portable project backups within the existing size cap.

## Data and execution

The data root defaults to `.studio` next to the server. Override `STUDIO_HOME` with an absolute path for test or secondary workspaces. The server creates the directory with mode 0700. The `docs` table contains current project documents plus separate preferences, library and take documents. A save must present the current revision. The `snapshots` table retains 30 prior versions per project. The `usage` table holds per-request estimates, status, time, project ID, characters and speech seconds. Global take history uses a single metadata document. The current POST ceiling for JSON is 5 MB, so very large libraries will need pagination and a normalized take store.

Media is addressed by its SHA-256 digest and allowed suffix. Files are written under a temporary name and renamed. Original uploads outside the studio are never edited. Imported editor audio becomes a mono 24 kHz working copy. The edit list stores file IDs, frame offsets and lengths. Silence has no source file. A worker converts browser samples to WAV. FFmpeg performs effects and final encoding with a semaphore, limited thread counts and timeouts. Large audio and video imports are copied to temporary storage in blocks. Browser preview, portable JSON, image import and some exports still allocate full buffers. Do not run many large projects at once.

Speech runs sequentially in the browser tab. Before a call, the app persists its queue and pending flag. After each response it saves the completed file ID. A reload never resumes spending on its own. A lost response remains uncertain, even if content was saved. Each metered call reserves an estimate in a SQLite transaction before network access. Reusing a request ID is rejected. The UI also warns about matching speech text. Legacy PCM requests without a studio request ID are retained for the original local API and do not populate the metered ledger. Use the reviewed studio UI for all real requests.

## Test commands

Run from the project root. Use Python 3.12, Pillow, FFmpeg and libmp3lame. The browser tests need Node, Playwright and local Chrome. The app has no runtime dependency on Playwright or another project.

```bash
python3 -B -m unittest discover -s tests -v
node tests/test_sound.mjs
python3 -B tests/launcher.py
npm install --prefix /tmp/ritik-studio-qa --ignore-scripts --no-audit --no-fund playwright@1.65.1
NODE_PATH=/tmp/ritik-studio-qa/node_modules CHROME=/opt/google/chrome/chrome node tests/ui.cjs
NODE_PATH=/tmp/ritik-studio-qa/node_modules CHROME=/opt/google/chrome/chrome node tests/media-ui.cjs
```

The UI suite writes screenshots into `docs/screenshots`. Its temporary loopback server replaces the Sarvam transport with a local fixture. The microphone fixture is a silent WAV. The launch test checks browser handoff with a temporary executable. No microphone permission or live provider key is required.

## Adding an integration

For text services, add a fixed-host transport and capability adapter, model allowlist, input bounds, error mapping, cost estimator, budget check and explicit review. Replace the Sarvam-specific UI labels only after adding provider-specific tests. Do not accept arbitrary endpoint URLs or executable paths from project JSON.

For video, `composition.Renderer` defines the callable interface. A renderer receives validated timeline fields and returns MP4 bytes. The active registry keys are `slideshow` and `clip`. Additional adapters should declare input media, hardware and licenses, availability checks, upload behavior, pricing and cancellation semantics. Keep them disabled until tested. A separate process or isolated environment should load heavy models only on explicit use. Never fall back to a still frame while reporting a successful face animation.

### Optional face animation assessment

The Ubuntu host reported about 6.7 GiB of RAM, an AMD display device and no NVIDIA device nodes. No model downloads, GPU setup or paid activation were performed.

- [MuseTalk](https://github.com/TMElyralab/MuseTalk) modifies a face to follow audio. The project describes CUDA environments and a 4 GB RTX 3050 Ti laptop test at half precision. That example took about five minutes for eight seconds of video. Its [license and FAQ](https://github.com/TMElyralab/MuseTalk#disclaimerlicense) distinguish code, weights and third-party checkpoints, with an HDTF commercialization caveat. Resolve rights for the exact weights and dependencies before use.
- [LivePortrait](https://github.com/KlingAIResearch/LivePortrait) transfers motion from driving footage or a motion template. Audio alone does not provide the driving motion. The project documents PyTorch and hardware-specific setup. Its [license](https://github.com/KlingAIResearch/LivePortrait/blob/main/LICENSE) calls out restrictions on the InsightFace detection models for commercial use. No suitable CPU benchmark or licensed replacement was validated here.

To stage a future adapter, choose an authorized model and supported GPU host, isolate its dependencies from this app, verify the model licenses and run a short consented local test. Check actual motion, sync, resource usage and output dimensions before registering it. A remote provider additionally needs a documented API, separate credentials, cost preview and an explicit portrait-and-audio transfer confirmation. No third-party face model is currently selectable.

