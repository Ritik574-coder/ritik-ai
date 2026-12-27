import {
  S,
  $,
  api,
  esc,
  btn,
  head,
  empty,
  modal,
  ask,
  toast,
  go,
  render,
  dirty,
  flush,
  refresh,
  projects,
  project,
  newProject,
  remember,
  val,
  money,
  bytes,
  date,
  media,
  download,
  choose,
  b64,
  getBlob,
  task,
} from "./core.js";
import { clock } from "./sound.js";
const refs = (d) => [
  ...new Set(JSON.stringify(d).match(/[a-f0-9]{64}\.(wav|jpg|mp4)/g) || []),
];
S.actions.backup = async (id) => {
  const d = projects().find((x) => x.id === id);
  S.actions.close();
  await task("Preparing backup", async () => {
    const data = structuredClone(d.data),
      files = {},
      history = S.takes.filter((t) => t.project === d.id);
    let total = 0;
    for (const file of refs({ data, history })) {
      const blob = await getBlob(file);
      total += blob.size;
      if (total > 75000000)
        throw Error(
          "Project too large for portable JSON. Copy the .studio folder with the server stopped.",
        );
      files[file] = await b64(blob);
    }
    download(
      new Blob([JSON.stringify({ version: 1, data, files, history })]),
      d.data.name + ".ritik.json",
    );
  });
};
S.actions.import = () =>
  choose(".json", async (file) => {
    if (file.size > 110000000) throw Error("Backup exceeds 110 MB.");
    const {
      data,
      version,
      files,
      history = [],
    } = JSON.parse(await file.text());
    if (
      version !== 1 ||
      !data ||
      typeof data.name !== "string" ||
      !files ||
      JSON.stringify(data).length > 2000000 ||
      Object.keys(data).some((k) =>
        /secret|apikey|__proto__|constructor/i.test(k),
      )
    )
      throw Error("Invalid project.");
    const invalid = () => {
      throw Error("Invalid project structure or media reference.");
    };
    const audio = (x) => typeof x === "string" && /^[a-f0-9]{64}\.wav$/.test(x);
    if (data.videoFile && !/^[a-f0-9]{64}\.mp4$/.test(data.videoFile))
      invalid();
    const part = (x) =>
      x &&
      typeof x.text === "string" &&
      typeof x.voice === "string" &&
      x.text.length <= 4000;
    for (const [k, v] of Object.entries(data)) {
      if (
        v === null ||
        (typeof v === "object" && !["edits", "scenes", "queue"].includes(k))
      )
        invalid();
      if (
        [
          "original",
          "lastTake",
          "answerFile",
          "sttFile",
          "introFile",
          "outroFile",
          "dialogue",
          "narration",
          "bed",
        ].includes(k) &&
        v &&
        !audio(v)
      )
        invalid();
    }
    if (
      data.scenes &&
      (!Array.isArray(data.scenes) ||
        data.scenes.length > 12 ||
        data.scenes.some(
          (x) => typeof x !== "string" || !/^[a-f0-9]{64}\.jpg$/.test(x),
        ))
    )
      invalid();
    if (
      data.edits &&
      (!Array.isArray(data.edits) ||
        data.edits.length > 1000 ||
        data.edits.some(
          (p) =>
            !p ||
            !Number.isSafeInteger(p.n) ||
            p.n < 1 ||
            !Number.isSafeInteger(p.at) ||
            p.at < 0 ||
            (p.file && !audio(p.file)),
        ))
    )
      invalid();
    const q = data.queue;
    if (
      q &&
      (!Array.isArray(q.parts) ||
        !Array.isArray(q.done) ||
        q.parts.length > 300 ||
        !q.parts.every(part) ||
        !q.done.every((x) => part(x) && audio(x.file)) ||
        q.done.length > q.parts.length)
    )
      invalid();
    if (
      !Array.isArray(history) ||
      history.some(
        (t) =>
          !t ||
          !audio(t.file) ||
          typeof t.name !== "string" ||
          !Array.isArray(t.parts) ||
          !t.parts.every((x) => part(x) && audio(x.file)),
      )
    )
      invalid();
    if (JSON.stringify(history).length > 2000000) invalid();
    await task("Importing project", async () => {
      for (const name of refs({ data, history })) {
        if (typeof files[name] !== "string")
          throw Error("Missing media in backup.");
        const raw = Uint8Array.from(atob(files[name]), (x) => x.charCodeAt(0));
        await api("restore-media", new Blob([raw]), { "X-File": name });
      }
      const doc = newProject(data.name + " (imported)", data);
      if (history.length) {
        S.takes.unshift(
          ...history.map((t) => ({
            ...t,
            project: doc.id,
            id: crypto.randomUUID(),
          })),
        );
        dirty("takes");
      }
      remember();
      await flush();
      render();
    });
  });
const sum = (rows, key) =>
  rows.reduce(
    (n, r) => n + (r.status === "completed" || key === "cost" ? r[key] : 0),
    0,
  );
const spent = () => sum(S.usage.filter(S.month), "cost");
S.spent = spent;
const tally = (rows, label) =>
  `<div class="metric">${esc(label)}<b>${sum(rows, "chars").toLocaleString()} chars · ${clock(sum(rows, "seconds"))} · ${money(sum(rows, "cost"))}</b></div>`;
const log = () =>
  S.usage
    .map(
      (r) =>
        `<div class="row"><div><b>${esc(r.kind)} · Sarvam</b><p>${date(r.created)} · ${esc(r.status)} · ${esc(projects().find((x) => x.id === r.project)?.data.name || "Archived project")}</p></div>${money(r.cost)}</div>`,
    )
    .join("") ||
  empty(
    "history",
    "No API requests yet",
    "Local edits are free. Provider requests will appear here.",
  );
S.views.usage = () => {
  const today = new Date();
  today.setHours(0, 0, 0, 0);
  const limit = +S.prefs.budget;
  return (
    head(
      "Usage & cost",
      "Local estimates in INR · Unconfirmed attempts are included in the limit.",
      btn("go", "settings", "Budget settings", "", "settings"),
    ) +
    `<div class="two"><section><h2>Speech time & text usage</h2>${tally(
      S.usage.filter((r) => r.created >= +today / 1000),
      "Today",
    )}${tally(
      S.usage.filter((r) => r.created >= +today / 1000 - 6 * 86400),
      "Last 7 days",
    )}${tally(S.usage.filter(S.month), "This month")}${tally(S.usage, "All time")}</section><section><h2>Monthly budget</h2><p>${limit ? money(Math.max(0, limit - spent())) + " remaining of " + money(limit) : "No local limit set"}</p>${limit ? `<progress max="${limit}" value="${spent()}"></progress>${spent() >= limit * 0.8 ? '<p class="danger">At least 80% of the budget is reserved.</p>' : ""}` : ""}${tally(S.usage.filter(S.month), "Sarvam")}<p>Check Sarvam billing for actual charges and balance. Estimates use public pay-as-you-go rates.</p></section></div><br><section><h2>By project · all time</h2>${projects()
      .map((d) =>
        tally(
          S.usage.filter((r) => r.project === d.id),
          d.data.name,
        ),
      )
      .join("")}<hr><h2>Request history</h2>${log()}</section>`
  );
};
export function takes(rows) {
  return (
    rows
      .map(
        (t) =>
          `<div class="row"><div class="grow"><b>${esc(t.name)}</b><p>${date(t.time)} · ${clock(t.duration)} · ${t.parts.length} sections</p></div><div class="line">${btn("playFile", "play", "Play", "", t.file)}${btn("details", "list-music", "Sections", "", t.id)}${btn("editFile", "scissors", "", "ghost", t.file, "Edit take")}${btn("removeTake", "trash-2", "", "ghost", t.id, "Remove take")}</div></div>`,
      )
      .join("") ||
    empty(
      "headphones",
      "No takes yet",
      "Generated audio is saved on this computer.",
    )
  );
}
S.views.history = () =>
  head(
    "Generation history",
    "Preview, compare or reuse past takes.",
    btn("compare", "headphones", "Compare takes"),
  ) +
  `<section>${takes(S.takes)}</section><br><section><h2>Sarvam requests</h2>${log()}</section>`;
S.actions.details = (id) => {
  const t = S.takes.find((t) => t.id === id);
  modal(
    "Take sections",
    t.parts
      .map(
        (p, i) =>
          `<div class="row"><div class="grow">${i + 1}. ${esc(p.text)}</div>${btn("playFile", "play", "", "ghost", p.file, "Play section")}${btn("download", "download", "", "ghost", p.file, "Download WAV")}</div>`,
      )
      .join("") + btn("download", "download", "Merged WAV", "primary", t.file),
  );
};
S.actions.download = (f) =>
  download(media(f), "Studio-" + f.slice(0, 8) + f.slice(-4));
S.actions.removeTake = (id) =>
  ask(
    "Remove take?",
    "This removes the history entry. Project drafts may still reference its audio.",
    "Remove",
    () => {
      S.takes.splice(
        S.takes.findIndex((t) => t.id === id),
        1,
      );
      dirty("takes");
      render();
    },
  );
S.compare = (rows) => {
  if (rows.length < 2) throw Error("Add at least two audio clips first.");
  modal(
    "Compare recordings",
    ["A", "B"]
      .map(
        (l, i) =>
          `<label>Recording ${l}<select id="compare${i}">${rows.map((r, j) => `<option value="${j}" ${j === i ? "selected" : ""}>${esc(r.name)}</option>`).join("")}</select></label><audio controls id="audio${i}" src="${media(rows[i].file)}"></audio>`,
      )
      .join(""),
  );
  for (let i = 0; i < 2; i++) {
    $("compare" + i).onchange = () => {
      $("audio" + i).src = media(rows[val("compare" + i)].file);
    };
    $("audio" + i).onplay = () => {
      $("sound").pause();
      $("audio" + (1 - i)).pause();
    };
  }
};
S.actions.compare = () => S.compare(S.takes);
S.actions.clean = async () => {
  const r = await api("cleanup");
  ask(
    "Remove unused media?",
    `Permanently delete ${r.count} unreferenced studio files (${bytes(r.bytes)}) older than one day? Original imports outside the studio are untouched.`,
    "Delete unused files",
    async () => {
      await api("cleanup", { confirm: true });
      await refresh();
      render();
    },
  );
};
