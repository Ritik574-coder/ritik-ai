import {
  S,
  $,
  api,
  esc,
  icon,
  btn,
  opt,
  head,
  empty,
  modal,
  ask,
  toast,
  go,
  render,
  boot,
  dirty,
  flush,
  refresh,
  projects,
  providerMatch,
  project,
  newProject,
  remember,
  run,
  val,
  money,
  bytes,
  date,
  media,
  download,
  choose,
} from "./core.js";
import { clock } from "./sound.js";
const pages = {
  home: ["Command Center", "layout-dashboard"],
  spaces: ["My Workspace", "panels-top-left"],
  plans: ["Project Management", "folder-open"],
  board: ["Tasks & Kanban", "rows-3"],
  calendar: ["Calendar & Scheduling", "calendar-days"],
  data: ["Data Engineering", "database"],
  creative: ["Voice & Audio Studio", "audio-waveform"],
  tools: ["AI Tools Hub", "sparkles"],
  assistant: ["Chat", "message-square-text"],
  rules: ["Automation Center", "cable"],
  notes: ["Knowledge Base", "book-open"],
  research: ["Research Center", "bookmark"],
  learning: ["Learning", "notebook-pen"],
  assets: ["Files & Assets", "files"],
  insights: ["Productivity Analytics", "chart-pie"],
  inbox: ["Notifications", "bell"],
  speech: ["Text to Speech", "audio-lines"],
  clone: ["Voice Cloning", "mic"],
  library: ["Voice Library", "library"],
  editor: ["Audio Editor", "sliders-horizontal"],
  writer: ["AI Script Assistant", "wand-sparkles"],
  stt: ["Speech to Text", "scan-text"],
  translate: ["Translation", "languages"],
  podcast: ["Podcast Studio", "podcast"],
  video: ["Video Studio", "clapperboard"],
  interview: ["Interview Studio", "briefcase-business"],
  projects: ["Projects", "folder-closed"],
  history: ["Generation History", "history"],
  usage: ["Usage & Cost", "chart-no-axes-column"],
  settings: ["Settings", "settings"],
};
const creativeGroups = {
  Create: [
    "speech",
    "clone",
    "library",
    "editor",
    "writer",
    "stt",
    "translate",
  ],
  Studios: ["podcast", "video", "interview"],
  Workspace: ["projects", "history", "usage"],
};
const groups = {
  Workspace: ["spaces", "plans", "board", "calendar"],
  Studios: ["data", "creative", "video", "tools", "assistant", "rules"],
  Library: ["notes", "research", "learning", "assets"],
  Overview: ["insights", "inbox"],
  "Creative tools": [
    ...creativeGroups.Create,
    "podcast",
    "interview",
    ...creativeGroups.Workspace,
  ],
};
const link = (k, style = "") => btn("go", pages[k][1], pages[k][0], style, k);
const nav = (k) =>
  S.page === k
    ? link(k, "active").replace("<button ", '<button aria-current="page" ')
    : link(k, "ghost");
const all = () => Object.keys(pages).filter((k) => S.views[k]);
const toolPages = () =>
  all().filter((k) =>
    Object.values(creativeGroups).slice(0, 2).flat().includes(k),
  );
S.pages = pages;
S.shell = () => {
  $("nav").innerHTML =
    `<div class="brand"><img src="mark.svg" alt=""><div>Ritik <strong>AI</strong></div></div><nav>${nav("home")}${Object.entries(
      groups,
    )
      .map(([g, ids]) => `<small>${g}</small>${ids.map(nav).join("")}`)
      .join(
        "",
      )}</nav><div class="navfoot">${nav("settings")}<div class="local"><i></i><span>Local workspace</span></div></div>`;
  $("bar").innerHTML =
    `${btn("sidebar", "panel-left", "", "ghost", "", "Toggle sidebar")}<b>${pages[S.page][0]}</b><button class="search" data-do="search" title="Search tools and projects"><span>${icon("search")}Search workspace</span><kbd>Ctrl K</kbd></button><div class="spacer"></div>${btn("quick", "plus", "", "ghost quickTop", "", "Quick create")}<button class="connect ghost"  data-do="connect" title="${S.page === "assistant" ? "Provider settings" : "Sarvam API settings"}"><i class="${S.key ? "" : "offline"}"></i><span>${S.page === "assistant" ? "API settings" : S.key === true ? "Sarvam saved" : S.key ? "Sarvam connected" : "Connect API"}</span></button>${btn("tasks", "activity", S.tasks.length ? String(S.tasks.length) : "", "ghost", "", "Background tasks")}${btn("theme", S.prefs.light ? "moon" : "sun", "", "ghost", "", "Switch theme")}<button class="avatar" title="User preferences" data-do="go" data-arg="settings">${esc((S.prefs.name || "Ritik")[0].toUpperCase())}</button>`;
};
function wave() {
  const c = $("wave");
  if (!c) return;
  const g = c.getContext("2d"),
    w = c.width,
    h = c.height;
  const grad = g.createLinearGradient(0, 0, w, 0);
  [
    "#6d53ff00",
    "#6d53ff88",
    "#ae80ff",
    "#695aff",
    "#4fe1ff",
    "#9080ff",
  ].forEach((color, i) => grad.addColorStop(i / 5, color));
  g.strokeStyle = grad;
  g.lineWidth = 1.65;
  for (let j = 0; j < 104; j++) {
    const t = j / 104;
    g.globalAlpha = 0.16 + 0.52 * Math.pow(Math.cos(t * 7), 8);
    g.beginPath();
    for (let x = 0; x <= w; x += 3) {
      const u = x / w,
        v = u * 11.5 - 1.8 + t * 3.15;
      const y =
        h *
        (0.53 +
          (0.05 + 0.26 * Math.exp(-((u - 0.64) ** 2) / 0.07)) * Math.sin(v) +
          0.105 * Math.sin(16 * u - 4 * t) +
          0.07 * Math.cos(t * 6 + u * 10));
      g.lineTo(x, y);
    }
    g.stroke();
  }
  for (let i = 0; i < 470; i++) {
    let x = ((Math.sin(i * 73) + 1) * w) / 2,
      y = ((Math.sin(i * 33.79) + 1) * h) / 2;
    g.globalAlpha = ((i % 7) * 0.085 * x) / w;
    g.fillStyle = "#bcd5ff";
    g.fillRect(x, y, 2 + (i % 3), 2 + (i % 3));
  }
}
export const month = (r) =>
  new Date(r.created * 1000).toDateString().slice(4, 7) ===
    new Date().toDateString().slice(4, 7) &&
  new Date(r.created * 1000).getFullYear() === new Date().getFullYear();
S.month = month;
const sum = (rows, k) =>
  rows.reduce(
    (n, r) => n + (k === "cost" || r.status === "completed" ? r[k] : 0),
    0,
  );
function stats(rows) {
  return [
    ["audio-lines", "Speech generated", clock(sum(rows, "seconds"))],
    ["type", "Characters", sum(rows, "chars").toLocaleString("en-IN")],
    ["indian-rupee", "Estimated spend", money(sum(rows, "cost"))],
  ]
    .map(([i, l, n]) => `<div class="metric">${icon(i)}${l}<b>${n}</b></div>`)
    .join("");
}
const row = (i, title, sub, actions) =>
  `<div class="row"><span class="tile">${icon(i)}</span><div class="grow"><b>${esc(title)}</b><p>${esc(sub)}</p></div><div class="line">${actions}</div></div>`;
const listing = (records, mini = false) =>
  records
    .map((d) =>
      row(
        pages[d.data.page]?.[1] || "folder",
        d.data.name,
        (d.data.folder ? d.data.folder + " / " : "") + date(d.changed),
        btn(
          "fav",
          "star",
          "",
          d.data.fav ? "gold ghost" : "ghost",
          d.id,
          "Favorite project",
        ) +
          btn("open", "arrow-up-right", "Open", "ghost", d.id) +
          (mini
            ? ""
            : btn(
                "manage",
                "more-horizontal",
                "",
                "ghost",
                d.id,
                "Manage project",
              )),
      ),
    )
    .join("") ||
  empty(
    "folder-open",
    "No projects yet",
    "Start a project to keep scripts, edits and takes together.",
    btn("new", "plus", "Create project", "soft"),
  );
const tools = () => S.prefs.tools || ["speech", "clone", "editor", "video"];
const real = () => projects().filter((x) => x.rev || S.dirty.has(x.id));
let tab = "Projects";
S.views.creative =
  () => `<div class="hero"><canvas id="wave" width="1650" height="470"></canvas><div><small>${icon("sparkles")}Creative workspace</small><h1>Welcome back, ${esc(S.prefs.name || "Ritik")}</h1><p>What would you like to create today?</p><div class="line">${btn("new", "plus", "New project", "primary")}${btn("quick", "chevron-down", "Quick create", "reverse")}</div></div></div>
<div class="head sectionhead"><h2>Quick actions</h2>${btn("custom", "settings-2", "Customize", "ghost")}</div>
${S.quickCards()}<div class="dash"><section><div class="head"><h2>Recent activity</h2>${btn("go", "arrow-right", "View all", "ghost reverse", { Projects: "projects", Audio: "history", Voices: "library" }[tab])}</div>
<div class="tabs">${["Projects", "Audio", "Voices"].map((x) => `<button data-do="tab" data-arg="${x}" class="${x === tab ? "selected" : ""}">${x}</button>`).join("")}</div>
${
  tab === "Projects"
    ? listing(real().slice(0, 3), true)
    : tab === "Audio"
      ? S.takes
          .slice(0, 3)
          .map((t) =>
            row(
              "file-audio",
              t.name,
              date(t.time),
              btn("playFile", "play", "Play", "", t.file),
            ),
          )
          .join("") ||
        empty(
          "headphones",
          "No generated speech",
          "Completed takes will appear here.",
          link("speech"),
        )
      : [...S.library, ...S.voices]
          .slice(0, 3)
          .map((v) => row("mic", v.name, v.language, link("library")))
          .join("") ||
        empty(
          "mic",
          "No voices loaded",
          "Add a recording or connect Sarvam.",
          link("clone"),
        )
}</section>
<section><div class="head"><h2>Usage overview</h2>${btn("go", "arrow-up-right", "", "ghost", "usage", "See usage and cost")}</div><p>${new Date().toLocaleDateString("en-IN", { month: "long", year: "numeric" })}</p>${stats(S.usage.filter(month))}<div class="metric">${icon("hard-drive")}Local storage<b>${bytes(S.storage)}</b></div></section></div>
<div class="line status"><i></i>Local server online · ${S.ffmpeg ? "FFmpeg ready" : "FFmpeg missing"}<div class="spacer"></div>${btn("tasks", "activity", S.tasks.length + " active tasks", "ghost")}${btn("help", "circle-help", "Quick guide", "ghost")}</div>`;
S.init.creative = wave;
S.quickCards = () => `<div class="quick">${tools()
  .map(
    (k, j) =>
      `<button class="quickcard c${j}" data-do="go" data-arg="${k}" title="${pages[k][0]}"><span class="tile">${icon(pages[k][1])}</span><div>${pages[k][0]}<p>${{ speech: "Generate narration", clone: "Create a voice", editor: "Trim and mix audio", video: "Compose a video", writer: "Write a script", library: "Browse voices", stt: "Transcribe media", translate: "Translate text", podcast: "Mix an episode", interview: "Practice answers" }[k]}</p></div>${icon("arrow-up-right")}</button>`,
  )
  .join("")}</div>
`;
S.views.projects = () =>
  head(
    "Projects",
    "Stored on this computer",
    btn("import", "upload", "Import") +
      btn("new", "plus", "New project", "primary"),
  ) +
  `<section><input id="filter" placeholder="Search projects or folders" aria-label="Search projects"><div id="list">${listing(real().sort((a, b) => !!b.data.fav - !!a.data.fav))}</div></section>`;
S.init.projects = () => {
  $("filter").oninput = () => {
    $("list").innerHTML = listing(
      real().filter((d) =>
        (d.data.name + " " + (d.data.folder || ""))
          .toLowerCase()
          .includes(val("filter").toLowerCase()),
      ),
    );
  };
};
const lookup = (id) => S.docs.find((d) => d.id === id);
function palette(quick = false) {
  modal(
    quick ? "Quick create" : "Search workspace",
    `<input id="query" placeholder="Find a provider, page, task, note or project…" aria-label="Search"><div id="results"></div>`,
  );
  const q = $("query");
  let delay;
  q.oninput = () => {
    clearTimeout(delay);
    const match = (x) => x.toLowerCase().includes(q.value.toLowerCase());
    $("results").innerHTML =
      (!quick && q.value.trim()
        ? Object.keys(S.accounts?.hosts || {})
            .filter((p) => providerMatch(p, q.value))
            .map((p) =>
              btn(
                "openProvider",
                "plug",
                p +
                  " · " +
                  (S.accounts.saved[p] ? "Saved provider" : "Provider"),
                "ghost",
                p,
              ),
            )
            .join("")
        : "") +
        (quick ? toolPages() : all())
          .filter((k) => match(pages[k][0]))
          .map((k) => link(k, "ghost"))
          .join("") +
        (quick
          ? ""
          : real()
              .filter((d) => match(d.data.name))
              .map((d) => btn("open", "folder", d.data.name, "ghost", d.id))
              .join("")) || "<p>No results</p>";
    const term = q.value.trim();
    if (term && !quick)
      delay = setTimeout(
        () =>
          run(async () => {
            const result = await api("work", {
              op: "search",
              space: S.prefs.space || 1,
              term,
            });
            if (
              $("query") !== q ||
              q.value.trim() !== term ||
              !result.rows.length
            )
              return;
            if (!$("results").querySelector("button"))
              $("results").textContent = "";
            $("results").insertAdjacentHTML(
              "beforeend",
              result.rows
                .map((x) =>
                  btn(
                    "wJump",
                    "file-text",
                    x.title + " · " + x.kind,
                    "ghost",
                    x.id,
                  ),
                )
                .join(""),
            );
          }),
        180,
      );
  };
  q.onkeydown = (e) => {
    if (e.key === "Enter") $("results").querySelector("button")?.click();
  };
  q.oninput();
  q.focus();
}
Object.assign(S.actions, {
  sidebar() {
    if (innerWidth < 801) document.body.classList.toggle("menu");
    else {
      S.prefs.small = !S.prefs.small;
      dirty("prefs");
      document.body.classList.toggle("small", S.prefs.small);
    }
  },
  theme() {
    S.prefs.light = !S.prefs.light;
    dirty("prefs");
    document.body.classList.toggle("light", S.prefs.light);
    S.shell();
  },
  tab(t) {
    tab = t;
    render();
  },
  openProvider(p) {
    S.openChatProvider = p;
    go("assistant");
  },
  search: () => palette(),
  quick: () => palette(true),
  tasks() {
    modal(
      "Background tasks",
      S.tasks.map((t) => `<p>${esc(t.name)}</p>`).join("") +
        (S.queuePanel?.() || "") || "<p>No pending tasks.</p>",
    );
  },
  help() {
    modal(
      "Studio guide",
      "<p>Use Ctrl K to find a tool, Ctrl S to save, Alt V for the voice selector, and Space outside a field to play audio. Add a reference in Voice Cloning, then choose it in Text to Speech. Check your permission and review the estimate before sending anything to Sarvam.</p><p>Everything in Projects stays on this computer. Export a backup before removing local files.</p>",
    );
  },
  custom() {
    modal(
      "Favorite tools",
      tools()
        .map(
          (k, j) =>
            `<label>Shortcut ${j + 1}<select id="fav${j}">${opt(Object.fromEntries(toolPages().map((x) => [x, pages[x][0]])), k)}</select></label>`,
        )
        .join(""),
      "Save",
      () => {
        const list = tools().map((_, j) => val("fav" + j));
        if (new Set(list).size !== 4)
          throw Error("Choose four different tools.");
        S.prefs.tools = list;
        dirty("prefs");
        render();
      },
    );
  },
  new() {
    modal(
      "New project",
      '<label>Project name<input id="title" maxlength="80" placeholder="Untitled project"></label><label>Folder<input id="folder" maxlength="60" placeholder="Optional"></label><label>Start with<select id="start">' +
        opt(
          Object.fromEntries(
            toolPages()
              .filter((x) => x !== "library")
              .map((k) => [k, pages[k][0]]),
          ),
          "speech",
        ) +
        "</select></label>",
      "Create project",
      async () => {
        await flush();
        newProject(val("title").trim() || "Untitled project", {
          folder: val("folder"),
          page: val("start"),
        });
        remember();
        await flush();
        go(project().page);
      },
    );
  },
  async open(id) {
    await flush();
    S.project = lookup(id);
    remember();
    go(toolPages().includes(project().page) ? project().page : "speech");
  },
  fav(id) {
    const d = lookup(id);
    d.data.fav = !d.data.fav;
    dirty(id);
    render();
  },
  manage(id) {
    const d = lookup(id);
    modal(
      "Manage project",
      `<label>Name<input id="title" maxlength="80" value="${esc(d.data.name)}"></label><label>Folder<input id="folder" value="${esc(d.data.folder)}"></label><div class="line">${btn("duplicate", "copy", "Duplicate", "", id)}${btn("versions", "history", "Versions", "", id)}${btn("backup", "download", "Backup", "", id)}${btn("delete", "trash-2", "Delete", "danger", id)}</div>`,
      "Save",
      () => {
        d.data.name = val("title").trim() || d.data.name;
        d.data.folder = val("folder");
        dirty(id);
        render();
      },
    );
  },
  duplicate(id) {
    const d = lookup(id);
    newProject(d.data.name + " copy", structuredClone(d.data));
    remember();
    S.actions.close();
    render();
  },
  async versions(id) {
    await flush();
    const { versions } = await api("versions", { id });
    S.versions = versions;
    modal(
      "Restore a draft",
      versions
        .map((d, i) =>
          row(
            "history",
            "Revision " + d.rev,
            date(d.changed),
            btn("restore", "rotate-ccw", "Restore", "", i),
          ),
        )
        .join("") || "<p>No previous drafts yet.</p>",
    );
  },
  restore(i) {
    if (S.tasks.length)
      throw Error("Wait for active tasks before restoring a project.");
    const v = S.versions[i];
    ask(
      "Restore revision " + v.rev + "?",
      "The current draft will be in version history.",
      "Restore",
      () => {
        lookup(v.id).data = v.data;
        dirty(v.id);
        render();
      },
    );
  },
  delete(id) {
    if (S.tasks.length)
      throw Error("Wait for active tasks before deleting a project.");
    ask(
      "Delete project?",
      "This permanently removes the project and its drafts. Generated takes are retained in History.",
      "Delete",
      async () => {
        await flush();
        const d = lookup(id);
        await api("delete", { id, rev: d.rev });
        S.docs.splice(S.docs.indexOf(d), 1);
        if (S.project === d) {
          S.project = projects()[0] || {
            id: crypto.randomUUID(),
            data: { name: "Untitled project" },
            rev: 0,
            changed: Date.now() / 1000,
          };
          if (!S.project.rev) S.docs.push(S.project);
          remember();
        }
        render();
      },
    );
  },
});
document.addEventListener("keydown", (e) => {
  if ($("modal").open) {
    if ((e.ctrlKey || e.metaKey) && e.key === "s" && $("wForm")) {
      e.preventDefault();
      $("modal").querySelector("[data-do=accept]")?.click();
    }
    return;
  }
  if (e.ctrlKey || e.metaKey) {
    if (e.key === "k") {
      e.preventDefault();
      palette();
    }
    if (e.key === "s") {
      e.preventDefault();
      if (!S.workPages.includes(S.page)) dirty();
      run(async () => {
        await flush();
        toast("Saved locally");
      });
    }
  }
  if (e.altKey && e.key.toLowerCase() === "v") {
    e.preventDefault();
    Promise.resolve(go("speech")).then(() => $("voice")?.focus());
  }
  if (e.key === "Escape") document.body.classList.remove("menu");
  if (e.code === "Space" && e.target.matches("body,main")) {
    e.preventDefault();
    run(() => S.actions.play());
  }
});
async function start() {
  await boot();
  await Promise.all(
    ["player", "projects", "provider", "workspace"].map(
      (name) => import("./" + name + ".js"),
    ),
  );
  S.actions.editFile = async (file) => {
    await import("./editor.js");
    return S.actions.editFile(file);
  };
  if (project().queue) await import("./voice.js");
  S.lazy = {
    speech: "voice",
    clone: "voice",
    library: "voice",
    editor: "editor",
    writer: "writing",
    stt: "writing",
    translate: "writing",
    interview: "writing",
    podcast: "video",
    video: "video",
  };
  for (const key of Object.keys(S.lazy))
    S.views[key] ??= () => '<div class="skeleton"></div>';
  if (location.pathname === "/chat") S.page = "assistant";
  render();
}
start().catch((e) => {
  $("main").textContent = "Could not load studio. " + e.message;
  console.error(e);
});
