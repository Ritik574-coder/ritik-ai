"""Offline UI test server. All Sarvam traffic terminates in this process."""

import base64
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from PIL import Image

import accounts
import providers
import media
import research
import chat_providers
import store
import studio


def mock(key, path, *args, **kwargs):
    if path.startswith("/voices?"):
        return {
            "data": {
                "voices": [
                    {
                        "id": "svc-test",
                        "name": "QA Voice",
                        "language": "en-IN",
                        "status": "active",
                    }
                ]
            }
        }
    if path == "/voices/clone":
        time.sleep(0.35)
        return {"audio_b64": base64.b64encode(media.wav(bytes(48000))).decode()}
    if path == "/speech-to-text":
        return {
            "language_code": "en-IN",
            "transcript": "Test transcript",
            "segments": [{"start": 0, "end": 1, "text": "Test transcript"}],
        }
    if path == "/translate":
        return {"translated_text": "नमस्ते"}
    if path == "/v2/chat/completions":
        return {"choices": [{"message": {"content": "Test suggestion"}}]}
    raise AssertionError(path)


def offline_model(_):
    raise media.MediaError("Local model unavailable in this fixture.")


def search_fixture(name, query, key=""):
    yield (
        "Test <source> " + name,
        "https://example.org/" + name + "/" + str(len(query)),
        "Index excerpt for " + query,
        "Test excerpt",
    )


def chat_fixture(conn, method, path, body=None, headers=None):
    if path == "/api/tags":
        return {"models": [{"name": "fixture-only"}]}
    if path == "/api/chat":
        return {"done": True, "message": {"content": "Local fixture reply"}}
    if body and body.get("messages", [{}])[-1].get("content") == "Interactive fixture":
        assert body.get("max_tokens") == 10000
        return {
            "choices": [
                {
                    "message": {
                        "content": """### What is a Transformer?

A **Transformer** uses *attention* to connect related words.

#### How it works

1. Split the sentence into tokens.
2. Compare the tokens.

```flow
Tokens | Split the input into small pieces.
Attention | Find which pieces matter to one another.
Output | Combine useful information.
```

| Step | Purpose |
| --- | --- |
| Tokenize | Split text |
| Attend | Connect words |

```quiz
Which step identifies connections?
- Tokenization
+ Attention
> Attention weighs relationships between tokens.
```

```sql
SELECT 1 AS value;
```

> Read **carefully**.

[Guide](https://example.org/guide) ![remote](https://example.org/image.png) [bad](javascript:alert(1)) <img onerror=alert(1)>"""
                    }
                }
            ]
        }
    return {
        "choices": [{"message": {"content": "Provider fixture [1] <img src=x>"}}],
        "usage": {"completion_tokens": 8},
    }


# Never touch desktop credentials in browser tests.
keys = {}


def fake_credential(action, name, key=""):
    if action == "save":
        keys[name] = key
        return True
    if action == "remove":
        return keys.pop(name, None) is not None
    return keys.get(name)


providers.schema = True
accounts.credential = fake_credential
providers.credential = lambda action, key="": fake_credential(action, "Sarvam", key)
research.lookup = search_fixture
chat_providers.exchange = chat_fixture
chat_providers.discovery.public_connection = lambda host: type("Offline", (), {})()
studio.providers.local_write = offline_model
studio.sarvam = mock
with tempfile.TemporaryDirectory() as t:
    store.ROOT = Path(t)
    (store.ROOT / "silent.wav").write_bytes(media.wav(bytes(48000 * 8)))
    Image.new("RGB", (500, 500), "#4638aa").save(store.ROOT / "square.png")
    with studio.Studio(0) as server:
        print(server.server_port, t, flush=True)
        server.serve_forever()
