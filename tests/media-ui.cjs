// Exercises the media workspaces without ever connecting a key.
const assert = require("node:assert/strict");
const { spawn } = require("node:child_process");
const { chromium } = require("playwright");
const fs = require("node:fs");
const server = spawn("python3", ["-B", "tests/fixture.py"], {
  stdio: ["ignore", "pipe", "inherit"],
});
(async () => {
  const [port, dir] = await new Promise((res) =>
    server.stdout.once("data", (d) => res(d.toString().trim().split(" "))),
  );
  const browser = await chromium.launch({
    executablePath: process.env.CHROME || "/opt/google/chrome/chrome",
  });
  const page = await browser.newPage({
    viewport: { width: 1366, height: 800 },
  });
  const problems = [];
  page.on("pageerror", (e) => problems.push(e.message));
  page.on("request", (r) => {
    if (/\/api\/(voices|speech|create|write|stt|translate)$/.test(r.url()))
      problems.push("Unexpected provider request");
  });
  page.setDefaultTimeout(20000);
  const click = (key, arg) =>
    page
      .locator(
        `[data-do="${key}"]${arg === undefined ? "" : '[data-arg="' + arg + '"]'}`,
      )
      .first()
      .click();
  async function upload(action, name) {
    const selection = page.waitForEvent("filechooser");
    await click(action);
    await (await selection).setFiles(dir + "/" + name);
  }
  async function saveVideo(filename) {
    const wait = page.waitForEvent("download", { timeout: 40000 });
    await click("renderVideo", "download");
    const result = await wait;
    await result.saveAs(dir + "/" + filename);
    assert.equal(
      fs.readFileSync(dir + "/" + filename).toString("ascii", 4, 8),
      "ftyp",
    );
    await page.waitForFunction(
      () => document.querySelector("#finalVideo")?.duration > 0,
    );
  }
  try {
    await page.goto("http://127.0.0.1:" + port + "/");
    await page.locator(".quickcard[data-arg=editor]").click();
    await upload("uploadAudio", "silent.wav");
    await page.waitForSelector("#scope");
    await page.fill("#from", "1");
    await page.locator("#from").blur();
    await page.fill("#to", "4");
    await page.locator("#to").blur();
    await click("edit", "trim");
    await page.waitForSelector("#scope");
    await page.check("#compress");
    await click("mix", "preview");
    await page.waitForFunction(
      () => document.querySelector("#now").textContent === "Mix preview",
    );
    await page.waitForFunction(
      () => Math.abs(document.querySelector("#sound").duration - 3) < 0.1,
    );
    await click("mix", "video");
    await page.waitForSelector("#narration");
    assert.match(await page.inputValue("#narration"), /\.wav$/);
    await upload("images", "square.png");
    await page.waitForSelector(".strip img");
    await page.fill("#overlay", "Local media test");
    await saveVideo("export.mp4");
    await click("videoMode", "clip");
    await upload("clipUpload", "export.mp4");
    await page.waitForFunction(
      () => document.querySelector("#clipPlayer")?.duration > 0,
    );
    await page.fill("#clipStart", "0.25");
    await page.fill("#clipEnd", "1.75");
    await click("playClip");
    await page.waitForFunction(
      () => document.querySelector("#clipPlayer").currentTime > 0.25,
    );
    await saveVideo("trim.mp4");
    assert(
      Math.abs(
        (await page.locator("#finalVideo").evaluate((v) => v.duration)) - 1.5,
      ) < 0.1,
    );
    await page.check("#replaceSound");
    await saveVideo("dub.mp4");
    await page.waitForTimeout(850);
    await page.reload();
    await page.locator(".quickcard[data-arg=video]").click();
    await page.waitForSelector("#clipPlayer");
    assert.equal(await page.inputValue("#clipEnd"), "1.75");
    await page.getByText("Workflow presets", { exact: true }).click();
    await page.fill("#presetName", "Monthly review");
    await click("saveRenderPreset");
    await page.getByText("Saved in Automation Center").waitFor();
    await click("go", "rules");
    await click("wNew", "rule");
    await page.fill("#w_title", "Queue a review");
    await page.selectOption("#w_status", "Enabled");
    await page.selectOption("#w_action", "Review render");
    await page.selectOption("#w_preset", { label: "Monthly review" });
    await click("accept");
    await click("rRun");
    await click("rRender");
    await click("accept");
    await page
      .getByText(/Queued|Success/)
      .first()
      .waitFor();
    await click("go", "assets");
    await page
      .locator("summary")
      .filter({ hasText: "Video renders" })
      .first()
      .click();
    const results = page
      .locator("details")
      .filter({ hasText: "Video renders" });
    await results
      .locator(".row")
      .filter({ hasText: "Monthly review" })
      .locator("[data-do=rPreview]")
      .first()
      .click();
    await page.waitForFunction(
      () => document.querySelector("dialog video")?.duration > 0,
    );
    await page.locator("dialog video").evaluate(async (v) => {
      v.muted = true;
      await v.play();
    });
    await page.waitForFunction(
      () => document.querySelector("dialog video")?.currentTime > 0,
    );
    await click("rFrame");
    await page.locator('img[alt="Video thumbnail"]').first().waitFor();
    await page.waitForFunction(
      () =>
        document.querySelector('img[alt="Video thumbnail"]')?.naturalWidth > 0,
    );
    console.log("PASS saved and displayed video frame thumbnail");
    await click("go", "rules");
    await page.getByText("Success", { exact: true }).first().waitFor();
    console.log("PASS reviewed local render workflow with a saved MP4 preset");
    assert.deepEqual(problems, []);
    console.log(
      "PASS no-key editor trim, processed preview, send mix, slideshow, MP4 import, seek, trim, original & replacement audio, project reload",
    );
  } catch (e) {
    console.error(await page.locator("body").innerText());
    throw e;
  } finally {
    await browser.close();
  }
})().finally(() => server.kill());
