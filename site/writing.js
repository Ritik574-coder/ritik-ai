import {
  S,
  $,
  api,
  esc,
  btn,
  empty,
  toast,
  go,
  render,
  dirty,
  flush,
  project,
  val,
  media,
  download,
  choose,
  getBlob,
  task,
  opt,
  grid,
  field,
  check,
  icon,
  run,
  ask,
} from "./core.js";
import { size, chunks, clock } from "./sound.js";
import {
  title,
  ingest,
  drop,
  record,
  langs,
  review,
  paid,
  sendText,
} from "./provider.js";
const formats = [
  "Professional introduction",
  "Job interview script",
  "Resume-based introduction",
  "Podcast script",
  "YouTube script",
  "Product description",
  "Storytelling",
  "Business presentation",
  "Educational narration",
  "Short-form video",
  "Correct grammar",
  "Rewrite sentences",
  "Translate",
  "Conversational rewrite",
  "Shorten",
  "Expand",
  "Fit speaking duration",
];
const h = (i, x) => `<h2>${icon(i)}${x}</h2>`;
const send = (key) =>
  btn("toSpeech", "audio-lines", "Send to Text to Speech", "", key);
S.actions.toSpeech = (k) => sendText(project()[k]);
const note =
  "<p>AI-generated suggestion. Check names, facts and qualifications before use.</p>";
function update(d, key, value) {
  d.data[key] = value;
  dirty(d.id);
  if (d === S.project && $(key)) $(key).value = value;
}
const model = () => S.prefs.model || "sarvam-105b";
let inFlight = new Set();
function submit(title, what, cost, fn) {
  if (inFlight.has(title)) throw Error("This task is already running.");
  review(title, what, cost, async () => {
    inFlight.add(title);
    try {
      await fn();
      toast(title + " complete");
    } finally {
      inFlight.delete(title);
    }
  });
}
function write(prompt, key, what) {
  const d = S.project,
    m = model();
  if (size(prompt) > 24000)
    throw Error("Shorten the inputs to fit 24,000 characters.");
  submit(
    "Write with Sarvam",
    what +
      " Model " +
      m +
      ". Conservative estimate based on UTF-8 input bytes and the 3,072 token output cap.",
    (new TextEncoder().encode(prompt).length + 1000) * 0.00001 +
      3072 * 0.000025,
    async () => {
      const r = await paid("write", { model: m, text: prompt }, d.id);
      update(d, key, r.text);
    },
  );
}
S.views.writer = () =>
  title() +
  grid(
    `${h("notebook-pen", "Script assistant")}${field("brief", "Notes or source text", "area", "", 'placeholder="Describe your idea, paste a draft or add verified resume facts…" rows="8"')}<div class="line">${btn("write", "wand-sparkles", "Write script", "primary")}${btn("write", "audio-lines", "Optimize for Voice", "", "voice")}</div><hr>${note}${field("suggestion", "Editable suggestion", "area", "", 'rows="9"')}<div class="line">${send("suggestion")}${btn("reuse", "copy", "Use as draft")}</div>`,
    `${h("settings-2", "Direction")}${field("purpose", "Task", formats)}${field("audience", "Target audience", "text", "General audience")}${field("writingLang", "Language", langs)}${field("formality", "Formality", ["Neutral", "Formal", "Casual"])}${field("tone", "Tone", ["Warm", "Confident", "Calm", "Energetic", "Thoughtful"])}${field("target", "Target duration · seconds", "number", "60", 'min="5" max="3600"')}${field("objective", "Objective")}${field("style", "Preferred style")}<p>Powered by Sarvam · ${esc(model())}</p>`,
  );
S.actions.reuse = () => {
  if (!val("suggestion")) throw Error("Write a suggestion first.");
  update(S.project, "brief", val("suggestion"));
};
S.actions.write = (mode) => {
  const source =
    mode === "voice" && val("suggestion").trim()
      ? val("suggestion")
      : val("brief");
  if (!source.trim()) throw Error("Add your notes first.");
  const task =
    mode === "voice"
      ? "Optimize for voice. Rewrite for natural pronunciation, clear pauses and conversational rhythm. Use short sentences."
      : val("purpose");
  write(
    `${task}. Write for ${val("audience")} in ${langs[val("writingLang")]}. ${val("formality")}, ${val("tone")}. Aim for ${val("target")} seconds. Objective ${val("objective")}. Style ${val("style")}.\nSource material\n${source}`,
    "suggestion",
    "Send your source text and writing directions to Sarvam.",
  );
};
const questions = [
  "Tell me about yourself.",
  "Why should we hire you?",
  "Explain a project you built.",
  "Describe a challenge using STAR.",
  "What would you improve in your last project?",
  "How do you test a technical change?",
  "What would you like to learn in this role?",
];
const skills = [
  "python",
  "sql",
  "javascript",
  "typescript",
  "html",
  "css",
  "react",
  "java",
  "c++",
  "pandas",
  "numpy",
  "dbt",
  "spark",
  "airflow",
  "aws",
  "azure",
  "gcp",
  "etl",
  "postgresql",
  "mysql",
  "snowflake",
  "excel",
  "power bi",
  "tableau",
  "kafka",
  "linux",
  "docker",
  "git",
  "communication",
  "leadership",
  "sales",
  "marketing",
  "customer service",
  "data analysis",
  "machine learning",
  "statistics",
  "fastapi",
  "kubernetes",
  "data engineering",
  "data modeling",
];
function report() {
  const d = project(),
    resume = (d.resume || "").toLowerCase(),
    jd = (d.jd || "").toLowerCase();
  const has = (s, k) =>
    (" " + s.replace(/[^\p{L}\p{N}+#]+/gu, " ") + " ").includes(" " + k + " ");
  const asked = skills.filter((x) => has(jd, x)),
    answer = d.practice || "",
    fillers =
      answer.match(/\b(um+|uh+|erm|like|you know|basically|actually)\b/gi) ||
      [];
  return `Local keyword comparison (limited vocabulary)\nFound in both — ${asked.filter((x) => has(resume, x)).join(", ") || "None detected"}\nNot found in resume — ${asked.filter((x) => !has(resume, x)).join(", ") || "None detected"}\n\nRecording — ${d.answerFile ? clock(d.answerDuration) : "No answer recorded"}\nPossible fillers in practice transcript — ${fillers.length} ${fillers.slice(0, 25).join(", ")}`;
}
S.views.interview = () =>
  title() +
  grid(
    `${h("briefcase-business", "Interview preparation")}<p>Use your own facts. A keyword match does not verify a skill.</p>${btn("resumeFile", "upload", "Import PDF, DOCX or TXT")}${field("resume", "Resume text · check before sharing", "area")}${field("jd", "Job description", "area")}${field("question", "Preparation task", [...questions, "Professional introduction", "Technical interview questions", "HR interview questions", "STAR answer outline"])}${btn("answer", "wand-sparkles", "Draft with Sarvam", "primary")}${field("answer", "Suggested answer or questions", "area")}${note}${send("answer")}`,
    `${h("mic", "Mock interview")}<p id="prompt">${esc(questions[project().questionIndex || 0])}</p><div class="line">${btn("nextQuestion", "arrow-right", "Next question")}${btn("recordAnswer", "mic", "Record answer", "soft")}</div>${project().answerFile ? `<audio controls src="${media(project().answerFile)}"></audio>${btn("answerTranscript", "scan-text", "Transcribe answer")}` : ""}${field("practice", "Practice transcript", "area")}<h3>Preparation report</h3><pre id="report">${esc(report())}</pre>${btn("report", "download", "Download report")}`,
  );
S.init.interview = () => {
  for (const k of ["resume", "jd", "practice"])
    $(k).oninput = () =>
      queueMicrotask(() => ($("report").textContent = report()));
};
const txt = (s, name) =>
  download(new Blob([s], { type: "text/plain;charset=utf-8" }), name);
Object.assign(S.actions, {
  resumeFile: () =>
    choose(".pdf,.txt,.docx", async (file) => {
      if (file.size > 5000000) throw Error("Use a file under 5 MB.");
      const d = S.project,
        r = await api("resume", file);
      update(d, "resume", r.text);
      if (S.page === "interview") render();
      if (r.truncated) toast("Only the first 40,000 characters were imported.");
    }),
  answer() {
    if (!val("resume").trim() || !val("jd").trim())
      throw Error("Add resume facts and a job description.");
    write(
      `Prepare for this interview task: ${val("question")}\nUse only the candidate facts below. Label missing facts with placeholders.\nResume\n${val("resume")}\nJob listing\n${val("jd")}`,
      "answer",
      "Send the displayed resume text, job description and task to Sarvam. Remove contact details first.",
    );
  },
  nextQuestion() {
    project().questionIndex =
      ((project().questionIndex || 0) + 1) % questions.length;
    dirty();
    $("prompt").textContent = questions[project().questionIndex];
  },
  recordAnswer() {
    const d = S.project;
    return record(async (file) => {
      const a = await ingest(file);
      Object.assign(d.data, {
        answerFile: a.file,
        answerDuration: a.duration,
        practice: "",
      });
      dirty(d.id);
      render();
    });
  },
  answerTranscript() {
    Object.assign(project(), {
      sttFile: project().answerFile,
      sttDuration: project().answerDuration,
      sttName: "Interview answer",
    });
    dirty();
    go("stt");
  },
  report: () =>
    txt(
      report() +
        "\n\nPractice transcript\n" +
        val("practice") +
        "\n\nDraft for verification\n" +
        val("answer"),
      "Interview-report.txt",
    ),
});
S.views.translate = () =>
  title() +
  grid(
    `${h("languages", "Translation")}<div class="two">${field("sourceLang", "From", langs, "en-IN")}${field("targetLang", "To", langs, "hi-IN")}</div>${field("sourceText", "Source text", "area", "", 'rows="8"')}${btn("translate", "languages", "Translate with Sarvam", "primary")}${field("translation", "Translation", "area", "", 'rows="8"')}<div class="line">${send("translation")}${btn("saveTranslation", "download", "TXT")}</div>`,
    `<h2>Sarvam Translate v1</h2><p>Translate up to 2,000 characters per request. Review the estimate before submitting.</p>${btn("useTranscript", "scan-text", "Use project transcript")}`,
  );
S.actions.translate = () => {
  const d = S.project,
    text = val("sourceText").trim(),
    source = val("sourceLang"),
    language = val("targetLang");
  if (!text || size(text) > 2000 || source === language)
    throw Error("Enter 1–2,000 characters and select different languages.");
  submit(
    "Translate text",
    "Send the displayed source to Sarvam Translate v1.",
    size(text) * 0.002,
    async () =>
      update(
        d,
        "translation",
        (await paid("translate", { text, source, language }, d.id)).text,
      ),
  );
};
S.actions.saveTranslation = () => txt(val("translation"), "Translation.txt");
function parse(text) {
  return (text || "")
    .split("\n")
    .filter((x) => x.trim())
    .map((line, i) => {
      const m = line.match(/^([\d.]+)\s*-->\s*([\d.]+)\s*\|\s*(.*)$/);
      if (!m || !m[3] || !(+m[2] > +m[1]) || +m[2] > 86400)
        throw Error(
          "Check timestamp on line " + (i + 1) + ". Use 0.00 --> 2.00 | Text",
        );
      return { start: +m[1], end: +m[2], text: m[3] };
    });
}
const plain = () =>
  parse(project().transcript)
    .map((x) => x.text)
    .join("\n");
S.actions.useTranscript = () => {
  const t = plain();
  if (!t) throw Error("No transcript yet.");
  update(S.project, "sourceText", t);
};
function time(n, srt) {
  return new Date(Math.round(n * 1000))
    .toISOString()
    .slice(11, 23)
    .replace(".", srt ? "," : ".");
}
function subtitle(type) {
  const srt = type === "srt";
  return (
    (srt ? "" : "WEBVTT\n\n") +
    parse(val("transcript"))
      .map(
        (s, i) =>
          `${i + 1}\n${time(s.start, srt)} --> ${time(s.end, srt)}\n${s.text}\n\n`,
      )
      .join("")
  );
}
async function load(file) {
  const d = S.project,
    a = await ingest(file);
  Object.assign(d.data, {
    sttFile: a.file,
    sttDuration: a.duration,
    sttName: file.name,
  });
  dirty(d.id);
  render();
}
S.views.stt = () =>
  title() +
  grid(
    `${h("scan-text", "Transcript")}<div id="drop" class="drop">${empty("upload", project().sttName || "Drop audio or video here", project().sttFile ? clock(project().sttDuration) + " · audio extracted locally" : "Up to 100 MB · 30 minutes", btn("uploadStt", "upload", "Choose media"))}</div>${project().sttFile ? `<audio controls src="${media(project().sttFile)}"></audio>` : ""}<div class="line">${btn("transcribe", "scan-text", "Transcribe", "primary")}${btn("stopStt", "pause", "Stop after section", "ghost")}</div><hr><input id="findText" type="search" placeholder="Find in transcript · press Enter for next" aria-label="Search transcript">${field("transcript", "Start → end in seconds, followed by a vertical bar", "area", "", 'rows="9" placeholder="0.00 --> 3.20 | First subtitle"')}<div class="line">${["txt", "srt", "vtt"].map((x) => btn("subtitle", "download", x.toUpperCase(), "", x)).join("")}</div>`,
    `${h("settings-2", "Recognition")}${field("sttLang", "Speech language", { unknown: "Detect automatically", ...langs })}<p>Saaras v4 · 28-second sections. Timestamps use provider segments when available and section boundaries otherwise.</p><p>${esc(project().detected || "")}</p><hr><h3>Use transcript</h3>${["speech", "translate", "video", "interview"].map((x) => btn("routeText", S.pages[x][1], S.pages[x][0], "full", x)).join("")}`,
  );
S.init.stt = () => {
  drop("drop", load);
  let at = 0;
  $("findText").oninput = () => (at = 0);
  $("findText").onkeydown = (e) => {
    if (e.key === "Enter") {
      e.preventDefault();
      const t = $("transcript"),
        q = val("findText").toLowerCase(),
        str = t.value.toLowerCase();
      let i = str.indexOf(q, at);
      if (i < 0) i = str.indexOf(q);
      if (i < 0 || !q) return toast("No matches.");
      at = i + q.length;
      t.focus();
      t.setSelectionRange(i, at);
      t.scrollTop = (str.slice(0, i).split("\n").length - 1) * 26;
    }
  };
};
let stop = false;
Object.assign(S.actions, {
  uploadStt: () => choose("audio/*,video/*", load),
  subtitle(ext) {
    if (!plain()) throw Error("Add transcript lines first.");
    txt(ext === "txt" ? plain() : subtitle(ext), "Transcript." + ext);
  },
  routeText(x) {
    const text = plain();
    if (!text) throw Error("Add a transcript first.");
    if (x === "speech") return sendText(text);
    const key = {
      video: "captions",
      interview: "practice",
      translate: "sourceText",
    }[x];
    project()[key] = x === "video" ? val("transcript") : text;
    dirty();
    go(x);
  },
  stopStt() {
    if (!inFlight.has("Transcription"))
      throw Error("No transcription in progress.");
    stop = true;
    toast("Stopping after this section.");
  },
  transcribe() {
    const d = S.project,
      { sttFile: file, sttDuration: duration } = d.data,
      language = val("sttLang");
    if (!file) throw Error("Choose audio or video first.");
    const count = Math.ceil(duration / 28);
    submit(
      "Transcription",
      `Send the extracted audio to Sarvam in ${count} section(s). The first successful section replaces the current transcript.`,
      (duration * 0.49) / 60,
      async () => {
        stop = false;
        const rows = [];
        for (let start = 0; start < duration && !stop; start += 28) {
          const r = await paid("stt", { start, language, file }, d.id);
          const segments = r.segments.length
            ? r.segments
            : [{ start: 0, end: r.duration, text: r.text }];
          for (const s of segments)
            if (s.text?.trim())
              rows.push(
                `${(start + Number(s.start)).toFixed(2)} --> ${(start + Number(s.end)).toFixed(2)} | ${s.text.replace(/\s+/g, " ")}`,
              );
          update(d, "transcript", rows.join("\n"));
          update(d, "detected", r.language || "");
          await flush();
        }
        if (d === S.project && S.page === "stt") render();
        if (stop) throw Error("Stopped. Completed sections are saved.");
      },
    );
  },
});
export { parse };
