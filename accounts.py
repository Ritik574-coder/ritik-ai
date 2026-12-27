"""Saved connections. SQLite stores only service names, model IDs and revisions."""

import hashlib
import json
from pathlib import Path
import re
import secrets
import threading

import media
import providers
import store

_LOCK = threading.RLock()
_PREFIX = "connection:"
_DEFAULT = "preferredChatProvider"


def check(condition, message):
    if not condition:
        raise media.MediaError(message)


def credential(action, name, key=""):
    try:
        if name == "Sarvam":
            return providers.credential(action, key)
        check(
            providers.schema is not None,
            "Install Ubuntu Secret Service support to save keys.",
        )
        lib = providers.Secret
        scope = hashlib.sha256(str(store.ROOT.resolve()).encode()).hexdigest()[:24]
        attrs = {"provider": "chat-" + scope + "-" + name}
        if action == "save":
            return lib.password_store_sync(
                providers.schema,
                attrs,
                lib.COLLECTION_DEFAULT,
                "Ritik AI • " + name,
                key,
                None,
            )
        if action == "remove":
            return lib.password_clear_sync(providers.schema, attrs, None)
        return lib.password_lookup_sync(providers.schema, attrs, None)
    except media.MediaError:
        raise
    except Exception:
        raise media.MediaError(
            "Ubuntu keyring unavailable. Unlock your login keyring and retry."
        ) from None


def legacy_sarvam():
    # Look only for the legacy label, without loading credentials or unlocking.
    if (
        providers.schema is None
        or store.ROOT.resolve() != Path(__file__).resolve().parent / ".studio"
    ):
        return False
    try:
        lib = providers.Secret
        service = lib.Service.get_sync(lib.ServiceFlags.NONE, None)
        return bool(
            service.search_sync(
                providers.schema, {"provider": "sarvam"}, lib.SearchFlags.NONE, None
            )
        )
    except Exception:
        return False


def inventory():
    with store.database() as db:
        rows = db.execute(
            "SELECT key,value FROM metadata WHERE key LIKE 'connection:%' OR key=?",
            (_DEFAULT,),
        ).fetchall()
    saved = {}
    selected = None
    for k, v in rows:
        if k == _DEFAULT:
            selected = v
        else:
            data = json.loads(v)
            saved[k[len(_PREFIX) :]] = {
                "model": data["model"],
                "revision": data["revision"],
            }
    if "Sarvam" not in saved and legacy_sarvam():
        saved["Sarvam"] = {"model": "sarvam-105b", "revision": "legacy"}
    return {"saved": saved, "selected": selected if selected in saved else None}


def remember(
    name,
    model,
    key,
    *,
    previous=None,
    replace=False,
    select=True,
    voice=False,
    voices=None,
):
    check(
        isinstance(key, str) and (not key or re.fullmatch(r"[!-~]{4,512}", key)),
        "Check the key. Spaces are not supported.",
    )
    with _LOCK:
        current = inventory()["saved"].get(name)
        if current:
            if voice:
                model = current["model"]
            else:
                check(
                    previous == current["revision"],
                    "This connection changed. Reopen Providers.",
                )
            check(not key or replace, "Confirm replacement of the saved key.")
        elif not voice:
            check(not previous, "This saved connection was deleted. Reopen Providers.")
        if name != "Ollama":
            check(key or current, "Enter an API key to save this connection.")
            if key:
                check(
                    credential("save", name, key),
                    "Keyring did not save the key. Unlock it and try again.",
                )
        else:
            check(not key, "Local Ollama does not require a key.")
        row = {"model": model, "revision": secrets.token_hex(16)}
        with store.database() as db:
            if name == "Sarvam" and key:
                db.execute("DELETE FROM metadata WHERE key='voiceList'")
                if voices is not None:
                    db.execute(
                        "INSERT INTO metadata VALUES('voiceList',?)",
                        (json.dumps(voices),),
                    )
            db.execute(
                "INSERT OR REPLACE INTO metadata VALUES(?,?)",
                (_PREFIX + name, json.dumps(row)),
            )
            if select and name != "Brave":
                db.execute(
                    "INSERT OR REPLACE INTO metadata VALUES(?,?)", (_DEFAULT, name)
                )
        return row


def remove(name, revision):
    with _LOCK:
        current = inventory()["saved"].get(name)
        check(
            current and revision == current["revision"],
            "Connection changed. Refresh before deleting.",
        )
        if name != "Ollama":
            removed = credential("remove", name)
            if not removed:
                check(
                    not credential("read", name),
                    "Could not remove the key. Unlock the keyring and retry.",
                )
        with store.database() as db:
            if name == "Sarvam":
                db.execute("DELETE FROM metadata WHERE key='voiceList'")
            db.execute(
                "DELETE FROM metadata WHERE key=? OR (key=? AND value=?)",
                (_PREFIX + name, _DEFAULT, name),
            )


def read(name, revision):
    with _LOCK:
        current = inventory()["saved"].get(name)
        check(
            current and revision == current["revision"],
            "Saved connection changed. Reopen Chat to refresh.",
        )
        key = credential("read", name)
        check(key, "Unlock your Ubuntu keyring or update the saved key in Providers.")
        return key


def voice_list():
    with store.database() as db:
        row = db.execute("SELECT value FROM metadata WHERE key='voiceList'").fetchone()
    return json.loads(row[0]) if row else []


def update_voice_list(voices, revision):
    with _LOCK:
        current = inventory()["saved"].get("Sarvam")
        if current and current["revision"] == revision:
            with store.database() as db:
                db.execute(
                    "INSERT OR REPLACE INTO metadata VALUES('voiceList',?)",
                    (json.dumps(voices),),
                )
