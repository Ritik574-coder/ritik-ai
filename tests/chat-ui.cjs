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
    let sent = 0;
    p.on("request", (r) => {
      if (r.url().endsWith("/api/chat") && r.postDataJSON()?.op === "send")
        sent++;
    });
    await nav("assistant");
    await p.waitForSelector("#chatText");
    await shot("chat");
    await axe("chat");
    await click("chatProviders");
    await p.fill("#chatProviderSearch", "nvedia");
    assert.equal(await p.inputValue("#chatService"), "NVIDIA");
    await p.fill("#chatProviderSearch", "Google AI");
    assert.equal(await p.inputValue("#chatService"), "Gemini");
    assert(await p.isChecked("#chatRemember"));
    await p.fill("#chatModel", "chat-fixture");
    await p.fill("#chatKey", "fixture-secret-only");
    await save();
    await p.waitForFunction(
      () => document.querySelector("#chatProvider")?.value === "Gemini",
    );
    await click("chatOptions");
    assert.equal(await p.inputValue("#chatLimit"), "8000");
    await p.fill("#chatLimit", "10001");
    await click("accept", undefined, "dialog");
    await p.getByText(/whole number from 256/).waitFor();
    await click("chatSetLimit", "10000", "dialog");
    await save();
    await p.fill("#chatText", "Interactive fixture");
    await click("chatSend");
    await p.waitForSelector(".chatReview");
    assert.match(await p.innerText("dialog"), /10000 output tokens/);
    await save();
    await p.waitForSelector(".answerFlow");
    assert.equal(
      await p.locator(".chatAnswer h4").innerText(),
      "What is a Transformer?",
    );
    assert.equal(await p.locator(".chatAnswer img").count(), 0);
    assert.equal(await p.locator(".chatAnswer a").count(), 1);
    assert.equal(await p.locator(".chatAnswer table tbody tr").count(), 2);
    assert.match(await p.locator(".chatAnswer code").innerText(), /SELECT 1/);
    await p.waitForSelector("#notice", { state: "hidden" });
    await shot("interactive");
    await ctx.grantPermissions(["clipboard-read", "clipboard-write"]);
    await click("answerCopy");
    assert.match(
      await p.evaluate(() => navigator.clipboard.readText()),
      /SELECT 1 AS value/,
    );
    await p.setViewportSize({ width: 390, height: 844 });
    assert(
      await p.evaluate(
        () =>
          document.querySelector(".chatTurn").scrollWidth <=
          document.querySelector(".chatTurn").clientWidth + 1,
      ),
    );
    await p.setViewportSize({ width: 1366, height: 800 });
    await p.locator(".answerFlow summary").nth(1).click();
    await p.locator(".answerFlow details[open]").nth(1).waitFor();
    await click("answerTry", "no");
    await p.waitForSelector(".answerQuiz .wrong");
    await click("answerTry", "yes");
    await p.waitForSelector(".answerQuiz details[open]");
    const answerDownload = p.waitForEvent("download");
    await click("chatMarkdown");
    const answerFile = await answerDownload;
    assert.match(
      require("fs").readFileSync(await answerFile.path(), "utf8"),
      /### What is a Transformer/,
    );
    await click("chatNew", undefined, ".chatBar");
    await p.waitForSelector(".chatIntro");
    sent = 0;
    await p.fill("#chatText", "Hello <img src=x>");
    await p.press("#chatText", "Shift+Enter");
    await p.press("#chatText", "Enter");
    await p.waitForSelector(".chatReview");
    await p.keyboard.press("Escape");
    assert.equal(sent, 0);
    await click("chatSend");
    await p.waitForSelector(".chatReview");
    await save();
    await p.waitForSelector(".chatAnswer");
    assert.match(await p.innerText(".chatAnswer"), /Provider fixture/);
    assert.equal(await p.locator(".chatTurn img").count(), 0);
    await p.fill("#chatText", "Why?");
    await click("chatSend");
    await p.waitForSelector(".chatReview");
    assert.match(await p.textContent(".chatReview"), /Provider fixture/);
    await p.keyboard.press("Escape");
    await click("chatOptions");
    await p.uncheck("#chatMemory");
    await save();
    await click("chatSend");
    await p.waitForSelector(".chatReview");
    assert.doesNotMatch(await p.textContent(".chatReview"), /Provider fixture/);
    await p.keyboard.press("Escape");
    await click("chatMore");
    await p.fill("#w_chatTitle", "Warehouse");
    await save();
    await p.getByText("Warehouse", { exact: true }).first().waitFor();
    await click("chatMore");
    const download = p.waitForEvent("download");
    await click("chatExport", undefined, "dialog");
    const file = await download;
    assert.equal(file.suggestedFilename(), "chat.md");
    const text = require("node:fs").readFileSync(await file.path(), "utf8");
    assert(
      text.includes("Provider fixture") &&
        !text.includes("fixture-secret-only"),
    );
    await p.keyboard.press("Escape");
    await p.selectOption("#chatMode", "Deep research");
    await p.waitForSelector('[data-do=chatSend]:has-text("Find sources")');
    await p.fill("#chatText", "Warehouse pipelines");
    await click("chatSend");
    await p.fill("#chatAngle", "Batch reliability");
    await save();
    await p.waitForSelector(".chatEvidence .chatSource");
    assert.equal(await p.locator(".chatEvidence .chatSource").count(), 6);
    await click("chatSend");
    await p.waitForSelector(".chatReview");
    assert.match(await p.textContent(".chatReview"), /Index excerpt/);
    await save();
    await p.waitForSelector(".chatAnswer a");
    assert.equal(sent, 2);
    await axe("answer");
    await p.goto("http://127.0.0.1:" + port + "/chat");
    await p.waitForSelector("#chatText");
    await p.reload();
    await p.waitForSelector("#chatText");
    assert.equal(await p.inputValue("#chatProvider"), "Gemini");
    await p.keyboard.press("Control+k");
    await p.fill("#query", "openrouter");
    await click("openProvider", "OpenRouter", "dialog");
    await p.waitForSelector("#chatService");
    assert.equal(await p.inputValue("#chatService"), "OpenRouter");
    await p.fill("#chatProviderSearch", "chat-fixture");
    assert.equal(await p.inputValue("#chatService"), "Gemini");
    assert.equal(await p.inputValue("#chatKey"), "");
    assert.equal(await p.inputValue("#chatModel"), "chat-fixture");
    await shot("chat-providers");
    await click("chatForget", "Gemini", "dialog");
    await p.keyboard.press("Escape");
    await click("chatProviders");
    await click("chatForget", "Gemini", "dialog");
    await save();
    await p.reload();
    await p.waitForSelector("#chatText");
    assert.equal(await p.inputValue("#chatProvider"), "Sarvam");
    await click("chatOpen");
    await p.waitForSelector(".chatAnswer a");
    await click("chatMore");
    await click("chatDelete", undefined, "dialog");
    await save();
    await p.waitForSelector(".chatIntro");
    await p.selectOption("#chatMode", "Web search");
    await p.waitForSelector('[data-do=chatSend]:has-text("Find sources")');
    await p.fill("#chatText", "Open data");
    await click("chatSend");
    await p.waitForSelector("#chatQuery");
    await save();
    await click("chatSaveSearch");
    await p
      .getByText(/Saved search results/)
      .first()
      .waitFor();
    assert.equal(sent, 2);
    await click("chatNew", undefined, ".chatBar");
    await p.waitForSelector(".chatIntro");
    await click("chatProviders");
    await p.selectOption("#chatService", "Ollama");
    await click("chatModels", undefined, "dialog");
    await p.waitForFunction(
      () => document.querySelector("#chatModel")?.value === "fixture-only",
    );
    await save();
    await p.selectOption("#chatMode", "Data engineering");
    await p.waitForSelector('[data-do=chatSend]:has-text("Review analysis")');
    await p.fill("#chatText", "Diagnose skew");
    await click("chatSend");
    await p.waitForSelector(".chatReview");
    assert.match(await p.textContent(".chatReview"), /idempotency/);
    await save();
    await p.getByText("Local fixture reply", { exact: true }).waitFor();
    await click("chatNew", undefined, ".chatBar");
    await p.waitForSelector(".chatIntro");
    await click("chatFold");
    await p.waitForSelector(".chatShell.compact");
    await p.setViewportSize({ width: 390, height: 844 });
    await p.waitForSelector("#notice", { state: "hidden" });
    await shot("chat-phone");
    assert(
      await p.evaluate(
        () => document.documentElement.scrollWidth <= innerWidth,
      ),
    );
    await click("chatFold");
    await click("chatPlanner");
    await click("chatBack");
    await p.waitForSelector("#chatText");
    assert.deepEqual(errors, []);
    assert.deepEqual(violations, []);
    console.log(
      "PASS Chat desktop and phone, mocked providers, review, history, sources, export, deletion, sampled axe checks",
    );
  } catch (e) {
    console.error((await p.innerText("body")).slice(-1200), errors);
    await shot("failure");
    throw e;
  } finally {
    await browser.close();
  }
})().finally(() => server.kill());
