"""Confirm interactive answers and the planner load inside Ubuntu WebKitGTK."""

import os
from pathlib import Path
import sys
import tempfile
import threading
import time
import uuid

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("WebKit2", "4.1")
from gi.repository import GLib, Gtk, WebKit2

app = (
    Path(sys.argv[1]).resolve()
    if len(sys.argv) > 1
    else Path(__file__).resolve().parents[1]
)
sys.path.insert(0, str(app))
import store
import studio
import workspace

probe = """(()=>{
 const q=s=>document.querySelector(s), click=s=>q(s).click();
 if(!window.stage && q('.welcome')){window.stage=1;click('aside [data-arg=assistant]')}
 else if(window.stage===1 && q('[data-do=chatOpen]')){window.stage=2;click('[data-do=chatOpen]')}
 else if(window.stage===2 && q('.chatAnswer h4') && q('.answerQuiz') && !q('.chatAnswer img')){
   click('.answerQuiz button[data-arg=yes]');
   if(q('.answerQuiz details[open]')){window.stage=3;click('[data-do=chatOptions]')}
 }
 else if(window.stage===3 && q('#chatLimit')?.value==='8000'){window.stage=4;click('dialog [data-do=close]')}
 else if(window.stage===4 && !q('dialog[open]')){window.stage=5;click('[data-do=chatContext]')}
 else if(window.stage===5 && q('#chatFile')?.multiple){window.stage=6;click('dialog [data-do=close]')}
 else if(window.stage===6 && !q('dialog[open]')){window.stage=7;click('[data-do=chatPlanner]')}
 else if(window.stage===7 && q('#w_prompt') && q('[data-do=planFiles]')){window.stage=8;click('aside [data-arg=board]')}
 else if(window.stage===8 && q('[data-do=wView][data-arg=Gantt]')){window.stage=9;click('[data-do=wView][data-arg=Gantt]')}
 else if(window.stage===9 && q('.schedBar')?.getBoundingClientRect().width>10){window.stage=10;click('.schedBar')}
 else if(window.stage===10 && q('#w_schedStart')?.value==='2027-02-08T09:00'){
   click('[data-shift="1"]');
   if(q('#w_schedStart').value==='2027-02-09T09:00'){window.stage=11;click('dialog [data-do=accept]')}
 }
 else if(window.stage===11 && !q('dialog[open]') && q('.schedBar')?.title.includes('9 Feb')){window.stage=12;click('[data-do=wView][data-arg=Timeline]')}
 else if(window.stage===12 && q('#taskTimeline h3')?.innerText.includes('9 February 2027'))return 'ready';
 return 'stage '+window.stage;
})()"""
answer = """### Test answer

```quiz
Which is an integer?
- a
+ 1
> One is a whole number.
```

<img src=invalid>
"""
success = False
stage = "starting"


def observe(view, result):
    global success, stage
    try:
        stage = view.evaluate_javascript_finish(result).to_string()
        if stage == "ready":
            success = True
            Gtk.main_quit()
    except GLib.Error:
        pass


def check():
    view.evaluate_javascript(probe, -1, None, None, None, observe)
    return True


with tempfile.TemporaryDirectory() as home:
    store.ROOT = Path(home)
    for key in list(os.environ):
        if key.startswith("STUDIO_"):
            del os.environ[key]
    with store.database() as db:
        key = str(uuid.uuid4())
        db.execute("INSERT INTO chats VALUES(?,1,'Reading',1,?)", (key, time.time()))
        db.execute(
            "INSERT INTO chat_turns(chat,request,created,provider,model,mode,question,answer,sources) VALUES(?,?,?,'NVIDIA','offline','Chat','Test',?,'{}')",
            (key, str(uuid.uuid4()), time.time(), answer),
        )
    workspace.command(
        {
            "op": "save",
            "item": {
                "title": "Schedule smoke",
                "kind": "task",
                "start": "2027-02-08T09:00",
                "due": "2027-02-10T17:00",
            },
        }
    )
    with studio.Studio(0) as server:
        worker = threading.Thread(target=server.serve_forever, daemon=True)
        worker.start()
        try:
            win = Gtk.OffscreenWindow()
            win.set_default_size(1366, 700)
            view = WebKit2.WebView.new_with_context(WebKit2.WebContext.new_ephemeral())
            view.get_settings().set_hardware_acceleration_policy(
                WebKit2.HardwareAccelerationPolicy.NEVER
            )
            win.add(view)
            win.show_all()
            view.load_uri(f"http://127.0.0.1:{server.server_port}/")
            GLib.timeout_add(400, check)
            GLib.timeout_add_seconds(42, Gtk.main_quit)
            Gtk.main()
            win.destroy()
            assert success, stage
            print(
                "PASS native WebKitGTK: existing Markdown reply, interactive quiz, 8000 tokens, multiple selection, planner, Gantt save and timeline",
                studio.BUILD,
            )
        finally:
            server.shutdown()
            worker.join()
