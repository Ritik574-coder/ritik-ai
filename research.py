"""Search a few fixed public indexes. Never fetch a result URL or execute page content."""

from concurrent.futures import ThreadPoolExecutor
from html import unescape
from urllib.parse import quote, urlencode, urlsplit
import http.client
import ipaddress
import json
import re
import threading
import time

import discovery
import media

PUBLIC = ("Wikipedia", "Crossref", "GitHub")
BRAVE = "Brave"
POOL = ThreadPoolExecutor(max_workers=3, thread_name_prefix="search")
SLOTS = threading.BoundedSemaphore(2)


def plain(value, limit):
    if not isinstance(value, str):
        return ""
    text = unescape(re.sub(r"<[^>]{0,500}>", " ", value[:8000]))
    return " ".join(text.split())[:limit]


def safe_url(value):
    if (
        not isinstance(value, str)
        or len(value) > 1500
        or re.search(r"[\x00-\x20\\]", value)
    ):
        return False
    try:
        url = urlsplit(value)
        host = url.hostname or ""
        if (
            url.scheme != "https"
            or url.username is not None
            or url.password is not None
            or url.port not in (None, 443)
            or not re.fullmatch(r"[a-z0-9.-]+\.[a-z]{2,}", host)
            or host.endswith(
                (
                    ".local",
                    ".internal",
                    ".localhost",
                    ".test",
                    ".invalid",
                    ".home",
                    ".lan",
                )
            )
        ):
            return False
        try:
            ipaddress.ip_address(host)
            return False
        except ValueError:
            return True
    except ValueError:
        return False


def fetch(host, path, params, headers=None):
    conn = discovery.public_connection(host)
    conn.timeout = 10
    try:
        conn.request(
            "GET",
            path + "?" + urlencode(params),
            headers={
                "User-Agent": "RitikCreativeStudio/1.0 (local research client)",
                "Accept": "application/json",
                **(headers or {}),
            },
        )
        r = conn.getresponse()
        if r.status != 200 or "json" not in r.getheader("Content-Type", "").lower():
            raise ValueError
        raw = r.read(2_000_001)
        if len(raw) > 2_000_000:
            raise ValueError
        return json.loads(raw)
    finally:
        conn.close()


def lookup(name, query, key=""):
    if name == "Wikipedia":
        lang = "hi" if re.search("[\u0900-\u097f]", query) else "en"
        host = lang + ".wikipedia.org"
        data = fetch(
            host,
            "/w/api.php",
            dict(
                action="query",
                generator="search",
                gsrsearch=query,
                gsrlimit=4,
                prop="extracts",
                exintro=1,
                explaintext=1,
                exchars=1200,
                exlimit=4,
                format="json",
                formatversion=2,
            ),
        )
        for row in sorted(
            data.get("query", {}).get("pages", []), key=lambda x: x.get("index", 99)
        ):
            yield (
                row["title"],
                "https://" + host + "/wiki/" + quote(row["title"].replace(" ", "_")),
                row.get("extract", ""),
                "Article introduction",
            )
    elif name == "GitHub":
        data = fetch(
            "api.github.com",
            "/search/repositories",
            dict(q=query + " archived:false fork:false", per_page=4),
        )
        for row in data["items"]:
            if row.get("private") or row.get("disabled") or row.get("archived"):
                continue
            yield (
                row["full_name"],
                row["html_url"],
                row.get("description") or "",
                "Repository description",
            )
    elif name == "Crossref":
        data = fetch(
            "api.crossref.org",
            "/works",
            {
                "query.bibliographic": query,
                "rows": 4,
                "select": "title,DOI,abstract,published,container-title",
            },
        )
        for row in data["message"]["items"]:
            if not row.get("title") or not row.get("DOI"):
                continue
            year = row.get("published", {}).get("date-parts", [[None]])[0][0]
            journal = (row.get("container-title") or [""])[0]
            yield (
                row["title"][0],
                "https://doi.org/" + quote(row["DOI"], safe="/"),
                " · ".join(
                    filter(None, [str(year or ""), journal, row.get("abstract")])
                ),
                "Abstract" if row.get("abstract") else "Publication metadata",
            )
    elif name == BRAVE and key:
        data = fetch(
            "api.search.brave.com",
            "/res/v1/web/search",
            dict(q=query, count=6, safesearch="moderate", text_decorations="false"),
            {"X-Subscription-Token": key},
        )
        for row in data.get("web", {}).get("results", []):
            yield row["title"], row["url"], row.get("description", ""), "Web snippet"
    else:
        raise ValueError


def collect(name, queries, key):
    results = []
    failed = 0
    for n, query in enumerate(queries):
        if n:
            time.sleep(1.1)
        try:
            for title, url, summary, kind in lookup(name, query, key):
                title = plain(title, 240)
                if title and safe_url(url):
                    results.append(
                        dict(
                            source=name,
                            title=title,
                            url=url,
                            excerpt=plain(summary, 1100),
                            kind=kind,
                            query=query,
                        )
                    )
        except (
            ValueError,
            TypeError,
            IndexError,
            KeyError,
            AttributeError,
            OSError,
            http.client.HTTPException,
        ):
            failed += 1
    return results, failed


def search(data, key=""):
    queries = data.get("queries")
    deep = data.get("mode") == "Deep research"
    if (
        data.get("confirmed") is not True
        or not isinstance(queries, list)
        or not 1 <= len(queries) <= (3 if deep else 1)
        or not all(isinstance(q, str) and 1 <= len(q.strip()) <= 240 for q in queries)
    ):
        raise media.MediaError("Review up to 240 characters per search query.")
    queries = list(dict.fromkeys(q.strip() for q in queries))
    if deep and len({q.casefold() for q in queries}) < 2:
        raise media.MediaError("Enter a second, distinct search angle.")
    names = list(PUBLIC) if deep or not key else []
    if key:
        names.insert(0, BRAVE)
    if not SLOTS.acquire(False):
        raise media.MediaError("Two searches are already running. Try again shortly.")
    try:
        futures = {
            name: POOL.submit(collect, name, queries, key if name == BRAVE else "")
            for name in names
        }
        groups = []
        failed = []
        for name, future in futures.items():
            rows, errors = future.result()
            if errors:
                failed.append(name)
            groups.extend([[r for r in rows if r["query"] == q] for q in queries])
        seen = set()
        sources = []
        # Interleave indexes so one successful service cannot crowd out the others.
        for i in range(max(map(len, groups), default=0)):
            for group in groups:
                if i >= len(group):
                    continue
                row = group[i]
                identity = row["url"].split("#")[0].rstrip("/").lower()
                if identity not in seen:
                    sources.append(row)
                    seen.add(identity)
        return dict(
            sources=sources[: 16 if deep else 8],
            queries=queries,
            failed=failed,
            indexes=names,
            checked=time.time(),
        )
    finally:
        SLOTS.release()
