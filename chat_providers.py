"""Fixed provider adapters and short-lived local credential handles."""

import http.client
import json
import re
import secrets
import threading
import time

import accounts
import discovery
import media
import providers

CLOUD = {
    "NVIDIA": ("integrate.api.nvidia.com", "/v1/chat/completions"),
    "OpenAI": ("api.openai.com", "/v1/chat/completions"),
    "OpenRouter": ("openrouter.ai", "/api/v1/chat/completions"),
    "Mistral": ("api.mistral.ai", "/v1/chat/completions"),
    "Together AI": ("api.together.ai", "/v1/chat/completions"),
    "Cerebras": ("api.cerebras.ai", "/v1/chat/completions"),
    "Hugging Face": ("router.huggingface.co", "/v1/chat/completions"),
    "Perplexity": ("api.perplexity.ai", "/chat/completions"),
    "Gemini": ("generativelanguage.googleapis.com", "/v1beta/openai/chat/completions"),
    "Groq": ("api.groq.com", "/openai/v1/chat/completions"),
    "DeepSeek": ("api.deepseek.com", "/chat/completions"),
}
HOSTS = {
    "Sarvam": "api.sarvam.ai",
    "Ollama": "127.0.0.1:11434",
    "Claude": "api.anthropic.com",
    **{k: v[0] for k, v in CLOUD.items()},
    "Brave": "api.search.brave.com",
}
MODELS = tuple(k for k in HOSTS if k != "Brave")
_LOCK = threading.Lock()
_KEYS = {}


def require(ok, message):
    if not ok:
        raise media.MediaError(message)


def expire(now):
    with _LOCK:
        for token in list(_KEYS):
            if _KEYS[token][2] <= now:
                del _KEYS[token]


def connection(d):
    name = d["provider"]
    require(name in HOSTS, "Choose a supported provider.")
    if d["op"] == "save-provider":
        model = "" if name == "Brave" else model_name(name, d["model"])
        return accounts.remember(
            name,
            model,
            d.get("key", ""),
            previous=d.get("revision"),
            replace=d.get("replace") is True,
        )
    if d["op"] == "delete-provider":
        require(d.get("confirmed") is True, "Confirm deletion.")
        accounts.remove(name, d.get("revision"))
        return {"removed": True}
    require(name != "Ollama", "Ollama does not need a key.")
    now = time.monotonic()
    expire(now)
    with _LOCK:
        old = d.get("handle")
        if d["op"] == "disconnect":
            _KEYS.pop(old, None)
            return {"removed": True}
        key = d["key"]
        require(
            isinstance(key, str) and re.fullmatch(r"[!-~]{4,512}", key),
            "Enter a key without spaces.",
        )
        _KEYS.pop(old, None)
        require(len(_KEYS) < 64, "Disconnect unused sessions or restart Studio.")
        token = secrets.token_urlsafe(32)
        _KEYS[token] = (name, key, now + 4 * 3600)
        return dict(handle=token)


def secret(name, token):
    if isinstance(token, str) and token.startswith("saved:"):
        require(name in HOSTS and name != "Ollama", "Unknown provider.")
        return accounts.read(name, token[6:])
    with _LOCK:
        item = _KEYS.get(token)
        if item and item[2] <= time.monotonic():
            _KEYS.pop(token, None)
            item = None
        require(
            item and item[0] == name and item[2] > time.monotonic(),
            f"Connect {name} in Providers. Sessions expire after four hours.",
        )
        return item[1]


def model_name(name, value):
    require(name in MODELS, "Choose a chat provider.")
    require(
        isinstance(value, str)
        and re.fullmatch(r"[\w][a-zA-Z0-9_./:+-]{0,149}", value, re.ASCII),
        "Enter the model ID shown by your provider.",
    )
    if name == "Sarvam":
        require(
            value in ("sarvam-105b", "sarvam-105b-conversations"),
            "Select a supported Sarvam model.",
        )
    if name == "Ollama":
        require("cloud" not in value.lower(), "Choose an installed local Ollama model.")
    return value


def exchange(conn, method, path, body=None, headers=None):
    try:
        conn.request(
            method,
            path,
            json.dumps(body).encode() if body is not None else None,
            {
                "Content-Type": "application/json",
                "Accept": "application/json",
                **(headers or {}),
            },
        )
        r = conn.getresponse()
        if r.status != 200:
            raise media.MediaError(
                {
                    401: "The provider rejected this key.",
                    403: "The provider denied access.",
                    429: "Rate limit or quota reached. Check usage before retrying.",
                    404: "Model unavailable. Check your model ID.",
                }.get(
                    r.status,
                    "Provider rejected the request. Check your model, context size and usage.",
                )
            )
        data = r.read(2_000_001)
        if len(data) > 2_000_000:
            raise ValueError
        return json.loads(data)
    finally:
        conn.close()


def installed():
    data = exchange(
        http.client.HTTPConnection("127.0.0.1", 11434, timeout=4), "GET", "/api/tags"
    )
    return [
        x["name"]
        for x in data["models"][:100]
        if isinstance(x.get("name"), str)
        and "cloud" not in x["name"].lower()
        and not x.get("remote_host")
        and not x.get("remote_model")
    ]


def generate(d, messages, key, send, estimate):
    name = d["provider"]
    model = d["model"]
    limit = d["limit"]
    payload = dict(model=model, messages=messages, max_tokens=limit)
    try:
        if name == "Sarvam":
            providers.reserve(d, "Chat", estimate, 0)
            reply = send(key, "/v2/chat/completions", payload, as_json=True)
        elif name == "Ollama":
            require(
                model in installed(),
                "Select an installed local Ollama model. Studio never pulls models.",
            )
            reply = exchange(
                http.client.HTTPConnection("127.0.0.1", 11434, timeout=150),
                "POST",
                "/api/chat",
                dict(
                    model=model,
                    messages=messages,
                    stream=False,
                    keep_alive=0,
                    options=dict(num_predict=limit),
                ),
            )
            require(reply.get("done") is True, "Local generation did not finish.")
            answer = reply["message"]["content"]
            tokens = reply.get("eval_count")
        elif name == "Claude":
            conn = discovery.public_connection(HOSTS[name])
            conn.timeout = 120
            reply = exchange(
                conn,
                "POST",
                "/v1/messages",
                dict(
                    model=model,
                    system=messages[0]["content"],
                    messages=messages[1:],
                    max_tokens=limit,
                ),
                {"x-api-key": key, "anthropic-version": "2023-06-01"},
            )
            answer = "\n".join(
                block["text"] for block in reply["content"] if block["type"] == "text"
            )
            tokens = reply.get("usage", {}).get("output_tokens")
        else:
            if name == "OpenAI":
                payload["max_completion_tokens"] = payload.pop("max_tokens")
                payload["store"] = False
            host, path = CLOUD[name]
            conn = discovery.public_connection(host)
            conn.timeout = 120
            reply = exchange(
                conn, "POST", path, payload, {"Authorization": "Bearer " + key}
            )
        if name not in ("Ollama", "Claude"):
            answer = reply["choices"][0]["message"]["content"]
            tokens = reply.get("usage", {}).get("completion_tokens")
        require(
            isinstance(answer, str) and 0 < len(answer.strip()) <= 65000,
            "Empty or oversized answer. Check provider usage before retrying.",
        )
        if name == "Sarvam":
            providers.finish(d)
        return answer.strip(), tokens if type(
            tokens
        ) is int and 0 <= tokens < 1000000 else None
    except (
        OSError,
        http.client.HTTPException,
        ValueError,
        TypeError,
        AttributeError,
        IndexError,
        KeyError,
    ):
        raise media.MediaError(
            f"{name} did not return a usable response. Check access, model and usage before retrying."
        ) from None
