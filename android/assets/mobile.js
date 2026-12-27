import {
  S,
  $,
  btn,
  esc,
  modal,
  db,
  persist,
  val,
  toast,
  fetchAt,
} from "./core.js";
import { reports } from "./catalog.js";
import { view, init } from "./chat.js";
import { notebook } from "./workspace.js";
let revision = 0;
S.reload = async () => {
  const n = ++revision;
  const html = await view();
  if (n !== revision) return;
  S.dispose?.();
  $("workspace").innerHTML = html;
  init();
};
function header() {
  document.body.classList.toggle("light", !!db.light);
  $("phoneBar").innerHTML =
    `<div class="brand"><img src="/mark.svg" alt=""><span>Ritik <strong>AI</strong></span></div><div class="line">${btn("chatPlanner", "bookmark", "Notebook", "ghost")}${btn("theme", db.light ? "moon" : "sun", "", "ghost", "", "Switch theme")}${btn("privacy", "circle-help", "", "ghost", "", "Privacy")}</div>`;
}
S.actions.reportAnswer = (id) => {
  const t = db.threads.flatMap((x) => x.turns).find((y) => y.id === +id);
  if (!t) return;
  if (t.flagged) {
    modal(
      "Flagged answer",
      "<p>This answer is hidden. Restoring it does not retract a submitted report.</p>",
      "Show again",
      () => {
        delete t.flagged;
        persist();
        return S.reload;
      },
    );
    return;
  }
  const detail = reports
    ? `<p>Review the excerpt and remove personal information. Only the selected reason, excerpt, provider and model go to ${esc(reports)}. Your prompt and key are excluded.</p><label>Excerpt<textarea id="excerpt" rows="5" maxlength="2000">${esc(t.answer.slice(0, 2000))}</textarea></label>`
    : "<p>This test build has no developer reporting service. Flagging hides this answer locally. No report will be delivered.</p>";
  modal(
    "Flag this answer",
    `<label>Reason<select id="reason"><option>Unsafe content</option><option>Harassment</option><option>False information</option><option>Privacy concern</option><option>Other</option></select></label>` +
      detail,
    reports ? "Send report and hide" : "Flag on device",
    async () => {
      if (reports) {
        const result = await fetchAt(
          "__reports",
          "",
          JSON.stringify({
            reason: val("reason"),
            excerpt: val("excerpt"),
            provider: t.provider,
            model: t.model,
          }),
        );
        if (result?.accepted !== true)
          throw Error("The report service did not confirm receipt.");
      }
      t.flagged = true;
      persist();
      toast(reports ? "Report received" : "Hidden on this phone");
      return S.reload;
    },
  );
};
S.actions.chatPlanner = notebook;
S.actions.theme = () => {
  db.light = !db.light;
  persist();
  header();
};
S.actions.privacy = () =>
  modal(
    "Your data",
    `<p>Chat history, notes, tasks and saved provider keys are encrypted locally using Android Keystore. Uninstalling or clearing app data removes them. Saved keys can be removed under Providers. Deleting a chat does not remove independent notes and tasks.</p><p>Reviewed queries go to the search indexes listed in the review. Reviewed messages and included context go to your chosen provider, which may charge you and retain data. No automatic provider calls, ads or analytics. Avoid pasting credentials into chat. Verify AI output before relying on it.</p><p>Ritik AI · Android 1.0.0</p>`,
  );
header();
S.reload();
