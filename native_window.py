"""Ritik AI GTK window. The loopback launch capability arrives on a private pipe."""

import sys
import re
from pathlib import Path
from urllib.parse import urlsplit
import gi

gi.require_version("Gtk", "3.0")
gi.require_version("WebKit2", "4.1")
from gi.repository import GLib, Gtk, Gio, WebKit2


def main():
    uri = sys.stdin.readline(256).strip()
    if not re.fullmatch(r"http://127\.0\.0\.1:[0-9]{1,5}/#[a-zA-Z0-9_-]{32,64}", uri):
        raise SystemExit("Invalid launch address.")
    origin = uri.split("#")[0]
    GLib.set_prgname("ritik-ai")
    GLib.set_application_name("Ritik AI")
    app = Gtk.Application(application_id="ai.ritik.Desktop.p" + str(urlsplit(uri).port))

    def activate(app):
        if app.get_windows():
            app.get_windows()[0].present()
            return
        win = Gtk.ApplicationWindow(application=app, title="Ritik AI")
        win.set_default_size(1240, 810)
        win.set_icon_from_file(str(Path(__file__).with_name("site") / "ritik-ai.svg"))
        context = WebKit2.WebContext.new_ephemeral()
        view = WebKit2.WebView.new_with_context(context)
        settings = view.get_settings()
        settings.set_enable_media_stream(True)
        settings.set_enable_developer_extras(False)
        settings.set_enable_write_console_messages_to_stdout(False)

        def permission(view, request):
            allow = False
            if (
                isinstance(request, WebKit2.UserMediaPermissionRequest)
                and (view.get_uri() or "").startswith(origin)
                and request.is_for_audio_device()
                and not request.is_for_video_device()
            ):
                dlg = Gtk.MessageDialog(
                    transient_for=win,
                    modal=True,
                    message_type=Gtk.MessageType.QUESTION,
                    buttons=Gtk.ButtonsType.YES_NO,
                    text="Allow Ritik AI to use your microphone?",
                )
                allow = dlg.run() == Gtk.ResponseType.YES
                dlg.destroy()
            request.allow() if allow else request.deny()
            return True

        def navigate(view, decision, kind):
            if kind not in (
                WebKit2.PolicyDecisionType.NAVIGATION_ACTION,
                WebKit2.PolicyDecisionType.NEW_WINDOW_ACTION,
            ):
                return False
            action = decision.get_navigation_action()
            dest = action.get_request().get_uri()
            if dest.startswith(origin) or dest.startswith("blob:" + origin):
                return False
            decision.ignore()
            if action.is_user_gesture() and dest.startswith("https://"):
                Gio.AppInfo.launch_default_for_uri(dest, None)
            return True

        def save(download, name):
            picker = Gtk.FileChooserNative.new(
                "Save from Ritik AI", win, Gtk.FileChooserAction.SAVE, "Save", "Cancel"
            )
            picker.set_current_name(Path(name or "download").name)
            picker.set_do_overwrite_confirmation(True)
            if picker.run() == Gtk.ResponseType.ACCEPT:
                download.set_allow_overwrite(True)
                download.set_destination(Path(picker.get_filename()).as_uri())
            else:
                download.cancel()
            picker.destroy()
            return True

        context.connect(
            "download-started", lambda ctx, d: d.connect("decide-destination", save)
        )
        view.connect("decide-policy", navigate)
        view.connect("permission-request", permission)
        view.connect("close", lambda v: win.destroy())
        win.add(view)
        win.show_all()
        view.load_uri(uri)
        if "--smoke" in sys.argv:

            def probe():
                def observed(view, result):
                    try:
                        value = view.evaluate_javascript_finish(result).to_string()
                        if value == "ready":
                            print("PASS native GTK window and workspace", flush=True)
                            app.quit()
                    except GLib.Error:
                        pass

                view.evaluate_javascript(
                    "document.title==='Ritik AI' && document.querySelector('.welcome') ? 'ready':'waiting'",
                    -1,
                    None,
                    None,
                    None,
                    observed,
                )
                return True

            GLib.timeout_add(500, probe)
            GLib.timeout_add_seconds(30, app.quit)

    app.connect("activate", activate)
    sys.exit(app.run([]))


if __name__ == "__main__":
    main()
