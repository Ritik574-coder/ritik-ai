import {
  S,
  $,
  api,
  esc,
  btn,
  head,
  modal,
  ask,
  toast,
  go,
  render,
  dirty,
  flush,
  refresh,
  project,
  val,
  money,
  bytes,
  task,
  opt,
  grid,
} from "./core.js";
export const langs = {
  "en-IN": "English (India)",
  "hi-IN": "Hindi · हिन्दी",
  "as-IN": "Assamese",
  "bn-IN": "Bengali",
  "gu-IN": "Gujarati",
  "kn-IN": "Kannada",
  "ml-IN": "Malayalam",
  "mr-IN": "Marathi",
  "od-IN": "Odia",
  "pa-IN": "Punjabi",
  "ta-IN": "Tamil",
  "te-IN": "Telugu",
};
export const remote = async (path, body, key = S.key) => {
  if (!key || S.prefs.disabled)
    throw Error("Enable and connect Sarvam in Settings.");
  return api(path, body, {
    "X-Timeout": S.prefs.timeout || 150,
    ...(key === true ? { "X-Keyring": "read" } : { "X-Sarvam-Key": key }),
  });
};
function disconnect() {
  S.key = "";
  S.voices = [];
  render();
}
window.addEventListener("pagehide", () => {
  S.key = "";
  S.voices = [];
  if ($("secret")) $("secret").value = "";
});
window.addEventListener("pageshow", (e) => {
  if (e.persisted) disconnect();
});
S.actions.connect = () => {
  if ($("chatText") && S.actions.chatProviders)
    return S.actions.chatProviders();
  if (S.key) return go("settings");
  if (S.prefs.disabled) {
    toast("Uncheck Disable Sarvam and save preferences first.");
    if (S.page !== "settings") go("settings");
    return;
  }
  modal(
    "Connect Sarvam",
    `<p>Check your saved voices without generating speech. This tests voice library access only. Other services depend on your account.</p><label>API key<input type="password" autocomplete="off" id="secret" maxlength="512" placeholder="Enter key locally"></label>${S.keyring ? '<label class="check"><input id="remember" type="checkbox" checked>Save in Ubuntu keyring until I delete it</label>' + btn("unlock", "key-round", "Use stored key") : ""}${S.sarvamSaved ? '<label class="check"><input type="checkbox" id="replaceVoiceKey">Replace the saved Sarvam key shared with Chat</label>' : ""}<p>Only unchecked keys expire with this tab. Saved keys are shared with Chat.</p>`,
    "Test & connect",
    async () => {
      const k = val("secret").trim();
      if (!/^[!-~]{4,512}$/.test(k))
        throw Error("Enter a valid key without spaces.");
      const remember = !!$("remember")?.checked;
      const replace = !!$("replaceVoiceKey")?.checked;
      if (remember && S.sarvamSaved && !replace)
        throw Error("Confirm replacement or use the stored key.");
      S.voices = (await remote("voices", { remember, replace }, k)).voices;
      if (remember) await refresh();
      S.key = remember || k;
      render();
      toast("Voice library connected");
    },
  );
  $("secret").onkeydown = (e) => {
    if (e.key === "Enter") $("modal").querySelector("[data-do=accept]").click();
  };
};
S.actions.unlock = async () => {
  try {
    S.voices = (await remote("voices", {}, true)).voices;
    S.key = true;
    S.actions.close();
    render();
  } catch (e) {
    $("problem").textContent = e.message;
  }
};
S.actions.disconnect = disconnect;
S.actions.forget = () =>
  ask(
    "Remove stored credential?",
    "Remove the shared Sarvam key from Chat and voice tools on this computer? Chats and voice projects will stay.",
    "Remove",
    async () => {
      await api("forget", {
        confirmed: true,
        revision: S.sarvamSaved?.revision,
      });
      await refresh();
      disconnect();
    },
  );
S.actions.sync = async () => {
  if (!S.key) return S.actions.connect();
  S.voices = (await remote("voices", {})).voices;
  render();
  toast("Saved voices refreshed");
};
S.views.settings = () =>
  head("Settings", "Preferences apply to this local workspace.") +
  grid(
    `<h2>Sarvam AI</h2><p>${S.key ? (S.voices.length ? S.voices.length + " voices" : "Key available · use Test connection to refresh voices") : "Disconnected · Offline tools are available"}</p><div class="line">${S.key ? btn("sync", "refresh-cw", "Test connection") + btn("disconnect", "unplug", "Disconnect") : btn("connect", "plug", "Connect Sarvam", "primary")}${S.sarvamSaved ? btn("forget", "trash-2", "Remove stored key", "ghost") : ""}</div>
<label class="check"><input type="checkbox" id="disabled" ${S.prefs.disabled ? "checked" : ""}>Disable Sarvam</label>
<label>Request timeout in seconds<input id="timeout" type="number" min="10" max="300" value="${esc(S.prefs.timeout || 150)}"></label>
<label>Writing model<select id="model">${opt(["sarvam-105b", "sarvam-105b-conversations"], S.prefs.model)}</select></label><p>Speech uses instant voice cloning. Transcription uses Saaras v4 and translation uses Sarvam Translate v1. Account access is unverified until each service responds.</p>
<label>Monthly spending limit in ₹ · 0 for unlimited<input id="budget" type="number" step="0.01" min="0" value="${esc(S.prefs.budget || 0)}"></label><p>Local estimates only. Voice registration has no published separate estimate.</p><hr>${btn("prefs", "save", "Save preferences", "primary")}`,
    `<h2>Workspace</h2><label>Display name<input maxlength="35" id="username" value="${esc(S.prefs.name || "Ritik")}"></label><div class="line">${btn("theme", S.prefs.light ? "moon" : "sun", "Switch theme")}${btn("custom", "star", "Favorite tools")}</div><hr><h3>Local storage</h3><p>${bytes(S.storage)} · ${S.ffmpeg ? "FFmpeg available" : "Install FFmpeg for media tools"}</p>${btn("clean", "hard-drive", "Manage storage")}<hr>${btn("help", "circle-help", "Quick guide")}`,
  );
S.actions.prefs = async () => {
  const timeout = +val("timeout"),
    budget = +val("budget");
  if (timeout < 10 || timeout > 300 || budget < 0 || !Number.isFinite(budget))
    throw Error("Check timeout and budget.");
  Object.assign(S.prefs, {
    name: val("username").trim(),
    disabled: $("disabled").checked,
    model: val("model"),
    timeout,
    budget,
  });
  dirty("prefs");
  await flush();
  if (S.prefs.disabled) disconnect();
  else {
    if (S.sarvamSaved && !S.key) S.key = true;
    render();
  }
  toast("Preferences saved");
};
export function review(title, summary, cost, fn) {
  if (S.prefs.disabled) throw Error("Enable Sarvam in Settings first.");
  if (!S.key) return S.actions.connect();
  const limit = S.prefs.budget,
    total = S.spent() + cost;
  if (limit && total > limit)
    throw Error("This exceeds the local monthly budget.");
  const warning =
    limit && total >= 0.8 * limit
      ? " At least 80% of your limit will be reserved."
      : "";
  ask(
    title,
    summary +
      " Estimated charge " +
      money(cost) +
      ". Actual Sarvam billing may vary." +
      warning,
    "Send to Sarvam",
    async () => {
      await flush();
      return () =>
        task(title, async () => {
          try {
            await fn();
          } finally {
            await refresh();
            if (["usage", "history", "home"].includes(S.page)) render();
          }
        });
    },
  );
}
export function paid(path, data, projectId = S.project.id) {
  return remote(path, {
    ...data,
    project: projectId,
    request: crypto.randomUUID(),
    confirmed: true,
  });
}
export function sendText(text) {
  if (!text?.trim()) throw Error("Add some text first.");
  const copy = () => {
    project().text = text;
    dirty();
    go("speech");
  };
  if (project().text && project().text !== text)
    ask(
      "Replace the current speech draft?",
      "The previous draft is available under project versions.",
      "Replace",
      async () => {
        await flush();
        copy();
      },
    );
  else copy();
}
export const title = (actions = "") =>
  head(
    project().name,
    "",
    `<span class="hint" id="saving">${S.dirty.has(S.project.id) ? "Saving…" : S.project.rev ? "Saved locally" : "Local draft"}</span>${actions}${btn("go", "folder-open", "Projects", "ghost", "projects")}`,
  );
export async function ingest(file, ext = "wav") {
  if (!file || !file.size || file.size > 100000000)
    throw Error("Choose a nonempty file under 100 MB.");
  return task("Reading local media", () =>
    api("ingest", file, { "X-Format": ext }),
  );
}
export function drop(id, fn) {
  const x = $(id);
  x.ondragover = (e) => {
    e.preventDefault();
    x.classList.add("hover");
  };
  x.ondragleave = () => x.classList.remove("hover");
  x.ondrop = (e) => {
    e.preventDefault();
    x.classList.remove("hover");
    if (e.dataTransfer.files.length)
      Promise.resolve(fn(e.dataTransfer.files[0])).catch((e) =>
        toast(e.message),
      );
  };
}
export async function record(fn) {
  if (S.recording) {
    S.recording.stop();
    return;
  }
  if (!navigator.mediaDevices?.getUserMedia || !window.MediaRecorder)
    throw Error("Microphone recording is unavailable in this browser.");
  const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
  try {
    const r = new MediaRecorder(stream),
      parts = [];
    S.recording = r;
    r.ondataavailable = (e) => parts.push(e.data);
    const start = Date.now(),
      timer = setInterval(() => {
        if ($("timer"))
          $("timer").textContent =
            Math.floor((Date.now() - start) / 1000) + " s";
        if (Date.now() - start >= 600000 && r.state === "recording") r.stop();
      }, 250);
    r.onstop = async () => {
      clearInterval(timer);
      stream.getTracks().forEach((t) => t.stop());
      S.recording = null;
      S.actions.close();
      if (!r.discard)
        try {
          await fn(new File(parts, ["Recording.webm"], { type: r.mimeType }));
        } catch (e) {
          toast(e.message);
        }
    };
    r.start(500);
    modal(
      "Recording locally",
      '<p id="timer">0 s</p>' +
        btn("stopRecord", "square", "Stop & use recording", "primary") +
        "<p>Closing this dialog discards the recording. Maximum 10 minutes.</p>",
    );
    const m = $("modal");
    m.addEventListener(
      "close",
      () => {
        if (r.state === "recording") {
          r.discard = true;
          r.stop();
        }
      },
      { once: true },
    );
  } catch (e) {
    stream.getTracks().forEach((t) => t.stop());
    throw e;
  }
}
S.actions.stopRecord = () => S.recording.stop();
