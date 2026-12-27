// Use only assets extracted from the signed APK and an isolated, in-memory native bridge fixture.
const { chromium } = require("playwright"),
  assert = require("node:assert/strict"),
  { execFileSync } = require("node:child_process");
const apk = process.env.APK || "releases/Ritik-AI-test.apk";
(async () => {
  const b = await chromium.launch({
    executablePath: process.env.CHROME || "/opt/google/chrome/chrome",
  });
  try {
    const p = await b.newPage({
      viewport: { width: 390, height: 844 },
      isMobile: true,
      hasTouch: true,
    });
    p.setDefaultTimeout(9000);
    const errors = [];
    p.on("pageerror", (e) => errors.push(e.message));
    p.on("console", (m) => {
      if (m.type() === "error") console.error(m.text().slice(0, 150));
    });
    const origin = "https://appassets.androidplatform.net/";
    await p.route("**/*", async (r) => {
      const name = r.request().url().slice(origin.length);
      if (
        !r.request().url().startsWith(origin) ||
        !/^[-a-zA-Z0-9_]+\.(woff2|js|html|css|svg)$/.test(name)
      ) {
        errors.push("network");
        return r.abort();
      }
      const body = execFileSync("unzip", ["-p", apk, "assets/" + name]);
      await r.fulfill({
        body,
        contentType: {
          html: "text/html",
          svg: "image/svg+xml",
          css: "text/css",
          js: "text/javascript",
          woff2: "font/woff2",
        }[name.split(".").pop()],
      });
    });
    await p.addInitScript(() => {
      window.Ritik = {
        readState: () => localStorage.getItem("mockstate") || "",
        writeState: (s) => {
          localStorage.setItem("mockstate", s);
          return true;
        },
        storeKey: (p, k) => k === "fixture-secret",
        removeKey: () => true,
        fetch: (id, n, q, body) =>
          setTimeout(() => {
            const data = q
              ? n === "Wikipedia"
                ? { query: { pages: [{ title: q, extract: "Sample info" }] } }
                : n === "Crossref"
                  ? { message: { items: [] } }
                  : { items: [] }
              : {
                  choices: [
                    {
                      message: {
                        content:
                          "### Mobile answer [1] <img src=x>\n\n```quiz\nReady?\n+ Yes\n- No\n> Done.\n```",
                      },
                    },
                  ],
                };
            window.receive(id, JSON.stringify(data));
          }, 40),
      };
    });
    const btn = (action, root = "body") =>
      p.locator(root + " [data-do=" + action + "]").first();
    const save = async () => {
      await btn("accept", "dialog").click();
      await p.waitForSelector("dialog", { state: "hidden" });
    };
    await p.goto(origin + "index.html");
    await p.waitForSelector("#chatText");
    await p.screenshot({ path: "/tmp/ritik-mobile.png" });
    await btn("chatContext").click();
    const footer = Buffer.from(
      "1502192c4804726f6f7425020015023802696400160400",
      "hex",
    );
    const parquet = process.env.PARQUET_TEST
      ? require("fs").readFileSync(process.env.PARQUET_TEST)
      : Buffer.concat([
          Buffer.from("PAR1"),
          footer,
          Buffer.from([footer.length, 0, 0, 0]),
          Buffer.from("PAR1"),
        ]);
    await p.setInputFiles(
      "#chatFile",
      [
        ["customers.csv", "id,name\n1,PRIVATE_CELL\n"],
        ["orders.json", '[{"id":2}]'],
        ["notes.jsonl", '{"region":"PRIVATE_CELL"}'],
        ["sales.parquet", parquet],
        ["guide.md", "### Import guide\n\n**Step one**"],
      ].map(([name, content]) => ({
        name,
        mimeType: "application/octet-stream",
        buffer: Buffer.from(content),
      })),
    );
    await p.locator("[data-preview]").click();
    await p.getByRole("heading", { name: "Import guide" }).waitFor();
    await save();
    await p.waitForFunction(
      () => document.querySelector("#chatMode")?.value === "Data engineering",
    );
    const attached = await p.inputValue("#chatText");
    assert.match(attached, /Parquet footer/);
    assert.match(attached, /customers.csv/);
    assert.match(attached, /notes.jsonl/);
    assert.match(attached, /orders.json/);
    assert.doesNotMatch(attached, /PRIVATE_CELL/);
    await p.fill("#chatText", "");
    await btn("chatOptions").click();
    assert.equal(await p.inputValue("#chatLimit"), "8000");
    await p.fill("#chatLimit", "10000");
    await save();
    await btn("chatProviders").click();
    await p.fill("#chatProviderSearch", "NVIDIA");
    assert.equal(await p.inputValue("#chatService"), "NVIDIA");
    await p.fill("#chatKey", "fixture-secret");
    await p.fill("#chatModel", "test/demo");
    await save();
    await p.reload();
    await p.waitForSelector("#chatText");
    assert.equal(await p.inputValue("#chatProvider"), "NVIDIA");
    assert(
      !(await p.evaluate(() => Ritik.readState())).includes("fixture-secret"),
    );
    await p.fill("#chatText", "What is a partition?");
    await btn("chatSend").click();
    await save();
    await p.waitForSelector(".chatAnswer");
    assert.match(await p.innerText(".chatAnswer"), /Mobile answer/);
    assert.equal(await p.locator(".chatAnswer img").count(), 0);
    await p.locator(".chatAnswer h4").waitFor();
    await p.locator(".answerQuiz [data-arg=yes]").click();
    await p.locator(".answerQuiz details[open]").waitFor();
    await btn("reportAnswer").click();
    await save();
    await p
      .getByText("Flagged answer hidden on this phone.", { exact: true })
      .waitFor();
    await btn("reportAnswer").click();
    await save();
    await btn("chatNote").click();
    await save();
    await btn("chatPlanner", "#phoneBar").click();
    await p.getByText("What is a partition?", { exact: true }).last().waitFor();
    await btn("close", "dialog").click();
    await p.selectOption("#chatMode", "Deep research");
    await p.waitForSelector('[data-do=chatSend]:has-text("Find sources")');
    await p.fill("#chatText", "Data quality");
    await btn("chatSend").click();
    await p.fill("#chatAngle", "Lineage");
    await save();
    await p.waitForSelector(".chatEvidence .chatSource");
    await btn("chatSend").click();
    await save();
    await p.waitForSelector(".chatAnswer a");
    await p.reload();
    await btn("chatFold").click();
    await btn("chatOpen").click();
    await p.waitForSelector(".chatAnswer a");
    await btn("chatProviders").click();
    await btn("chatForget", "dialog").click();
    await save();
    await p.reload();
    await p.waitForSelector("#chatText");
    assert.equal(await p.inputValue("#chatProvider"), "Sarvam");
    for (const width of [320, 360, 412, 800]) {
      await p.setViewportSize({ width, height: 800 });
      assert(
        await p.evaluate(() => document.body.scrollWidth <= innerWidth),
        String(width),
      );
    }
    assert.deepEqual(errors, []);
    console.log(
      "PASS signed APK assets in Chrome, simulated Android bridge, key save/delete, history, notes, search, reviewed answers, 320–800px",
    );
  } finally {
    await b.close();
  }
})();
