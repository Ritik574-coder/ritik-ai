const { chromium } = require("playwright"),
  { AxeBuilder } = require("@axe-core/playwright");
const { spawn } = require("node:child_process"),
  assert = require("node:assert/strict");
const server = spawn("python3", ["-B", "tests/fixture.py"], {
  stdio: ["ignore", "pipe", "inherit"],
  env: { ...process.env, STUDIO_OLLAMA_MODEL: "fixture-only" },
});
(async () => {
  const [port, dir] = await new Promise((resolve) =>
    server.stdout.once("data", (d) => resolve(d.toString().trim().split(" "))),
  );
  const browser = await chromium.launch({
    executablePath: process.env.CHROME || "/opt/google/chrome/chrome",
  });
  const ctx = await browser.newContext({
      viewport: { width: 1366, height: 800 },
    }),
    p = await ctx.newPage();
  const errors = [];
  p.setDefaultTimeout(12000);
  p.on("pageerror", (e) => errors.push(e.message));
  p.on("request", (r) => {
    if (
      !r.url().startsWith("http://127.0.0.1:" + port + "/") &&
      !r.url().startsWith("blob:")
    )
      errors.push("External request");
  });
  const click = (a, arg, root = "main") =>
    p
      .locator(
        root +
          ' [data-do="' +
          a +
          '"]' +
          (arg === undefined ? "" : '[data-arg="' + arg + '"]'),
      )
      .first()
      .click();
  const nav = async (k) => {
    await click("go", k, "aside");
    await p.waitForSelector("#workspace > :not(.skeleton)");
    assert(!(await p.innerText("main")).includes("Could not load"), k);
  };
  const save = async () => {
    await click("accept", undefined, "dialog");
    await p.waitForSelector("dialog", { state: "hidden" });
    await p.waitForSelector("#workspace > :not(.skeleton)");
  };
  const shot = (name) => p.screenshot({ path: "/tmp/vs-" + name + ".png" });
  const violations = [];
  async function axe(route) {
    const result = await new AxeBuilder({ page: p })
      .withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"])
      .analyze();
    for (const v of result.violations) {
      console.log(
        "AXE",
        route,
        v.id,
        v.nodes.length,
        v.nodes[0].target,
        v.nodes[0].failureSummary,
      );
      violations.push([route, v.id]);
    }
  }
  try {
    await p.goto("http://127.0.0.1:" + port + "/");
    await p.waitForSelector(".welcome");
    const perf = await p.evaluate(() => ({
      dom_ms: Math.round(performance.now()),
      heap_bytes: performance.memory?.usedJSHeapSize,
      resources: performance
        .getEntriesByType("resource")
        .map((x) => [
          x.name.split("/").pop(),
          x.encodedBodySize,
          x.decodedBodySize,
        ]),
    }));
    console.log("Initial page", JSON.stringify(perf));
    assert(
      perf.resources
        .filter((r) => r[0].endsWith(".js"))
        .reduce((n, r) => n + r[1], 0) < 300000,
    );
    await axe("home");
    await nav("spaces");
    await click("wSpace", "new");
    await p.fill("#w_name", "QA");
    await save();
    await nav("plans");
    await click("wNew", "project");
    await p.fill("#w_title", "Warehouse");
    await p.fill("#w_phases", "Intake\nQuality review");
    await p.selectOption("#w_template", "Data engineering");
    await save();
    await p.getByText("0 / 15 · 0%").waitFor();
    await click("wProject");
    await p.waitForSelector(".bulk");
    await click("wNew", "task");
    assert.equal(await p.inputValue("#w_parent"), "");
    await p.fill("#w_title", "Validate shipments");
    await p.fill("#w_phase", "Intake");
    await p.fill("#w_due", "2027-02-02T13:30");
    await p.fill("#w_checklist", "Read\n  Inspect data");
    await save();
    await p.locator("details summary").first().click();
    await p.locator("[data-check]").first().check();
    await p.getByText("Checklist · 1/2").waitFor();
    await p.selectOption("#wPhaseFilter", "+Intake");
    await p.waitForSelector(".bulk");
    assert.equal(await p.locator(".bulk").count(), 1);
    await p.locator(".bulk").check();
    await click("wAssignPhase");
    await p.fill("#w_phaseAssign", "Quality review");
    await save();
    await p.getByText("No matching tasks").waitFor();
    await nav("plans");
    await p.locator(".phaseStats summary").click();
    await p
      .locator(".phaseStats .row")
      .filter({ hasText: "Quality review" })
      .getByText("Show tasks")
      .click();
    await p.waitForSelector(".bulk");
    assert.equal(await p.inputValue("#wPhaseFilter"), "+Quality review");
    await p.selectOption("#wPhaseFilter", "");
    await p.locator(".bulk").nth(15).waitFor();
    await click("wView", "Kanban");
    await p.waitForSelector("[data-lane]");
    await shot("board");
    await axe("board");
    await p
      .locator("[data-drag]")
      .filter({ hasText: "Validate shipments" })
      .dragTo(p.locator('[data-lane="In progress"]'));
    await p.locator('[data-lane="In progress"] [data-drag]').waitFor();
    for (const v of ["Table", "Progress", "Gantt", "Timeline", "List"]) {
      await click("wView", v);
      await p.waitForSelector("#workspace .tabs");
      assert(!(await p.innerText("main")).includes("Could not load"));
    }
    await click("wNew", "task");
    await p.fill("#w_title", "Past deadline");
    await p.fill("#w_due", "2020-01-01T12:00");
    await p.fill("#w_estimate", "45");
    await save();
    await nav("calendar");
    const overdueId = await p
      .locator('[data-do="wTomorrow"]')
      .first()
      .getAttribute("data-arg");
    await click("wTomorrow", overdueId);
    await p
      .locator("dialog")
      .getByText(/45 min/)
      .waitFor();
    await save();
    await p
      .locator(`[data-do="wTomorrow"][data-arg="${overdueId}"]`)
      .waitFor({ state: "hidden" });
    await click("wNew", "event");
    await p.fill("#w_title", "Standup");
    await p.fill("#w_start", "2027-02-02T09:30");
    await p.fill("#w_due", "2027-02-02T10:00");
    await p.selectOption("#w_repeat", "weekly");
    await save();
    await p.fill("#wAnchor", "2027-02-02");
    await p
      .locator("[data-day='2027-02-09']")
      .getByText(/Standup/)
      .waitFor();
    await click("wRoutine", "morning");
    assert.equal(await p.inputValue("#w_repeat"), "daily");
    assert.equal(await p.inputValue("#w_title"), "Morning routine");
    await p.keyboard.press("Escape");
    await click("wRoutine", "evening");
    assert.equal(await p.inputValue("#w_title"), "Evening routine");
    await p.keyboard.press("Escape");
    await click("wNew", "event");
    await p.fill("#w_title", "Review window");
    await p.selectOption("#w_span", "All day");
    await p.fill("#w_start", "2027-02-03");
    await p.locator("#w_start").blur();
    assert.equal(await p.inputValue("#w_due"), "2027-02-04");
    await p.fill("#w_location", "Studio A");
    await p.selectOption("#w_repeat", "daily");
    await p.fill("#w_interval", "2");
    await p.fill("#w_repeatCount", "4");
    await p.fill("#w_skipDates", "2027-02-05");
    await save();
    const review = (date) =>
      p
        .locator('[data-day="2027-02-' + date + '"]')
        .getByText(/All day Review window · Studio A/);
    await review("03").waitFor();
    await review("07").waitFor();
    assert.equal(await review("05").count(), 0);
    await review("07").dragTo(p.locator('[data-day="2027-02-08"]'));
    await p.getByText("Move one occurrence?").waitFor();
    await save();
    await review("08").waitFor();
    assert.equal(await review("07").count(), 0);
    await review("09").waitFor();
    await shot("calendar");
    const exported = p.waitForEvent("download");
    await click("wICS");
    const calendarFile = await exported;
    assert.equal(calendarFile.suggestedFilename(), "schedule.ics");
    const ics = require("node:fs").readFileSync(
      await calendarFile.path(),
      "utf8",
    );
    assert(ics.includes("RRULE:FREQ=DAILY;INTERVAL=2;COUNT=4"));
    assert(ics.includes("EXDATE;VALUE=DATE:20270207"));
    assert(ics.includes("DTSTART;VALUE=DATE:20270208"));
    const chooser = p.waitForEvent("filechooser");
    await click("wImport");
    await (
      await chooser
    ).setFiles({
      name: "team.ics",
      mimeType: "text/calendar",
      buffer: Buffer.from(
        ics.replace(
          "END:VCALENDAR",
          "BEGIN:VEVENT\r\nSUMMARY:Team <workshop>\r\nDTSTART;VALUE=DATE:20270211\r\nEND:VEVENT\r\nEND:VCALENDAR",
        ),
      ),
    });
    await p
      .locator('[data-day="2027-02-11"]')
      .getByText("All day Team <workshop>")
      .waitFor();
    assert.equal(await review("03").count(), 1);
    console.log(
      "PASS calendar routines, all-day exceptions, drag, ICS download and import",
    );
    await nav("data");
    const f = p.waitForEvent("filechooser");
    await click("profile");
    await (
      await f
    ).setFiles({
      name: "sample.csv",
      mimeType: "text/csv",
      buffer: Buffer.from("id,test\n1,\n2,yes\n"),
    });
    await p.getByText(/75% complete/).waitFor();
    await click("deChat");
    await p.waitForSelector("#chatText");
    assert.equal(await p.inputValue("#chatMode"), "Data engineering");
    assert.match(await p.inputValue("#chatText"), /Sample rows: 2/);
    assert.match(await p.inputValue("#chatText"), /test \(1\/2\)/);
    assert.doesNotMatch(await p.inputValue("#chatText"), /yes/);
    await nav("data");
    await click("deQuality");
    await p.check("#required0");
    await p.check("#distinct0");
    await p.fill("#w_lo0", "0");
    await click("accept", undefined, "dialog");
    await p.setInputFiles("#qFile", {
      name: "check.csv",
      mimeType: "text/csv",
      buffer: Buffer.from("id,test\n-1,DRAFT_VALUE\n-1,other\n"),
    });
    await click("accept", undefined, "dialog");
    await p.getByText("id · range", { exact: true }).waitFor();
    await p.getByText("id · unique", { exact: true }).waitFor();
    assert(!(await p.innerText("dialog")).includes("DRAFT_VALUE"));
    const downloading = p.waitForEvent("download");
    await click("qDownload", undefined, "dialog");
    assert.match((await downloading).suggestedFilename(), /^quality-.*\.json$/);
    await click("qBack", undefined, "dialog");
    await click("qReport", undefined, "dialog");
    await p.getByText("id · unique", { exact: true }).waitFor();
    await click("close", undefined, "dialog");
    await click("deTab", "Sources");
    await click("wNew", "source");
    await p.fill("#w_title", "Order feed");
    await save();
    await p.getByText("Order feed", { exact: true }).waitFor();
    await click("deTab", "Datasets");
    const matching = p.waitForEvent("filechooser");
    await click("profile");
    await (
      await matching
    ).setFiles({
      name: "facts.csv",
      mimeType: "text/csv",
      buffer: Buffer.from("sample_id,amount\n1,4\n1,6\n"),
    });
    await p.getByText("facts.csv", { exact: true }).waitFor();
    await click("deTab", "Model");
    await click("deLink");
    await save();
    await p
      .locator(".graph pre")
      .filter({ hasText: "sample_id → sample.csv.id" })
      .waitFor();
    await click("wNew", "stage");
    await p.fill("#w_title", "Clean shipments");
    await p.selectOption("#w_deps", { label: "facts.csv" });
    await p.selectOption("#w_layer", "Silver");
    await save();
    await click("deTab", "Lineage");
    await p.locator("svg.lineageChart").waitFor();
    await p.selectOption("#traceFrom", {
      label: "Warehouse · facts.csv · dataset",
    });
    await p.getByText("1 upstream · 1 downstream").waitFor();
    assert.equal(await p.locator(".lineageChart g").count(), 3);
    assert.equal(await p.locator(".lineageChart path[marker-end]").count(), 2);
    assert((await p.locator("svg.lineageChart").boundingBox()).width > 800);
    await p.locator(".traceDiagram").scrollIntoViewIfNeeded();
    await shot("lineage");
    await p.selectOption("#traceSide", "Impact");
    assert.equal(await p.locator(".lineageChart g").count(), 2);
    assert.deepEqual(
      await p.locator(".lineageChart g title").allTextContents(),
      ["facts.csv", "Clean shipments"],
    );
    const svgDownload = p.waitForEvent("download");
    await click("traceExport");
    const svg = await svgDownload;
    assert.equal(svg.suggestedFilename(), "lineage.svg");
    const diagram = require("node:fs").readFileSync(await svg.path(), "utf8");
    assert(diagram.includes("Clean shipments") && !diagram.includes("<script"));
    await nav("notes");
    await click("wNew", "note");
    await p.fill("#w_title", "Field guide");
    await p.fill("#w_body", "Safe <img src=x>\n- shipment_line_id");
    await click("nSwitch", undefined, "dialog");
    await p.locator("#noteVisual").evaluate((box) => {
      const r = document.createRange();
      r.setStart(box.firstChild.firstChild, 0);
      r.setEnd(box.firstChild.firstChild, 4);
      const sel = getSelection();
      sel.removeAllRanges();
      sel.addRange(r);
    });
    await click("wFormat", "**", "dialog");
    assert.equal(await p.locator("#noteVisual strong").innerText(), "Safe");
    assert.equal(await p.locator("#noteVisual img,#noteVisual em").count(), 0);
    await click("nSwitch", undefined, "dialog");
    assert.equal(
      await p.inputValue("#w_body"),
      "**Safe** <img src=x>\n- shipment_line_id",
    );
    await save();
    assert.equal(await p.locator(".markdown img").count(), 0);
    await p.keyboard.press("Control+k");
    await p.fill("#query", "Field guide");
    await click("wJump", undefined, "dialog");
    await p.waitForSelector("#w_title");
    await click("close", undefined, "dialog");
    await nav("tools");
    await p.waitForSelector(".toolGrid article");
    await p.fill("#toolQuery", "LangChain");
    await p.getByText("langchain", { exact: true }).first().waitFor();
    await click("toolFav");
    await p.waitForSelector(".gold");
    await click("toolMode", "Favorites");
    await p.waitForSelector(".toolGrid article");
    await axe("tools");
    await click("toolMode", "Releases");
    await p.waitForSelector(".toolGrid article");
    await click("toolInfo");
    await p.locator("dialog a").first().waitFor();
    await click("close", undefined, "dialog");
    await nav("rules");
    await click("wNew", "rule");
    await p.fill("#w_title", "Review tasks");
    await p.selectOption("#w_status", "Enabled");
    await save();
    await click("rRun");
    await p.getByText("Success").waitFor();
    await nav("inbox");
    await p.getByText("Review tasks").waitFor();
    await nav("home");
    await shot("home");
    await click("wTimer");
    await save();
    await p.waitForSelector("#wClock");
    await click("wTimer");
    await save();
    await nav("learning");
    await click("rOutline");
    await p.fill("#w_courseName", "Database design");
    await p.fill("#w_chapters", "Entities\nRelationships");
    await save();
    await p.getByText("Relationships", { exact: true }).first().waitFor();
    await click("wNew", "study");
    await p.fill("#w_title", "SQL joins");
    await p.fill("#w_course", "Analytics");
    await save();
    await click("rReview");
    await p.getByText("SQL joins", { exact: true }).waitFor();
    await nav("assistant");
    await click("chatPlanner");
    await click("rRetrieve");
    await p.fill("#w_query", "Field guide");
    await click("accept", undefined, "dialog");
    await p.locator("dialog .excerpt").first().check();
    assert.equal(await p.locator("dialog img").count(), 0);
    await save();
    assert.match(await p.inputValue("#w_prompt"), /Field guide/);
    await click("rToday");
    assert.match(await p.inputValue("#w_prompt"), /SQL joins/);
    await click("connect", undefined, "header");
    await p.fill("#secret", "mock-only");
    await save();
    await p.selectOption("#w_provider", "Ollama");
    await p.waitForSelector("#w_prompt");
    let cloudRequests = 0;
    p.on("request", (req) => {
      if (req.url().endsWith("/api/write")) cloudRequests++;
    });
    await click("rAsk");
    await p.getByText("Run locally", { exact: true }).click();
    await p.getByText("Review with Sarvam", { exact: true }).click();
    await p.getByText("Send to Sarvam", { exact: true }).waitFor();
    assert.equal(cloudRequests, 0);
    await p
      .locator("dialog")
      .getByText(/SQL joins/)
      .waitFor();
    await save();
    await p.getByText("Test suggestion", { exact: true }).waitFor();
    assert.equal(cloudRequests, 1);
    await click("rTasks");
    await p.fill("#w_planTasks", "Check model grain");
    await save();
    await p.reload();
    await p.waitForSelector(".welcome");
    await nav("board");
    await p.getByText("Validate shipments", { exact: true }).waitFor();
    await p.getByText("Check model grain", { exact: true }).first().waitFor();
    for (const size of [1024, 390]) {
      await p.setViewportSize({ width: size, height: 844 });
      for (const k of [
        "home",
        "spaces",
        "plans",
        "board",
        "calendar",
        "data",
        "tools",
        "assistant",
        "rules",
        "notes",
        "research",
        "learning",
        "assets",
        "insights",
        "inbox",
      ]) {
        if (size === 390) await click("sidebar", undefined, "header");
        await nav(k);
        if (k === "home" && size === 390) await shot("phone");
        if (
          await p
            .locator("main")
            .evaluate((x) => x.scrollWidth > x.clientWidth + 1)
        )
          errors.push([size, k]);
      }
    }
    await p.setViewportSize({ width: 1366, height: 800 });
    const seeded = await p.evaluate(async () => {
      const { call } = await import("/workspace.js");
      return (
        await call("batch", {
          items: Array.from({ length: 96 }, (_, i) => ({
            kind: "task",
            title: "Paged task " + String(i).padStart(3, "0"),
          })),
        })
      ).ids.length;
    });
    assert.equal(seeded, 96);
    const nextRead = () =>
      p.waitForResponse(
        (r) =>
          r.url().endsWith("/api/work") &&
          r.request().method() === "POST" &&
          r.request().postDataJSON()?.op === "read",
      );
    const afterBatch = nextRead();
    await nav("board");
    const batchResponse = await (await afterBatch).json();
    assert(batchResponse.incremental);
    assert.equal(
      batchResponse.items.filter((x) => x.title.startsWith("Paged task "))
        .length,
      96,
    );
    await p.fill("#wQuery", "Paged task");
    await p.getByText("96 tasks · Page 1 of 2").waitFor();
    assert.equal(await p.locator(".bulk").count(), 80);
    await click("wBoardPage", "1");
    await p.getByText("96 tasks · Page 2 of 2").waitFor();
    assert.equal(await p.locator(".bulk").count(), 16);
    await click("wView", "Table");
    await p.getByText("96 tasks · Page 1 of 2").waitFor();
    assert.equal(await p.locator("tbody tr").count(), 80);
    console.log(
      "PASS phase assignment and filters, paged lists, versioned quality checks, history and exports, lineage trace, reviewed provider fallback",
    );
    const noChanges = nextRead();
    await click("wView", "List");
    const unchanged = await (await noChanges).json();
    assert(unchanged.incremental);
    assert.deepEqual(unchanged.items, []);
    assert.deepEqual(unchanged.sessions, []);
    const peer = await ctx.newPage();
    await peer.goto(p.url());
    await peer.waitForSelector(".welcome");
    await p.bringToFront();
    const remoteSave = async (item) =>
      peer.evaluate(async (item) => {
        const { call } = await import("/workspace.js");
        return call("save", { item });
      }, item);
    const incoming = nextRead();
    const added = await remoteSave({
      kind: "task",
      title: "Paged task 000 shared",
    });
    const single = await (await incoming).json();
    assert(single.incremental);
    assert.deepEqual(
      single.items.map((x) => x.id),
      [added.id],
    );
    await p.getByText("97 tasks · Page 1 of 2").waitFor();
    await p.locator(".bulk").first().waitFor();
    await click("wNew", "task");
    await p.fill("#w_title", "Unsaved draft kept");
    await remoteSave({ id: added.id, rev: 1, archived: true });
    await peer.evaluate(async (id) => {
      const { call } = await import("/workspace.js");
      await call("delete", { id, rev: 2 });
    }, added.id);
    assert.equal(await p.inputValue("#w_title"), "Unsaved draft kept");
    const onClose = nextRead();
    await p.keyboard.press("Escape");
    const deleted = await (await onClose).json();
    assert.deepEqual(deleted.removedItems, [added.id]);
    await p.getByText("96 tasks · Page 1 of 2").waitFor();
    await peer.close();
    console.log(
      "PASS incremental workspace reads, another tab's insert and deletion, draft protection",
    );
    console.log("Layout and runtime errors", errors);
    assert.deepEqual(errors, []);
    assert.deepEqual(violations, []);
    console.log(
      "PASS workspace Chrome, recurrence, cross-view drag, search, profiling, discovery UI, workflows, timer, restart, responsive, sampled axe checks",
    );
  } catch (e) {
    console.error((await p.innerText("body")).slice(-1200), errors);
    await shot("failure");
    throw e;
  } finally {
    await browser.close();
  }
})().finally(() => server.kill());
