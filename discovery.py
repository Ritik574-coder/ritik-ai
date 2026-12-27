"""GitHub-only discovery. No URL supplied by a user or feed is ever fetched."""

import http.client, ipaddress, json, re, socket, time, uuid
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlencode, urlsplit, unquote
import store
from workspace import check, clean, rows, fire

HOST = "api.github.com"
LICENSES = {
    "Apache-2.0",
    "MIT",
    "BSD-2-Clause",
    "BSD-3-Clause",
    "GPL-2.0",
    "GPL-3.0",
    "AGPL-3.0",
    "MPL-2.0",
    "LGPL-2.1",
    "LGPL-3.0",
}
TOPICS = {
    "text-to-speech": "Voice Generation",
    "machine-learning": "Machine Learning",
    "rag": "RAG & Vector Databases",
    "ai-agents": "AI Agents",
    "llm": "Large Language Models",
    "image-generation": "Image Generation",
    "video-generation": "Video Generation",
    "speech-recognition": "Audio Processing",
}
TRUSTED = {
    "huggingface",
    "microsoft",
    "google",
    "google-research",
    "openai",
    "pytorch",
    "langchain-ai",
    "tensorflow",
    "scikit-learn",
}
PATH = re.compile(r"/[a-zA-Z0-9_-]{1,50}/[a-zA-Z0-9_.-]{1,100}")


def utc(t):
    return datetime.fromtimestamp(t, timezone.utc)


def canonical(url):
    u = urlsplit(url.strip())
    check(
        u.scheme == "https"
        and u.netloc.lower() == "github.com"
        and PATH.fullmatch(u.path.rstrip("/"))
        and u.path.split("/")[-1] not in (".", ".."),
        "Use an official https://github.com/owner/project repository.",
    )
    path = u.path.rstrip("/").removesuffix(".git")
    check(path.split("/")[-1] not in ("", ".", ".."))
    return "https://github.com" + path


def insert(db, x, state, checked):
    return db.execute(
        "INSERT OR IGNORE INTO tools(id,name,url,category,description,details,state,checked) VALUES(?,?,?,?,?,?,?,?)",
        (
            x["id"],
            x["name"],
            canonical(x["url"]),
            x["category"],
            x["description"],
            json.dumps(x),
            state,
            checked,
        ),
    ).rowcount


def seed(db):
    if db.execute("SELECT 1 FROM metadata WHERE key='seed2'").fetchone():
        return
    for x in json.loads(Path(__file__).with_name("catalog.json").read_text()):
        if not insert(
            db,
            x,
            "published",
            datetime.fromisoformat(x["verified"])
            .replace(tzinfo=timezone.utc)
            .timestamp(),
        ):
            db.execute(
                "UPDATE tools SET details=? WHERE id=? AND url=?",
                (json.dumps(x), x["id"], x["url"]),
            )
    db.execute("INSERT OR IGNORE INTO metadata VALUES('seed2','ok')")


def public_connection(host):
    addresses = socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM)
    if not addresses or any(
        not ipaddress.ip_address(a[4][0]).is_global for a in addresses
    ):
        raise ValueError
    ip = addresses[0][4][0]
    conn = http.client.HTTPSConnection(host, timeout=25)
    conn._create_connection = lambda address, timeout, source_address: (
        socket.create_connection((ip, 443), timeout, source_address)
    )
    return conn


def public_json(path, missing=False):
    conn = public_connection(HOST)
    try:
        conn.request(
            "GET",
            path,
            headers={
                "Accept": "application/vnd.github+json",
                "User-Agent": "Ritik-Studio-Catalog",
            },
        )
        r = conn.getresponse()
        if missing and r.status == 404:
            return None
        if r.status != 200 or not r.getheader("Content-Type", "").startswith(
            "application/json"
        ):
            raise OSError("GitHub unavailable")
        buf = r.read(2000001)
        if len(buf) > 2000000:
            raise ValueError
        return json.loads(buf)
    finally:
        conn.close()


def search(query):
    data = public_json("/search/repositories?" + urlencode(query))
    if data.get("incomplete_results") or not isinstance(data["items"], list):
        raise ValueError
    return data


def latest_release(url, now):
    root = canonical(url)
    release = public_json(
        "/repos" + urlsplit(root).path + "/releases/latest", missing=True
    )
    if release is None:
        return {}
    link = release["html_url"]
    prefix = root + "/releases/tag/"
    tag = clean(release["tag_name"], 160)
    published = datetime.fromisoformat(release["published_at"])
    if (
        release["prerelease"]
        or release["draft"]
        or not published.tzinfo
        or published.timestamp() > now
        or not link.startswith(prefix)
        or unquote(link[len(prefix) :]) != tag
        or urlsplit(link).query
        or urlsplit(link).fragment
        or any(part in (".", "..") for part in tag.split("/"))
    ):
        raise ValueError
    return dict(
        latest=published.astimezone(timezone.utc).date().isoformat(),
        tag=tag,
        releaseSource=link,
    )


def candidate(r, now):
    name = clean(r["name"], 100)
    full = r["full_name"]
    url = canonical(r["html_url"])
    check(
        full == r["owner"]["login"] + "/" + name
        and url == "https://github.com/" + full
        and type(r["id"]) == int
    )
    if (
        r["private"]
        or r["fork"]
        or r["archived"]
        or r["disabled"]
        or not r.get("description")
    ):
        return None
    tags = [x for x in r["topics"][:20] if re.fullmatch("[a-z0-9-]{1,60}", x)]
    cat = next((v for k, v in TOPICS.items() if k in tags), None)
    if not cat or re.search(
        r"awesome|tutorial|roadmap|beginner|course|list of",
        name + " " + r["description"],
        re.I,
    ):
        return None
    license = (r.get("license") or {}).get("spdx_id")
    date = utc(now).date().isoformat()
    description = re.sub(r"\s+", " ", r["description"])[:240]
    safe = (
        license in LICENSES
        and r["owner"]["login"].lower() in TRUSTED
        and r["stargazers_count"] >= 100
        and not re.search(
            r"[<>]|https?:|ignore previous|execute|install|password", description, re.I
        )
    )
    return dict(
        id=str(r["id"]),
        name=name,
        url=url,
        category=cat,
        description=description,
        secondary="Open-source AI" if license in LICENSES else "AI",
        role="Developer",
        tags=tags,
        uses=[description],
        pricing="Unknown",
        api="Unknown",
        open=True if license in LICENSES else None,
        license=license,
        platform="Source · " + (r.get("language") or "GitHub"),
        released=None,
        discovered=date,
        verified=date,
        source="https://api.github.com/repos/" + full,
        availability="Public repository",
        icon="binary",
    ), ("published" if safe else "review")


def update(job="discover", force=False):
    check(job in ("discover", "verify", "releases"))
    now = time.time()
    with store.database() as db:
        db.execute("BEGIN IMMEDIATE")
        seed(db)
        db.execute("INSERT OR IGNORE INTO sources VALUES(?,NULL,0,0)", (job,))
        src = db.execute("SELECT * FROM sources WHERE job=?", (job,)).fetchone()
        db.execute(
            "UPDATE discovery SET status='Interrupted',ended=? WHERE status='Running' AND started<?",
            (now, now - 300),
        )
        if (not force and src["next"] > now) or db.execute(
            "SELECT 1 FROM discovery WHERE status='Running' OR started>?", (now - 10,)
        ).fetchone():
            return
        run = db.execute(
            "INSERT INTO discovery(started,job,status) VALUES(?,?,'Running')",
            (now, job),
        ).lastrowid
        batch = rows(
            db,
            "SELECT id,url FROM tools WHERE coalesce(checked,0)<? AND state IN ('published','review') ORDER BY checked LIMIT 5",
            (now - 7 * 86400,),
        )
        if job == "releases":
            batch = rows(
                db,
                """SELECT id,url FROM tools WHERE state='published' AND checked IS NOT NULL AND failures=0
                AND coalesce(json_extract(details,'$.releaseChecked'),0)<? ORDER BY coalesce(json_extract(details,'$.releaseChecked'),0),id LIMIT 2""",
                (now - 7 * 86400,),
            )
        freq = db.execute("SELECT value FROM metadata WHERE key='frequency'").fetchone()
    try:
        mark = src["watermark"]
        if job == "discover":
            start = datetime.fromisoformat(mark).timestamp() if mark else now - 86400
            end = min(now, start + 86400)
            for attempt in range(4):
                window = (
                    utc(start).strftime("%Y-%m-%dT%H:%M:%SZ")
                    + ".."
                    + utc(end).strftime("%Y-%m-%dT%H:%M:%SZ")
                )
                result = search(
                    dict(
                        q="topic:ai-agents archived:false stars:>=10 created:" + window,
                        sort="updated",
                        order="desc",
                        per_page=100,
                    )
                )
                if result["total_count"] <= 100:
                    break
                end = (start + end) / 2
                time.sleep(7)
            else:
                raise ValueError("Narrow discovery interval")
            incoming = [x for r in result["items"] if (x := candidate(r, now))]
            mark = utc(end).strftime("%Y-%m-%dT%H:%M:%SZ")
            delay = 900 if end < now - 1 else 3600 * int(freq[0] if freq else 24)
        elif job == "releases":
            versions = {}
            for item in batch:
                if versions:
                    time.sleep(1)
                versions[item["id"]] = latest_release(item["url"], now)
            delay = 1800 if batch else 3600
        else:
            incoming = []
            available = {}
            if batch:
                q = " ".join(
                    "repo:" + canonical(x["url"]).split("github.com/")[1] for x in batch
                )
                result = search(dict(q=q, per_page=10))
                available = {
                    canonical(r["html_url"]).casefold(): str(r["id"])
                    for r in result["items"]
                    if not r["archived"] and not r["disabled"] and not r["private"]
                }
            delay = 1800 if batch else 3600
        with store.database() as db:
            db.execute("BEGIN IMMEDIATE")
            count = 0
            if job == "discover":
                known = {
                    re.sub("[^a-z0-9]", "", r[0].lower())
                    for r in db.execute("SELECT name FROM tools")
                }
                for x, state in incoming:
                    name = re.sub("[^a-z0-9]", "", x["name"].lower())
                    if not name or name in known:
                        continue
                    if insert(db, x, state, now):
                        count += 1
                        known.add(name)
                        if state == "published":
                            for space in db.execute("SELECT * FROM spaces").fetchall():
                                fire(
                                    db,
                                    space,
                                    "Tool discovered",
                                    x["id"],
                                    x["name"],
                                    now,
                                )
                summary = f"{count} new records from {len(result['items'])} public repositories"
            elif job == "releases":
                for identity, version in versions.items():
                    db.execute(
                        "UPDATE tools SET details=json_patch(details,?) WHERE id=?",
                        (json.dumps({**version, "releaseChecked": now}), identity),
                    )
                summary = f"{sum(bool(v) for v in versions.values())} version dates from {len(batch)} repositories"
            else:
                for x in batch:
                    identity = available.get(x["url"].casefold())
                    ok = bool(
                        identity and (not x["id"].isdigit() or x["id"] == identity)
                    )
                    if ok:
                        db.execute(
                            "UPDATE tools SET details=json_patch(details,?) WHERE id=?",
                            (
                                json.dumps(
                                    dict(
                                        verified=utc(now).date().isoformat(),
                                        availability="Public repository",
                                        source=x["url"].replace(
                                            "github.com/", "api.github.com/repos/"
                                        ),
                                        sourceAccess="Free",
                                    )
                                ),
                                x["id"],
                            ),
                        )
                    db.execute(
                        """UPDATE tools SET checked=?, failures=CASE WHEN ? THEN 0 ELSE failures+1 END,
                    state=CASE WHEN ?=0 AND failures>=2 THEN 'inactive' ELSE state END WHERE id=?""",
                        (now, ok, ok, x["id"]),
                    )
                    count += ok
                summary = f"{count} available of {len(batch)} checked"
            db.execute(
                "UPDATE sources SET next=?,watermark=?,attempts=0 WHERE job=?",
                (now + delay, mark, job),
            )
            db.execute(
                "UPDATE discovery SET ended=?,status='Success',summary=? WHERE id=?",
                (time.time(), summary, run),
            )
        return summary
    except Exception as e:
        with store.database() as db:
            db.execute(
                "UPDATE sources SET next=?,attempts=attempts+1 WHERE job=?",
                (now + min(86400, 900 * 2 ** min(7, src["attempts"])), job),
            )
            db.execute(
                "UPDATE discovery SET ended=?,status='Failed',summary=? WHERE id=?",
                (time.time(), type(e).__name__ + " · update deferred", run),
            )
        return "Failed"


def command(d):
    op = d["op"]
    if op == "sync":
        return {
            "message": update(force=True)
            or "Already running or rate limited. Wait ten seconds."
        }
    with store.database() as db:
        db.execute("BEGIN IMMEDIATE")
        seed(db)
        key = d.get("id")
        if op == "frequency":
            check(d["hours"] in (6, 12, 24, 48, 168))
            db.execute(
                "INSERT OR REPLACE INTO metadata VALUES('frequency',?)",
                (str(d["hours"]),),
            )
            db.execute(
                "UPDATE sources SET next=? WHERE job='discover'",
                (time.time() + 3600 * d["hours"],),
            )
        elif op == "manage":
            state = d["state"]
            check(state in ("review", "published", "disabled", "rejected"))
            db.execute("UPDATE tools SET state=? WHERE id=?", (state, key))
        elif op == "favorite":
            db.execute("UPDATE tools SET favorite=1-favorite WHERE id=?", (key,))
        elif op == "visit":
            db.execute("UPDATE tools SET viewed=? WHERE id=?", (time.time(), key))
        elif op == "edit":
            name = clean(d["name"], 100)
            url = canonical(d["url"])
            normalized = re.sub("[^a-z0-9]", "", name.lower())
            check(
                normalized
                and all(
                    re.sub("[^a-z0-9]", "", r[0].lower()) != normalized
                    for r in db.execute(
                        "SELECT name FROM tools WHERE id<>?", (key or "",)
                    )
                ),
                "That name is already listed.",
            )
            check(
                not db.execute(
                    "SELECT 1 FROM tools WHERE (lower(url)=lower(?) OR name=?) AND id<>?",
                    (url, name, key or ""),
                ).fetchone(),
                "That project is already listed.",
            )
            cat = clean(d["category"], 70)
            desc = clean(d["description"], 400)
            x = dict(
                id=key or str(uuid.uuid4()),
                name=name,
                url=url,
                category=cat,
                description=desc,
                tags=[],
                uses=[desc],
                role="General",
                pricing="Unknown",
                api="Unknown",
                open=None,
                platform="GitHub",
                secondary="AI",
                released=None,
                discovered=utc(time.time()).date().isoformat(),
                source=url,
                availability="User submitted",
                icon="binary",
            )
            if key:
                old = db.execute("SELECT * FROM tools WHERE id=?", (key,)).fetchone()
                check(
                    old and old["url"] == url,
                    "Add a different repository as a new tool.",
                )
                db.execute(
                    "UPDATE tools SET name=?,category=?,description=? WHERE id=?",
                    (name, cat, desc, key),
                )
            else:
                insert(db, x, "review", None)
        elif op == "list":
            args = []
            clauses = []

            def where(sql, *values):
                clauses.append(sql)
                args.extend(values)

            mode = d.get("mode", "All")
            if mode == "Review":
                where("state<>'published'")
            else:
                where("state='published'")
            if mode == "Favorites":
                where("favorite=1")
            if mode == "Viewed":
                where("viewed IS NOT NULL")
            if mode == "Open source":
                where("json_extract(details,'$.open')=1")
            if mode == "Free source":
                where("json_extract(details,'$.sourceAccess')='Free'")
            if mode == "Releases":
                where("json_extract(details,'$.latest') IS NOT NULL")
            if d.get("category"):
                where("category=?", d["category"])
            if d.get("role"):
                where("json_extract(details,'$.role')=?", d["role"])
            if d.get("term"):
                term = "%" + d["term"][:100] + "%"
                where(
                    "(name LIKE ? OR description LIKE ? OR category LIKE ? OR json_extract(details,'$.tags') LIKE ?)",
                    term,
                    term,
                    term,
                    term,
                )
            query = " FROM tools WHERE " + " AND ".join(clauses)
            count = db.execute("SELECT count(*)" + query, args).fetchone()[0]
            order = {
                "Viewed": "viewed DESC",
                "Discovered": "json_extract(details,'$.discovered') DESC,name",
                "Releases": "json_extract(details,'$.latest') DESC",
                "Suggested": "favorite DESC,category IN (SELECT category FROM tools WHERE favorite OR viewed IS NOT NULL) DESC,name",
            }.get(mode, "name")
            found = rows(
                db,
                "SELECT *" + query + " ORDER BY " + order + " LIMIT 24 OFFSET ?",
                (*args, max(0, int(d.get("page", 0))) * 24),
            )
            freq = db.execute(
                "SELECT value FROM metadata WHERE key='frequency'"
            ).fetchone()
            return dict(
                count=count,
                items=[{**json.loads(x.pop("details")), **x} for x in found],
                categories=[
                    r[0]
                    for r in db.execute(
                        "SELECT DISTINCT category FROM tools ORDER BY 1"
                    )
                ],
                roles=[
                    r[0]
                    for r in db.execute(
                        "SELECT DISTINCT json_extract(details,'$.role') FROM tools ORDER BY 1"
                    )
                ],
                runs=rows(db, "SELECT * FROM discovery ORDER BY id DESC LIMIT 12"),
                hours=freq[0] if freq else "24",
                last=db.execute(
                    "SELECT max(ended) FROM discovery WHERE status='Success' AND job='discover'"
                ).fetchone()[0],
            )
        else:
            raise ValueError
        return {}


def repository(data):
    """Review a public repository's metadata. No user-controlled host or clone."""
    import http.client
    import media

    check(data.get("confirmed") is True)
    root = canonical(data["url"])
    try:
        info = public_json("/repos" + urlsplit(root).path)
        check(
            info["html_url"].casefold() == root.casefold()
            and ("https://github.com/" + info["full_name"]).casefold()
            == root.casefold()
            and not info["private"]
            and not info["disabled"],
            "Check this public repository address.",
        )
        return dict(
            url=root,
            title=clean(info["full_name"], 160),
            language=clean(info.get("language") or "Unknown", 80),
            branch=clean(info["default_branch"], 200),
            lastPush=datetime.fromisoformat(info["pushed_at"]).date().isoformat()
            if info.get("pushed_at")
            else "Unknown",
            license=(info.get("license") or {}).get("spdx_id") or "Unknown",
            archived=bool(info["archived"]),
            checked=utc(time.time()).date().isoformat(),
        )
    except (OSError, ValueError, KeyError, TypeError, http.client.HTTPException):
        raise media.MediaError(
            "Public GitHub repository unavailable. Check the address or retry later."
        )
