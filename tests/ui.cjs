const assert = require("node:assert/strict");
const { spawn } = require("node:child_process");
const { chromium } = require("playwright");
const server = spawn("python3", ["-B", "tests/fixture.py"], {
  stdio: ["ignore", "pipe", "inherit"],
});
const out = process.env.SCREENSHOTS || "docs/screenshots/";
(async () => {
  const [port, dir] = await new Promise((res) =>
    server.stdout.once("data", (d) => res(d.toString().trim().split(" "))),
  );
  const browser = await chromium.launch({
    executablePath: process.env.CHROME || "/opt/google/chrome/chrome",
    args: [
      "--use-fake-device-for-media-stream",
      "--use-fake-ui-for-media-stream",
      "--use-file-for-fake-audio-capture=" + dir + "/silent.wav",
    ],
  });
  try {
    const p = await browser.newPage({ viewport: { width: 1440, height: 900 } }),
      errors = [];
    p.setDefaultTimeout(20000);
    p.on("pageerror", (e) => {
      console.error(e);
      errors.push(e.message);
    });
    p.on("console", (m) => {
      if (m.type() === "error") console.error(m.text());
    });
    const click = async (action, arg, scope = "") =>
      p
        .locator(
          scope +
            ' [data-do="' +
            action +
            '"]' +
            (arg !== undefined ? '[data-arg="' + arg + '"]' : ""),
        )
        .first()
        .click();
    const nav = async (k) => {
      await click("go", k, "aside");
      await p.waitForTimeout(100);
    };
    const shot = async (name) => {
      await p.mouse.move(10, 10);
      await p.waitForTimeout(350);
      await p.screenshot({ path: out + name + ".png" });
    };
    async function upload(action, file) {
      const pending = p.waitForEvent("filechooser");
      await click(action);
      await (await pending).setFiles(dir + "/" + file);
    }
    const confirm = async () => {
      await click("accept");
      await p.waitForSelector("dialog", { state: "hidden" });
    };
    try {
      await p.goto("http://127.0.0.1:" + port + "/");
      await p.waitForSelector(".hero");
      await shot("dashboard-dark");
      await click("theme");
      await shot("dashboard-light");
      await click("theme");
      await p.keyboard.press("Control+k");
      await p.fill("#query", "projects");
      await p.keyboard.press("Enter");
      await p.waitForSelector("#filter");
      await click("new");
      await p.fill("#title", "Narration");
      await confirm();
      await p.fill("#text", "One paragraph.\nAnother paragraph.");
      await p.keyboard.press("Control+s");
      await p.waitForTimeout(400);
      await p.reload();
      await nav("speech");
      assert.match(await p.inputValue("#text"), /Another/);
      await click("template", "sample");
      await confirm();
      await p.locator("main").evaluate((m) => (m.scrollTop = 0));
      await shot("speech-dark");
      await click("theme");
      await shot("speech-light");
      await click("theme");
      for (const page of ["editor", "video"]) {
        await nav(page);
        await p.waitForTimeout(550);
        await shot(page + "-dark");
        await click("theme");
        await shot(page + "-light");
        await click("theme");
      }
      await nav("clone");
      await shot("cloning-dark");
      await click("theme");
      await shot("cloning-light");
      await click("theme");
      await upload("uploadRef", "silent.wav");
      await p.waitForSelector("#scope");
      await p.fill("#voiceName", "QA reference");
      await click("saveLocal");
      assert.match(await p.innerText("#notice"), /permission/);
      await p.check("#consent");
      await click("saveLocal");
      await p.waitForSelector("#text");
      await click("connect");
      await p.fill("#secret", "mock-only");
      await confirm();
      await p.fill("#text", "Test. ".repeat(400));
      await p.check("#consent");
      await click("generate", "", "main .inspector");
      await confirm();
      await click("pause");
      await p.waitForSelector("[data-do=resume]");
      await p.waitForTimeout(600);
      await p.reload();
      await nav("speech");
      await p.waitForSelector("[data-do=resume]");
      assert.match(await p.innerText("header"), /Sarvam saved/);
      await p.check("#consent");
      await click("resume");
      await confirm();
      await p.waitForSelector("[data-do=details]");
      await nav("history");
      await click("details");
      assert.equal(await p.locator("dialog .row").count(), 3);
      await click("close");
      await nav("editor");
      await upload("uploadAudio", "silent.wav");
      await p.waitForSelector("#scope");
      await click("preview");
      await p.waitForFunction(
        () => document.querySelector("#now").textContent === "Selection",
      );
      await p.fill("#from", "1");
      await p.locator("#from").blur();
      await click("edit", "split");
      await p.waitForSelector(".strip span:nth-child(2)");
      await click("edit", "undo");
      await p.waitForSelector("#scope");
      await click("edit", "copy");
      await click("edit", "paste");
      await p.waitForSelector(".strip span:nth-child(2)");
      await click("edit", "undo");
      await p.waitForSelector("#scope");
      await p.check("#normalize");
      await p.selectOption("#format", "mp3");
      let waiting = p.waitForEvent("download");
      await click("mix", "all");
      assert.match((await waiting).suggestedFilename(), /mp3$/);
      console.log(
        "PASS navigation, persistence, reference, mocked speech pause/resume, split, undo, MP3",
      );
      await nav("writer");
      await p.fill("#brief", "Test");
      await click("write");
      await confirm();
      await p.waitForFunction(
        () => document.querySelector("#suggestion").value === "Test suggestion",
      );
      await nav("interview");
      await click("recordAnswer");
      await p.waitForSelector("#timer");
      await p.waitForTimeout(1400);
      await click("stopRecord");
      await p.waitForSelector("main audio");
      console.log("PASS MediaRecorder with a silent virtual input");
      await p.fill("#resume", "Python");
      await p.fill("#jd", "Python SQL");
      assert.match(await p.innerText("#report"), /resume — sql/);
      await click("answer");
      await confirm();
      await p.waitForFunction(() => !!document.querySelector("#answer").value);
      await nav("stt");
      await upload("uploadStt", "silent.wav");
      await p.waitForSelector("main audio");
      await click("transcribe");
      await confirm();
      await p.waitForFunction(() =>
        document.querySelector("#transcript").value.includes("Test transcript"),
      );
      waiting = p.waitForEvent("download");
      await click("subtitle", "srt");
      assert.match((await waiting).suggestedFilename(), /srt$/);
      await click("routeText", "translate");
      await click("translate");
      await confirm();
      await p.waitForFunction(
        () => document.querySelector("#translation").value === "नमस्ते",
      );
      console.log(
        "PASS mocked writing, skill comparison, interview, transcription, SRT, translation",
      );
      await nav("podcast");
      await p.fill("#dialog", "Host: Welcome.\nGuest: Hello.");
      await p.selectOption("#host", "svc-test");
      await p.selectOption("#guest", { index: 1 });
      await p.check("#consent");
      await click("episodeGenerate");
      await confirm();
      await p.waitForSelector("main audio");
      await p.check("#balance");
      waiting = p.waitForEvent("download");
      await click("episodeMix", "all");
      assert.match((await waiting).suggestedFilename(), /mp3$/);
      await nav("video");
      await upload("images", "square.png");
      await p.waitForSelector(".strip img");
      await p.selectOption("#narration", { index: 1 });
      await p.fill("#overlay", "Test");
      await click("fromTranscript");
      await click("renderVideo");
      await p.waitForSelector("video", { timeout: 30000 });
      await p.waitForFunction(
        () => document.querySelector("video").duration > 0,
      );
      waiting = p.waitForEvent("download");
      await click("exportVideo");
      assert.match((await waiting).suggestedFilename(), /mp4$/);
      console.log(
        "PASS podcast, generated audio selection, rendered video playback metadata and MP4",
      );
      await nav("projects");
      await click("manage");
      waiting = p.waitForEvent("download");
      await click("backup");
      const backup = await waiting;
      const path = dir + "/test.json";
      await backup.saveAs(path);
      assert(!require("fs").readFileSync(path, "utf8").includes("mock-only"));
      await upload("import", "test.json");
      await p.getByText("Narration (imported)", { exact: true }).waitFor();
      await click("manage");
      await click("versions");
      await click("close");
      await nav("settings");
      await p.fill("#budget", "0.01");
      await click("prefs");
      await p.waitForTimeout(500);
      await nav("speech");
      await p.check("#consent");
      await click("generate", "", "main .inspector");
      assert.match(await p.innerText("#notice"), /budget/);
      await nav("settings");
      await p.fill("#budget", "0");
      await click("prefs");
      await p.waitForTimeout(450);
      console.log("PASS consent, reload while paused, spending limit");
      await nav("home");
      await click("sidebar");
      await click("sidebar");
      const ids = await p
        .locator("aside [data-do=go]")
        .evaluateAll((xs) => xs.map((x) => x.dataset.arg));
      assert.equal(ids.length, 30);
      for (const size of [1366, 390]) {
        await p.setViewportSize({
          width: size,
          height: size === 390 ? 844 : 768,
        });
        for (const id of ids) {
          if (size === 390) await click("sidebar");
          await nav(id);
          const widths = await p
            .locator("main")
            .evaluate((x) => [x.clientWidth, x.scrollWidth]);
          if (widths[1] > widths[0] + 1) errors.push([id, size, widths]);
          if (size === 390 && id === "home") await shot("mobile");
        }
      }
      console.log(
        "PASS backup reimport, menu, 30 workspaces at desktop and phone widths",
        errors,
      );
      /* more checks */
      assert.deepEqual(errors, []);
    } catch (e) {
      console.error(e);
      console.error(
        await p
          .locator("body")
          .innerText({ timeout: 3000 })
          .catch(() => "Page unresponsive"),
      );
      await p
        .screenshot({ path: "/tmp/studio-failure.png", timeout: 3000 })
        .catch(() => {});
      throw e;
    }
  } finally {
    await browser.close();
  }
})().finally(() => server.kill());
