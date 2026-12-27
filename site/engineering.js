import {
  S,
  $,
  api,
  esc,
  btn,
  opt,
  head,
  modal,
  toast,
  go,
  run,
  val,
  bytes,
  choose,
} from "./core.js";
import {
  W,
  refresh,
  call,
  rows,
  find,
  stamp,
  action,
  blank,
  label,
  control,
  options,
  editBtn,
  listRow,
  change,
  edit,
  link,
  external,
} from "./workspace.js";
import { profileFile, formats } from "./attachments.js";
export const lifecycle = [
  "Requirement analysis",
  "Source discovery",
  "Data inventory",
  "Schema inspection",
  "Profiling",
  "Quality assessment",
  "Candidate keys",
  "Relationship discovery",
  "Data modeling",
  "Ingestion planning",
  "Transformation planning",
  "Pipeline orchestration",
  "Testing and validation",
  "Deployment",
  "Monitoring and maintenance",
];
export function defs(k, x) {
  if (k === "source")
    return [
      [
        "system",
        "Source type",
        [
          "PostgreSQL",
          "SQL Server",
          "Snowflake",
          "Redshift",
          "AWS",
          "CSV",
          "JSON",
          "Parquet",
          "API",
          "Other",
        ],
      ],
      ["owner", "Technical owner"],
      [
        "classification",
        "Classification",
        ["Internal", "Public", "Confidential", "Restricted"],
      ],
      ["refresh", "Delivery frequency"],
      ["access", "Access process · never enter credentials", "area"],
    ];
  if (k === "repository") return [["purpose", "Purpose or model directory"]];
  if (k === "dataset")
    return [
      ["source", "Source system"],
      ["sourceId", "Catalog source", options(rows("source"))],
      ["owner", "Owner"],
      [
        "classification",
        "Classification",
        ["Internal", "Public", "Confidential", "Restricted"],
      ],
      ["version", "Schema version"],
      ["model", "Model", ["Source", "Fact", "Dimension", "Bridge"]],
      ["shape", "Schema", ["Relational", "Star", "Snowflake"]],
      ["grain", "Business grain"],
      ["scd", "History", ["None", "Type 1", "Type 2"]],
      ["pk", "Primary key"],
      ["fk", "Foreign keys · column → table.column", "area"],
      ["dictionary", "Column dictionary", "area"],
      ["quality", "Business rules and reconciliation notes", "area"],
      ["fresh", "Freshness target in hours", "number", 24, "min=1"],
    ];
  if (k === "pipeline")
    return [
      ["workflow", "Workflow", ["ETL", "ELT"]],
      ["load", "Load", ["Batch", "Incremental", "CDC"]],
      ["retry", "Retry limit", "number", 3, "min=0 max=10"],
      ["idempotency", "Idempotency key"],
      ["deploy", "Deployment checklist", "area"],
    ];
  if (k === "run")
    return [
      ["result", "Observed result and reconciliation", "area"],
      ["count", "Rows processed", "number"],
    ];
  return [
    [
      "layer",
      "Layer",
      [
        "Bronze",
        "Silver",
        "Gold",
        "Staging",
        "Intermediate",
        "Mart",
        "Analytics",
      ],
    ],
    [
      "system",
      "System",
      [
        "PostgreSQL",
        "SQL Server",
        "Snowflake",
        "Redshift",
        "AWS",
        "dbt",
        "PySpark",
        "Python",
        "Other",
      ],
    ],
    ["code", "SQL, Python or model reference", "area"],
  ];
}
let section = "Datasets";
const tabs = [
  "Datasets",
  "Sources",
  "Quality",
  "Model",
  "Pipelines",
  "Lineage",
  "Runs",
  "GitHub",
  "Lifecycle",
];
function suggestions(datasets) {
  const indexed = new Map(),
    possible = [];
  const columns = (x) => JSON.parse(x.meta.profile || "null")?.columns || [];
  const norm = (s) => s.toLowerCase().replace(/[^a-z0-9]/g, "");
  for (const x of datasets) {
    for (const c of columns(x)) {
      if (!(c.candidate || x.meta.pk === c.name)) continue;
      let key = norm(c.name);
      if (key === "id")
        key =
          norm(x.title.replace(/\.(csv|jsonl?|parquet)$/i, "")).replace(
            /s$/,
            "",
          ) + "id";
      if (!/(id|key|code)$/.test(key)) continue;
      const group = [x.project, c.type, key].join("|");
      if (!indexed.has(group)) indexed.set(group, []);
      indexed.get(group).push([x, c]);
    }
  }
  for (const x of datasets) {
    for (const c of columns(x)) {
      for (const [target, field] of indexed.get(
        [x.project, c.type, norm(c.name)].join("|"),
      ) || []) {
        if (target.id === x.id || x.deps.includes(target.id)) continue;
        if (
          c.candidate &&
          field.candidate &&
          target.id > x.id &&
          !(target.meta.pk === field.name)
        )
          continue;
        const key = c.name + " → " + target.title + "." + field.name;
        possible.push(
          label(
            x.title,
            key,
            btn(
              "deLink",
              "link",
              "Review",
              "",
              JSON.stringify([x.id, target.id, c.name, field.name]),
            ),
          ),
        );
        if (possible.length >= 24) return possible.join("");
      }
    }
  }
  return possible.join("");
}
S.actions.deLink = (token) => {
  const [source, target, local, remote] = JSON.parse(token),
    x = find(source),
    y = find(target);
  const fk = local + " → " + y.title + "." + remote;
  modal(
    "Propose a relationship",
    "<p>" +
      esc(x.title + " · " + fk) +
      "</p><p>Column names and types match a declared or possible key. This does not establish referential integrity. Use Reconcile to compare samples. This adds an upstream dependency and a foreign key note.</p>",
    "Add to model",
    () =>
      change("save", {
        item: {
          id: x.id,
          rev: x.rev,
          deps: [...x.deps, y.id],
          meta: { ...x.meta, fk: [x.meta.fk, fk].filter(Boolean).join("\n") },
        },
      }),
  );
};
S.actions.deRepo = (id) => {
  const x = find(id);
  modal(
    "Review a public GitHub repository",
    control("repo", "Public repository URL", "url", x?.meta.url || "") +
      "<p>Only the public owner and repository name go to the GitHub API. No files or code are downloaded. Never enter a private project or access token.</p>",
    "Check public metadata",
    async () => {
      const url = val("w_repo").trim();
      if (
        !/^https:\/\/github\.com\/[a-zA-Z0-9_-]+\/[a-zA-Z0-9._-]+\/?$/.test(url)
      )
        throw Error(
          "Use https://github.com/owner/repository without parameters.",
        );
      const info = await api("repository", { url, confirmed: true });
      return () =>
        modal(
          info.title,
          "<pre>" +
            esc(
              [
                info.language,
                info.branch,
                info.license,
                "Last push · " + info.lastPush,
                info.archived ? "Archived" : "Public",
              ].join("\n"),
            ) +
            "</pre>",
          "Save reference",
          () =>
            change("save", {
              item: {
                ...x,
                kind: "repository",
                title: info.title,
                project: x ? x.project : W.project || null,
                meta: { ...x?.meta, ...info },
              },
            }),
        );
    },
  );
};
S.actions.deChat = async (id) =>
  (await import("./chat.js")).fromDataset(find(id));
S.actions.deQuality = async (id) => (await import("./quality.js")).open(+id);
function quality(x) {
  const p = JSON.parse(x.meta.profile || "null");
  if (!p)
    return label(
      x.title,
      "No profile yet",
      btn("profile", "upload", "Profile", "", x.id),
    );
  const h = x.meta.fresh || 24,
    late = Date.now() - p.modified > +h * 3600000;
  return `<section><div class="line spread"><h2>${esc(x.title)}</h2><div class="line">${btn("deChat", "message-square-text", "Ask Chat", "soft", x.id)}${p.sample ? btn("deQuality", "list-filter", "Quality checks", "soft", x.id) : ""}${btn("profile", "upload", "New version", "", x.id)}</div></div>
 <p>${esc(p.name)} · ${bytes(p.size)} · ${p.sample ? p.sample + " sampled rows · " + p.duplicates + " duplicate rows · " + p.completeness + "% complete" : p.total + " rows · Parquet footer only"} · ${late ? "Older than target" : "Within freshness target"} by file modification time</p><p>${esc(x.meta.drift || "Initial schema")}</p>
 <div class="scroll"><table><thead><tr><th>Column</th><th>Observed type</th><th>Nulls</th><th>Repeated values</th><th>Possible key</th></tr></thead><tbody>${p.columns.map((c) => `<tr><td>${esc(c.name)}</td><td>${esc(c.type)}</td><td>${c.nulls ?? "—"}</td><td>${c.duplicates ?? "—"}</td><td>${c.candidate ? "Sample only" : "—"}</td></tr>`).join("")}</tbody></table></div><pre>${esc(x.meta.quality)}</pre></section>`;
}
let trace;
export function init() {
  if (section === "Lineage") trace?.setup();
}
export async function view() {
  const datasets = rows("dataset"),
    stages = rows("stage"),
    pipelines = rows("pipeline");
  let body = "";
  if (section === "Lineage") {
    trace = await import("./lineage.js");
    body = trace.lineage();
  }
  if (section === "Sources") {
    body =
      action("source", "New source", "soft") +
      rows("source")
        .map((x) =>
          label(
            x.title,
            [
              x.meta.system,
              x.meta.owner,
              x.meta.refresh,
              datasets.filter((d) => +d.meta.sourceId === x.id).length +
                " datasets",
            ]
              .filter(Boolean)
              .join(" · "),
            editBtn(x),
            "database",
          ),
        )
        .join("");
  }
  if (section === "GitHub") {
    body =
      btn("deRepo", "plus", "Check public repository", "soft") +
      rows("repository")
        .map((x) =>
          label(
            x.title,
            [
              x.meta.language,
              x.meta.branch,
              x.meta.lastPush,
              x.meta.license,
              x.meta.archived ? "Archived" : "",
              x.meta.purpose,
            ]
              .filter(Boolean)
              .join(" · "),
            external(x.meta.url) +
              btn("deRepo", "refresh-cw", "Refresh", "", x.id) +
              editBtn(x),
            "link",
          ),
        )
        .join("");
  }
  if (section === "Datasets")
    body = datasets
      .map((x) =>
        label(
          x.title,
          [
            find(x.meta.sourceId)?.title || x.meta.source,
            x.meta.owner,
            x.meta.classification,
            x.meta.version,
            x.meta.model,
          ]
            .filter(Boolean)
            .join(" · "),
          external(x.meta.url || "") +
            btn("profile", "upload", "Profile", "", x.id) +
            editBtn(x),
          "database",
        ),
      )
      .join("");
  if (section === "Quality") body = datasets.map(quality).join("");
  if (section === "Model" || section === "Pipelines") {
    const isModel = section === "Model",
      nodes = isModel ? datasets : stages;
    body =
      (isModel
        ? "<h2>Possible relationships</h2>" +
          (suggestions(datasets) ||
            "<p>No new key matches among the profiled columns. Add dependencies in Edit to model known links.</p>") +
          "<h2>Tables and upstream links</h2>"
        : pipelines.map(listRow).join("")) +
      nodes
        .map(
          (x) =>
            `<div class="graph"><div>${x.deps.map((id) => btn("wEdit", "database", find(id)?.title, "", id)).join("") || "<p>Source</p>"}</div><span>→</span><section><small>${esc(isModel ? x.meta.model : x.meta.layer)}</small><h3>${esc(x.title)}</h3><p>${esc(find(x.parent)?.title || "")}</p><pre>${esc(isModel ? [x.meta.grain, x.meta.pk && "PK " + x.meta.pk, x.meta.fk, x.meta.dictionary].filter(Boolean).join("\n") : x.meta.code)}</pre>${editBtn(x)}</section></div>`,
        )
        .join("");
  }
  if (section === "Runs") body = rows("run").map(listRow).join("");
  if (section === "Lifecycle")
    body =
      "<p>Choose Data engineering in the new project template to track these steps.</p>" +
      lifecycle
        .map((x, i) => label(x, "Step " + (i + 1), "", "circle-check"))
        .join("") +
      action("project");
  return (
    head(
      "Data Engineering Studio",
      "Local metadata and planning. Code and pipelines are never executed.",
      btn("deCompare", "list-filter", "Reconcile") +
        btn("profile", "upload", "Import files", "primary") +
        action("dataset", "Register", ""),
    ) +
    `<section><div class="tabs">${tabs.map((t) => `<button data-do="deTab" data-arg="${t}" class="${section === t ? "selected" : ""}">${t}</button>`).join("")}</div><div class="line">${action("pipeline", "Pipeline", "")}${action("stage", "Stage", "")}${action("run", "Log run", "")}${link("notes", "Code & documentation")}</div>
 <p>Select multiple CSV, JSON, JSONL and Parquet files together. Profiles use up to 500 rows within 1 MB or a Parquet footer. Only metadata is saved.</p>${body || blank("No " + section.toLowerCase() + " yet", "Register metadata or select a CSV, JSON, JSONL or Parquet file.", btn("profile", "upload", "Import files", "soft"))}</section>`
  );
}
S.actions.deTab = (t) => {
  section = t;
  S.actions.wReload();
};
async function profileItem(f, id, project) {
  const p = await profileFile(f);
  const x = (id && find(id)) || {
    kind: "dataset",
    title: f.name.slice(0, 180),
    meta: {},
    project,
  };
  const schema = (p) => p.columns.map((c) => c.name + " · " + c.type);
  const old = x.meta.profile ? schema(JSON.parse(x.meta.profile)) : [];
  const current = schema(p);
  const drift = old.length
    ? "Added or changed: " +
      (current.filter((k) => !old.includes(k)).join(", ") || "none") +
      " · Removed or changed: " +
      (old.filter((k) => !current.includes(k)).join(", ") || "none")
    : "";
  const profile = JSON.stringify({
    ...p,
    size: f.size,
    modified: f.lastModified,
    name: f.name,
  });
  return {
    ...x,
    meta: {
      ...x.meta,
      profile,
      drift,
      dictionary: x.meta.dictionary || current.join("\n"),
      version: String((parseInt(x.meta.version) || 0) + 1),
    },
  };
}
S.actions.profile = (id) => {
  const space = W.space.id,
    project = W.project || null;
  choose(
    formats,
    async (selection) => {
      const files = id ? [selection] : selection;
      if (files.length > 100) throw Error("Choose up to 100 files at once.");
      const failed = [],
        saved = [];
      let stopped = false;
      if (files.length > 1) {
        modal(
          "Import datasets",
          '<p role="status" id="importProgress"></p><progress id="importMeter" max="' +
            files.length +
            '" value="0"></progress><p>Each successful file is saved as a separate dataset. Closing stops the remaining queue.</p>',
        );
        $("modal").addEventListener(
          "close",
          () => {
            stopped = true;
          },
          { once: true },
        );
      }
      for (const [i, f] of files.entries()) {
        if (stopped || space !== W.space.id || S.page !== "data") break;
        if ($("importProgress"))
          $("importProgress").textContent =
            i + 1 + " of " + files.length + " · " + f.name;
        try {
          const item = await profileItem(f, id, project);
          if (stopped) break;
          await call("save", { item, space });
          saved.push(f.name);
        } catch (e) {
          failed.push([f.name, e.message]);
        }
        if ($("importMeter")) $("importMeter").value = i + 1;
      }
      if (space === W.space.id && S.page === "data" && saved.length) {
        section = files.length > 1 ? "Datasets" : "Quality";
        refresh();
      }
      if ($("importProgress")) S.actions.close();
      if (failed.length && !stopped)
        modal(
          saved.length + " imported · " + failed.length + " failed",
          failed
            .map(([name, why]) => label(name, why, "", "circle-alert"))
            .join(""),
        );
      else toast(saved.length + " of " + files.length + " datasets imported");
    },
    !id,
  );
};
S.actions.deCompare = () => {
  modal(
    "Reconcile data samples",
    `<p>Compare up to 500 rows per file, within the first 500 KB. Missing matches can reflect sampling. Data stays local. No code is executed.</p>
 <div class="formGrid">${["left", "right"].map((k, i) => `<label>${i ? "Reference" : "Source"} file<input id="file_${k}" type="file" accept=".csv,.json,.jsonl"></label>${control(k, i ? "Reference key" : "Source key")}`).join("")}
 ${control("column", "Optional numeric source column")}${control("operator", "Rule", ["at least", "at most", "equal"])}${control("value", "Numeric target", "number")}</div>`,
    "Compare",
    async () => {
      const samples = await Promise.all(
        ["left", "right"].map(async (k) => {
          const f = $("file_" + k).files[0];
          if (!f) throw Error("Select both files.");
          return {
            text: await f.slice(0, 500000).text(),
            ext: f.name.split(".").pop().toLowerCase(),
            truncated: f.size > 500000,
          };
        }),
      );
      const rule = Object.fromEntries(
        ["left", "right", "column", "operator", "value"].map((k) => [
          k,
          val("w_" + k).trim(),
        ]),
      );
      const result = await api("reconcile", { samples, ...rule });
      const title = "Reconciliation · " + rule.left + " → " + rule.right;
      const body = [
        ...samples.map(
          (x, i) => $(i ? "file_right" : "file_left").files[0].name,
        ),
        rule.column ? rule.column + " " + rule.operator + " " + rule.value : "",
        ...Object.entries(result).map(([k, v]) => k + " — " + v),
      ].join("\n");
      return () =>
        modal(
          title,
          "<pre>" +
            esc(body) +
            "</pre><p>Sample report only. Unmatched keys can occur outside the selected rows.</p>",
          "Save as note",
          () =>
            change("save", {
              item: { kind: "note", project: W.project || null, title, body },
            }),
        );
    },
  );
};
