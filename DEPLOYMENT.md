# Install, operate and recover

## Ubuntu desktop package

Run `sh ops/build-deb.sh` from the source tree with dpkg-deb and desktop-file-utils. On Ubuntu 24.04 use `sudo apt install ./releases/ritik-ai_1.2.0-1_all.deb`. APT resolves desktop, media and keyring dependencies from the configured repositories after user approval. The package includes no installation hooks, keys or personal data. Launch Ritik AI from Applications. The package starts GTK 3 and WebKitGTK 4.1 in a separate window. Credentials for opening the selected reference are passed on a private pipe. HTTPS source links open in the system browser. Use RITIK_WINDOW=browser only to request browser launch explicitly.

The system launcher uses the existing Documents/VoiceStudio/.studio database when present. Otherwise it uses XDG_DATA_HOME/ritik-ai or the corresponding home data folder. An owner-set STUDIO_HOME takes precedence. A local shortcut under ~/.local/share/applications overrides a system entry with the same filename. The existing checkout uses that local shortcut. Keep the checkout available while using it. For [Android packaging and signing](docs/ANDROID.md) use the separate mobile build.

### Reproduce a release

On the same Ubuntu toolchain, run `sh ops/build-deb.sh`, then `sh ops/package.sh`. Pass the printed archive path to `python3 -B tests/packaging.py PATH_TO_ARCHIVE`. The test rebuilds both artifacts twice in fresh directories with different time zones and permission masks. It checks installed file modes, ownership and hashes against the input archive and the local Debian package when present. The default timestamp in `ops/release-env.sh` is the release date in UTC. Set the same `SOURCE_DATE_EPOCH` for all steps to reproduce a custom release. For an encrypted recovery exercise on one Linux host, `python3 -B tests/portable_recovery.py` creates independent temporary GnuPG homes and uses synthetic data.

## Local install

Run as the desktop owner. The reference target is Ubuntu x86-64 with Python 3.12, SQLite JSON and FTS5, IANA time zone data, GTK 3, WebKitGTK 4.1 and sufficient local disk. Chrome is used for browser regression tests. Install distribution packages for Pillow, FFmpeg, libmp3lame, Poppler utilities, libseccomp2 and Noto fonts. The optional desktop keyring needs Secret Service. Planning requires no AI key or GPU.

Use a fresh release directory. Run these from the app root, with the same environment for all processes.

```bash
umask 077
python3 -B studio.py --migrate
python3 -B studio.py
```

Open the URL printed to the terminal. Check the actual port with `curl -fsS http://127.0.0.1:8794/api/health` when 8794 is selected. The launcher runs the same program with --open. Repeated launches with the same data root, build and configuration reuse the existing server. Compare the build field in health responses to distinguish different releases. Only a local process with the same UID can request a browser handoff. Older releases and processes with different configurations can remain on different ports. Close them before enabling protection. An old process cannot acquire the protections of newer code. A busy port selects a different address. Save and close old editing tabs before switching releases. Existing processes keep their startup assets. Run one interactive server per data directory. The default idle lifetime is four hours. Set STUDIO_KEEP_ALIVE=1 if needed.

The optional `sh ops/install-media.sh` installs a checksum-pinned static FFmpeg build and Pillow wheel for this CPU and Python combination into a fresh .runtime directory. It requires curl, pip, xz and Internet access. An updated upstream latest asset may cause a deliberate checksum failure. Review any replacement first. A system FFmpeg takes precedence. Confirm the selected runtime with `python3 -B -c 'import media, PIL; print(media.FF, PIL.__version__)'`. Review codec licensing before redistributing any binary.

Run `sh ops/package.sh` for a source-only release and checksum. The archive includes the browser assets, migrations, catalog, tests, operations files and docs. The server compresses static text at startup. No npm runtime or bundling step is required. Keep credentials, user data and binary dependencies out of the source archive. The private local runtime kit is for the original Linux environment. Check its companion SHA-256 file before extracting it beside a clean source release. Old desktop files contain this installation's absolute paths. Update these paths if relocating.

## Media process check

Use a Linux kernel that permits Landlock ABI 3 or later and seccomp filtering. The reference deployment uses Ubuntu x86-64. Keep the same isolation setting for the desktop and worker. From the release root run the following with the intended Python interpreter.

```bash
export PYTHONPATH="$PWD/.runtime/imaging"
python3 -B -m unittest discover -s tests -p 'test_media_guard.py' -v
python3 -B -m unittest discover -s tests -p 'test_features.py' -v
```

The first suite checks a restricted child against temporary files, environment inheritance and socket creation. It also exercises JPEG, PNG and PDF processing. The second covers the renderer, media formats and other existing features. Tests use synthetic inputs. The health field mediaPolicy names the configured mode. It does not prove that a decoder can start.

For isolation failures, check libseccomp2 availability, kernel support, parent service restrictions, file ownership, fonts and the configured media binaries. The default restricted mode fails closed. If an operator explicitly sets STUDIO_MEDIA_POLICY=compatibility and restarts, decoders have the owner's usual filesystem and network permissions. Use this reduced mode only for known, trusted local inputs. Remove the override and restart to restore the restricted policy. Changing this setting starts a separate desktop instance. Save drafts and stop the previous instance first.

## Configuration

[.env.example](.env.example) shows process variables. There is no dotenv reader. Set STUDIO_HOME to an absolute private local directory to keep data across releases. Default storage is .studio next to the server. Use a local filesystem supporting SQLite and file locks. Set STUDIO_HTTP_WORKERS from 2 to 32. Use STUDIO_LOG=1 for JSON HTTP status logging. See [security](SECURITY.md) before changing authentication.

- Set STUDIO_OLLAMA_MODEL to an already installed, local model tag on the operator's loopback daemon. The adapter calls [Ollama chat](https://docs.ollama.com/api/chat) on port 11434. No download runs here.
- For Google import, enable the Calendar API in your own project and store an authorized [desktop OAuth client](https://developers.google.com/identity/protocols/oauth2/native-app) JSON file outside this checkout with mode 0600. Point STUDIO_GOOGLE_CLIENT_FILE to it. Approve a one-time import in Calendar. The [events query](https://developers.google.com/workspace/calendar/api/v3/reference/events/list) reads the next 30 days from the primary calendar, up to four pages of 250 events. More pages abort the import. Known IDs are skipped. No edits or deletions are synchronized. All-day events become midnight blocks.
- Point STUDIO_N8N_URL_FILE at a private file containing a single authorized public HTTPS [n8n production webhook](https://docs.n8n.io/integrations/builtin/core-nodes/n8n-nodes-base.webhook/) with a /webhook/ path on port 443. No URL credentials or query string. Use a separate STUDIO_INBOUND_TOKEN_FILE with at least 32 random bytes represented as text for a local sender. Both files require mode 0600. Never expose the Studio port for inbound traffic. Outbound messages include their execution ID. Configure receiver-side deduplication.
- Sarvam setup and controls remain in [the provider guide](docs/API.md). Never enable paid calls for a deployment check.

## Optional encrypted configuration

Use a private interactive terminal with GnuPG installed. Create the desired owner-only settings files outside the source and data directories. Export only the file paths you need from the four variables below. Check that the destination is new. Use a unique passphrase of 16–1,024 UTF-8 bytes and keep it in a secure recovery location. There is no passphrase recovery.

```bash
umask 077
mkdir -p "$HOME/.config/ritik-studio"
bundle="$HOME/.config/ritik-studio/settings.gpg"
python3 -B secure_config.py "$bundle"
# Continue only after a successful seal.
unset STUDIO_PASSWORD_FILE STUDIO_GOOGLE_CLIENT_FILE STUDIO_N8N_URL_FILE STUDIO_INBOUND_TOKEN_FILE
STUDIO_CONFIG_ARCHIVE="$bundle" python3 -B studio.py --open
```

This copies the selected settings into an encrypted file. It leaves the originals intact. Confirm unlock and access before retiring any original through your own secure storage policy. The passphrase unlocks the bundle. HTTP login uses the separate owner password if supplied. Once an authenticated interactive session starts, the database remembers that owner login is mandatory. Supply the bundle or a valid owner password file on future launches, including after restoring that database. For rotation, close the protected server and launch with your replacement owner file or a newly sealed bundle. The worker has no HTTP listener and does not unlock the bundle. Keep Sarvam secrets in the separate desktop keyring.

## Scheduler and worker

`python3 -B studio.py --worker` runs independently of tabs. The interactive server also ticks every 15 seconds. Both use serialized transactions and durable tokens. A failed tick retries with backoff up to five minutes. At most 200 due schedules are processed per tick. Missed repeats coalesce into a single inbox notice, then advance to the next future occurrence. Notifications are stored in Studio. They are not OS alarms or push notifications. Refresh Notifications to see new entries. A sleeping or powered-off machine catches up on resume. Browser countdown text is only a display.

For the provided Ubuntu path, migrate first, then optionally install the user service.

```bash
mkdir -p "$HOME/.config/systemd/user"
install -m 0644 ops/studio-worker.service "$HOME/.config/systemd/user/"
systemctl --user daemon-reload
systemctl --user enable --now studio-worker.service
systemctl --user status studio-worker.service
journalctl --user -u studio-worker.service -n 40
```

The service restarts on failure after 15 seconds. Adjust WorkingDirectory and ReadWritePaths for custom storage before enabling. If needed, put STUDIO_HOME and STUDIO_DISCOVERY in the private file ~/.config/ritik-studio/worker.env. Set STUDIO_DISCOVERY=1 only for [automatic public metadata queries](AI_TOOLS_DISCOVERY.md). Restart after editing. No service was enabled during development. Availability after logout depends on the host user manager. To stop automatic processing use `systemctl --user disable --now studio-worker.service` and stop the interactive server.

## Encrypt a recovery copy

After creating and checking a recovery directory with the procedure below, use its path as `$checkpoint`. Run each command only after the preceding one succeeds. GnuPG prompts locally. Supply a fresh destination each time.

```bash
python3 -B vault.py seal "$checkpoint" "$checkpoint.gpg"
python3 -B vault.py unseal "$checkpoint.gpg" "$checkpoint-checked"
python3 -B maintenance.py check "$checkpoint-checked"
python3 -B maintenance.py restore "$checkpoint-checked" --to "$checkpoint-new"
```

Keep the encrypted copy and a separate recoverable copy of the settings bundle. Sealing never removes plaintext. Unsealing needs enough free space for the full backup. Decryption, archive validation, media hashes and SQLite checks must succeed before release into the new directory. Only restore trusted copies. Keep the source and extracted copies on private encrypted storage.

## Backup, restore and upgrade

Save drafts and stop editors and the worker to avoid concurrent media changes. Online SQLite backup is used. Recovery directories include all supported media, a database and a hash manifest. Secret files, the keyring and source are separate. Retain an encrypted copy off-device. Use a new timestamped directory for each backup.

```bash
umask 077
checkpoint="$HOME/StudioRecovery/$(date -u +%Y%m%dT%H%M%SZ)"
python3 -B maintenance.py backup "$checkpoint"
python3 -B maintenance.py check "$checkpoint"
python3 -B ops/recovery-drill.py "$checkpoint"
python3 -B maintenance.py restore "$checkpoint" --to "$checkpoint-restored"
STUDIO_HOME="$checkpoint-restored" python3 -B studio.py --migrate
STUDIO_HOME="$checkpoint-restored" python3 -B studio.py --port 0
```

Verify the new URL, workspaces, timers and media before switching STUDIO_HOME. Existing destinations are refused. Retain the previous source and data together for rollback. Never start an older build against a newer schema. The initial pre-upgrade checkpoint has a separate SHA256SUMS file and .studio directory, so verify it with `sha256sum -c SHA256SUMS` inside that checkpoint. It predates the maintenance manifest format.

### Recovery drill and failure handling

The drill uses private temporary storage for a full copy. Allow space for another copy of the media and database. It opens the restored database twice through the current migrations and compares original application rows, media hashes and database integrity. A new migration marker is allowed only if the key was absent. Search index internals and other SQLite shadow tables are excluded from row comparisons. The printed summary contains counts and migration key names. Only use copies you trust. A hash manifest cannot prove who created a backup.

The Ubuntu package includes the drill at `/usr/lib/ritik-ai/ops/recovery-drill.py`. Backup, plain restore and encrypted extraction stage files in a private sibling directory. They sync the contents and publish the verified directory through one Linux rename that refuses an existing destination. Use a local filesystem that supports no-replace rename. If copying fails, check available space and retry into a fresh directory. A hard power loss can leave hidden `.ritik-recovery-*` staging folders. Treat them as private unfinished copies. If an error occurs while syncing the parent directory after publication, check the destination before retrying.

A missing media reference stops validation. Use a prior verified copy to locate the named content hash. Keep the original store intact while investigating. For a repeatable scheduling and storage test run `python3 -B tests/storage_observation.py --seconds 240` from source. This uses synthetic records and a separate worker. It does not exercise concurrent media edits.

## Monitoring and troubleshooting

- Check health, free disk space, service state, recent failures, the inbox and the directory's last successful update. Health alone cannot validate a provider, a scheduled reminder or a backup. Review failed local render jobs under Files & Assets. An interrupted local job can resume once. Confirm uncertain provider or webhook outcomes before attempting a new request.
- Missing media controls usually mean an old tab or missing codec. Save work, restart, check the new URL and inspect the selected binary. For a stale revision, reopen the saved document and reapply edits. For unavailable OAuth, verify owner permissions, time and the desktop client type.
- The workflow under .github/workflows assumes Studio is the repository root. If deployed inside a larger Git project, configure the CI working directory there. Remote CI execution and public hosting have not been validated. No container or paid infrastructure is required for this deployment.

## Optional knowledge retrieval

Chat → Workspace planner → Find context uses SQLite full-text search by default. It returns up to 12 matching notes, research records, risks or decisions from the current workspace. Select excerpts and inspect the editable prompt. Nothing is generated automatically. For optional local semantic ranking set STUDIO_OLLAMA_EMBED_MODEL to a locally installed embedding model, restart and choose Local semantic search. Review the query and up to 12 recent excerpts before sending them to the [local embedding endpoint](https://docs.ollama.com/api/embed). The server computes cosine similarity and discards the vectors. Only separately selected excerpts enter the writing prompt. No persistent vector index, automatic model download or silent transfer to Sarvam is involved.

For a release drill, run `python3 -B ops/verify-release.py PATH_TO_SOURCE_ARCHIVE` on a host with the required distribution packages and Node.js. On the original Ubuntu machine append `--runtime backups/studio-linux-runtime-20261225.tar.gz` after validating its checksum. This extracts to fresh storage, runs migrations twice, executes the Python regressions and checks the launcher and sound helpers. It does not touch the production store.

Append --browser to the release verification command to run all four Chrome suites from the extracted source. Install the QA lock in the original tests directory first or set NODE_PATH to the directory containing those modules.

## Chat setup

Use the printed Studio URL followed by `/chat` or open Chat from the sidebar. No new dependency or key is required to open the screen. Use the [Chat guide](docs/CHAT.md) for optional connections. The tab can select an installed Ollama model without setting an environment variable. Provider saving is enabled by default with Ubuntu Secret Service. Session-only access is optional. Model and provider metadata remain local to the selected store. Restoring a database elsewhere does not restore the keyring. Never copy them to a command, project file or chat. Existing provider and planner settings continue to work.

Stop editing on older builds once drafts are saved. Open the new process address to get the new routes. The first database open adds [chat tables](chat-schema.sql) and [workspace change tracking](sync-schema.sql) transactionally. Make a private recovery copy first. To roll back, restore the pre-upgrade copy into a fresh directory and start the corresponding older release there. Later chat messages and edits will be absent from that older copy.
