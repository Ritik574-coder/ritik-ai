<div align="center">

# Ritik AI

### A local-first workspace for creative work, projects, data engineering, and AI

[![Verification](https://github.com/Ritik574-coder/ritik-ai/actions/workflows/verify.yml/badge.svg)](https://github.com/Ritik574-coder/ritik-ai/actions/workflows/verify.yml)
![Python](https://img.shields.io/badge/Python-3.12-blue?logo=python&logoColor=white)
![Platform](https://img.shields.io/badge/platform-Ubuntu%2024.04-orange?logo=ubuntu&logoColor=white)
![Storage](https://img.shields.io/badge/storage-local%20%7C%20SQLite-4051b5)

[Features](#features) · [Screenshots](#screenshots) · [Quick start](#quick-start) · [Documentation](#documentation) · [Security](#security)

</div>

> **Hosting status:** Ritik AI is currently a single-user, local Ubuntu application. It is not a hosted website, and its Python backend must not be exposed to the public internet. GitHub Pages can display static files, but cannot run this app's backend.

Ritik AI combines project planning, scheduling, data-quality workflows, research, AI-assisted writing, and audio/video tools in one responsive interface. It runs on your own machine, stores work locally in SQLite and local files, and can be used without connecting an AI provider.

## Features

- **Projects and productivity:** projects, tasks, Kanban, table, Gantt, timeline, calendar, focus sessions, reminders, and workspace search.
- **Data engineering:** file profiling, reconciliation, quality checks, model and pipeline catalogs, lineage, and scan reports.
- **Research and knowledge:** chat, source discovery, notes, learning plans, and an AI tools catalog.
- **Creative studio:** text-to-speech, voice tools, audio editing, podcasts, video composition, transcription, and translation.
- **Local-first controls:** SQLite storage, local media processing, explicit provider requests, usage estimates, backups, and version history.

See the [feature inventory](FEATURE_INVENTORY.md) for the complete list and the [implementation status](IMPLEMENTATION_STATUS.md) for known limits.

## Screenshots

| Workspace dashboard | Creative studio |
| --- | --- |
| [![Workspace dashboard](docs/verification/vs-home.png)](docs/verification/vs-home.png) | [![Creative studio dashboard](docs/screenshots/dashboard-dark.png)](docs/screenshots/dashboard-dark.png) |

The interface is responsive and includes a [mobile layout](docs/screenshots/mobile.png). These are screenshots of the local app, not a live hosted demo.

## Quick start

Ritik AI is tested on **Ubuntu 24.04** with Python 3.12. Install the operating-system dependencies listed in the [deployment guide](DEPLOYMENT.md#local-install), then run from the project directory:

```bash
python3 -B studio.py
```

Open the loopback URL printed in the terminal. The default is `http://127.0.0.1:8794`. For the desktop window, use:

```bash
bash "Start Ritik AI.sh"
```

The server binds to loopback and the data directory is private to the local OS account. Keep the app on a trusted device; do not put it behind a public proxy.

## Documentation

| Guide | What it covers |
| --- | --- |
| [Deployment](DEPLOYMENT.md) | Ubuntu setup, desktop package, media requirements, backup and recovery |
| [Security](SECURITY.md) | Supported local security boundary, credentials, media isolation, and limits |
| [Architecture](ARCHITECTURE.md) | Application components and request/data flow |
| [Feature inventory](FEATURE_INVENTORY.md) | Current capabilities and constraints |
| [Implementation status](IMPLEMENTATION_STATUS.md) | Completion matrix and known gaps |
| [Test report](TEST_REPORT.md) | Automated test evidence and verification scope |
| [Chat setup](docs/CHAT.md) | Optional AI providers, public search, and chat features |
| [Calendar and scheduling](docs/CALENDAR.md) | Events, tasks, reminders, and scheduling |
| [Data engineering](docs/DATA_ENGINEERING.md) | Profiling, quality checks, reconciliation, and lineage |
| [API configuration](docs/API.md) | Provider setup, privacy, and cost controls |
| [Android guide](docs/ANDROID.md) | Android build and release notes |

## Privacy and security

The server is designed for **one trusted local user**. It binds to `127.0.0.1`; workspaces share that user's local data and provider access. The app does not provide public-user accounts or tenant isolation. Review [SECURITY.md](SECURITY.md) before using it with sensitive material.

Provider credentials are optional. Add your own keys in the app if you choose to use external AI services; provider charges and retention are governed by those services. Never commit API keys, local databases, media, credentials, or backups.

## Tests

Run the Python and JavaScript unit tests from the project root:

```bash
python3 -B -m unittest discover -s tests -v
node tests/test_sound.mjs
```

Browser, packaging, and native-window checks require additional tools; see [the developer guide](docs/DEVELOPMENT.md).

## License

No project-level license has been added yet. Until one is included, the source is publicly viewable but reuse and redistribution are not granted.
