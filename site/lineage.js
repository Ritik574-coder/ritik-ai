// A local dependency graph of declared sources, tables and stages.
import { $, S, btn, download, esc, opt } from "./core.js";
import { rows, editBtn, label, find, blank } from "./workspace.js";

const graphKinds = ["source", "dataset", "stage"];
const cleanText = (value) =>
  String(value ?? "").replace(/[\x00-\x1f\x7f]/g, " ");
const clipped = (value, n = 27) => {
  const chars = Array.from(cleanText(value));
  return esc(
    chars.length > n ? chars.slice(0, n - 1).join("") + "…" : chars.join(""),
  );
};
const detail = (x) =>
  x.kind === "source"
    ? x.meta.system
    : x.kind === "stage"
      ? x.meta.layer
      : x.meta.model;
const descriptions = (x) => {
  if (x.kind === "source") return [x.meta.owner, x.meta.refresh];
  if (x.kind === "stage") return [find(x.parent)?.title, x.meta.system];
  const cols = JSON.parse(x.meta.profile || "null")?.columns || [];
  return [
    x.meta.pk ? "PK " + x.meta.pk : cols.length ? cols.length + " columns" : "",
    x.meta.fk ? "FK " + x.meta.fk : x.meta.grain,
  ];
};
function network() {
  const nodes = rows().filter((x) => graphKinds.includes(x.kind));
  const index = new Map(
    nodes.map((x) => [x.id, { x, up: new Set(), down: new Set() }]),
  );
  for (const n of index.values()) {
    const source = n.x.kind === "dataset" && index.get(+n.x.meta.sourceId);
    const parents = new Set(n.x.deps);
    if (source && source.x.kind === "source") parents.add(source.x.id);
    for (const id of parents)
      if (index.has(id)) {
        n.up.add(id);
        index.get(id).down.add(n.x.id);
      }
  }
  return index;
}
function walk(index, id, side) {
  const result = new Set(),
    stack = [id];
  while (stack.length) {
    const next = stack.pop();
    if (!index.has(next) || result.has(next)) continue;
    result.add(next);
    for (const adjacent of index.get(next)[side]) stack.push(adjacent);
  }
  result.delete(id);
  return result;
}

function diagram(index, selected, focus) {
  const degree = new Map(),
    level = new Map(),
    pending = [];
  for (const id of selected) {
    const n = [...index.get(id).up].filter((x) => selected.has(x)).length;
    degree.set(id, n);
    level.set(id, 0);
    if (!n) pending.push(id);
  }
  for (const id of pending) {
    for (const child of index.get(id).down) {
      if (!selected.has(child)) continue;
      level.set(child, Math.max(level.get(child), level.get(id) + 1));
      degree.set(child, degree.get(child) - 1);
      if (!degree.get(child)) pending.push(child);
    }
  }
  if (pending.length !== selected.size) return "";
  const layers = [];
  for (const id of pending) (layers[level.get(id)] ??= []).push(id);
  const height = Math.max(...layers.map((l) => l.length)) * 142 + 38,
    width = layers.length * 300 - 28;
  const positions = new Map();
  layers.forEach((nodes, i) =>
    nodes.forEach((id, j) =>
      positions.set(id, {
        left: 18 + i * 300,
        top: 18 + j * 142 + (height - 38 - 142 * nodes.length) / 2,
      }),
    ),
  );
  let paths = "",
    cards = "";
  for (const id of pending) {
    const { x, up } = index.get(id),
      { left, top } = positions.get(id);
    for (const parent of up) {
      if (!positions.has(parent)) continue;
      const p = positions.get(parent),
        start = p.left + 236,
        y = p.top + 55,
        end = left - 6;
      const d =
        level.get(id) > level.get(parent) + 1
          ? `M${start} ${y} Q${start + 18} ${y} ${start + 18} ${p.top + 121} H${end - 14} Q${end - 14} ${top + 55} ${end} ${top + 55}`
          : `M${start} ${y} C${start + 32} ${y} ${end - 32} ${top + 55} ${end} ${top + 55}`;
      paths += `<path d="${d}" stroke="#8ac259" stroke-width="2" fill="none" marker-end="url(#tip)"/>`;
    }
    const [a, b] = descriptions(x);
    cards += `<g transform="translate(${left},${top})"><title>${esc(cleanText(x.title))}</title><rect width="236" height="110" rx="12" fill="${focus === id ? "#1b361c" : "#101a14"}" stroke="${focus === id ? "#9cff1e" : "#38513f"}"/><text x="14" y="22" font-size="11" fill="#aff86b">${clipped([x.kind.toUpperCase(), detail(x)].filter(Boolean).join("  ·  "), 28)}</text><text x="14" y="47" font-size="14" font-weight="bold" fill="#ffffff">${clipped(x.title, 23)}</text><text x="14" y="71" font-size="12" fill="#b9c7be">${clipped(a, 28)}</text><text x="14" y="91" font-size="12" fill="#b9c7be">${clipped(b, 28)}</text></g>`;
  }
  return `<svg class="lineageChart" style="width:${width}px;height:${height}px" xmlns="http://www.w3.org/2000/svg" width="${width}" height="${height}" viewBox="0 0 ${width} ${height}" role="img" aria-label="Declared upstream dependencies, left to right" font-family="monospace" stroke="none"><defs><marker id="tip" markerWidth="6" markerHeight="6" refX="5" refY="3" orient="auto"><path d="M0 0 L6 3 L0 6 Z" fill="#8ac259" stroke="none"/></marker></defs><rect width="100%" height="100%" rx="12" fill="#07100b"/>${paths}${cards}</svg>`;
}

export function lineage() {
  const index = network();
  if (!index.size)
    return blank(
      "No lineage yet",
      "Add a source, dataset or stage. Link it with a catalog source or dependencies in Edit.",
    );
  const choices = Object.fromEntries([
    ["", "All declared links"],
    ...[...index.values()].map(({ x }) => [
      x.id,
      [find(x.project)?.title, x.title, x.kind].filter(Boolean).join(" · "),
    ]),
  ]);
  return `<section><h2>Data lineage</h2><p>Arrows follow declared catalog sources and dependencies. Select an item to trace its inputs and downstream impact. Only registered sources, datasets and stages appear here. These links describe the design, not an observed pipeline run.</p><div class="line"><label>Trace from<select id="traceFrom">${opt(choices, "")}</select></label><label>Direction<select id="traceSide">${opt(["Both", "Inputs", "Impact"], "Both")}</select></label></div><div id="traceBody"></div></section>`;
}
export function setup() {
  if (!$("traceFrom")) return;
  const index = network(),
    body = $("traceBody");
  function draw() {
    const focus = +$("traceFrom").value,
      side = $("traceSide").value;
    const upstream = walk(index, focus, "up"),
      downstream = walk(index, focus, "down");
    const selected = focus
      ? new Set([
          focus,
          ...(side === "Impact" ? [] : upstream),
          ...(side === "Inputs" ? [] : downstream),
        ])
      : new Set(index.keys());
    const bounded =
      selected.size <= 80 &&
      [...selected].reduce((n, id) => n + index.get(id).up.size, 0) <= 260;
    const svg = bounded ? diagram(index, selected, focus) : "";
    const summary = focus
      ? upstream.size + " upstream · " + downstream.size + " downstream"
      : selected.size + " records";
    body.innerHTML = `<div class="line spread"><h3>${esc(summary)}</h3>${svg ? btn("traceExport", "download", "Export SVG") : ""}</div>${svg ? `<div tabindex="0" role="region" aria-label="Scrollable lineage" class="scroll traceDiagram">${svg}</div>` : `<p>${bounded ? "A cycle prevents a layered diagram. Review the dependencies below." : "Choose a narrower trace for the diagram. Maximum 80 nodes and 260 incoming links."}</p>`}<div id="traceList"></div>`;
    S.actions.traceExport = () =>
      download(new Blob([svg], { type: "image/svg+xml" }), "lineage.svg");
    let offset = 0;
    const ids = [...selected];
    const more = () => {
      $("traceMore")?.remove();
      $("traceList").insertAdjacentHTML(
        "beforeend",
        ids
          .slice(offset, offset + 30)
          .map((id) => {
            const { x, up } = index.get(id);
            const parents = [...up]
              .filter((k) => selected.has(k))
              .map((k) => index.get(k).x.title);
            return label(
              x.title,
              [
                x.kind,
                ...descriptions(x),
                parents.length ? "Inputs · " + parents.join(", ") : "",
              ]
                .filter(Boolean)
                .join(" · "),
              btn("tracePick", "search", "Trace", "", id) + editBtn(x),
              "database",
            );
          })
          .join(""),
      );
      offset += 30;
      if (offset < ids.length)
        $("traceList").insertAdjacentHTML(
          "beforeend",
          `<div id="traceMore">${btn("traceMore", "plus", "Show more")}</div>`,
        );
    };
    S.actions.traceMore = more;
    more();
  }
  S.actions.tracePick = (id) => {
    $("traceFrom").value = id;
    draw();
    $("traceFrom").focus();
  };
  $("traceFrom").onchange = draw;
  $("traceSide").onchange = draw;
  draw();
}
