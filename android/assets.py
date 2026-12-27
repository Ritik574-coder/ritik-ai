"""Share the same Chat UI, provider hosts and prompt text with the Android client."""

import sys, json, shutil, os, re
from pathlib import Path

base = Path(__file__).resolve().parent
sys.path.insert(0, str(base.parent))
import chat, chat_providers as providers

out = Path(sys.argv[1])
shutil.copytree(base / "assets", out, dirs_exist_ok=True)
site = base.parent / "site"
for name in (
    "icons.js",
    "sound.js",
    "notebook.js",
    "answer.js",
    "markdown-it.js",
    "LICENSE-markdown-it",
    "attachments.js",
    "chat.css",
    "style.css",
    "mark.svg",
    "geist.woff2",
    "LICENSE-geist",
    "LICENSE-lucide",
):
    shutil.copyfile(site / name, out / name)
shutil.copyfile(site / "core.js", out / "common.js")
hosts = {k: v for k, v in providers.HOSTS.items() if k != "Ollama"}
endpoints = {k: "https://" + v[0] + v[1] for k, v in providers.CLOUD.items()}
endpoints.update(
    Claude="https://api.anthropic.com/v1/messages",
    Sarvam="https://api.sarvam.ai/v2/chat/completions",
    Brave="https://api.search.brave.com/res/v1/web/search",
)
assert set(endpoints) == set(hosts)
reports = os.environ.get("RITIK_REPORT_URL", "")
if reports:
    if not re.fullmatch(r"https://[a-z0-9.-]+\.[a-z]{2,}/[a-zA-Z0-9/_-]+", reports):
        raise SystemExit(
            "Use a fixed HTTPS developer report endpoint without credentials or query parameters."
        )
    endpoints["__reports"] = reports
(out / "endpoints.json").write_text(json.dumps(endpoints))
prompts = dict(
    base=chat.BASE, engineering=chat.ENGINEERING, web=chat.WEB, deep=chat.DEEP
)
(out / "catalog.js").write_text(
    "export const reports="
    + json.dumps(reports)
    + ", hosts="
    + json.dumps(hosts)
    + ", prompts="
    + json.dumps(prompts)
    + ";"
)
s = (site / "chat.js").read_text()
for a, b in [
    (
        '${btn("chatReuse",',
        '${t.provider==="Search"?"":btn("reportAnswer","circle-alert","Flag","ghost",t.id)}${btn("chatReuse",',
    ),
    (
        '<div class="chatAnswer">${rich(t.answer, t.sources)}</div>',
        '<div class="chatAnswer">${t.flagged?"Flagged answer hidden on this phone.":rich(t.answer, t.sources)}</div>',
    ),
    ("Workspace planner", "Notebook"),
    (
        "Save in Ubuntu keyring until I delete it",
        "Save on this device until I delete it",
    ),
    (
        "Saved Sarvam keys are shared with Voice Studio.",
        "Sarvam access depends on the model enabled for your account.",
    ),
    ("Voice Studio shares this key. ", ""),
    ("this computer", "this phone"),
    (
        "Your provider may charge for this request. Sarvam limits do not cover this provider.",
        "Your provider may charge for this request. Desktop spending limits do not apply on Android.",
    ),
    (
        "Creating tasks can trigger enabled workflows.",
        "These tasks will be saved in Notebook on this phone.",
    ),
    (
        "Usage receipts and existing backups remain.",
        "Independent notes and saved exports remain.",
    ),
    ('target="_blank"', 'target="_self"'),
]:
    assert a in s, a
    s = s.replace(a, b)
(out / "chat.js").write_text(s)
