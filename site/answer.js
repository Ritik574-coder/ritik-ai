// All generated text is untrusted. No HTML, remote embeds or executable widgets.
import MarkdownIt from "./markdown-it.js";
import { S, btn, esc, icon, toast } from "./core.js";

const md = new MarkdownIt({
  html: false,
  linkify: false,
  breaks: false,
  maxNesting: 16,
});
const rules = md.renderer.rules;
const target = typeof window.Ritik !== "undefined" ? "_self" : "_blank";
const trustedLink = (href) => {
  try {
    const url = new URL(href);
    return (
      /^https:\/\//i.test(href) &&
      url.protocol === "https:" &&
      !url.username &&
      !url.password
    );
  } catch {
    return false;
  }
};
md.validateLink = trustedLink;
const link = (url, title = "") =>
  `<a href="${esc(url)}" target="${target}" rel="noopener noreferrer" referrerpolicy="no-referrer" title="${esc(title || url)}">`;
rules.link_open = (tokens, i) =>
  link(tokens[i].attrGet("href"), tokens[i].attrGet("title"));
rules.image = (tokens, i) => esc(tokens[i].content || "Image omitted");
rules.text = (tokens, i, options, env) =>
  esc(tokens[i].content).replace(/\[(\d{1,2})\]/g, (label, n) => {
    const source = env.refs?.sources?.[+n - 1];
    return source && trustedLink(source.url)
      ? link(source.url, source.title) + label + "</a>"
      : label;
  });
rules.heading_open = (tokens, i) => `<h${Math.min(+tokens[i].tag[1] + 1, 6)}>`;
rules.heading_close = (tokens, i) =>
  `</h${Math.min(+tokens[i].tag[1] + 1, 6)}>\n`;
rules.table_open = () =>
  '<div class="answerTable" tabindex="0" role="region" aria-label="Scrollable table"><table>';
rules.table_close = () => "</table></div>";
function flow(lines) {
  const items = lines.map((l) => l.split("|").map((s) => s.trim()));
  if (
    items.length < 2 ||
    items.length > 12 ||
    items.some(
      ([name, desc, ...rest]) =>
        !name || !desc || rest.length || name.length > 100,
    )
  )
    return "";
  return `<div class="answerFlow"><strong>${icon("rows-3")} Step by step</strong>${items.map(([name, desc], i) => `<details ${i ? "" : "open"}><summary><b>${i + 1}</b>${esc(name)}${icon("chevron-down")}</summary><p>${esc(desc)}</p></details>`).join("")}</div>`;
}
function quiz(lines) {
  const [question, ...answers] = lines;
  const why = answers.pop();
  if (
    !question ||
    !why?.startsWith("> ") ||
    answers.length < 2 ||
    answers.length > 5 ||
    answers.filter((a) => a.startsWith("+ ")).length !== 1 ||
    !answers.every((a) => /^[+-] .+/.test(a))
  )
    return "";
  return `<div class="answerQuiz"><strong>${icon("circle-help")} Quick check</strong><p>${esc(question)}</p><div>${answers.map((a) => `<button type="button" data-do="answerTry" data-arg="${a[0] === "+" ? "yes" : "no"}">${esc(a.slice(2))}</button>`).join("")}</div><p role="status"></p><details><summary>Show explanation</summary><p>${esc(why.slice(2))}</p></details></div>`;
}
function code(text, lang) {
  return `<div class="codeCard"><div><span>${esc(lang || "Code")}</span>${btn("answerCopy", "copy", "Copy code", "ghost")}</div><pre class="chatCode" tabindex="0"><code>${esc(text)}</code></pre></div>`;
}
rules.code_block = (tokens, i) => code(tokens[i].content);
rules.fence = (tokens, i) => {
  const t = tokens[i],
    lang = t.info.trim().split(/\s/)[0].slice(0, 40);
  const lines = t.content
    .trim()
    .split("\n")
    .map((s) => s.trim())
    .filter(Boolean);
  return (
    (lang === "flow" && flow(lines)) ||
    (lang === "quiz" && quiz(lines)) ||
    code(t.content, lang)
  );
};
export function rich(text, refs) {
  try {
    const wrapped = text
      .trim()
      .match(/^```(?:markdown|md)\s*\n([\s\S]*?)\n```$/i);
    return md.render(wrapped ? wrapped[1] : text, { refs });
  } catch {
    return "<pre>" + esc(text) + "</pre>";
  }
}
S.actions.answerTry = (choice, button) => {
  const quiz = button.closest(".answerQuiz");
  for (const option of quiz.querySelectorAll("button")) {
    option.classList.remove("right", "wrong");
    option.setAttribute("aria-pressed", String(option === button));
  }
  const correct = choice === "yes";
  button.classList.add(correct ? "right" : "wrong");
  quiz.querySelector("[role=status]").textContent = correct
    ? "Correct!"
    : "Try another option or open the explanation.";
  if (correct) quiz.querySelector("details").open = true;
};
S.actions.answerCopy = async (_, button) => {
  const block = button.closest(".codeCard").querySelector("code");
  try {
    await navigator.clipboard.writeText(block.textContent);
    toast("Code copied");
  } catch {
    const range = document.createRange();
    range.selectNodeContents(block);
    const selection = window.getSelection();
    selection.removeAllRanges();
    selection.addRange(range);
    toast("Code selected. Use Copy to copy it.");
  }
};
