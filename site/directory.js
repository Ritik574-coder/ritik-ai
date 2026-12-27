import {
  S,
  $,
  api,
  esc,
  icon,
  btn,
  opt,
  head,
  modal,
  toast,
  run,
  val,
} from "./core.js";
import { W, stamp, control, blank, external, refresh } from "./workspace.js";
const filter = { mode: "All", term: "", category: "", role: "", page: 0 };
const modes = [
  "All",
  "Favorites",
  "Suggested",
  "Viewed",
  "Discovered",
  "Releases",
  "Free source",
  "Open source",
  "Review",
];
const compare = new Map();
let result;
const request = (op, data = {}) => api("catalog", { op, ...data });
const lookup = (id) => result.items.find((x) => x.id === id);
const visit = (x) =>
  external(x.url, "Repository").replace("<a ", `<a data-tool="${esc(x.id)}" `);
const status = (x) =>
  !x.checked
    ? "Unverified"
    : x.failures
      ? "Verification missed"
      : new Date(x.checked * 1000).toISOString().slice(0, 10);
const attributes = (x) => ({
  Category: x.category,
  Audience: x.role,
  Platform: x.platform,
  Pricing: x.pricing,
  "API access": x.api,
  "Source license": x.license || "Unknown",
  "First release": x.released || "Unverified",
  "Version release": x.latest || "Unverified",
  Discovered: x.discovered,
  "Last check": status(x),
  Availability: x.failures ? "Unconfirmed" : x.availability,
});
function card(x) {
  return `<article><div class="line spread"><span class="tile">${icon("binary")}</span>${btn("toolFav", "star", "", x.favorite ? "gold ghost" : "ghost", x.id, x.favorite ? "Remove favorite" : "Add favorite")}</div><h2>${esc(x.name)}</h2><p>${esc(x.category)} · ${esc(x.license || "Unknown license")}</p><p>${esc(x.description)}</p>${x.latest ? external(x.releaseSource, x.latest + " · " + x.tag) : ""}<div class="line">${visit(x)}${btn("toolInfo", "circle-help", "Details", "ghost", x.id)}${btn("toolCompare", "panels-top-left", "", compare.has(x.id) ? "soft" : "ghost", x.id, "Toggle comparison")}</div>${x.state !== "published" ? "<small>" + esc(x.state) + "</small>" : ""}</article>`;
}
export async function view() {
  result = await request("list", filter);
  const { count, items, categories, roles, runs, last, hours } = result;
  return (
    head(
      "AI Tools Hub",
      count +
        " matches · " +
        (last
          ? "Last discovery " + stamp(last)
          : "Bundled catalog · verified 25 Dec 2026"),
      btn("toolAdd", "plus", "Add tool") +
        btn("toolSync", "refresh-cw", "Discover", "primary"),
    ) +
    `<div class="line filters"><input id="toolQuery" type="search" aria-label="Search AI tools" value="${esc(filter.term)}" placeholder="Search by name, use or tag"><select id="toolCategory" aria-label="Category">${opt({ "": "All categories", ...Object.fromEntries(categories.map((x) => [x, x])) }, filter.category)}</select><select id="toolRole" aria-label="Role">${opt({ "": "All roles", ...Object.fromEntries(roles.map((x) => [x, x])) }, filter.role)}</select></div>
 <div class="line">${modes.map((m) => btn("toolMode", m === "Favorites" ? "star" : "list-filter", m, m === filter.mode ? "soft" : "ghost", m)).join("")}${compare.size ? btn("toolShow", "panels-top-left", "Compare (" + compare.size + ")") : ""}</div>
 <details><summary>Sources and discovery history</summary><p>GitHub public repository metadata. Checks confirm public listing. Free source access may still require paid hosting or APIs. Suggested tools prioritize favorites and their categories. Automatic updates require the opt-in discovery worker.</p><div class="line">${control("hours", "Discovery interval · hours", ["6", "12", "24", "48", "168"], hours)}${btn("toolFrequency", "save", "Save interval")}</div>${runs.map((x) => `<p>${stamp(x.started)} · ${esc(x.job)} · ${esc(x.status)} · ${esc(x.summary)}</p>`).join("")}</details>
 <div class="toolGrid">${items.map(card).join("")}</div>${items.length ? "" : blank("No matching tools", "Only independently recorded pricing and release dates qualify for those filters.")}<div class="line">${filter.page ? btn("toolPage", "arrow-left", "Previous", "", "-1") : ""}<p>Page ${filter.page + 1} of ${Math.max(1, Math.ceil(count / 24))}</p>${count > (filter.page + 1) * 24 ? btn("toolPage", "arrow-right", "Next", "", "1") : ""}</div>`
  );
}
function apply(values) {
  Object.assign(filter, { page: 0 }, values);
  refresh();
}
export function init() {
  let timeout;
  $("toolQuery").oninput = (e) => {
    clearTimeout(timeout);
    timeout = setTimeout(async () => {
      if (!e.target.isConnected) return;
      filter.term = e.target.value;
      filter.page = 0;
      await import("./workspace.js").then((m) => m.load());
      $("toolQuery")?.focus();
    }, 260);
  };
  $("toolCategory").onchange = (e) => apply({ category: e.target.value });
  $("toolRole").onchange = (e) => apply({ role: e.target.value });
}
document.addEventListener("click", (e) => {
  const a = e.target.closest("[data-tool]");
  if (a) run(() => request("visit", { id: a.dataset.tool }));
});
Object.assign(S.actions, {
  toolMode: (mode) => apply({ mode }),
  toolPage: (n) => {
    apply({ page: filter.page + +n });
    $("main").scrollTop = 0;
  },
  async toolSync(_, el) {
    el.disabled = true;
    try {
      const r = await request("sync");
      toast(r.message);
      refresh();
    } finally {
      el.disabled = false;
    }
  },
  async toolFrequency() {
    await request("frequency", { hours: +val("w_hours") });
    toast("Interval saved");
  },
  async toolFav(id) {
    await request("favorite", { id });
    refresh();
  },
  toolCompare(id) {
    if (compare.has(id)) compare.delete(id);
    else {
      if (compare.size >= 4) throw Error("Compare up to four tools.");
      compare.set(id, lookup(id));
    }
    refresh();
  },
  toolShow() {
    const tools = [...compare.values()];
    modal(
      "Compare tools",
      '<div class="scroll"><table><tr><th>Field</th>' +
        tools.map((x) => "<th>" + esc(x.name) + "</th>").join("") +
        "</tr>" +
        Object.keys(attributes(tools[0]))
          .map(
            (k) =>
              "<tr><th>" +
              k +
              "</th>" +
              tools
                .map((x) => "<td>" + esc(attributes(x)[k]) + "</td>")
                .join("") +
              "</tr>",
          )
          .join("") +
        "</table></div>",
    );
  },
  toolInfo(id) {
    const x = lookup(id);
    modal(
      x.name,
      `<p>${esc(x.description)}</p>${x.latest ? external(x.releaseSource, x.latest + " · " + x.tag) : ""}<div class="line">${visit(x)}${external(x.source, "Source")}${x.releaseSource ? external(x.releaseSource, x.tag) : ""}</div>${Object.entries(
        attributes(x),
      )
        .map(
          ([k, v]) =>
            `<div class="line spread"><b>${k}</b><p>${esc(v)}</p></div>`,
        )
        .join(
          "",
        )}<p>${esc(x.tags.join(" · "))}</p><hr><div class="line">${btn("toolAdd", "square-pen", "Edit", "", id)}${x.state === "published" ? btn("toolManage", "archive", "Disable", "", "disabled") : btn("toolManage", "check", "Approve", "primary", "published") + btn("toolManage", "x", "Reject", "", "rejected")}</div>`,
    );
    S.actions.toolManage = async (state) => {
      await request("manage", { id, state });
      S.actions.close();
      refresh();
    };
  },
  toolAdd(id) {
    const x = lookup(id) || {};
    modal(
      id ? "Edit tool" : "Add to review",
      control("name", "Name", "text", x.name) +
        control(
          "url",
          "GitHub repository URL",
          "url",
          x.url,
          id ? "readonly" : "",
        ) +
        control("cat", "Category", result.categories, x.category) +
        control("desc", "Description", "area", x.description),
      "Save",
      async () => {
        await request("edit", {
          id,
          name: val("w_name"),
          url: val("w_url"),
          category: val("w_cat"),
          description: val("w_desc"),
        });
        apply(
          id
            ? { page: filter.page }
            : { mode: "Review", term: "", category: "", role: "" },
        );
      },
    );
  },
});
