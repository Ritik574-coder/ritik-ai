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
    const ids = await p.evaluate(async () => {
      const { call } = await import("/workspace.js");
      const item = async (d) => (await call("save", { item: d })).id;
      const project = await item({
        kind: "project",
        title: "Warehouse refresh",
      });
      const make = (
        title,
        start,
        due,
        status,
        phase,
        deps = [],
        kind = "task",
      ) =>
        item({
          project,
          kind,
          title,
          status,
          meta: { phase },
          deps,
          start: start ? "2027-02-" + start + "T09:00" : null,
          due: due ? "2027-02-" + due + "T17:00" : null,
        });
      const a = await make(
        "Map source columns",
        "08",
        "09",
        "Done",
        "Discovery",
      );
      const b = await make(
        "Load order history",
        "10",
        "12",
        "In progress",
        "Ingestion",
        [a],
      );
      const c = await make(
        "Reconcile returns",
        "12",
        "14",
        "Blocked",
        "Quality",
        [b],
      );
      const d = await make("Refresh daily sales", "15", "17", "To do", "Mart", [
        c,
      ]);
      const e = await make(
        "Publish dashboard",
        null,
        "18",
        "To do",
        "Release",
        [d],
        "milestone",
      );
      const f = await make(
        "Write the handover",
        null,
        null,
        "To do",
        "Release",
      );
      return { a, b, c, d, e, f, project };
    });
    const check = async (id) =>
      p.evaluate(async (id) => {
        const { call, local } = await import("/workspace.js");
        const row = (await call("read")).items.find((x) => x.id === id);
        return {
          start: row.start == null ? null : local(row.start),
          due: row.due == null ? null : local(row.due),
          deps: row.deps,
        };
      }, id);
    const grid = () => p.waitForSelector("#scheduleGrid");
    const bar = (id) => p.locator('.schedBar[data-arg="' + id + '"]');
    await nav("board");
    await click("wView", "Gantt");
    await grid();
    await shot("gantt");
    assert.equal(await p.locator(".schedLine").count(), 6);
    assert.equal(await p.locator(".schedBar").count(), 5);
    assert.equal(await p.locator(".schedEdges path").count(), 4);
    assert.equal(await p.locator(".schedEdges .clash").count(), 1);
    await axe("Gantt");
    await bar(ids.c).click();
    await p.getByText(/Load order history is due after/).waitFor();
    await p.click('[data-shift="1"]');
    assert.equal(await p.inputValue("#w_schedStart"), "2027-02-13T09:00");
    await p.getByText(/Refresh daily sales starts before/).waitFor();
    await shot("schedule-editor");
    await axe("schedule editor");
    await save();
    await grid();
    assert.deepEqual(await check(ids.c), {
      start: "2027-02-13T09:00",
      due: "2027-02-15T17:00",
      deps: [ids.b],
    });
    await click("planSchedule", ids.f);
    await p.fill("#w_schedStart", "2027-02-18T09:00");
    await p.fill("#w_schedDue", "2027-02-17T17:00");
    await click("accept", undefined, "dialog");
    await p
      .locator("#problem")
      .getByText(/deadline on or after/)
      .waitFor();
    await p.fill("#w_schedDue", "2027-02-19T17:00");
    await p.fill("#schedSearch", "dashboard");
    await p.click('[data-add="' + ids.e + '"]');
    await save();
    await grid();
    assert.deepEqual((await check(ids.f)).deps, [ids.e]);
    await bar(ids.b).click();
    await p.click('[data-add="' + ids.f + '"]');
    await click("accept", undefined, "dialog");
    await p.locator("#problem").getByText(/cycle/).waitFor();
    await click("close", undefined, "dialog");
    assert.deepEqual((await check(ids.b)).deps, [ids.a]);
    async function drag(id, days, handle = "") {
      const cell =
        (await p.locator(".schedRail").first().boundingBox()).width / 14;
      const element = handle
        ? bar(id).locator('[data-handle="' + handle + '"]')
        : bar(id);
      const box = await element.boundingBox();
      await p.mouse.move(box.x + box.width / 2, box.y + box.height / 2);
      await p.mouse.down();
      await p.mouse.move(
        box.x + box.width / 2 + cell * days,
        box.y + box.height / 2,
        { steps: 8 },
      );
      await p.mouse.up();
      await p.waitForSelector("#schedEdit");
    }
    await drag(ids.b, 1);
    assert.equal(await p.inputValue("#w_schedStart"), "2027-02-11T09:00");
    assert.equal(await p.inputValue("#w_schedDue"), "2027-02-13T17:00");
    await click("close", undefined, "dialog");
    assert.equal((await check(ids.b)).start, "2027-02-10T09:00");
    await drag(ids.b, -1, "due");
    await save();
    await grid();
    assert.deepEqual(await check(ids.b), {
      start: "2027-02-10T09:00",
      due: "2027-02-11T17:00",
      deps: [ids.a],
    });
    await p.selectOption("#schedDays", "7");
    await p
      .locator("#scheduleGrid .schedHeader .schedDates>div")
      .nth(6)
      .waitFor();
    assert.equal(await p.locator(".schedHeader .schedDates>div").count(), 7);
    await click("schedRange", "1");
    await grid();
    await p.locator('[data-do="schedLocate"]').first().click();
    await grid();
    await click("wView", "Timeline");
    await p.waitForSelector("#taskTimeline");
    await shot("timeline");
    await axe("Timeline");
    await p
      .locator('.moment [data-do="planSchedule"][data-arg="' + ids.b + '"]')
      .first()
      .press("Enter");
    await p.fill("#w_schedDue", "2027-02-11T15:15");
    await save();
    await p.getByText("15:15", { exact: true }).waitFor();
    await click("wView", "Table");
    await p
      .locator("tr")
      .filter({ hasText: "Load order history" })
      .filter({ hasText: "15:15" })
      .waitFor();
    await click("wView", "Gantt");
    await grid();
    await p.setViewportSize({ width: 360, height: 740 });
    await p
      .locator(".schedScroll")
      .evaluate((e) => e.scrollIntoView({ block: "center" }));
    await shot("gantt-phone");
    assert(
      await p
        .locator("main")
        .evaluate((m) => m.scrollWidth <= m.clientWidth + 1),
    );
    await axe("mobile Gantt");
    await p.reload();
    await p.waitForSelector(".welcome");
    await click("sidebar", undefined, "header");
    await nav("board");
    await click("wView", "Timeline");
    await p.getByText("15:15", { exact: true }).waitFor();
    assert(
      await p
        .locator("main")
        .evaluate((m) => m.scrollWidth <= m.clientWidth + 1),
    );
    await axe("mobile timeline");
    await p.locator(".moment [data-do=planSchedule]").first().click();
    assert(
      await p
        .locator("dialog")
        .evaluate((m) => m.scrollWidth <= m.clientWidth + 1),
    );
    await click("close", undefined, "dialog");
    await p.setViewportSize({ width: 1366, height: 800 });
    await click("wView", "Calendar");
    await p
      .locator('[data-day="2027-02-11"] [data-drag="' + ids.b + '"]')
      .waitFor();
    await p
      .locator('[data-day="2027-02-11"] [data-drag="' + ids.b + '"]')
      .click();
    assert.equal(await p.inputValue("#w_due"), "2027-02-11T15:15");
    await click("close", undefined, "dialog");
    await p
      .locator('[data-day="2027-02-10"] [data-drag="' + ids.b + '"]')
      .dragTo(p.locator('[data-day="2027-02-09"]'));
    await p
      .locator('[data-day="2027-02-09"] [data-drag="' + ids.b + '"]')
      .waitFor();
    assert.deepEqual(await check(ids.b), {
      start: "2027-02-09T09:00",
      due: "2027-02-10T15:15",
      deps: [ids.a],
    });
    await p.evaluate(async () => {
      const { call } = await import("/workspace.js");
      await call("space", {
        name: "DST",
        zone: "America/New_York",
        hours: "09:00–17:00",
      });
      await call("save", {
        item: {
          kind: "task",
          title: "Clock change",
          start: "2027-03-13T09:00",
          due: "2027-03-13T10:00",
        },
      });
    });
    await nav("board");
    await p.fill("#wQuery", "Clock change");
    await p
      .getByText("Warehouse refresh · Discovery · Done", { exact: true })
      .first()
      .waitFor({ state: "hidden" });
    await p.locator(".moment").filter({ hasText: "Clock change" }).waitFor();
    await click("wView", "Gantt");
    await grid();
    await p.locator(".schedBar").first().click();
    await p.click('[data-shift="1"]');
    await save();
    await grid();
    await p.locator(".schedBar").first().click();
    assert.equal(await p.inputValue("#w_schedStart"), "2027-03-14T09:00");
    assert.equal(await p.inputValue("#w_schedDue"), "2027-03-14T10:00");
    await p.fill("#w_schedStart", "2027-03-14T02:30");
    await click("accept", undefined, "dialog");
    await p
      .locator("#problem")
      .getByText(/does not exist/)
      .waitFor();
    await click("close", undefined, "dialog");
    await p.evaluate(async () => {
      const { call } = await import("/workspace.js");
      await call("batch", {
        items: Array.from({ length: 45 }, (_, i) => ({
          kind: "task",
          title: "Long schedule " + i,
          start: "2027-04-01T10:00",
          due: "2027-08-01T10:00",
        })),
      });
    });
    await p.fill("#wQuery", "Long schedule");
    await p.locator(".schedLine").nth(44).waitFor();
    await click("wView", "Timeline");
    await p.getByText("90 entries · Page 1 of 2").waitFor();
    assert.equal(await p.locator(".moment").count(), 80);
    await click("wBoardPage", "1");
    await p.getByText("90 entries · Page 2 of 2").waitFor();
    assert.equal(await p.locator(".moment").count(), 10);
    assert.equal(
      await p.locator(".moment").filter({ hasText: "Due" }).count(),
      10,
    );
    assert.deepEqual(violations, []);
    assert.deepEqual(errors, []);
    console.log(
      "PASS Gantt and timeline, scheduling, linked tasks, overlaps, cycles, reviewed drag and resize, persistence, mobile, accessibility",
    );
  } catch (e) {
    await shot("schedule-error");
    console.log(errors, (await p.innerText("main")).slice(-380));
    throw e;
  } finally {
    await browser.close();
  }
})()
  .catch((e) => {
    console.error(e);
    process.exitCode = 1;
  })
  .finally(() => server.kill());
