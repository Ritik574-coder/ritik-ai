// Only field definitions, rule revisions and aggregate counts persist.
import { $, S, api, btn, esc, modal, val } from "./core.js";
import { call, control, find, jsonFile, label, stamp } from "./workspace.js";

const types = [
  "any",
  "integer",
  "number",
  "text",
  "boolean",
  "date",
  "timestamp",
  "object",
  "array",
];
const flag = (id, title, on) =>
  `<label class="check"><input type="checkbox" id="${id}" ${on ? "checked" : ""}>${esc(title)}</label>`;
const predicted = (name) =>
  ({
    str: "text",
    bool: "boolean",
    dict: "object",
    list: "array",
    float: "number",
    "integer/number": "number",
  })[name] || (types.includes(name) ? name : "any");

export async function open(id, preset = null) {
  const x = find(id);
  const p = JSON.parse(x.meta.profile);
  const { contract, history } = await call("quality", { id: x.id });
  const current = contract?.revision || 0;
  const target = { id: x.id, rev: x.rev, revision: current, space: x.space };
  const old = new Map(contract?.columns.map((c) => [c.name, c]) || []);
  const changes =
    contract &&
    (old.size !== p.columns.length || p.columns.some((c) => !old.has(c.name)));
  const editor = () =>
    modal(
      "Register schema · " + x.title,
      `<p>Use the current profile as a schema. Each save creates a new version. Blank bounds are ignored. Use Required to reject empty values. Unique checks non-empty values.</p>${changes ? "<p>Columns changed since the last registration. Review the new list before saving.</p>" : ""}
    <div class="formGrid">${control("coverage", "Minimum completeness (%)", "number", contract?.completeness ?? 100, "min=0 max=100 step=0.01")}${control("maxAge", "File freshness limit (hours)", "number", contract?.freshness_hours ?? (x.meta.fresh || 24), "min=0.01 step=0.01")}</div>
    ${flag("extraColumns", "Reject unexpected columns", contract?.reject_extra ?? true)}
    ${p.columns
      .map((c, i) => {
        const saved = old.get(c.name);
        return `<fieldset class="qualityField"><legend>${esc(c.name)}</legend><div class="line">${control("type" + i, "Expected type", types, saved?.expected || predicted(c.type))}${flag("required" + i, "Required", saved?.required ?? false)}${flag("distinct" + i, "Unique", saved?.distinct_values ?? false)}</div><div class="formGrid">${control("lo" + i, "Minimum", "text", saved?.lower_bound ?? "", "inputmode=decimal maxlength=72")}${control("hi" + i, "Maximum", "text", saved?.upper_bound ?? "", "inputmode=decimal maxlength=72")}</div></fieldset>`;
      })
      .join("")}`,
      "Save schema",
      async () => {
        await call("quality-save", {
          ...target,
          completeness: val("w_coverage"),
          freshness_hours: val("w_maxAge"),
          reject_extra: $("extraColumns").checked,
          columns: p.columns.map((c, i) => ({
            name: c.name,
            expected: val("w_type" + i),
            required: $("required" + i).checked,
            distinct_values: $("distinct" + i).checked,
            lower_bound: val("w_lo" + i).trim(),
            upper_bound: val("w_hi" + i).trim(),
          })),
        });
        return () => open(x.id,preset);
      },
    );
  const report = async (run) => {
    const r = await call("quality", { id: x.id, space: x.space, run });
    const result = r.result;
    const mapping = result.relationship;
    const failed = result.checks.length - result.passed;
    modal(
      x.title + " · " + (failed ? failed + " failed" : "All checks passed"),
      `<p>Schema v${r.contract.revision} · ${esc(stamp(r.created))} · ${result.rows} ${result.partial ? "sampled rows (limit reached)" : "rows checked"} · ${result.passed} of ${result.checks.length} checks passed</p>
      <p>${result.full ? "Full file · " + esc(result.format.toUpperCase()) : "Sample results only"}. Original rows are not stored.</p>
      ${mapping ? `<fieldset class="qualityField"><legend>Foreign key match</legend><b>${esc(mapping.source.join(" + "))} → ${esc(mapping.target.join(" + "))}</b><p>${mapping.matched} of ${result.rows} source rows matched · ${mapping.referenceRows} reference rows · ${mapping.unused} unused reference keys</p></fieldset>` : ""}
      <div class="line">${btn("qDownload", "download", "Export JSON")}${btn("qBack", "arrow-left", "History")}</div>
      ${[...result.checks]
        .sort((a, b) => Number(a.passed) - Number(b.passed))
        .map((c) =>
          label(
            c.label,
            c.detail,
            c.passed ? "Pass" : '<strong class="danger">Fail</strong>',
            c.passed ? "circle-check" : "file-text",
          ),
        )
        .join("")}`,
    );
    S.actions.qDownload = () =>
      jsonFile(
        { dataset: x.title, created: r.created, contract: r.contract, result },
        "quality-" + x.id + "-" + run,
      );
    S.actions.qBack = () => open(x.id);
  };
  if (!current || preset?.pairs.some(([name])=>!old.has(name))) return editor();
  modal(
    "Quality checks · " + x.title,
    `<p>Schema v${current} · ${contract.columns.length} columns · ${contract.completeness}% completeness target · ${contract.freshness_hours} h freshness</p>
    ${btn("qEdit", "square-pen", "Review rules")}
    <fieldset class="qualityField" id="qInputs"><legend>Check a delivery</legend>
    <label>Choose files with this schema<input type="file" id="qFile" multiple accept=".csv,.json,.jsonl"></label>
    ${flag("qFull", "Check every row · CSV or JSONL", false)}
    <p id="qSample">Sample up to 500 rows within 1 MB of each CSV, JSON or JSONL file.</p>
    <div id="qFullOptions" hidden><p>Each scan runs locally. Limits include the reference file, up to 128 MiB, 1 million rows and 6 million cells. Each delivery gets a separate report.</p>
    ${flag("qJoin", "Check foreign keys against a reference file", false)}
    <div id="qMapping" hidden>
    ${preset ? '<p>Model reference · <strong>'+esc(preset.title)+'</strong>. Select both files again. Edits here apply only to this scan.</p>' : ""}
    ${flag("qUnique","One-to-one · require unique source keys",false)}
    <label>Reference file<input type="file" id="qReference" accept=".csv,.jsonl"></label>
    <p>Match exact text, including spaces and leading zeros. Missing key parts fail the check. Leave extra pairs blank for a single key.</p>
    ${[0, 1, 2].map((i) => `<div class="formGrid"><label>Source column ${i + 1}<select id="qKey${i}">${i ? '<option value="">None</option>' : ""}${contract.columns.map((c) => `<option value="${esc(c.name)}">${esc(c.name)}</option>`).join("")}</select></label><label>Reference column ${i + 1}<input id="qRef${i}" maxlength="160" placeholder="Exact name"></label></div>`).join("")}
    </div></div></fieldset>
    <div id="qWorking" hidden><p role="status" id="qStatus"></p><button id="qStop" type="button">Stop scan</button></div>
    <h3>Recent results</h3>${history.map((r) => label(stamp(r.created) + " · v" + r.revision, (r.full ? "Full file" : "Sample") + " · " + r.rows + " rows · " + r.passed + "/" + r.total + " passed", btn("qReport", "file-text", "View report", "", r.id))).join("") || "<p>Choose a file to run your first checks.</p>"}`,
    "Run checks",
    async () => {
      const files = [...$("qFile").files],
        full = $("qFull").checked,
        join = full && $("qJoin").checked;
      if (!files.length || files.length > 10)
        throw Error("Select 1–10 files with the same schema.");
      const ref = join ? $("qReference").files[0] : null;
      if (join && !ref?.size) throw Error("Select a non-empty reference file.");
      const ext = (f) => f.name.split(".").pop().toLowerCase();
      const pairs = [0, 1, 2]
        .map((i) => [val("qKey" + i), val("qRef" + i)])
        .filter(([a, b]) => a || b);
      if (join && pairs.some(([a, b]) => !a || !b))
        throw Error("Complete both fields in each key pair.");
      const reference = ref
        ? {
            bytes: ref.size,
            uniqueSource: $("qUnique").checked,
            ext: ext(ref),
            source: pairs.map((x) => x[0]),
            target: pairs.map((x) => x[1]),
          }
        : null;
      const reports = [],
        status = $("qStatus"),
        stop = $("qStop");
      let cancelled = false,
        request;
      stop.onclick = async () => {
        cancelled = true;
        stop.disabled = true;
        status.textContent = "Stopping…";
        if (full && request)
          await api("quality-progress", { request, stop: true }).catch(
            () => {},
          );
      };
      $("qInputs").disabled = true;
      $("qWorking").hidden = false;
      stop.disabled = false;
      try {
        for (const [i, file] of files.entries()) {
          if (cancelled) break;
          const title = i + 1 + " of " + files.length + " · " + file.name;
          status.textContent = title + " · Reading";
          request = crypto.randomUUID();
          const data = {
            ...target,
            ext: ext(file),
            modified: file.lastModified,
            request,
          };
          let timer;
          try {
            let result;
            if (!file.size) throw Error("The selected file is empty.");
            if (full) {
              if (file.size + (ref?.size || 0) > 128 * 1024 * 1024)
                throw Error("The combined scan exceeds 128 MiB.");
              if (
                ![file, ref]
                  .filter(Boolean)
                  .every((f) => ["csv", "jsonl"].includes(ext(f)))
              )
                throw Error("Use CSV or JSONL for full scans.");
              const header = new Blob([JSON.stringify({ ...data, reference })]);
              const token = request;
              timer = setInterval(async () => {
                try {
                  const progress = await api("quality-progress", {
                    request: token,
                    stop: cancelled,
                  });
                  if (progress.active && !cancelled && token === request)
                    status.textContent =
                      title +
                      " · " +
                      progress.phase +
                      " · " +
                      progress.rows.toLocaleString() +
                      " rows";
                } catch {}
              }, 1400);
              result = await api(
                "quality-scan",
                new Blob([header, ...(ref ? [ref] : []), file]),
                { "X-Quality-Header": String(header.size) },
              );
            } else {
              const raw = await file.slice(0, 1000000).arrayBuffer();
              const text = new TextDecoder("utf-8", { fatal: true }).decode(
                raw,
                { stream: file.size > 1000000 },
              );
              result = await call("quality-run", {
                ...data,
                text,
                truncated: file.size > 1000000,
              });
            }
            reports.push({ name: file.name, run: result.run });
          } catch (e) {
            if (files.length === 1) throw e;
            reports.push({ name: file.name, error: e.message });
          } finally {
            clearInterval(timer);
            request = null;
          }
        }
      } finally {
        $("qInputs").disabled = false;
        $("qWorking").hidden = true;
      }
      if (files.length === 1 && reports[0]?.run)
        return () => report(reports[0].run);
      return () =>
        modal(
          cancelled ? "Scan stopped" : "Delivery reports",
          reports
            .map((r) =>
              label(
                r.name,
                r.error || "Report saved",
                r.run
                  ? btn("qReport", "file-text", "View report", "", r.run)
                  : "",
              ),
            )
            .join("") + btn("qBack", "arrow-left", "History"),
        );
    },
  );
  $("qFull").onchange = () => {
    $("qFullOptions").hidden = !$("qFull").checked;
    $("qSample").hidden = $("qFull").checked;
    $("qFile").accept = $("qFull").checked
      ? ".csv,.jsonl"
      : ".csv,.json,.jsonl";
  };
  $("qJoin").onchange = () => ($("qMapping").hidden = !$("qJoin").checked);
  if (preset) {
    for (const id of ["qFull","qJoin"]) {
      $(id).checked=true;
      $(id).onchange();
    }
    $("qUnique").checked = preset.cardinality==="1:1";
    preset.pairs.forEach(([source,target],i)=>{
      $("qKey"+i).value=source;
      $("qRef"+i).value=target;
    });
  }
  S.actions.qEdit = editor;
  S.actions.qReport = report;
  S.actions.qBack = () => open(x.id);
}
