// Date geometry uses workspace calendar days. A DST transition is still one column.
import { S, $, esc, icon, btn, opt, modal, run } from "./core.js";
import {
  W,
  find,
  tasks,
  day,
  local,
  done,
  offset,
  control,
  patch,
  refresh,
  editBtn,
} from "./workspace.js";

const dateLabel = new Intl.DateTimeFormat("en-GB", {
  timeZone: "UTC",
  day: "numeric",
  month: "short",
});
const fullLabel = new Intl.DateTimeFormat("en-GB", {
  timeZone: "UTC",
  weekday: "long",
  day: "numeric",
  month: "long",
  year: "numeric",
});
const startOf = (x) => x.start ?? x.due;
const endOf = (x) => x.due ?? x.start;
const display = (t) => (t == null ? "" : dateLabel.format(Date.parse(day(t))));
const clock = (t) => local(t).slice(11);
const span = (x) =>
  x.start != null && x.due != null
    ? display(x.start) + " – " + display(x.due)
    : x.due != null
      ? "Due " + display(x.due)
      : x.start != null
        ? "Starts " + display(x.start)
        : "Unscheduled";
const position = (date) =>
  Math.round((Date.parse(date) - Date.parse(origin)) / 86400000);
const shortDays = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"];
const tone = (x) =>
  done(x)
    ? "finished"
    : x.status === "Blocked"
      ? "blocked"
      : x.status === "In progress"
        ? "working"
        : "planned";
let origin,
  filterKey,
  count = 14;
const conflicts = (a, b) =>
  !done(a) && a.due != null && b.start != null && a.due > b.start;
function dependencies(x) {
  const names = x.deps.map(find).filter(Boolean);
  const clash = names.filter((d) => conflicts(d, x));
  return names.length
    ? `<button class="depBadge ${clash.length ? "overlap" : ""}" data-do="planSchedule" data-arg="${x.id}" title="${esc(names.map((d) => d.title).join(", "))}" aria-label="${esc("Dependencies for " + x.title + ", " + names.length + " linked, " + clash.length + " overlap")}">${icon(clash.length ? "circle-alert" : "link")}${names.length}</button>`
    : "";
}
function rowName(x) {
  return `<div class="schedName" data-edit="${x.id}"><button data-do="wEdit" data-arg="${x.id}" title="${esc(x.title)}"><b>${esc(x.title)}</b><span>${esc([x.meta.phase || find(x.project)?.title, x.status].filter(Boolean).join(" · "))}</span></button>${dependencies(x)}</div>`;
}
function marker(x, i) {
  if (startOf(x) == null) return null;
  const a = position(day(startOf(x))),
    b = position(day(endOf(x)));
  if (b < 0 || a >= count) return null;
  return { x, i, a, b, left: Math.max(a, 0), right: Math.min(b + 1, count) };
}
// Only join rows visible together. The dependency dialog always lists all links.
function edges(placed) {
  let paths = [];
  for (const to of placed.values()) {
    if (!to || to.a < 0) continue;
    for (const id of to.x.deps) {
      const from = placed.get(id);
      if (!from || from.b >= count) continue;
      const x1 = from.right * 100 - 6,
        x2 = to.left * 100 + 6,
        y1 = from.i * 60 + 30,
        y2 = to.i * 60 + 30;
      const halfway = y2 + (y1 < y2 ? -29 : 29);
      const path =
        x2 - x1 >= 45
          ? `M ${x1} ${y1} H ${(x1 + x2) / 2} V ${y2} H ${x2}`
          : `M ${x1} ${y1} H ${Math.min(count * 100 - 2, x1 + 12)} V ${halfway} H ${Math.max(2, x2 - 12)} V ${y2} H ${x2}`;
      paths.push(
        `<path class="${conflicts(from.x, to.x) ? "clash" : ""}" d="${path}" vector-effect="non-scaling-stroke"/>`,
      );
    }
  }
  return `<svg class="schedEdges" viewBox="0 0 ${count * 100} ${placed.size * 60}" preserveAspectRatio="none" aria-hidden="true">${paths.join("")}</svg>`;
}
function rail(x, mark) {
  const id = x.id;
  if (!mark) {
    const dated = startOf(x) != null,
      earlier = dated && day(endOf(x)) < origin;
    return `<div class="schedRail emptyRail">${dated ? btn("schedLocate", earlier ? "arrow-left" : "arrow-right", span(x), "ghost", id, span(x) + " · Show " + x.title + " on the chart") : btn("planSchedule", "plus", "Set dates", "ghost", id, "Set dates for " + x.title)}</div>`;
  }
  const { left, right, a, b } = mark;
  const label = x.title + " · " + span(x) + " · " + x.status;
  const milestone = x.kind === "milestone";
  const caption = milestone
    ? "◆"
    : right - left === 1
      ? done(x)
        ? "✓"
        : a === b
          ? clock(endOf(x))
          : "…"
      : span(x);
  const handle = (side, shown) =>
    shown
      ? `<span class="schedGrip" data-handle="${side}" title="Drag to change ${side}"></span>`
      : "";
  return `<div class="schedRail"><button class="schedBar ${tone(x)} ${milestone ? "schedDiamond" : ""}" data-do="planSchedule" data-arg="${id}" title="${esc(label)}" aria-label="${esc(caption + " · Schedule " + label)}" style="left:calc(${(100 * left) / count}% + 3px);width:calc(${(100 * (right - left)) / count}% - 6px)">${handle("start", a >= 0 && x.start != null && !milestone)}<span class="barText">${esc(caption)}</span>${handle("due", b < count && x.due != null && !milestone)}</button></div>`;
}
function gantt(list) {
  const today = day(),
    dates = list
      .filter((x) => startOf(x) != null)
      .map((x) => day(startOf(x)))
      .sort();
  const key = JSON.stringify([
    W.space.id,
    W.project,
    W.phase,
    W.status,
    W.filter,
    W.boardPage,
  ]);
  if (key !== filterKey || !origin) {
    filterKey = key;
    const nearest = dates.find((d) => d >= today) ?? dates.at(-1) ?? today;
    origin = offset(
      dates.some((d) => d >= offset(today, -2) && d <= offset(today, count - 3))
        ? today
        : nearest,
      -1,
    );
  }
  if (origin < "1970-01-01") origin = "1970-01-01";
  if (origin > "2099-12-31") origin = "2099-12-31";
  const last = offset(origin, count - 1);
  const fmt = (d) =>
    dateLabel.format(Date.parse(d)) +
    (origin.slice(0, 4) !== last.slice(0, 4) || d === last
      ? " " + d.slice(0, 4)
      : "");
  const marks = new Map(list.map((x, i) => [x.id, marker(x, i)]));
  const days = Array.from({ length: count }, (_, i) => offset(origin, i));
  const dayClass = (d) =>
    d === today
      ? "isToday"
      : [0, 6].includes(new Date(d).getUTCDay())
        ? "weekend"
        : "";
  const scheduled = list.filter((x) => startOf(x) != null).length;
  return `<div class="schedTools" data-board-date="${origin}"><div class="line">${btn("schedRange", "arrow-left", "", "ghost", "-1", "Earlier dates")}<b>${fmt(origin)} – ${fmt(last)}</b>${btn("schedRange", "arrow-right", "", "ghost", "1", "Later dates")}</div><div class="line"><button data-do="schedRange" data-arg="0">Today</button><input type="date" min="1970-01-01" max="2099-12-31" id="schedDate" aria-label="First visible day" value="${origin}"><select id="schedDays" aria-label="Visible days">${opt({ 7: "1 week", 14: "2 weeks", 28: "4 weeks" }, count)}</select></div></div>
 <div class="schedScroll" role="region" tabindex="0" aria-label="Task schedule in ${esc(W.space.zone)}"><div id="scheduleGrid" style="--days:${count}">
 <div class="schedHeader"><div class="schedSummary"><b>Tasks</b><span>${scheduled} of ${list.length} scheduled</span></div><div class="schedDates">${days.map((d) => `<div class="${dayClass(d)}" title="${fullLabel.format(Date.parse(d))}"><span>${shortDays[new Date(d).getUTCDay()]}</span><b>${Number(d.slice(-2))}</b></div>`).join("")}</div></div>
 <div class="schedBody"><div class="schedCanvas"><div class="schedDates">${days.map((d) => `<div class="${dayClass(d)}"></div>`).join("")}</div>${edges(marks)}</div>
 ${list.map((x) => `<div class="schedLine">${rowName(x)}${rail(x, marks.get(x.id))}</div>`).join("")}</div></div></div>
 <div class="schedLegend">${["To do", "In progress", "Done", "Blocked"].map((s, i) => `<span class="${["planned", "working", "finished", "blocked"][i]}">${s}</span>`).join("")}<span class="warningKey">${icon("circle-alert")} Overlap</span></div>
 <p class="scheduleHint">Drag a bar to move it or its edges to resize. Select a bar to edit dates and dependencies. Times use ${esc(W.space.zone)}.</p>`;
}
export function entries(list) {
  const events = [];
  for (const x of list) {
    if (x.start != null && x.due != null && day(x.start) !== day(x.due)) {
      events.push(
        { x, t: x.start, label: "Starts" },
        { x, t: x.due, label: "Due" },
      );
    } else
      events.push({
        x,
        t: startOf(x),
        label:
          x.kind === "milestone"
            ? "Milestone"
            : x.start == null
              ? "Due"
              : x.due == null
                ? "Starts"
                : "Scheduled",
      });
  }
  events.sort((a, b) => (a.t ?? Infinity) - (b.t ?? Infinity));
  return events;
}
function timeline(events) {
  let prev = "";
  return (
    `<div id="taskTimeline" data-board-date="${events[0]?.t == null ? "" : day(events[0].t)}"><p>Starts and deadlines · ${esc(W.space.zone)}</p>` +
    events
      .map(({ x, t, label }) => {
        const key = t == null ? "none" : day(t),
          heading =
            key !== prev
              ? `<h3>${key === "none" ? "Unscheduled" : (key === day() ? "Today · " : "") + fullLabel.format(Date.parse(key))}</h3>`
              : "";
        prev = key;
        const period =
          t == null
            ? "Set dates"
            : clock(t) +
              (x.due != null && t !== x.due && day(x.due) === key
                ? " – " + clock(x.due)
                : "");
        return (
          heading +
          `<div class="moment ${tone(x)}" data-edit="${x.id}"><button data-do="planSchedule" data-arg="${x.id}" title="${esc("Schedule " + x.title)}"><span>${period}</span> <span>${t == null ? "" : label}</span><span class="schedSr"> Schedule ${esc(x.title)}</span></button><div><b>${esc(x.title)}</b><p>${esc([find(x.project)?.title, x.meta.phase, x.status].filter(Boolean).join(" · "))}</p></div>${dependencies(x)}${editBtn(x)}</div>`
        );
      })
      .join("") +
    "</div>"
  );
}
export function view(list) {
  return W.view === "Gantt" ? gantt(list) : timeline(list);
}

const wall = (t) => (t == null ? "" : local(t));
function scheduleEditor(x, delta = 0, side = "both") {
  const linked = new Set(x.deps);
  const candidates = tasks().filter(
    (d) => d.project === x.project && d.id !== x.id && !d.archived,
  );
  const dependents = tasks().filter((d) => d.deps.includes(x.id));
  const dateValue = (t, key) =>
    t == null
      ? ""
      : delta && (side === "both" || side === key)
        ? offset(day(t), delta) + local(t).slice(10)
        : wall(t);
  const limits = 'min="1970-01-01T00:00" max="2099-12-31T23:59"';
  modal(
    "Schedule task",
    `<div id="schedEdit">
 <h3>${esc(x.title)}</h3><p>${esc(W.space.zone)}${delta ? " · Review the new dates before saving." : ""}</p>
 <div class="formGrid">${control("schedStart", "Starts", "datetime-local", dateValue(x.start, "start"), limits)}${control("schedDue", "Due", "datetime-local", dateValue(x.due, "due"), limits)}</div>
 <div class="line schedNudge"><button data-shift="-1">−1 day</button><button data-shift="1">+1 day</button><button data-shift="7">+1 week</button><button class="ghost" id="schedClear">Clear dates</button></div>
 <div id="schedClash" aria-live="polite"></div>
 <h3>Depends on</h3><div id="schedLinks"></div>
 <label>Find a task in this project<input id="schedSearch" type="search" placeholder="Search by task name"></label><div id="schedChoices"></div>
 ${dependents.length ? `<h3>Following tasks</h3><p>${esc(dependents.map((d) => d.title).join(" · "))}</p>` : ""}</div>`,
    "Save schedule",
    async () => {
      const start = $("w_schedStart"),
        due = $("w_schedDue");
      if (!start.checkValidity() || !due.checkValidity())
        throw Error("Enter valid dates between 1970 and 2099.");
      if (start.value && due.value && start.value > due.value)
        throw Error("Choose a deadline on or after the start.");
      const fields = {};
      if (start.value !== wall(x.start)) fields.start = start.value || null;
      if (due.value !== wall(x.due)) fields.due = due.value || null;
      if (linked.size !== x.deps.length || x.deps.some((id) => !linked.has(id)))
        fields.deps = [...linked];
      if (!Object.keys(fields).length) return;
      const target = start.value || due.value;
      const result = await patch(x, fields);
      if (
        target &&
        W.view === "Gantt" &&
        (position(target.slice(0, 10)) < 0 ||
          position(target.slice(0, 10)) >= count)
      )
        origin = offset(target.slice(0, 10), -1);
      return result;
    },
  );
  const start = $("w_schedStart"),
    due = $("w_schedDue"),
    search = $("schedSearch");
  function check() {
    const lines = [];
    if (start.value && due.value && start.value > due.value)
      lines.push("The deadline is before the start.");
    for (const id of linked) {
      const d = find(id);
      if (d && !done(d) && start.value && wall(d.due) > start.value)
        lines.push(d.title + " is due after this task starts.");
    }
    for (const d of dependents) {
      if (
        !done(x) &&
        !done(d) &&
        due.value &&
        d.start != null &&
        wall(d.start) < due.value
      )
        lines.push(d.title + " starts before this task is due.");
    }
    $("schedClash").innerHTML = lines.length
      ? `<p class="danger">${icon("circle-alert")}${esc(lines.join(" "))}</p><p>Other tasks keep their dates.</p>`
      : "";
  }
  start.oninput = due.oninput = check;
  function suggestions() {
    const query = search.value.trim().toLowerCase();
    const matches = candidates.filter(
      (d) => !linked.has(d.id) && d.title.toLowerCase().includes(query),
    );
    $("schedChoices").innerHTML =
      matches
        .slice(0, 12)
        .map(
          (d) =>
            `<button data-add="${d.id}">${icon("plus")}<span>${esc(d.title)}</span><small>${esc(d.status)}</small></button>`,
        )
        .join("") +
      (matches.length > 12
        ? "<p>Showing 12 matches. Narrow your search.</p>"
        : matches.length
          ? ""
          : "<p>No other matching tasks in this project.</p>");
  }
  function update() {
    $("schedLinks").innerHTML =
      [...linked]
        .map((id) => {
          const d = find(id);
          return `<button data-remove="${id}" title="Remove dependency">${icon("link")}<span>${esc(d?.title || "Unavailable task")}</span> <small>${d ? esc(span(d)) : ""}</small>${icon("x")}<span class="schedSr"> Remove dependency</span></button>`;
        })
        .join("") || "<p>No dependencies selected.</p>";
    suggestions();
    check();
  }
  search.oninput = suggestions;
  $("schedEdit").onclick = (e) => {
    const b = e.target.closest("button");
    if (!b) return;
    if (b.dataset.add) {
      linked.add(+b.dataset.add);
      search.value = "";
      update();
      search.focus();
    }
    if (b.dataset.remove) {
      linked.delete(+b.dataset.remove);
      update();
      search.focus();
    }
    if (b.id === "schedClear") {
      start.value = due.value = "";
      check();
    }
    if (b.dataset.shift) {
      if (!start.value && !due.value) {
        start.value = day() + "T" + W.space.hours.slice(0, 5);
        due.value = day() + "T" + W.space.hours.slice(6);
      }
      for (const field of [start, due])
        if (field.value)
          field.value =
            offset(field.value.slice(0, 10), +b.dataset.shift) +
            field.value.slice(10);
      check();
    }
  };
  update();
}
Object.assign(S.actions, {
  planSchedule(id) {
    scheduleEditor(find(id));
  },
  schedRange(n) {
    origin = +n ? offset(origin, count * Number(n)) : day();
    refresh();
  },
  schedLocate(id) {
    origin = offset(day(startOf(find(id))), -1);
    refresh();
  },
});
export function init() {
  const grid = $("scheduleGrid");
  if (!grid) return;
  $("schedDate").onchange = (e) => {
    if (e.target.value && e.target.checkValidity()) {
      origin = e.target.value;
      refresh();
    }
  };
  $("schedDays").onchange = (e) => {
    count = Number(e.target.value);
    refresh();
  };
  for (const bar of grid.querySelectorAll(".schedBar")) {
    let gesture = null;
    bar.onpointerdown = (e) => {
      if (!e.isPrimary || e.button !== 0) return;
      gesture = {
        id: e.pointerId,
        left: e.clientX,
        width: bar.parentElement.getBoundingClientRect().width / count,
        side: e.target.dataset.handle || "both",
        delta: 0,
      };
      bar.setPointerCapture(e.pointerId);
    };
    bar.onpointermove = (e) => {
      if (gesture?.id !== e.pointerId) return;
      const n = Math.round((e.clientX - gesture.left) / gesture.width);
      if (n === gesture.delta) return;
      gesture.delta = n;
      const px = n * gesture.width;
      bar.classList.toggle("moving", !!n);
      bar.style.transform = gesture.side === "due" ? "" : `translateX(${px}px)`;
      if (gesture.side !== "both") {
        gesture.widthBefore ??= bar.style.width;
        bar.style.width = `max(10px,calc(${gesture.widthBefore} + ${gesture.side === "due" ? px : -px}px))`;
      }
      bar.querySelector(".barText").textContent = n
        ? (n > 0 ? "+" : "") + n + "d"
        : bar.dataset.caption;
    };
    bar.dataset.caption = bar.querySelector(".barText").textContent;
    function finish(e) {
      if (gesture?.id !== e.pointerId) return;
      const { delta, side, widthBefore } = gesture;
      gesture = null;
      bar.classList.remove("moving");
      bar.style.transform = "";
      if (widthBefore) bar.style.width = widthBefore;
      bar.querySelector(".barText").textContent = bar.dataset.caption;
      if (delta && e.type === "pointerup") {
        // Swallow the click synthesized by this drag, keeping keyboard activation.
        bar.onclick = (evt) => {
          if (evt.detail) evt.stopPropagation();
          bar.onclick = null;
        };
        setTimeout(() => {
          bar.onclick = null;
        }, 350);
        run(() => scheduleEditor(find(bar.dataset.arg), delta, side));
      }
    }
    bar.onpointerup = bar.onpointercancel = bar.onlostpointercapture = finish;
  }
}
