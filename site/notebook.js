// Markdown is the only stored representation. Render only escaped user text.
import { $, btn, esc, toast } from "./core.js";

export function markdown(text) {
  return text
    .split("\n")
    .map((line) => {
      const heading = line.startsWith("## ")
        ? 2
        : line.startsWith("# ")
          ? 1
          : 0;
      const bullet = line.startsWith("- ");
      const tag = heading === 1 ? "h2" : heading === 2 ? "h3" : "div";
      const content = esc(
        line.slice(heading ? heading + 1 : bullet ? 2 : 0),
      ).replace(
        /\x60([^\x60]+)\x60|\*\*([^*]+)\*\*|(?<!\w)_([^_\n]+)_(?!\w)/g,
        (_, code, bold, em) =>
          code
            ? `<code>${code}</code>`
            : bold
              ? `<strong>${bold}</strong>`
              : `<em>${em}</em>`,
      );
      return `<${tag}${bullet ? ' class="noteBullet"' : ""}>${content || "<br>"}</${tag}>`;
    })
    .join("");
}

export function toolbar() {
  return (
    '<div id="noteTools" class="line">' +
    btn("nSwitch", "file-text", "Rich text", "soft") +
    [
      ["type", "Heading", "# "],
      ["pen-line", "Bold", "**"],
      ["pen-line", "Italic", "_"],
      ["binary", "Code", "\x60"],
      ["rows-3", "List", "- "],
    ]
      .map(([icon, title, marker]) => btn("wFormat", icon, title, "", marker))
      .join("") +
    '</div><div id="noteVisual" class="markdown" role="textbox" contenteditable="true" aria-multiline="true" aria-label="Formatted note" hidden></div>'
  );
}

function serialize(root) {
  const walk = (n) => {
    if (n.nodeType === Node.TEXT_NODE) return n.data;
    if (n.nodeType !== Node.ELEMENT_NODE) return "";
    if (n.tagName === "BR")
      return n.parentNode.childNodes.length === 1 ? "" : "\n";
    const content = Array.from(n.childNodes, walk).join("");
    const marker = { STRONG: "**", B: "**", I: "_", EM: "_", CODE: "\x60" }[
      n.tagName
    ];
    if (marker) return content ? marker + content + marker : "";
    const prefix =
      n.classList.contains("noteBullet") || n.tagName === "LI"
        ? "- "
        : n.tagName === "H2"
          ? "# "
          : n.tagName === "H3"
            ? "## "
            : "";
    return prefix + content;
  };
  let text = "";
  for (const child of root.childNodes) {
    if (
      child.previousSibling &&
      (/^(DIV|P|H2|H3|LI)$/.test(child.nodeName) ||
        /^(DIV|P|H2|H3|LI)$/.test(child.previousSibling.nodeName))
    )
      text += "\n";
    text += walk(child);
  }
  return text;
}

export function install() {
  const tools = $("noteTools"),
    visual = $("noteVisual"),
    source = $("w_body");
  const toggle = tools.querySelector("[data-do=nSwitch]");
  const sync = () => {
    source.value = serialize(visual);
  };
  const selected = () => {
    const selection = getSelection();
    if (!selection?.rangeCount) return null;
    const range = selection.getRangeAt(0);
    return visual.contains(range.commonAncestorContainer) ? range : null;
  };
  const place = (node) => {
    const range = document.createRange();
    range.selectNodeContents(node);
    range.collapse(false);
    const selection = getSelection();
    selection.removeAllRanges();
    selection.addRange(range);
  };
  const insertText = (value) => {
    const range = selected();
    if (!range) return;
    range.deleteContents();
    const node = document.createTextNode(value);
    range.insertNode(node);
    place(node);
    sync();
  };
  visual.oninput = sync;
  visual.ondrop = (e) => e.preventDefault();
  visual.onpaste = (e) => {
    e.preventDefault();
    insertText(e.clipboardData.getData("text/plain").slice(0, 100000));
  };
  visual.onbeforeinput = (e) => {
    if (e.inputType === "insertFromDrop" || e.inputType === "insertHTML")
      e.preventDefault();
  };
  tools.onmousedown = (e) => {
    if (e.target.closest("button")) e.preventDefault();
  };
  tools.onclick = (e) => {
    const button = e.target.closest("button");
    if (!button) return;
    e.preventDefault();
    e.stopPropagation();
    if (button === toggle) {
      const show = visual.hidden;
      if (show) visual.innerHTML = markdown(source.value);
      visual.hidden = !show;
      source.closest("label").hidden = show;
      const title = show ? "Markdown" : "Rich text";
      toggle.querySelector("span").textContent = title;
      toggle.setAttribute("aria-label", title);
      toggle.title = title;
      (show ? visual : source).focus();
      return;
    }
    const marker = button.dataset.arg;
    if (visual.hidden) {
      const a = source.selectionStart,
        b = source.selectionEnd;
      source.setRangeText(
        marker +
          source.value.slice(a, b) +
          (marker.endsWith(" ") ? "" : marker),
        a,
        b,
        "select",
      );
      source.setSelectionRange(a + marker.length, b + marker.length);
      source.focus();
      return;
    }
    const range = selected();
    if (!range) return toast("Select some text first.");
    let line = range.startContainer;
    while (line.parentNode && line.parentNode !== visual)
      line = line.parentNode;
    if (line.parentNode !== visual || !line.contains(range.endContainer))
      return toast("Format one line at a time.");
    if (marker.endsWith(" ")) {
      const same =
        marker === "# "
          ? line.nodeName === "H2"
          : line.classList?.contains("noteBullet");
      const block = document.createElement(
        marker === "# " && !same ? "h2" : "div",
      );
      if (marker === "- " && !same) block.className = "noteBullet";
      if (line.nodeType === Node.TEXT_NODE) block.textContent = line.data;
      else block.append(...line.childNodes);
      line.replaceWith(block);
      place(block);
    } else {
      if (range.collapsed) return toast("Select text before formatting.");
      const tag = marker === "**" ? "strong" : marker === "_" ? "em" : "code";
      const parent = range.startContainer.parentElement?.closest(tag);
      if (
        parent &&
        visual.contains(parent) &&
        parent.contains(range.endContainer)
      ) {
        const plain = document.createTextNode(parent.textContent);
        parent.replaceWith(plain);
        place(plain);
      } else {
        const span = document.createElement(tag);
        span.textContent = range.toString();
        range.deleteContents();
        range.insertNode(span);
        place(span);
      }
    }
    sync();
  };
}
