import {
  S,
  $,
  esc,
  btn,
  modal,
  ask,
  val,
  opt,
  toast,
  db,
  persist,
} from "./core.js";
export const W = { space: { id: 1 } },
  rows = (k) => db.records.filter((x) => !k || x.kind === k),
  find = (id) => db.records.find((x) => x.id === +id);
export const control = (id, label, type, value = "", extra = "") =>
  `<label>${esc(label)}${typeof type === "object" ? `<select id="w_${id}">${opt(type, value)}</select>` : type === "area" ? `<textarea id="w_${id}" ${extra}>${esc(value)}</textarea>` : `<input id="w_${id}" ${extra} value="${esc(value)}">`}</label>`;
export function refresh() {
  return S.reload();
}
export function change(op, d) {
  for (const x of d.items)
    db.records.unshift({
      id: ++db.seq,
      meta: {},
      body: "",
      status: "Open",
      ...x,
    });
  persist();
  toast("Saved to Notebook");
}
export function edit(x = { kind: "note", title: "", body: "" }) {
  modal(
    x.kind === "task" ? "Task" : "Note",
    control("title", "Title", "text", x.title, "maxlength=180") +
      control("body", "Details", "area", x.body, "rows=8"),
    "Save",
    () => {
      if (!val("w_title").trim()) throw Error("Add a title.");
      Object.assign(x, { title: val("w_title").trim(), body: val("w_body") });
      if (!x.id) change("batch", { items: [x] });
      else persist();
    },
  );
}
export function notebook() {
  modal(
    "Notebook",
    `<div class="line">${btn("addNote", "plus", "Note")}${btn("addTask", "plus", "Task")}</div>` +
      db.records
        .map(
          (x) =>
            `<div class="mobileRow"><strong>${esc(x.title)}</strong><p>${esc(x.body)}</p><div class="line">${x.kind === "task" ? btn("done", "check", x.status === "Done" ? "Reopen" : "Complete", "soft", x.id) : ""}${btn("editLocal", "pen-line", "Edit", "ghost", x.id)}${btn("removeLocal", "trash-2", "Delete", "danger", x.id)}</div></div>`,
        )
        .join(""),
  );
}
Object.assign(S.actions, {
  addNote: () => edit(),
  addTask: () => edit({ kind: "task", title: "", body: "" }),
  editLocal: (id) => edit(find(id)),
  done: (id) => {
    let x = find(id);
    x.status = x.status === "Open" ? "Done" : "Open";
    persist();
    notebook();
  },
  removeLocal: (id) =>
    ask(
      "Delete this item?",
      "This removes it from this phone.",
      "Delete",
      () => {
        db.records = db.records.filter((x) => x.id !== +id);
        persist();
        return notebook;
      },
    ),
});
