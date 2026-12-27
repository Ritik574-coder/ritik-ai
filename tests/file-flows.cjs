const { chromium } = require("playwright");
const { spawn } = require("node:child_process");
const assert = require("node:assert/strict");
const { AxeBuilder } = require("@axe-core/playwright");
const fs = require("node:fs");
const server = spawn("python3", ["-B", "tests/fixture.py"], {
  stdio: ["ignore", "pipe", "inherit"],
  env: { ...process.env, STUDIO_OLLAMA_MODEL: "fixture-only" },
});
(async () => {
  const port = await new Promise((resolve) =>
    server.stdout.once("data", (b) => resolve(b.toString().split(" ")[0])),
  );
  const origin = "http://127.0.0.1:" + port;
  const browser = await chromium.launch({
    executablePath: process.env.CHROME || "/opt/google/chrome/chrome",
  });
  const ctx = await browser.newContext({
    viewport: { width: 1366, height: 700 },
  });
  const page = await ctx.newPage();
  page.setDefaultTimeout(10000);
  const errors = [];
  page.on("pageerror", (e) => errors.push(e.message));
  page.on("request", (req) => {
    if (!req.url().startsWith(origin + "/") && !req.url().startsWith("blob:"))
      errors.push("external request");
  });
  const shot = (name) =>
    page.screenshot({ path: "/tmp/ritik-" + name + ".png" });
  const click = (action, root = "main") =>
    page
      .locator(root + " [data-do=" + action + "]")
      .first()
      .click();
  const accept = () => click("accept", "dialog");
  const nav = async (id) => {
    await page.locator("aside [data-do=go][data-arg=" + id + "]").click();
    await page.waitForSelector("#workspace > :not(.skeleton)");
  };
  const file = (name, content) => ({
    name,
    mimeType: "application/octet-stream",
    buffer: Buffer.from(content),
  });
  const footer = Buffer.from(
    "1502192c4804726f6f7425020015023802696400160400",
    "hex",
  );
  const parquet = process.env.PARQUET_TEST
    ? fs.readFileSync(process.env.PARQUET_TEST)
    : Buffer.concat([
        Buffer.from("PAR1"),
        footer,
        Buffer.from([footer.length, 0, 0, 0]),
        Buffer.from("PAR1"),
      ]);
  const batch = [
    file("orders.csv", "id,secret\n1,PRIVATE_CELL\n2,ok\n"),
    file("items.json", '[{"id":1,"product":"PRIVATE_CELL"}]'),
    file("extra.jsonl", '{"name":"PRIVATE_CELL"}\n'),
    file("warehouse.parquet", parquet),
  ];
  const check = (text) => {
    for (let f of batch) assert(text.includes(f.name), f.name);
    assert(!text.includes("PRIVATE_CELL"));
    assert(text.includes("Parquet footer"));
  };
  const attach = async () => {
    await page.setInputFiles("#chatFile", [
      ...batch,
      file("remove.txt", "IGNORE"),
    ]);
    await page.locator("#chosenFiles button").last().click();
    assert.equal(await page.locator("#chosenFiles button").count(), 4);
    await shot("files");
    await accept();
    await page.waitForSelector("dialog", { state: "hidden" });
  };
  try {
    await page.goto(origin);
    await page.waitForSelector(".welcome");
    await nav("assistant");
    await click("chatContext");
    await attach();
    await page.waitForFunction(
      () => document.getElementById("chatMode")?.value === "Data engineering",
    );
    check(await page.inputValue("#chatText"));
    await click("chatPlanner");
    await page.waitForSelector("#w_prompt");
    await shot("planner");
    await click("planStarter");
    await click("planFiles");
    await attach();
    check(await page.inputValue("#w_prompt"));
    await page.waitForSelector("#notice", { state: "hidden" });
    const axe = await new AxeBuilder({ page })
      .withTags(["wcag2a", "wcag2aa", "wcag21aa"])
      .analyze();
    for (const violation of axe.violations)
      console.error(violation.id, violation.nodes[0].target);
    assert.equal(axe.violations.length, 0);
    for (let width of [390, 768, 1366]) {
      await page.setViewportSize({ width, height: width === 1366 ? 700 : 830 });
      await shot("planner-" + width);
      assert(
        await page.evaluate(
          () =>
            document.documentElement.scrollWidth <= innerWidth &&
            document.querySelector(".planPage").scrollWidth <=
              document.querySelector(".planPage").clientWidth + 1,
        ),
      );
    }
    await click("chatBack");
    check(await page.inputValue("#chatText"));
    await nav("data");
    const chooser = page.waitForEvent("filechooser");
    await click("profile");
    const picker = await chooser;
    assert(picker.isMultiple());
    await picker.setFiles([...batch, file("broken.parquet", "bad")]);
    await page.getByText("4 imported · 1 failed", { exact: true }).waitFor();
    await click("close", "dialog");
    await page.reload();
    await page.waitForSelector(".welcome");
    await nav("data");
    for (let f of batch)
      await page.getByText(f.name, { exact: true }).first().waitFor();
    await page.locator("main [data-do=deTab][data-arg=Quality]").click();
    await page
      .getByText(/Parquet footer only/)
      .first()
      .waitFor();
    console.log(
      "PASS mixed files in Chat, planner and dataset library, per-file failures, persistence, raw data exclusion, layout and accessibility",
    );
    {
      await page
        .locator("section")
        .filter({
          has: page.getByRole("heading", { name: "orders.csv", exact: true }),
        })
        .last()
        .locator("[data-do=deQuality]")
        .click();
      await page.check("#distinct0");
      await accept();
      await page.check("#qFull");
      await page.check("#qJoin");
      await page.fill("#qRef0", "order_key");
      await page.setInputFiles(
        "#qReference",
        file("ref.csv", "order_key\n1\n2\n3\n"),
      );
      await page.setInputFiles(
        "#qFile",
        file("source.csv", "id,secret\n" + "1,ok\n".repeat(505) + "8,hidden\n"),
      );
      await accept();
      await page.getByText("Unmatched source rows", { exact: true }).waitFor();
      assert.match(await page.innerText("dialog"), /506 rows/);
      await shot("full-report");
      await click("qBack", "dialog");
      await page.getByText(/Full file · 506 rows/).waitFor();
      console.log("PASS full-file scorecard with reference and history");
    }
    assert.deepEqual(errors, []);
  } catch (e) {
    console.error(
      errors,
      (await page.innerText("dialog").catch(() => "")).slice(-400),
    );
    await shot("files-error");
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
