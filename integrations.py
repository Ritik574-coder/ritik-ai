"""Explicit transfers. Operator-managed secret files and fixed service destinations."""

import base64
import hashlib
import http.client
import json
import secure_config
import re
import secrets
import threading
import time
from urllib.parse import urlencode, parse_qs, urlsplit
from datetime import datetime, timedelta, timezone

import store
import workspace
from scheduling import instant
from media import MediaError


def private_file(name):
    if not secure_config.configured(name):
        raise MediaError("This integration has not been configured.")
    try:
        return secure_config.read(name).strip()
    except (OSError, KeyError, ValueError):
        raise MediaError("Choose a private owner-only configuration file.") from None


def request(host, path, method="GET", body=None, headers=None):
    conn = http.client.HTTPSConnection(host, timeout=25)
    try:
        conn.request(method, path, body, headers or {})
        response = conn.getresponse()
        if response.status != 200:
            raise ValueError
        data = response.read(3_000_001)
        if len(data) > 3_000_000:
            raise ValueError
        return json.loads(data)
    finally:
        conn.close()


def b64(raw):
    return base64.urlsafe_b64encode(raw).decode().rstrip("=")


class Calendar:
    def __init__(self):
        self.lock = threading.Lock()
        self.pending = {}

    def begin(self, port, space, execution=None):
        client = json.loads(private_file("STUDIO_GOOGLE_CLIENT_FILE"))["installed"]
        redirect = f"http://127.0.0.1:{port}/oauth/calendar"
        state = secrets.token_urlsafe(32)
        verifier = secrets.token_urlsafe(64)
        with self.lock:
            now = time.monotonic()
            self.pending = {k: v for k, v in self.pending.items() if v[0] > now}
            if len(self.pending) >= 6:
                raise MediaError("Finish the current sign-in first.")
            self.pending[state] = (
                now + 300,
                verifier,
                redirect,
                client,
                int(space),
                execution,
            )
        return dict(
            url="https://accounts.google.com/o/oauth2/v2/auth?"
            + urlencode(
                dict(
                    client_id=client["client_id"],
                    response_type="code",
                    redirect_uri=redirect,
                    scope="https://www.googleapis.com/auth/calendar.events.readonly",
                    access_type="online",
                    state=state,
                    code_challenge=b64(hashlib.sha256(verifier.encode()).digest()),
                    code_challenge_method="S256",
                )
            )
        )

    def callback(self, path):
        params = parse_qs(urlsplit(path).query, max_num_fields=16)
        with self.lock:
            pending = self.pending.pop(params["state"][0], None)
        if not pending or pending[0] < time.monotonic():
            raise ValueError
        _, verifier, redirect, client, sid, execution = pending
        token = request(
            "oauth2.googleapis.com",
            "/token",
            "POST",
            urlencode(
                dict(
                    code=params["code"][0],
                    client_id=client["client_id"],
                    client_secret=client["client_secret"],
                    code_verifier=verifier,
                    grant_type="authorization_code",
                    redirect_uri=redirect,
                )
            ),
            {"Content-Type": "application/x-www-form-urlencoded"},
        )["access_token"]
        now = datetime.now(timezone.utc)
        query = dict(
            timeMin=now.isoformat(),
            timeMax=(now + timedelta(days=30)).isoformat(),
            singleEvents="true",
            maxResults=250,
            fields="nextPageToken,items(id,start,end,summary,status)",
        )
        events = []
        for _ in range(4):
            page = request(
                "www.googleapis.com",
                "/calendar/v3/calendars/primary/events?" + urlencode(query),
                headers={"Authorization": "Bearer " + token},
            )
            events.extend(page.get("items", []))
            if not page.get("nextPageToken"):
                break
            query["pageToken"] = page["nextPageToken"]
        else:
            raise ValueError
        count = 0
        with store.database() as db:
            db.execute("BEGIN IMMEDIATE")
            space = db.execute("SELECT * FROM spaces WHERE id=?", (sid,)).fetchone()
            if execution is not None:
                if not db.execute(
                    """UPDATE executions SET status='Success' WHERE id=? AND status='Calendar approval'
                    AND rule IN (SELECT id FROM items WHERE space=? AND status='Enabled' AND archived=0)""",
                    (int(execution), sid),
                ).rowcount:
                    raise ValueError
            for e in events:
                if e.get("status") == "cancelled" or not e.get("end"):
                    continue
                uid = "google:" + e["id"]
                if db.execute(
                    "SELECT 1 FROM items WHERE space=? AND kind='event' AND json_extract(meta,'$.uid')=?",
                    (sid, uid),
                ).fetchone():
                    continue

                def stamp(v):
                    return instant(
                        v.get("dateTime") or v["date"],
                        space["zone"]
                        if "date" in v
                        else v.get("timeZone", space["zone"]),
                    )

                workspace.save(
                    db,
                    space,
                    dict(
                        kind="event",
                        title=(e.get("summary") or "Calendar event")[:180],
                        start=stamp(e["start"]),
                        due=stamp(e["end"]),
                        meta={
                            "uid": uid,
                            "span": "All day" if "date" in e["start"] else "Timed",
                        },
                    ),
                    time.time(),
                    False,
                )
                count += 1
        return count


def incoming(auth, data):
    secret = private_file("STUDIO_INBOUND_TOKEN_FILE")
    if len(secret) < 32 or not secrets.compare_digest(
        auth.encode(), b"Bearer " + secret
    ):
        raise ValueError
    key = workspace.clean(data["event"], 100)
    title = workspace.clean(data["title"], 150)
    with store.database() as db:
        db.execute("BEGIN IMMEDIATE")
        space = db.execute(
            "SELECT * FROM spaces WHERE id=?", (int(data["space"]),)
        ).fetchone()
        if not space:
            raise ValueError
        workspace.fire(db, space, "Webhook received", key, title, time.time())
    return dict(received=True)


def deliver(sid, execution, approve):
    """Only a preconfigured HTTPS n8n endpoint can receive approved local messages."""
    from discovery import public_connection

    url = urlsplit(private_file("STUDIO_N8N_URL_FILE").decode())
    if (
        url.scheme != "https"
        or not url.hostname
        or url.username
        or url.password
        or url.port not in (None, 443)
        or not re.fullmatch("/webhook/[a-zA-Z0-9_/-]{8,200}", url.path)
        or url.query
        or url.fragment
    ):
        raise ValueError
    with store.database() as db:
        db.execute("BEGIN IMMEDIATE")
        x = db.execute(
            "SELECT e.* FROM executions e JOIN items i ON i.id=e.rule WHERE i.space=? AND e.id=? AND e.status='Review' AND i.status='Enabled' AND i.archived=0",
            (sid, execution),
        ).fetchone()
        if not x:
            raise ValueError
        if approve is None:
            return dict(destination=url.hostname, message=x["detail"])
        db.execute(
            "UPDATE executions SET status=? WHERE id=?",
            ("Sending" if approve else "Cancelled", execution),
        )
    if not approve:
        return {}
    status = "Unconfirmed"
    conn = None
    try:
        conn = public_connection(url.hostname)
        conn.request(
            "POST",
            url.path,
            json.dumps(dict(message=x["detail"], id=execution)),
            {"Content-Type": "application/json", "Idempotency-Key": str(execution)},
        )
        status = "Success" if 200 <= conn.getresponse().status < 300 else "Failed"
    except (OSError, http.client.HTTPException, ValueError):
        pass
    finally:
        if conn:
            conn.close()
        with store.database() as db:
            db.execute("UPDATE executions SET status=? WHERE id=?", (status, execution))
            if status != "Success":
                workspace.notice(
                    db,
                    sid,
                    "webhook-failure-" + str(execution),
                    "Check webhook delivery before retrying.",
                    time.time(),
                )
    return dict(status=status)
