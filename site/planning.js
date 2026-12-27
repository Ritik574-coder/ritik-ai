import {
  S,
  api,
  ask,
  $,
  esc,
  icon,
  btn,
  opt,
  head,
  modal,
  toast,
  go,
  dirty,
  flush,
  projects,
  run,
  val,
  media,
  download,
  choose,
} from "./core.js";
import {
  W,
  call,
  rows,
  find,
  tasks,
  done,
  percent,
  now,
  local,
  day,
  offset,
  stamp,
  link,
  action,
  blank,
  label,
  control,
  external,
  editBtn,
  listRow,
  elapsed,
  duration,
  clock,
  timerButton,
  refresh,
  change,
  patch,
  edit,
  statusList,
  phaseNames,
  jsonFile,
} from "./workspace.js";
const tabs = (name, values, v) =>
  `<div class="tabs">${values.map((t) => `<button data-do="${name}" data-arg="${t}" class="${t === v ? "selected" : ""}">${t}</button>`).join("")}</div>`;
const summary = (name, n, i, target) =>
  `<button class="stat" data-do="go" data-arg="${target}">${icon(i)}<span>${name}</span><b>${n}</b></button>`;
const pending = () =>
  tasks()
    .filter((x) => !done(x))
    .sort((a, b) => (a.due || Infinity) - (b.due || Infinity));
const progress = (x) => {
  const list = tasks().filter((t) => t.project === x.id),
    n = percent(list);
  return `<div class="projectLine"><div class="line spread"><button data-do="wProject" data-arg="${x.id}" class="ghost">${icon("folder-closed")}${esc(x.title)}</button><p>${list.filter(done).length} / ${list.length} · ${n}%</p></div><progress value="${n}" max="100" aria-label="${esc(x.title)}"></progress></div>`;
};
const taskRow = (x, bulk = false) => {
  const late = x.due && x.due < now() && !done(x),
    parent = find(x.parent);
  const checks = (x.meta.checklist || "").split("\n").filter((t) => t.trim());
  return `<div class="row" data-edit="${x.id}">${bulk ? `<input type="checkbox" class="bulk" value="${x.id}" aria-label="Select ${esc(x.title)}">` : ""}${btn("wDone", done(x) ? "circle-check" : "circle-plus", "", done(x) ? "soft" : "ghost", x.id, done(x) ? "Reopen" : "Complete")}<div class="grow"><b>${esc(x.title)}</b><p>${esc([parent?.title || find(x.project)?.title, x.meta.phase, x.priority, x.status, x.meta.tags].filter(Boolean).join(" · "))}</p></div><p class="${late ? "danger" : ""}">${stamp(x.due)}</p>${editBtn(x)}${checks.length ? `<details class="wide"><summary>Checklist · ${checks.filter((t) => t.trim().startsWith("[x]")).length}/${checks.length}</summary>${checks.map((t, i) => `<label style="margin-left:${Math.min(60, (t.length - t.trimStart().length) * 8)}px" class="check"><input type="checkbox" data-check="${x.id}-${i}" ${t.trim().startsWith("[x]") ? "checked" : ""}>${esc(t.trim().replace(/^\\[[ x]\\] */, ""))}</label>`).join("")}</details>` : ""}</div>`;
};
const widgets = [
  "Priorities",
  "Today",
  "Projects",
  "This week",
  "Recent work",
  "Milestones",
  "Automations",
  "AI tools",
];
const ordered = () => S.prefs.widgets || widgets;
const dateTitle = (d, opts) =>
  new Date(d + "T12:00Z").toLocaleDateString("en-GB", {
    timeZone: "UTC",
    ...opts,
  });
function home() {
  const todo = pending(),
    today = day(),
    ps = rows("project"),
    session = W.sessions.find((s) => !s.end);
  const data = {
    Priorities: [
      link("board", "All tasks"),
      todo
        .slice(0, 4)
        .map((x) => taskRow(x))
        .join("") ||
        blank(
          "No open tasks",
          "Add a first task to plan your day.",
          action("task"),
        ),
    ],
    Today: [
      link("calendar", "Calendar"),
      W.occurrences
        .filter((x) => day(x.at) === today && !done(find(x.id)))
        .map((o) =>
          label(find(o.id).title, stamp(o.at), editBtn(find(o.id)), "clock-3"),
        )
        .join("") ||
        blank(
          "Your day is open",
          "Reserve time for focused work.",
          action("event", "Block time", "soft"),
        ),
    ],
    Projects: [
      link("plans", "View all"),
      ps.slice(0, 4).map(progress).join("") ||
        blank(
          "No active projects",
          "Start with a blank project or choose a template.",
          action("project", "New project", "soft"),
        ),
    ],
    "This week": [link("insights", "Analytics"), activity()],
    "Recent work": [
      link("assets", "Files"),
      [
        ...rows()
          .filter((r) => ["note", "research", "dataset"].includes(r.kind))
          .map((r) => ({ t: r.changed, html: () => listRow(r) })),
        ...W.videos.map((r) => ({
          t: r.created,
          html: () => label(r.title, stamp(r.created), link("assets"), "film"),
        })),
        ...S.takes.slice(0, 4).map((r) => ({
          t: r.time,
          html: () =>
            label(
              r.name,
              stamp(r.time),
              btn("playFile", "play", "Play", "ghost", r.file),
              "file-audio",
            ),
        })),
        ...projects()
          .filter((r) => r.rev)
          .slice(0, 3)
          .map((r) => ({
            t: r.changed,
            html: () =>
              label(
                r.data.name,
                stamp(r.changed),
                btn("open", "arrow-up-right", "Open", "ghost", r.id),
                "folder",
              ),
          })),
      ]
        .sort((a, b) => b.t - a.t)
        .slice(0, 4)
        .map((x) => x.html())
        .join("") || "<p>Notes, media and creative projects appear here.</p>",
    ],
    Milestones: [
      action("milestone", "Add", "ghost"),
      todo
        .filter((x) => x.kind === "milestone")
        .slice(0, 4)
        .map((x) => taskRow(x))
        .join("") || "<p>No upcoming milestones.</p>",
    ],
    Automations: [
      link("rules", "View runs"),
      W.runs
        .filter((r) => !["Success", "Cancelled"].includes(r.status))
        .slice(0, 3)
        .map((r) => label(r.detail, r.status + " · " + stamp(r.created)))
        .join("") || "<p>No failed or pending runs in recent history.</p>",
    ],
    "AI tools": [
      link("tools", "Browse"),
      W.recently.map((r) => external(r.url, r.name)).join(" ") ||
        "<p>Recently viewed tools appear here.</p>",
    ],
  };
  return `<div class="hero welcome"><div><small>${esc(W.space.name)} / ${dateTitle(today, { weekday: "long", day: "numeric", month: "long" })}</small><h1>Welcome back, ${esc(S.prefs.name || "Ritik")}</h1><p>${session ? esc(session.mode) + ' · <b id="wClock"></b>' : esc(W.space.zone) + " · " + esc(W.space.hours)}</p></div><div class="line">${timerButton()}${action("task", "New task")}${btn("wWidgets", "settings-2", "", "ghost", "", "Customize dashboard")}</div></div>
 <div class="statGrid">${summary("Active projects", ps.filter((x) => !done(x)).length, "folder", "plans")}${summary("Completed projects", ps.filter(done).length, "circle-check", "plans")}${summary("Open tasks", todo.length, "rows-3", "board")}${summary("Overdue", todo.filter((x) => x.due && x.due < now()).length, "alarm-clock", "board")}</div>
 <div class="line prompt">${icon("sparkles")}<div class="grow"><b>Daily plan</b><p>${esc(todo.length ? "Next by deadline · " + todo[0].title : "Add a task or time block to begin.")}</p></div>${btn("openPlanner", "sparkles", "Plan with AI", "soft")}</div>
 <div class="panes">${ordered()
   .filter((k) => data[k])
   .map(
     (k) =>
       `<section><div class="line spread"><h2>${k}</h2>${data[k][0]}</div>${data[k][1]}</section>`,
   )
   .join(
     "",
   )}</div><div class="head sectionhead"><h2>Creative shortcuts</h2>${btn("custom", "settings-2", "Customize", "ghost")}</div>${S.quickCards()}`;
}
export function activity() {
  const days = Array.from({ length: 7 }, (_, i) => offset(day(), i - 6)),
    nums = days.map(
      (d) =>
        tasks().filter((x) => x.completed && day(x.completed) === d).length,
    );
  return (
    '<div class="chart">' +
    days
      .map(
        (d, i) =>
          `<div><b>${nums[i]}</b><div style="height:${Math.max(2, (82 * nums[i]) / Math.max(...nums, 1))}px"></div><p>${dateTitle(d, { weekday: "short" })}</p></div>`,
      )
      .join("") +
    "</div><p>Tasks completed · last seven days</p>"
  );
}
function spaces() {
  return (
    head(
      "My Workspace",
      "Planning spaces share the creative library and tool catalog.",
      btn("wSpace", "plus", "New workspace", "primary", "new") +
        btn("wSpace", "settings", "Configure"),
    ) +
    `<section>${W.spaces.map((x) => label(x.name, x.zone + " · " + x.hours, x.id === W.space.id ? "Current" : btn("wSwitch", "arrow-right", "Switch", "", x.id), "panels-top-left")).join("")}</section><div class="panes"><section><h2>Recent activity</h2>${
      W.history
        .slice(0, 12)
        .map((x) =>
          label(
            find(x.item)?.title,
            x.action + " · " + stamp(x.created),
            editBtn(find(x.item)),
          ),
        )
        .join("") || "<p>Saved changes appear here.</p>"
    }</section><section><h2>Archive</h2>${
      W.items
        .filter((x) => x.archived)
        .map(listRow)
        .join("") || "<p>Archived records can be restored here.</p>"
    }<hr>${btn("wDump", "download", "Export workspace")}${link("projects", "Creative projects")}</section></div>`
  );
}
const projectPicker = () =>
  `<select id="wProject" aria-label="Filter project">${opt({ 0: "All projects", ...Object.fromEntries(rows("project").map((x) => [x.id, x.title])) }, W.project)}</select>`;
function phaseProgress(project) {
  const names = phaseNames(project.id);
  if (!names.length) return "";
  const grouped = new Map(names.map((x) => [x, []]));
  for (const t of tasks().filter((t) => t.project === project.id)) {
    const key = t.meta.phase?.trim() || "";
    if (!grouped.has(key)) grouped.set(key, []);
    grouped.get(key).push(t);
  }
  return (
    '<details class="phaseStats"><summary>Phase progress</summary>' +
    [...grouped]
      .map(([name, list]) =>
        label(
          name || "Unassigned",
          list.length
            ? list.filter(done).length +
                " of " +
                list.length +
                " complete · " +
                list.reduce((n, t) => n + t.estimate, 0) +
                " min planned · " +
                clock(list.reduce((n, t) => n + duration(t), 0)) +
                " logged"
            : "No scheduled tasks",
          list.length
            ? btn(
                "wPhaseView",
                "rows-3",
                "Show tasks",
                "ghost",
                JSON.stringify([project.id, name]),
              )
            : "",
          "folder-closed",
        ),
      )
      .join("") +
    "</details>"
  );
}
function plans() {
  const p = find(W.project),
    list = rows("project").filter((x) => !p || x === p);
  return (
    head(
      "Project Management",
      W.space.name,
      projectPicker() + action("project", "New project"),
    ) +
    `<div class="panes">${list.map((x) => `<section>${progress(x)}<p>${esc([x.status, x.priority, x.meta.phase, x.meta.tags, stamp(x.due)].filter(Boolean).join(" · "))}</p><pre>${esc(x.body)}</pre>${phaseProgress(x)}<div class="line">${btn("wProject", "rows-3", "Tasks", "soft", x.id)}${editBtn(x)}${x.meta.creative ? btn("open", "audio-waveform", "Studio", "", x.meta.creative) : ""}</div></section>`).join("") || blank("Create your first project", "Use a template to create the initial task list.", action("project"))}</div>
 <section><div class="line spread"><h2>Project records</h2><div class="line">${["risk", "decision", "bug", "milestone", "note"].map((k) => action(k, k, "ghost")).join("")}</div></div>${
   rows()
     .filter(
       (x) =>
         ["risk", "decision", "note", "bug", "milestone"].includes(x.kind) &&
         (!p || x.project === p.id),
     )
     .map(listRow)
     .join("") || "<p>Track decisions, risks and delivery milestones.</p>"
 }</section>`
  );
}
let schedule;
async function board() {
  const phases = W.project
    ? phaseNames(W.project)
    : [
        ...new Set(
          tasks()
            .map((x) => x.meta.phase?.trim())
            .filter(Boolean),
        ),
      ];
  if (W.phase && W.phase !== "-" && !phases.includes(W.phase.slice(1)))
    W.phase = "";
  const phaseOptions = Object.fromEntries([
    ["", "All phases"],
    ["-", "Unassigned"],
    ...phases.map((x) => ["+" + x, x]),
  ]);
  let list = tasks().filter(
    (x) =>
      (!W.project || x.project === W.project) &&
      (W.status === "All" || x.status === W.status) &&
      (!W.phase || (x.meta.phase?.trim() || "") === W.phase.slice(1)) &&
      [x.title, x.body, x.meta.tags, x.kind, x.meta.phase]
        .join(" ")
        .toLowerCase()
        .includes(W.filter.toLowerCase()),
  );
  const rank = { Urgent: 0, High: 1, Normal: 2, Low: 3 };
  list.sort((a, b) =>
    W.sort === "Name"
      ? a.title.localeCompare(b.title)
      : W.sort === "Priority"
        ? rank[a.priority] - rank[b.priority]
        : (a.due || Infinity) - (b.due || Infinity),
  );
  const statuses = [
    ...new Set([
      ...statusList({ project: W.project }),
      ...tasks().map((x) => x.status),
    ]),
  ];
  if (["Gantt", "Timeline"].includes(W.view) && list.length) {
    schedule ??= await import("./schedule.js");
    if (W.view === "Timeline") list = schedule.entries(list);
  }
  const total = list.length,
    pages = Math.ceil(total / 80),
    paged = ["List", "Table", "Timeline", "Gantt"].includes(W.view);
  W.boardPage = Math.max(0, Math.min(pages - 1, W.boardPage || 0));
  if (W.view === "Gantt")
    list.sort(
      (a, b) =>
        Number(a.start == null && a.due == null) -
        Number(b.start == null && b.due == null),
    );
  if (paged) list = list.slice(W.boardPage * 80, (W.boardPage + 1) * 80);
  let body = "";
  if (W.view === "List")
    body =
      `<div class="line">${btn("wAssignPhase", "folder-closed", "Set phase")}${btn("wBulk", "check", "Complete selected")}${btn("wBulk", "archive", "Archive selected", "", "archive")}</div>` +
      list.map((x) => taskRow(x, true)).join("");
  if (W.view === "Kanban")
    body = `<div class="board">${statuses
      .map(
        (s) =>
          `<div data-lane="${esc(s)}"><h3>${esc(s)}</h3>${list
            .filter((x) => x.status === s)
            .map(
              (x) =>
                `<section draggable="true" data-drag="${x.id}" data-edit="${x.id}"><b>${esc(x.title)}</b><p>${esc([x.meta.phase, x.priority].filter(Boolean).join(" · "))} · ${stamp(x.due)}</p><div class="line">${editBtn(x)}${btn("wDone", "check", done(x) ? "Reopen" : "Done", "ghost", x.id)}</div></section>`,
            )
            .join("")}</div>`,
      )
      .join("")}</div>`;
  if (W.view === "Table")
    body = `<div class="scroll"><table><thead><tr>${["Task", "Phase", "Status", "Priority", "Due", "Planned", "Logged", "Depends on", ""].map((c) => "<th>" + c + "</th>").join("")}</tr></thead><tbody>${list.map((x) => `<tr>${[x.title, x.meta.phase, x.status, x.priority, stamp(x.due), x.estimate + " min", clock(duration(x)), x.deps.map((k) => find(k)?.title).join(", ")].map((c) => "<td>" + esc(c) + "</td>").join("")}<td>${editBtn(x)}</td></tr>`).join("")}</tbody></table></div>`;
  if (["Gantt", "Timeline"].includes(W.view) && list.length) {
    body = schedule.view(list);
  }
  if (W.view === "Progress")
    body =
      rows("project")
        .filter((x) => !W.project || x.id === W.project)
        .map((x) => progress(x) + phaseProgress(x))
        .join("") + `<p>${percent(list)}% complete across filtered tasks</p>`;
  return (
    head(
      "Tasks & Kanban",
      W.space.name,
      timerButton() + action("task", "New task"),
    ) +
    `<div class="line filters">${projectPicker()}${phases.length ? '<select id="wPhaseFilter" aria-label="Phase">' + opt(phaseOptions, W.phase) + "</select>" : ""}<input id="wQuery" aria-label="Search tasks" value="${esc(W.filter)}" placeholder="Search tasks and labels"><select aria-label="Status" id="wStatus">${opt(["All", ...statuses], W.status)}</select><select id="wSort" aria-label="Sort by">${opt(["Due", "Priority", "Name"], W.sort)}</select></div><section>${tabs("wView", ["List", "Kanban", "Gantt", "Timeline", "Calendar", "Table", "Progress"], W.view)}${paged && pages > 1 ? `<div class="line"><p>${total} ${W.view === "Timeline" ? "entries" : "tasks"} · Page ${W.boardPage + 1} of ${pages}</p>${W.boardPage ? btn("wBoardPage", "arrow-left", "Previous", "", "-1") : ""}${W.boardPage + 1 < pages ? btn("wBoardPage", "arrow-right", "Next", "", "1") : ""}</div>` : ""}${list.length ? body : blank("No matching tasks", "Change the filters or create a task.", action("task"))}</section>`
  );
}
function calendar() {
  const anchor = W.anchor || day(),
    first = anchor.slice(0, 8) + "01",
    month = W.period === "Month",
    week = W.period === "Week",
    agenda = W.period === "Agenda";
  const origin = month ? first : anchor;
  const begin =
    week || month
      ? offset(origin, -((new Date(origin).getUTCDay() + 6) % 7))
      : anchor;
  const days = Array.from(
    { length: month ? 42 : week ? 7 : agenda ? 30 : 1 },
    (_, i) => offset(begin, i),
  );
  const events = W.occurrences.filter(
    (o) => !W.project || find(o.id).project === W.project,
  );
  // Format each timestamp once, regardless of the number of visible days.
  const byDay = new Map(days.map((d) => [d, []]));
  for (const o of events) {
    const from = day(o.at),
      to = day(Math.max(o.at, o.end - 1));
    for (
      let d = from < begin ? begin : from;
      d <= to && byDay.has(d);
      d = offset(d, 1)
    ) {
      byDay.get(d).push(o);
    }
  }
  return (
    head(
      "Calendar",
      W.space.zone + " · Working hours " + W.space.hours,
      projectPicker() + timerButton() + action("event", "New event"),
    ) +
    `<section><div class="line spread">${tabs("wPeriod", ["Day", "Week", "Month", "Agenda"], W.period)}<div class="line">${btn("wDate", "arrow-left", "", "ghost", "-1", "Previous")}${btn("wDate", "calendar-days", "Today", "", "0")}${btn("wDate", "arrow-right", "", "ghost", "1", "Next")}<input type="date" aria-label="Go to date" id="wAnchor" value="${anchor}"></div></div><h2>${dateTitle(anchor, { month: "long", year: "numeric" })}</h2><div class="scroll"><div class="calendar ${week || month ? "gridDays" : ""}">${
      days
        .map((d) => {
          const matches = byDay.get(d);
          if (agenda && !matches.length) return "";
          return `<div data-day="${d}" class="${d === day() ? "today" : ""}"><button data-do="wBlock" data-arg="${d}" class="ghost">${dateTitle(d, { weekday: "short", day: "numeric" })}</button>${matches
            .map((o) => {
              const x = find(o.id),
                conflict =
                  o.end > o.at &&
                  matches.some(
                    (t) =>
                      t.id !== o.id &&
                      t.end > t.at &&
                      o.at < t.end &&
                      o.end > t.at,
                  );
              return `<button draggable="true" data-drag="${x.id}" data-at="${o.at}" data-do="wEdit" data-arg="${x.id}" class="${conflict ? "danger" : "soft"}">${conflict ? "Overlap · " : ""}${o.marker === "start" ? "Starts · " : o.marker === "due" ? "Due · " : ""}${x.meta.span === "All day" ? "All day" : local(o.at).slice(11)}${o.marker === "block" && o.end > o.at ? " – " + local(o.end).slice(11) : ""} ${esc(x.title)}${x.meta.location ? " · " + esc(x.meta.location) : ""}${done(x) ? " ✓" : ""}</button>`;
            })
            .join("")}</div>`;
        })
        .join("") || "<p>No scheduled work in the next 30 days.</p>"
    }</div></div><div class="line">${btn("wRoutine", "sun", "Morning routine", "soft", "morning")}${btn("wRoutine", "moon", "Evening routine", "soft", "evening")}${btn("wICS", "download", "Export events")}${btn("wImport", "upload", "Import ICS")}${S.integrations.google ? btn("wGoogle", "calendar-days", "Import Google Calendar") : ""}${btn("wReload", "refresh-cw", "Refresh")}</div><p>Drag a task date to move its whole schedule. Drag a repeating event to move one occurrence. Reminders appear in Notifications when the local server or worker runs.</p></section><section><h2>Reschedule overdue work</h2>${
      pending()
        .filter((x) => x.due && x.due < now())
        .map((x) =>
          label(
            x.title,
            stamp(x.due),
            btn("wTomorrow", "calendar-days", "Find free time", "", x.id),
          ),
        )
        .join("") || "<p>Nothing overdue.</p>"
    }</section>`
  );
}
export const view = (page) =>
  ({ home, spaces, plans, board, calendar })[page]();
export function init() {
  schedule?.init();
  for (const [id, key] of Object.entries({
    wProject: "project",
    wStatus: "status",
    wPhaseFilter: "phase",
    wSort: "sort",
    wAnchor: "anchor",
  }))
    if ($(id))
      $(id).onchange = (e) => {
        W.boardPage = 0;
        if (key === "project") W.phase = "";
        W[key] = key === "project" ? +e.target.value : e.target.value;
        refresh();
      };
  if ($("wQuery")) {
    let delay;
    $("wQuery").oninput = (e) => {
      W.boardPage = 0;
      W.filter = e.target.value;
      clearTimeout(delay);
      delay = setTimeout(async () => {
        if (!e.target.isConnected) return;
        await import("./workspace.js").then((m) => m.load());
        $("wQuery")?.focus();
      }, 250);
    };
  }
  document.querySelectorAll("[data-check]").forEach(
    (el) =>
      (el.onchange = () =>
        run(() => {
          const [id, i] = el.dataset.check.split("-"),
            x = find(id),
            lines = x.meta.checklist.split("\n").filter((s) => s.trim());
          lines[i] = lines[i].replace(
            /^(\s*)(?:\[[ x]\] *)?/,
            el.checked ? "$1[x] " : "$1",
          );
          return patch(x, { meta: { ...x.meta, checklist: lines.join("\n") } });
        })),
  );
  document.querySelectorAll("[data-drag]").forEach(
    (el) =>
      (el.ondragstart = (e) => {
        e.dataTransfer.setData("application/x-task", el.dataset.drag);
        if (el.dataset.at)
          e.dataTransfer.setData("application/x-occurrence", el.dataset.at);
      }),
  );
  document.querySelectorAll("[data-lane],[data-day]").forEach((el) => {
    el.ondragover = (e) => e.preventDefault();
    el.ondrop = (e) =>
      run(async () => {
        e.preventDefault();
        const x = find(e.dataTransfer.getData("application/x-task"));
        if (!x) return;
        if (el.dataset.lane) return patch(x, { status: el.dataset.lane });
        if (x.kind === "event" && x.meta.repeat && x.meta.repeat !== "once") {
          const at = +e.dataTransfer.getData("application/x-occurrence"),
            target = el.dataset.day;
          if (!at || target === day(at)) return;
          return ask(
            "Move one occurrence?",
            x.title +
              " · " +
              day(at) +
              " → " +
              target +
              ". This creates a separate event and skips the original date. Later repeats stay in place.",
            "Move occurrence",
            () =>
              change("move-occurrence", { id: x.id, rev: x.rev, at, target }),
          );
        }
        const date = el.dataset.day,
          rawAt = e.dataTransfer.getData("application/x-occurrence");
        const source = rawAt === "" ? null : Number(rawAt);
        if (source == null || ![x.start, x.due].includes(source)) return;
        const delta = (Date.parse(date) - Date.parse(day(source))) / 86400000;
        if (!delta) return;
        const move = (t) =>
          t != null ? offset(day(t), delta) + local(t).slice(10) : null;
        await patch(x, { start: move(x.start), due: move(x.due) });
      });
  });
}
Object.assign(S.actions, {
  async openPlanner() {
    (await import("./chat.js")).openPlanner();
  },
  wWidgets() {
    const order = [
      ...ordered(),
      ...widgets.filter((k) => !ordered().includes(k)),
    ];
    modal(
      "Dashboard widgets",
      order
        .map(
          (k, i) =>
            `<div class="line spread"><label class="check"><input type="checkbox" id="show${i}" ${ordered().includes(k) ? "checked" : ""}>${esc(k)}</label><input type="number" min="1" max="8" aria-label="${esc(k)} position" id="order${i}" value="${i + 1}" style="width:75px"></div>`,
        )
        .join(""),
      "Save",
      () => {
        S.prefs.widgets = order
          .map((k, i) => ({
            k,
            on: $("show" + i).checked,
            n: +val("order" + i),
          }))
          .filter((x) => x.on)
          .sort((a, b) => a.n - b.n)
          .map((x) => x.k);
        dirty("prefs");
        refresh();
      },
    );
  },
  wDump: () => jsonFile(W, W.space.name),
  async wSwitch(id) {
    S.prefs.space = +id;
    dirty("prefs");
    await flush();
    Object.assign(W, {
      project: 0,
      filter: "",
      status: "All",
      anchor: "",
      phase: "",
      boardPage: 0,
    });
    go("spaces");
  },
  wSpace(mode) {
    const x =
      mode === "new" ? { zone: "Asia/Kolkata", hours: "09:00–18:00" } : W.space;
    modal(
      "Workspace",
      control("name", "Name", "text", x.name) +
        control("zone", "IANA time zone", "text", x.zone) +
        control("open", "Start of day", "time", x.hours.slice(0, 5)) +
        control("end", "End of day", "time", x.hours.slice(6)),
      "Save",
      async () => {
        const r = await call("space", {
          new: mode === "new",
          name: val("w_name"),
          zone: val("w_zone"),
          hours: val("w_open") + "–" + val("w_end"),
        });
        return () => S.actions.wSwitch(r.id);
      },
    );
  },
  wProject(id) {
    W.phase = "";
    W.boardPage = 0;
    W.project = +id;
    W.status = "All";
    W.filter = "";
    go("board");
  },
  wDone(id) {
    const x = find(id);
    return patch(x, { status: done(x) ? "To do" : "Done" });
  },
  wBoardPage(delta) {
    W.boardPage += +delta;
    refresh();
  },
  wPhaseView(arg) {
    const [project, phase] = JSON.parse(arg);
    Object.assign(W, {
      project,
      phase: phase ? "+" + phase : "-",
      boardPage: 0,
      view: "List",
      filter: "",
      status: "All",
    });
    go("board");
  },
  wAssignPhase() {
    const selected = [...document.querySelectorAll(".bulk:checked")].map((el) =>
      find(el.value),
    );
    if (!selected.length) throw Error("Select tasks first.");
    if (new Set(selected.map((x) => x.project)).size !== 1)
      throw Error("Choose tasks from one project.");
    modal(
      "Set phase for " + selected.length + " tasks",
      control(
        "phaseAssign",
        "Phase name · leave blank to clear",
        "text",
        "",
        "maxlength=80 list=phaseSuggestions",
      ) +
        '<datalist id="phaseSuggestions">' +
        phaseNames(selected[0].project)
          .map((n) => '<option value="' + esc(n) + '"></option>')
          .join("") +
        "</datalist>",
      "Apply",
      () => {
        const phase = val("w_phaseAssign").trim();
        return change("batch", {
          items: selected.map((x) => ({
            id: x.id,
            rev: x.rev,
            meta: { ...x.meta, phase },
          })),
        });
      },
    );
  },
  wBulk(mode) {
    const items = [...document.querySelectorAll(".bulk:checked")].map((el) => {
      const x = find(el.value);
      return {
        id: x.id,
        rev: x.rev,
        ...(mode ? { archived: 1 } : { status: "Done" }),
      };
    });
    if (!items.length) throw Error("Select tasks first.");
    return change("batch", { items });
  },
  wView(v) {
    if (v === "Calendar") {
      const anchor = document.querySelector("#workspace [data-board-date]")
        ?.dataset.boardDate;
      if (anchor) {
        W.anchor = anchor;
        W.period = "Agenda";
      }
      return go("calendar");
    }
    W.boardPage = 0;
    W.view = v;
    refresh();
  },
  wPeriod(v) {
    W.period = v;
    refresh();
  },
  wDate(n) {
    const a = W.anchor || day();
    W.anchor = !+n
      ? day()
      : W.period === "Month"
        ? new Date(Date.UTC(+a.slice(0, 4), +a.slice(5, 7) - 1 + +n, 1))
            .toISOString()
            .slice(0, 10)
        : offset(a, +n * { Day: 1, Week: 7, Agenda: 30 }[W.period]);
    refresh();
  },
  async wRoutine(period) {
    const morning = period === "morning";
    const minutes = W.space.hours
      .split("–")
      .map((h) => +h.slice(0, 2) * 60 + +h.slice(3));
    const [a, b] = minutes;
    const format = (n) =>
      (W.anchor || day()) +
      "T" +
      new Date(n * 60000).toISOString().slice(11, 16);
    await edit({
      kind: "event",
      title: morning ? "Morning routine" : "Evening routine",
      project: W.project,
      meta: { repeat: "daily" },
    });
    $("w_start").value = format(morning ? a : Math.max(a, b - 30));
    $("w_due").value = format(morning ? Math.min(a + 30, b) : b);
  },
  wBlock(d) {
    return edit({ kind: "event", project: W.project, meta: {} }).then(() => {
      $("w_start").value = d + "T" + W.space.hours.slice(0, 5);
      $("w_due").value = d + "T" + W.space.hours.slice(6);
    });
  },
  async wTomorrow(id) {
    const x = find(id),
      request = { id: x.id, rev: x.rev, space: W.space.id };
    const { start, due, minutes } = await call("suggest", request);
    ask(
      "Reschedule " + x.title + "?",
      local(start).replace("T", " ") +
        " – " +
        local(due).slice(11) +
        " · " +
        W.space.zone +
        " · " +
        minutes +
        " min" +
        (x.estimate ? "" : " (default)") +
        ". This moves both the start and deadline. Studio checks events and scheduled work across this workspace.",
      "Move task",
      () => change("reschedule", { ...request, start, due }),
    );
  },
  wGoogle(execution) {
    ask(
      "Import Google Calendar?",
      "Sign in to Google for read-only access. Studio will copy event titles and times for the next 30 days into this workspace. Existing imports are skipped.",
      "Continue",
      async () => {
        const r = await api("calendar-auth", {
          execution: +execution || null,
          space: W.space.id,
          confirmed: true,
        });
        return () =>
          modal(
            "Google sign-in",
            external(r.url, "Continue to Google") +
              "<p>Authorization expires in five minutes. Refresh Calendar after import.</p>",
          );
      },
    );
  },
  wImport() {
    choose(".ics", async (file) => {
      if (file.size > 1000000) throw Error("Use an ICS file under 1 MB.");
      const r = await change("import", {
        text: await file.text(),
        project: W.project || null,
      });
      toast("Imported " + r.count + " events");
    });
  },
  async wICS() {
    const { text } = await call("ics", { project: W.project || null });
    download(
      new Blob([text], { type: "text/calendar;charset=utf-8" }),
      "schedule.ics",
    );
  },
});
