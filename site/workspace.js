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
  dirty,
  flush,
  projects,
  run,
  val,
  bytes,
  money,
  media,
  download,
  choose,
} from "./core.js";
export const W = {
  view: "List",
  project: 0,
  filter: "",
  sort: "Due",
  status: "All",
  phase: "",
  boardPage: 0,
  showArchive: false,
  period: "Month",
  anchor: "",
  page: 0,
};
const modules = {
  home: "planning",
  spaces: "planning",
  plans: "planning",
  board: "planning",
  calendar: "planning",
  data: "engineering",
  assets: "resources",
  notes: "resources",
  research: "resources",
  learning: "resources",
  rules: "resources",
  assistant: "chat",
  insights: "resources",
  inbox: "resources",
  tools: "directory",
};
S.workPages = Object.keys(modules);
const updates =
  typeof BroadcastChannel === "function"
    ? new BroadcastChannel("studio-planning-v1")
    : null;
const writes = new Set([
  "save",
  "model-key",
  "model-link",
  "model-remove",
  "batch",
  "timer",
  "space",
  "delete",
  "duplicate",
  "seen",
  "move-occurrence",
  "reschedule",
  "import",
  "run",
  "approve-render",
  "discard",
]);
export async function call(op, data = {}) {
  const space = S.prefs.space || 1;
  const result = await api("work", { space, op, ...data });
  if (writes.has(op)) updates?.postMessage(space);
  return result;
}

// Tabs share only the changed workspace ID. Never replace an open editor or
// selections, and fetch authoritative rows again after a successful write.
let pendingSpace = null,
  updateTimer;
function applyPending() {
  if (pendingSpace == null || document.hidden || $("modal").open) return;
  if (pendingSpace !== W.space?.id || !S.workPages.includes(S.page)) {
    pendingSpace = null;
    return;
  }
  if (
    ![
      "home",
      "board",
      "calendar",
      "plans",
      "spaces",
      "inbox",
      "insights",
    ].includes(S.page) ||
    document.querySelector(
      "#workspace .bulk:checked, #workspace input:focus, #workspace textarea:focus, #workspace select:focus",
    )
  ) {
    toast("Workspace changed in another tab. Reopen the view to refresh.");
    pendingSpace = null;
    return;
  }
  pendingSpace = null;
  refresh();
}
if (updates) {
  updates.onmessage = ({ data }) => {
    if (data !== W.space?.id) return;
    pendingSpace = data;
    clearTimeout(updateTimer);
    updateTimer = setTimeout(applyPending, 100);
  };
  document.addEventListener("visibilitychange", applyPending);
  $("modal").addEventListener("close", applyPending);
}
let cursor;
function readSnapshot(range = {}) {
  const id = S.prefs.space || 1;
  return call("read", {
    ...range,
    cursor: W.space?.id === id ? cursor : undefined,
  });
}
function commitSnapshot(data) {
  const {
    cursor: next,
    incremental,
    removedItems,
    removedSessions,
    items,
    sessions,
    ...other
  } = data;
  if (!incremental) {
    W.items = items;
    W.index = new Map(items.map((x) => [x.id, x]));
    W.sessions = sessions;
  } else {
    if (items.length || removedItems.length) {
      for (const id of removedItems) W.index.delete(id);
      for (const item of items) W.index.set(item.id, item);
      W.items = Array.from(W.index.values()).sort(
        (a, b) => b.changed - a.changed || a.id - b.id,
      );
    }
    if (sessions.length || removedSessions.length) {
      const byId = new Map(W.sessions.map((x) => [x.id, x]));
      for (const id of removedSessions) byId.delete(id);
      for (const session of sessions) byId.set(session.id, session);
      W.sessions = Array.from(byId.values()).sort((a, b) => b.id - a.id);
    }
  }
  Object.assign(W, other);
  cursor = next;
}
export const rows = (kind) =>
  W.items.filter(
    (x) =>
      !x.archived &&
      (!x.project || !find(x.project)?.archived) &&
      (!kind || x.kind === kind),
  );
export const find = (id) => W.index?.get(+id);
export const tasks = () =>
  rows().filter((x) =>
    ["task", "milestone", "bug", "study", "goal", "habit"].includes(x.kind),
  );
export function phaseNames(id) {
  const project = find(id);
  return [
    ...new Set(
      [
        ...(project?.meta.phases || "").split("\n"),
        project?.meta.phase,
        ...tasks()
          .filter((x) => id === x.project)
          .map((x) => x.meta.phase),
      ]
        .filter(Boolean)
        .map((s) => s.trim())
        .filter(Boolean),
    ),
  ];
}
export const done = (x) => x.status === "Done";
export const percent = (list) =>
  list.length ? Math.round((100 * list.filter(done).length) / list.length) : 0;
export const now = () => Date.now() / 1000;
const zoneFormats = new Map();
export function local(t = now(), zone = W.space.zone) {
  if (!zoneFormats.has(zone))
    zoneFormats.set(
      zone,
      new Intl.DateTimeFormat("en-GB", {
        timeZone: zone,
        year: "numeric",
        month: "2-digit",
        day: "2-digit",
        hour: "2-digit",
        minute: "2-digit",
        hourCycle: "h23",
      }),
    );
  const parts = Object.fromEntries(
    zoneFormats
      .get(zone)
      .formatToParts(new Date(t * 1000))
      .map((x) => [x.type, x.value]),
  );
  return (
    parts.year +
    "-" +
    parts.month +
    "-" +
    parts.day +
    "T" +
    parts.hour +
    ":" +
    parts.minute
  );
}
export const day = (t) => local(t).slice(0, 10);
export const offset = (d, n) =>
  new Date(Date.parse(d + "T12:00:00Z") + n * 86400000)
    .toISOString()
    .slice(0, 10);
export const stamp = (t) =>
  t
    ? new Date(t * 1000).toLocaleString("en-GB", {
        timeZone: W.space.zone,
        day: "numeric",
        month: "short",
        hour: "2-digit",
        minute: "2-digit",
      })
    : "Unscheduled";
export const link = (k, t = S.pages[k][0], cls = "ghost") =>
  btn("go", S.pages[k][1], t, cls, k);
export const action = (kind, label = "Add " + kind, cls = "primary") =>
  btn("wNew", "plus", label, cls, kind);
export const blank = (title, hint, cta = "") =>
  empty("folder-open", title, hint, cta);
export const label = (title, sub, actions = "", i = "file-text") =>
  `<div class="row"><span class="tile">${icon(i)}</span><div class="grow"><b>${esc(title)}</b><p>${esc(sub)}</p></div><div class="line">${actions}</div></div>`;
export const control = (k, title, type = "text", v = "", extra = "") =>
  `<label>${esc(title)}${typeof type === "object" ? `<select id="w_${k}" ${extra}>${opt(type, v)}</select>` : type === "area" ? `<textarea id="w_${k}" ${extra}>${esc(v)}</textarea>` : `<input id="w_${k}" type="${type}" value="${esc(v)}" ${extra}>`}</label>`;
export const fields = (defs, data) =>
  defs
    .map(([key, name, type = "text", def = "", extra = ""]) =>
      control(key, name, type, data[key] ?? def, extra),
    )
    .join("");
export const options = (list, first = "None") =>
  Object.fromEntries([["", first], ...list.map((x) => [x.id, x.title])]);
export const jsonFile = (data, name) =>
  download(
    new Blob([JSON.stringify(data, null, 2)], { type: "application/json" }),
    name + ".json",
  );
export const external = (url, title = "Open") =>
  /^https:\/\//i.test(url)
    ? `<a class="out" target="_blank" rel="noopener noreferrer" referrerpolicy="no-referrer" href="${esc(url)}">${esc(title)} ${icon("arrow-up-right")}</a>`
    : "";
export const repeat = ["once", "daily", "weekly", "monthly"];
const standard = ["To do", "In progress", "Blocked", "Done"];
const scheduled = [
  "event",
  "task",
  "bug",
  "study",
  "goal",
  "habit",
  "milestone",
  "rule",
];
export const statusList = (x) => [
  ...new Set(
    [
      ...standard,
      ...(find(x.project)?.meta.statuses || "")
        .split(",")
        .map((x) => x.trim())
        .filter(Boolean),
      x.status,
    ].filter(Boolean),
  ),
];
export const editBtn = (x) => btn("wEdit", "square-pen", "Edit", "ghost", x.id);
export const listRow = (x) =>
  label(
    x.title,
    [x.kind, x.status, find(x.project)?.title, x.due ? stamp(x.due) : ""]
      .filter(Boolean)
      .join(" · "),
    external(x.meta.url || "") + editBtn(x),
  );
export const elapsed = (s) =>
  Math.max(
    0,
    Math.round((s.end || Math.min(now(), s.target || now())) - s.start),
  );
export const duration = (x) =>
  W.sessions.filter((s) => s.item === x.id).reduce((n, s) => n + elapsed(s), 0);
export const clock = (n) =>
  [Math.floor(n / 3600), Math.floor(n / 60) % 60, Math.floor(n) % 60]
    .map((x) => String(x).padStart(2, "0"))
    .join(":");
export const timerButton = (id = "") =>
  btn(
    "wTimer",
    "clock-3",
    W.sessions.some((x) => !x.end) ? "View timer" : "Start focus",
    "",
    id,
  );
let seq = 0;
export async function load() {
  const n = ++seq,
    page = S.page,
    root = $("workspace");
  if (!root || !modules[page]) return;
  const range =
    W.anchor && page === "calendar"
      ? { from: offset(W.anchor, -50), to: offset(W.anchor, 65) }
      : {};
  try {
    const [data, m] = await Promise.all([
      readSnapshot(range),
      import("./" + modules[page] + ".js"),
    ]);
    if (n !== seq || !root.isConnected) return;
    commitSnapshot(data);
    if (!find(W.project) || find(W.project)?.archived) W.project = 0;
    const html = await m.view(page);
    if (n !== seq || !root.isConnected) return;
    S.dispose?.();
    S.dispose = null;
    root.innerHTML = html;
    m.init?.(page);
    root.querySelectorAll("[data-edit]").forEach(
      (el) =>
        (el.oncontextmenu = (e) => {
          e.preventDefault();
          edit(find(el.dataset.edit));
        }),
    );
    const active = W.sessions.find((x) => !x.end);
    const badge = $("nav").querySelector('[data-arg="inbox"] span');
    const unread = W.notices.filter((x) => !x.seen).length;
    if (badge)
      badge.textContent = "Notifications" + (unread ? " · " + unread : "");
    const tick = () => {
      if ($("wClock") && active)
        $("wClock").textContent = clock(
          active.target ? Math.max(0, active.target - now()) : elapsed(active),
        );
    };
    tick();
    if (active) {
      if (!$("wClock"))
        root.insertAdjacentHTML(
          "afterbegin",
          `<div class="line"><b id="wClock"></b>${esc(active.mode)} ${timerButton()}</div>`,
        );
      tick();
      const interval = setInterval(() => {
        tick();
        if (active.target && now() >= active.target) {
          clearInterval(interval);
          run(async () => {
            await call("timer", { stop: true });
            toast(active.mode + " finished");
            if (!$("modal").open) refresh();
          });
        }
      }, 1000);
      const disposePage = S.dispose;
      S.dispose = () => {
        disposePage?.();
        clearInterval(interval);
      };
    }
  } catch (e) {
    if (root.isConnected)
      root.innerHTML = blank(
        "Could not load this view",
        e.message,
        btn("wReload", "refresh-cw", "Retry"),
      );
  }
}
for (const key of S.workPages) {
  S.views[key] = () =>
    '<div id="workspace"><div class="skeleton" role="status" aria-label="Loading workspace"></div></div>';
  S.init[key] = load;
}
export function refresh() {
  if (S.workPages.includes(S.page)) render();
}
export async function change(op, data) {
  const result = await call(op, data);
  refresh();
  return result;
}
export async function patch(x, fields) {
  return change("save", { item: { id: x.id, rev: x.rev, ...fields } });
}
export async function edit(x) {
  const k = x.kind,
    meta = x.meta || {},
    existing = !!x.id,
    task = scheduled.includes(k),
    project = k === "project",
    rule = k === "rule";
  const defs = [["title", "Title", "text", "", "required maxlength=180"]];
  if (!project)
    defs.push(["project", "Project", options(rows("project"), "No project")]);
  const status = rule
    ? ["Disabled", "Enabled"]
    : k === "run"
      ? ["Pending", "Running", "Failed", "Done"]
      : project
        ? "text"
        : statusList(x);
  defs.push(
    [
      "status",
      project ? "Project status · Done marks complete" : "Status",
      status,
      project ? "Active" : rule ? "Disabled" : "To do",
    ],
    ["priority", "Priority", ["Low", "Normal", "High", "Urgent"], "Normal"],
  );
  if (task || project)
    defs.push(
      ["start", "Start · " + W.space.zone, "datetime-local"],
      ...(rule
        ? []
        : [
            ["due", k === "event" ? "End" : "Deadline", "datetime-local"],
            ["estimate", "Estimate in minutes", "number", 0, "min=0"],
          ]),
    );
  const extra = [["tags", "Labels · comma separated"]];
  if (project) {
    extra.push(
      ["statuses", "Additional task statuses · comma separated"],
      ["phase", "Current phase", "text", "", "maxlength=80"],
      [
        "phases",
        "Project phases · one per line in order",
        "area",
        "",
        "maxlength=4050 rows=3",
      ],
      [
        "creative",
        "Creative project",
        options(
          projects()
            .filter((d) => d.rev)
            .map((d) => ({ id: d.id, title: d.data.name })),
        ),
      ],
    );
    if (!existing)
      extra.push([
        "template",
        "Template",
        ["Blank", "Product launch", "Data engineering", "Study plan"],
      ]);
  }
  if (task && !rule && k !== "event")
    extra.push([
      "phase",
      "Project phase",
      "text",
      "",
      "maxlength=80 list=phaseNames",
    ]);
  if (task)
    extra.push(
      ["repeat", "Repeat", repeat],
      ["lead", "Reminder minutes before", "number", 0, "min=0 max=43200"],
    );
  if (k === "event")
    extra.push(
      ["span", "Duration", ["Timed", "All day"]],
      ["location", "Location", "text", "", "maxlength=500"],
      [
        "interval",
        "Repeat every · units above",
        "number",
        1,
        "min=1 max=365 required",
      ],
      ["repeatCount", "Number of occurrences", "number", "", "min=1 max=5000"],
      ["repeatUntil", "Or repeat through", "date"],
      [
        "monthMode",
        "Shorter months",
        { clamp: "Use the last day", skip: "Skip that month" },
      ],
      [
        "skipDates",
        "Skip dates · YYYY-MM-DD, …" +
          (meta.zone && meta.zone !== W.space.zone ? " · " + meta.zone : ""),
        "text",
        "",
        "maxlength=5000",
      ],
    );
  if (rule)
    extra.push(
      [
        "trigger",
        "When",
        [
          "Task created",
          "Task completed",
          "Project changed",
          "Deadline",
          "Scheduled",
          "Pipeline completed",
          "File uploaded",
          "Tool discovered",
          ...(S.integrations.incoming || meta.trigger === "Webhook received"
            ? ["Webhook received"]
            : []),
        ],
      ],
      [
        "action",
        "Then",
        [
          "Notify",
          "Create task",
          "Write report",
          "Daily summary",
          "Raise priority",
          "Record project progress",
          "Review render",
          ...(S.integrations.google || meta.action === "Review calendar import"
            ? ["Review calendar import"]
            : []),
          ...(S.integrations.n8n || meta.action === "Review webhook"
            ? ["Review webhook"]
            : []),
        ],
      ],
    );
  if (rule)
    extra.push(
      [
        "targetTask",
        "Task to raise to High",
        options(rows("task").filter((t) => !done(t))),
      ],
      [
        "preset",
        "Video preset · save in Video Studio",
        options((await api("render", { op: "presets" })).rows),
      ],
    );
  if (["study", "habit", "goal"].includes(k))
    extra.push(
      ["course", "Course or roadmap"],
      [
        "unit",
        "Learning activity",
        [
          "Chapter",
          "Course",
          "Practice",
          "Interview prep",
          "Revision",
          "Certification",
          "Project",
          "Routine",
        ],
      ],
      ["skill", "Skill or certification"],
      ["credential", "Certificate issuer or credential ID"],
      ["target", "Daily target"],
      ["interval", "Review interval in days", "number", 1, "min=1 max=365"],
    );
  if (["note", "research", "decision", "risk"].includes(k))
    extra.push(
      [
        "category",
        "Document type",
        [
          "Markdown",
          "Wiki",
          "Paper",
          "Bookmark",
          "SQL",
          "Python",
          "PySpark",
          "dbt",
          "Architecture",
          "PDF reference",
          "Interview",
          "Certification",
        ],
      ],
      ["citation", "Citation or source"],
      [
        "related",
        "Linked document",
        options(
          rows().filter(
            (r) =>
              ["research", "note", "decision"].includes(r.kind) &&
              r.id !== x.id,
          ),
        ),
      ],
    );
  if (
    ["dataset", "pipeline", "stage", "run", "source", "repository"].includes(k)
  ) {
    const de = await import("./engineering.js");
    extra.push(...de.defs(k, x));
  }
  extra.push(
    ["url", "External link · HTTPS", "url"],
    [
      "file",
      "Local media",
      options(
        (await call("assets")).rows.map((r) => ({
          id: r.file,
          title: r.title + " · " + r.kind,
        })),
      ),
    ],
  );
  const notebook = ["note", "research", "decision", "risk"].includes(k)
    ? await import("./notebook.js")
    : null;
  const linked = !project && !rule;
  const model = {
    ...x,
    start: x.start ? local(x.start) : "",
    due: x.due ? local(x.due) : "",
  };
  const details = existing
    ? `<hr><div class="line">${btn("wVersions", "history", "Versions", "", x.id)}${btn("wCopy", "copy", "Duplicate", "", x.id)}${btn("wArchive", x.archived ? "archive-restore" : "archive", x.archived ? "Restore" : "Archive", "", x.id)}${btn("wExport", "download", "Export", "", x.id)}${x.archived ? btn("wDelete", "trash", "Delete", "danger", x.id) : ""}</div>`
    : "";
  modal(
    (existing ? "Edit " : "New ") + k,
    `<form id="wForm" class="formGrid">${fields(defs, model)}${linked ? '<label>Parent<select id="w_parent"></select></label><label>Dependencies · use Ctrl to select several<select multiple id="w_deps"></select></label>' : ""}${fields(extra, { ...meta })}<div class="wide">${notebook?.toolbar() || ""}${control("body", rule ? "Message or title · {title} inserts the trigger name" : "Notes · Markdown", "area", x.body || "", "rows=5 maxlength=100000")}${task && !rule ? control("checklist", "Checklist · indent subtasks, one per line", "area", meta.checklist || "", "rows=3") : ""}</div></form>${details}`,
    "Save",
    async () => {
      if (!$("wForm").reportValidity())
        throw Error("Check the highlighted fields.");
      if (val("w_body").length > 100000)
        throw Error("Keep notes under 100,000 characters.");
      const collect = (list) =>
        Object.fromEntries(list.map(([key]) => [key, val("w_" + key)]));
      const item = {
        ...x,
        ...collect(defs),
        meta: { ...meta, ...collect(extra) },
        body: val("w_body"),
      };
      if ($("w_checklist")) item.meta.checklist = val("w_checklist");
      if (linked) {
        item.parent = +val("w_parent") || null;
        item.deps = [...$("w_deps").selectedOptions].map((o) => +o.value);
      }
      item.project = +item.project || null;

      if (k === "event" && item.start && item.due) {
        const allDay = item.meta.span === "All day";
        const begin = item.start + (allDay ? "T00:00" : "");
        const end = item.due + (allDay ? "T00:00" : "");
        const conflict = W.occurrences.some(
          (o) =>
            o.id !== x.id &&
            o.end > o.at &&
            local(o.at) < end &&
            local(o.end) > begin,
        );
        if (conflict && !confirm("This overlaps another event. Save anyway?"))
          throw Error("Choose another time.");
        if (existing && begin === model.start && end === model.due) {
          item.start = x.start;
          item.due = x.due;
        }
      }
      let template = [];
      if (project && !existing) {
        if (item.meta.template === "Data engineering")
          template = (await import("./engineering.js")).lifecycle;
        if (item.meta.template === "Product launch")
          template = ["Define scope", "Build", "Test", "Release"];
        if (item.meta.template === "Study plan")
          template = ["Set learning goals", "Practice", "Review"];
      }
      const result = await call("save", { item, template });
      if (project && !existing) W.project = result.id;
      refresh();
    },
  );
  $("wForm")
    .querySelectorAll("button")
    .forEach((b) => (b.type = "button"));
  notebook?.install();
  if (k === "event") {
    const start = $("w_start"),
      end = $("w_due");
    const repeatOptions = () => {
      const rule = val("w_repeat");
      for (const key of [
        "interval",
        "repeatCount",
        "repeatUntil",
        "skipDates",
        "monthMode",
      ]) {
        const element = $("w_" + key);
        element.disabled = element.closest("label").hidden =
          rule === "once" || (key === "monthMode" && rule !== "monthly");
      }
      $("w_interval").parentNode.firstChild.textContent =
        "Repeat every " +
        ({ daily: "(days)", weekly: "(weeks)", monthly: "(months)" }[rule] ||
          "");
    };
    $("w_repeat").onchange = repeatOptions;
    repeatOptions();
    const ensureEnd = () => {
      if (start.type === "date" && start.value && end.value <= start.value)
        end.value = offset(start.value, 1);
    };
    const times = [W.space.hours.slice(0, 5), W.space.hours.slice(6)];
    const duration = () => {
      const all = val("w_span") === "All day";
      [start, end].forEach((input, i) => {
        const date = input.value.slice(0, 10);
        if (input.value.length > 10) times[i] = input.value.slice(11);
        input.type = all ? "date" : "datetime-local";
        input.required = true;
        input.value = date && !all ? date + "T" + times[i] : date;
      });
      end.parentNode.firstChild.textContent = all
        ? "End · first day after"
        : "End";
      ensureEnd();
    };
    $("w_span").onchange = duration;
    start.onchange = ensureEnd;
    duration();
  }
  $("wForm").onsubmit = (e) => {
    e.preventDefault();
    $("modal").querySelector("[data-do=accept]").click();
  };
  if (linked) {
    if ($("w_phase"))
      $("w_phase").insertAdjacentHTML(
        "afterend",
        '<datalist id="phaseNames"></datalist>',
      );
    const populate = () => {
      if ($("phaseNames"))
        $("phaseNames").innerHTML = phaseNames(+val("w_project") || null)
          .map((name) => '<option value="' + esc(name) + '"></option>')
          .join("");
      if (task && !rule && k !== "event") {
        const old = val("w_status");
        $("w_status").innerHTML = opt(
          statusList({ project: +val("w_project"), status: old }),
          old,
        );
      }
      const list = rows().filter(
        (r) =>
          r.id !== x.id &&
          r.kind !== "project" &&
          +(r.project || 0) === +val("w_project"),
      );
      $("w_parent").innerHTML = opt(options(list), x.parent || "");
      $("w_deps").innerHTML = list
        .map(
          (r) =>
            `<option value="${r.id}" ${x.deps?.includes(r.id) ? "selected" : ""}>${esc(r.title)}</option>`,
        )
        .join("");
    };
    $("w_project").onchange = populate;
    populate();
  }
  if (rule) {
    const toggle = () => {
      $("w_targetTask").closest("label").hidden =
        val("w_action") !== "Raise priority";
      $("w_preset").closest("label").hidden =
        val("w_action") !== "Review render";
    };
    $("w_action").onchange = toggle;
    toggle();
  }
  $("w_title").focus();
}
Object.assign(S.actions, {
  wReload: refresh,
  wNew: (k) =>
    edit({ kind: k, project: k === "project" ? null : W.project || null }),
  wEdit: (id) => edit(find(id)),
  async wJump(id) {
    S.actions.close();
    const n = ++seq;
    const data = await readSnapshot();
    if (n !== seq) return;
    commitSnapshot(data);
    if (!find(id)) throw Error("This record is no longer available.");
    await edit(find(id));
  },
  async wArchive(id) {
    const x = find(id);
    await patch(x, { archived: !x.archived });
    S.actions.close();
  },
  async wCopy(id) {
    await change("duplicate", { id: +id });
    S.actions.close();
  },
  wDelete(id) {
    const x = find(id);
    ask(
      "Permanently delete?",
      x.title + " and its saved versions will be removed.",
      "Delete",
      () => change("delete", { id: x.id, rev: x.rev }),
    );
  },
  wExport(id) {
    const x = find(id);
    jsonFile([x, ...W.items.filter((y) => y.project === x.id)], x.title);
  },
  async wVersions(id) {
    const { rows } = await call("versions", { id: +id });
    modal(
      "Version history",
      rows
        .map((x, i) =>
          label(
            x.title,
            stamp(x.changed) + " · " + x.status,
            i ? btn("wRestore", "rotate-ccw", "Restore", "", i) : "Current",
          ),
        )
        .join(""),
    );
    S.actions.wRestore = (i) =>
      ask("Restore version?", rows[i].title, "Restore", () =>
        patch(find(id), { ...rows[i], rev: find(id).rev }),
      );
  },
  wTimer(id) {
    const active = W.sessions.find((s) => !s.end);
    if (active)
      return ask(
        "Stop " + active.mode + "?",
        clock(elapsed(active)) +
          " logged · " +
          (find(active.item)?.title || "Unassigned"),
        "Stop and save",
        () => change("timer", { stop: true }),
      );
    modal(
      "Start focus",
      control("focus", "Task", options(tasks()), id) +
        control("mode", "Mode", ["Pomodoro", "Stopwatch", "Countdown"]) +
        control(
          "minutes",
          "Minutes · ignored for stopwatch",
          "number",
          25,
          "min=1 max=1440",
        ),
      "Start",
      () =>
        change("timer", {
          mode: val("w_mode"),
          item: +val("w_focus"),
          minutes: val("w_minutes"),
        }),
    );
  },
});
