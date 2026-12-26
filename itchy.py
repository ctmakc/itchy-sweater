"""Itchy: an ugly sweater that itches until you do what you promised. Runs on one Fly.io Sprite.

    python3 itchy.py                     serve on :8080
    python3 itchy.py promise "x" "in 2 hours"   a promise for the house sweater (the builder's own)
    python3 itchy.py kept 12             the builder did it
"""
import datetime as dt
import hashlib
import hmac
import json
import os
import re
import secrets
import shutil
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
import zoneinfo
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import knit
from brain import CANNED, Brain, clean, due_from_text, read, strip_time
from store import Store

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.environ.get("ITCHY_DATA", os.path.join(HERE, "data"))
PORT = int(os.environ.get("PORT", "8080"))
REPO = os.environ.get("ITCHY_REPO", "https://github.com/ctmakc/itchy-sweater")
BOT = os.environ.get("ITCHY_BOT", "ItchySweaterBot")
GATEWAY = "http://sprite.internal/v1/gateway"
# Groq turns away the default Python user agent.
_opener = urllib.request.build_opener()
_opener.addheaders = [("User-Agent", "itchy-sweater/1.0")]
urllib.request.install_opener(_opener)
MARKS = ((0.6, 1), (0.85, 2), (1.0, 3))
MAX_OPEN = 12
DID = "🧶 I did it, stop itching!"
SAY = {
    "start": "🧶 Hello. You are wearing me now. No refunds.\n\nTell me what you promised, and by when:\n\"Send Bob the invoice in 2 hours\"\n\n"
             "💤 I nap.\n🌵 I wake up on time and itch until you press the button.\n🦌 Do it, and I grow a reindeer.\n"
             "🧦 Do not, and I knit it across my chest. In capitals. For good.\n\n"
             "First, what does your clock say? Send it like 14:35. My sleeves cover mine.",
    "help": "🧣 How to wear me\n\n🪡 Say a promise and a time: \"Call mum tomorrow at 9\"\n🧶 Done? Press the button, or just say so\n"
            "🕰 A bare time like 14:35 winds my clock to yours\n\n/itches  what I am itching about\n/sweater  look at the state of me\n"
            "/unravel  pull the thread, delete everything",
    "clock": "🕰 Tick, tock, purl. My clock is yours now.\n\nSo. What did you promise, and by when?",
    "empty": "🧣 Nothing itches. Suspicious. Promise me something, with a time on it.",
    "command": "🪡 I do not know that stitch. I know /itches, /sweater, /help and /unravel. Or just make me a promise.",
    "voice": "🧤 I have sleeves, not ears. Write it down: what did you promise, and by when?",
    "sticker": "🧤 Lovely. I am already covered in decorations. A promise, please, with a time on it.",
    "photo": "🧤 I have buttons for eyes and I cannot see a thing. Write me a promise, with a time on it.",
    "thing": "🧤 I do not know where to sew that on. Plain words, please: what did you promise, and by when?",
    "busy": "🧶 You talk faster than I can knit. Give my needles an hour.",
    "oops": "🧵 I dropped a stitch, and it ran all the way down. Say that again?",
    "cut?": "✂️ Pull this thread and I come apart: every promise, every reindeer, every disgrace. Nobody can knit it back.",
    "cut": "🧵 Unravelled. Every promise and every row is gone. I was warm for a moment.\n\nMiss me? Press /start.",
    "kept": "🧣 Good. I would have caught a cold.",
}
MANNERS = [
    ("setMyName", {"name": "Itchy the Ugly Sweater"}),
    ("setMyShortDescription", {"short_description": "🧶 An ugly Christmas sweater. I itch until you do what you promised."}),
    ("setMyDescription", {"description": "🧶 I am an ugly Christmas sweater, and I itch until you do what you promised.\n\nTell me what and by when. "
                          "I nap, wake up on time and scratch at your conscience.\n\n🦌 Do it, and I grow a reindeer.\n🧦 Do not, and I knit it "
                          "across my chest. In capitals.\n\nPress Start and stick your head through."}),
    ("setMyCommands", {"commands": [
        {"command": "itches", "description": "What I am itching about"},
        {"command": "sweater", "description": "Look at the state of me"},
        {"command": "help", "description": "How to wear me"},
        {"command": "unravel", "description": "Pull the thread, delete everything"}]}),
]


def gateways():
    """Ask the Sprite which connectors it may use. We get addresses, never keys."""
    try:
        with urllib.request.urlopen(GATEWAY + "/list", timeout=5) as r:
            return {c["provider_account_name"]: "%s/%s/%s" % (GATEWAY, c["provider"], c["id"]) for c in json.load(r)["connections"]}
    except Exception as e:
        print("no gateway:", type(e).__name__, flush=True)
        return {}


def grace(p):
    """How long after the deadline mercy lasts."""
    span = p["due"] - p["created"]
    return max(45.0, min(span * 0.2, 3600.0))


def next_event(p):
    """(when, level) of the next thing that happens to an open promise. Level 4 means broken."""
    span = p["due"] - p["created"]
    for part, level in MARKS:
        if p["level"] < level:
            return p["created"] + span * part, level
    return p["due"] + grace(p), 4


class Itchy:
    def __init__(self, path, gw=None, on_sprite=True):
        self.s, self.gw, self.on_sprite = Store(path), gw or {}, on_sprite
        self.brain = Brain(self.gw.get("groq"))
        self.tg = self.gw.get("telegram")
        self.lock, self.door, self.alarm = threading.Lock(), threading.Lock(), None
        self._hits = {}
        self.woke = 0
        self.started = time.time()
        if not self.s.get("first_beat"):
            self.s.put("first_beat", time.time())
        last = float(self.s.get("beat", 0))
        if last and time.time() - last > 15:
            self.s.x("insert or ignore into nap values(?,?,?)", last, time.time(), "cold")
        self.s.put("beat", time.time())

    # ------------------------------------------------------------ time
    def now(self, sw):
        tz = sw.get("tz")
        try:
            if tz and re.fullmatch(r"[+-]\d+", tz):
                return dt.datetime.now(dt.timezone(dt.timedelta(minutes=int(tz))))
            return dt.datetime.now(zoneinfo.ZoneInfo(tz or "America/New_York"))
        except Exception:
            return dt.datetime.now(zoneinfo.ZoneInfo("America/New_York"))

    def when(self, sw, ts):
        now = self.now(sw)
        t = dt.datetime.fromtimestamp(ts, now.tzinfo)
        days = (t.date() - now.date()).days
        day = "" if days == 0 else "tomorrow " if days == 1 else t.strftime("%a %d %b ")
        return day + t.strftime("%H:%M:%S" if ts - time.time() < 180 else "%H:%M")

    def beat(self):
        """Runs once a second while awake. A hole in the beats is a nap."""
        last, saved = time.time(), 0
        while True:
            time.sleep(1)
            t = time.time()
            if t - last > 5:
                self.s.x("insert or ignore into nap values(?,?,?)", last, t, "suspend")
                print("woke after %.0f s" % (t - last), flush=True)
                self.woke = t
            last = t
            if t - saved > 10:
                self.s.put("beat", t)
                saved = t
            try:
                self.tick()
            except Exception as e:
                print("tick:", repr(e)[:200], flush=True)

    def tick(self):
        """Move every open promise to where the clock says it is."""
        did = 0
        with self.lock:
            t = time.time()
            for p in self.s.q("select p.*, s.kind, s.key, s.tz from promise p join sweater s on s.id=p.sweater "
                              "where p.status='open' and p.due < ? + 86400*61", t):
                level = 0
                while True:
                    at, lv = next_event(p)
                    if at > t:
                        break
                    level = lv
                    if lv == 4:
                        break
                    p["level"] = lv
                if level:
                    did += self.itch(p, level)
        if did or self.alarm is None:
            self.set_alarm()
        return did

    def itch(self, p, level):
        if level == 4:
            if not self.s.close(p["id"], "broken"):
                return 0
            line = self.brain.line("broken", p["what"], last=p["last_line"])
        else:
            if not self.s.x("update promise set level=? where id=? and status='open' and level<?", level, p["id"], level):
                return 0
            line = self.brain.line(level, p["what"], last=p["last_line"])
        self.s.x("update promise set last_line=? where id=?", line, p["id"])
        if p["kind"] == "tg" and self.tg:
            night = not 8 <= self.now(p).hour < 23
            if level == 4:
                self.postcard(p, "SHAME!", "🧦 " + line, None, night, "hurt")
            elif level == 3 or not night:
                title, mood, mark = {1: ("TICKLE", "itchy", "🪶"), 2: ("ITCHY!", "itchy", "🌵"), 3: ("DO IT!", "furious", "🔥")}[level]
                self.postcard(p, title, "%s %s\n\n🧶 %s\n🔔 %s" % (
                    mark, line, p["what"], "Time is up. A little mercy, then the acid yarn." if level == 3 else "Due " + self.when(p, p["due"])),
                    [[(DID, "ok:%d" % p["id"])]], night, mood)
        return 1

    def set_alarm(self):
        """Tell the platform the exact minute of the next itch, then feel free to fall asleep."""
        soon = [next_event(p)[0] for p in self.s.q(
            "select p.* from promise p join sweater s on s.id=p.sweater where p.status='open' and s.kind!='web'")]
        at = min(soon) if soon else 0
        if self.alarm == at:
            return
        self.alarm = at
        if not self.on_sprite:
            return
        try:
            if at and at - time.time() < 150:
                run(["sprite-env", "keep-awake", "--for", "%ds" % (max(5, at - time.time()) + 40)])
            if at:
                m = dt.datetime.fromtimestamp(max(at, time.time()) + 60, dt.timezone.utc)  # never a minute too early
                cron = "%d %d %d %d *" % (m.minute, m.hour, m.day, m.month)
                cmd = ["--cron", cron, "--exec", "--timeout", "60", "--after", "sleep_if_woken", "--",
                       "/usr/bin/curl", "-fsS", "-m", "50", "http://localhost:%d/tick" % PORT]
                if run(["sprite-env", "automation", "update", "next-itch"] + cmd):
                    run(["sprite-env", "automation", "create", "next-itch"] + cmd)
                run(["sprite-env", "automation", "resume", "next-itch"])
            else:
                run(["sprite-env", "automation", "pause", "next-itch"])
        except Exception as e:
            print("alarm:", repr(e)[:200], flush=True)
            self.alarm = None

    # ------------------------------------------------------------ talking
    def say(self, sw, text):
        """One sentence from the wearer -> (reply, promise or None, kind)."""
        openp = self.s.open(sw["id"])
        r = read(self.brain, text, self.now(sw), openp)
        if r["intent"] == "promise":
            if len(openp) >= MAX_OPEN:
                return "Twelve itches already. Scratch one first, I am only a sweater.", None, "chat"
            t = time.time()
            pid = self.s.x("insert into promise(sweater,what,tag,created,due) values(?,?,?,?,?)", sw["id"], r["what"],
                           knit.label(r["tag"]), t, r["due"].timestamp())
            p = self.s.q("select * from promise where id=?", pid)[0]
            when = self.when(sw, p["due"])
            reply = (r["reply"] or CANNED["promise"][0].format(what=p["what"], when=when))
            if r["guessed"]:
                reply += " You gave me no time, so I picked %s myself." % when
            self.alarm = None
            self.set_alarm()
            return reply, p, "promise"
        if r["intent"] == "done":
            if r.get("done_id"):
                return self.scratch(sw, r["done_id"])[0], None, "done"
            return "Which one? Poke its button, I have no fingers to point with.", None, "list"
        if r["intent"] == "list":
            return ("%d itching. You can feel every one." % len(openp)) if openp else "Nothing itches. Suspicious.", None, "list"
        return r["reply"] or CANNED["chat"][0], None, "chat"

    def scratch(self, sw, pid):
        p = self.s.q("select * from promise where id=? and sweater=?", pid, sw["id"])
        if not p:
            return "That itch is not yours.", False
        if not self.s.close(pid, "kept"):
            return ("Already in the wool." if p[0]["status"] == "kept" else
                    "Too late. It is knitted in, and acid yellow does not unravel."), False
        self.alarm = None
        self.set_alarm()
        early = "They still had %d%% of the time left." % max(0, 100 * (p[0]["due"] - time.time()) /
                                                              max(1, p[0]["due"] - p[0]["created"]))
        return self.brain.line("kept", p[0]["what"], early), True

    def mood(self, sid):
        lv = [p["level"] for p in self.s.open(sid)]
        last = self.s.rows(sid, 1)
        if lv and max(lv) >= 3:
            return "furious"
        if lv and max(lv) >= 1:
            return "itchy"
        return {"kept": "proud", "broken": "hurt"}[last[-1]["status"]] if last else "calm"

    def grid(self, sid, limit=40, pupils=True):
        return knit.sweater([(r["status"], r["id"], r["tag"]) for r in self.s.rows(sid, limit)], self.mood(sid), pupils)

    def view(self, sw):
        t = time.time()
        return {"now": t, "mood": self.mood(sw["id"]), "grid": knit.garment(self.grid(sw["id"], 10, False)),
                "open": [{"id": p["id"], "what": p["what"], "due": p["due"], "created": p["created"], "level": p["level"],
                          "when": self.when(sw, p["due"]), "next": next_event(p)[0], "line": p["last_line"]} for p in self.s.open(sw["id"])],
                "closed": [{"id": r["id"], "what": r["what"], "status": r["status"], "closed": r["closed"]}
                           for r in self.s.rows(sw["id"])]}

    def sleep(self):
        """Measured, not estimated: beats while awake, holes while asleep."""
        t, first = time.time(), float(self.s.get("first_beat"))
        naps = self.s.q("select start,stop from nap where stop-start>5 order by start")
        asleep = sum(n["stop"] - n["start"] for n in naps)
        day = [n for n in naps if n["stop"] > t - 86400]
        return {"since": first, "now": t, "asleep": asleep, "awake": max(0, t - first - asleep), "naps": len(naps),
                "longest": max([n["stop"] - n["start"] for n in naps] or [0]),
                "day": [[max(0, (n["start"] - (t - 86400)) / 86400), (n["stop"] - (t - 86400)) / 86400] for n in day][-200:],
                "day_from": max(0, (first - (t - 86400)) / 86400)}

    # ------------------------------------------------------------ the pickpocket test
    def heist(self):
        """Look for keys the way a thief with a shell in this Sprite would, and show what turned up."""
        cached = getattr(self, "_heist", None)
        if cached and time.time() - cached["at"] < 600:
            return cached
        shape = re.compile(rb"gsk_[A-Za-z0-9]{20,}|\b\d{8,10}:[A-Za-z0-9_-]{35}\b")
        env = sum(1 for k, v in os.environ.items() if shape.search(v.encode()))
        files = hits = 0
        for root, dirs, names in os.walk(os.path.expanduser("~")):
            dirs[:] = [d for d in dirs if d not in ("node_modules", ".cache", ".rustup", ".cargo", ".npm")]
            for n in names:
                f = os.path.join(root, n)
                try:
                    if os.path.islink(f) or os.path.getsize(f) > 2_000_000 or files >= 4000:
                        continue
                    files += 1
                    with open(f, "rb") as h:
                        hits += bool(shape.search(h.read()))
                except OSError:
                    pass
        self._heist = {"at": time.time(), "env_vars": len(os.environ), "env_keys": env, "files": files, "file_keys": hits,
                       "through_gateway": status(self.gw["groq"] + "/models") if self.gw.get("groq") else None,
                       "direct": status("https://api.groq.com/openai/v1/models")}
        return self._heist

    # ------------------------------------------------------------ Telegram
    def call(self, method, body=None, files=None):
        if files:
            b = secrets.token_hex(12)
            parts = b"".join(b'--%s\r\nContent-Disposition: form-data; name="%s"\r\n\r\n%s\r\n' % (
                b.encode(), k.encode(), str(v).encode()) for k, v in body.items())
            for k, data in files.items():
                parts += (b'--%s\r\nContent-Disposition: form-data; name="%s"; filename="itchy.png"\r\n'
                          b"Content-Type: image/png\r\n\r\n" % (b.encode(), k.encode())) + data + b"\r\n"
            req = urllib.request.Request(self.tg + "/" + method, parts + b"--%s--\r\n" % b.encode(),
                                         {"content-type": "multipart/form-data; boundary=" + b})
        else:
            req = urllib.request.Request(self.tg + "/" + method, json.dumps(body or {}).encode(),
                                         {"content-type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=15) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:
            print("telegram", method, e.code, e.read()[:160], flush=True)
        except Exception as e:
            print("telegram", method, repr(e)[:160], flush=True)

    @staticmethod
    def keys(rows):
        return {"inline_keyboard": [[{"text": t, "callback_data": d} for t, d in row] for row in rows]}

    def send(self, chat, text, rows=None, quiet=False):
        body = {"chat_id": chat, "text": text, "disable_notification": quiet}
        if rows:
            body["reply_markup"] = self.keys(rows)
        return self.call("sendMessage", body)

    def postcard(self, sw, title, caption, rows=None, quiet=False, mood=None):
        """Every answer that matters arrives on a knitted card. If the card is lost in the post, the words still come."""
        sid = sw.get("sweater") or sw["id"]
        events = [(r["status"], r["id"], r["tag"]) for r in self.s.rows(sid, 6)]
        body = {"chat_id": sw["key"][3:], "caption": caption[:1000], "disable_notification": str(quiet).lower()}
        if rows:
            body["reply_markup"] = json.dumps(self.keys(rows))
        return (self.call("sendPhoto", body, {"photo": knit.png(knit.card(title, events, mood or self.mood(sid)))})
                or self.send(sw["key"][3:], caption, rows, quiet))

    def telegram(self, up):
        if "update_id" not in up or not self.s.first_time("tg%s" % up["update_id"]):
            return
        cb, msg = up.get("callback_query"), up.get("message")
        chat = (cb or {}).get("message", {}).get("chat") or (msg or {}).get("chat")
        if not chat or chat.get("type") != "private":
            return
        try:
            sw = self.s.sweater("tg", "tg:%d" % chat["id"])
            if cb:
                self.pressed(sw, chat["id"], cb)
            else:
                self.told(sw, chat["id"], msg)
        except Exception as e:
            print("tg:", repr(e)[:200], flush=True)
            self.send(chat["id"], SAY["oops"])

    def pressed(self, sw, chat, cb):
        data, line = cb.get("data") or "", ""
        m = re.fullmatch(r"ok:(\d{1,12})", data)
        if m:
            line, ok = self.scratch(sw, int(m[1]))
            self.call("answerCallbackQuery", {"callback_query_id": cb["id"], "text": "Aaah. That is the spot." if ok else line[:190]})
            if ok:
                self.postcard(sw, "GOOD!", "🦌 " + line, mood="proud")
            return
        self.call("answerCallbackQuery", {"callback_query_id": cb["id"], "text": "Snip." if data == "cut:yes" else "Mmm, warm."})
        if data == "cut:yes":
            self.s.x("delete from sweater where id=?", sw["id"])
            self.alarm = None
            self.send(chat, SAY["cut"])
        elif data == "cut:no":
            self.send(chat, SAY["kept"])

    def told(self, sw, chat, msg):
        text = clean(msg.get("text") or "", 400)
        cmd = text.split()[0].split("@")[0].lower() if text.startswith("/") else ""
        if not text:
            kind = next((k for k in ("voice", "sticker", "photo") if k in msg), "thing")
            return self.send(chat, SAY[kind])
        if cmd == "/start":
            return self.postcard(sw, "HELLO!", SAY["start"])
        if cmd == "/unravel":
            return self.send(chat, SAY["cut?"], [[("✂️ Yes, delete it all", "cut:yes")], [("🧣 No, keep me warm", "cut:no")]])
        if cmd == "/sweater":
            rows = self.s.rows(sw["id"])
            kept = sum(r["status"] == "kept" for r in rows)
            return self.postcard(sw, "BEHOLD", "🧶 This is what your word looks like in wool. Kept: %d. Broken: %d.%s" % (
                kept, len(rows) - kept, "" if rows else " Bare as a sheep in June. Promise me something."))
        if cmd == "/itches":
            text = "list"
        elif cmd == "/help":
            return self.send(chat, SAY["help"])
        elif cmd:
            return self.send(chat, SAY["command"])
        m = re.fullmatch(r"(\d{1,2})[:.](\d{2})\s*(am|pm)?", text.lower())
        if m and int(m[1]) < 24 and int(m[2]) < 60:
            return self.set_clock(sw, chat, int(m[1]), int(m[2]), m[3])
        if self.busy("tg:%d" % chat, 30):
            return self.send(chat, SAY["busy"])
        line, p, kind = ("", None, "list") if cmd else self.say(sw, text)
        if p:
            line = "🪡 %s\n\n🧶 %s\n🔔 I itch worst at %s" % (line, p["what"], self.when(sw, p["due"]))
            if not sw.get("tz"):
                line += "\n\nThat is New York time, where I was yarn. Send me your own clock, like 14:35, and I will wind myself to it."
            return self.postcard(sw, "SEWN IN", line, [[(DID, "ok:%d" % p["id"])]])
        if kind == "done":
            return self.postcard(sw, "GOOD!", "🦌 " + line, mood="proud")
        openp = self.s.open(sw["id"])
        if kind == "list":
            if not openp:
                return self.send(chat, SAY["empty"])
            text = "🧶 Itching right now:\n" + "".join("\n🔔 %s, by %s" % (q["what"], self.when(sw, q["due"])) for q in openp)
            return self.send(chat, text + "\n\nPoke the one you have done.", [[("🧶 Did it: " + q["what"][:40], "ok:%d" % q["id"])] for q in openp])
        self.send(chat, "🧣 " + line)

    def set_clock(self, sw, chat, h, m, half):
        if half == "pm" and h < 12:
            h += 12
        if half == "am" and h == 12:
            h = 0
        utc = dt.datetime.now(dt.timezone.utc)
        off = (h * 60 + m) - (utc.hour * 60 + utc.minute)
        off = round(off / 15) * 15
        off = off - 1440 if off > 840 else off + 1440 if off < -720 else off
        self.s.x("update sweater set tz=? where id=?", "%+d" % off, sw["id"])
        self.send(chat, SAY["clock"])

    # ------------------------------------------------------------ manners
    def busy(self, who, per_hour):
        t = time.time()
        with self.door:
            if len(self._hits) > 5000:
                self._hits.clear()
            h = self._hits[who] = [x for x in self._hits.get(who, []) if t - x < 3600]
            if len(h) >= per_hour:
                return True
            h.append(t)
            return False


def run(cmd):
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=20)
    if r.returncode and "update" not in cmd and "pause" not in cmd:
        print("run", cmd[1:4], r.stderr[:200], flush=True)
    return r.returncode


def status(url):
    try:
        with urllib.request.urlopen(url, timeout=8) as r:
            return r.status
    except urllib.error.HTTPError as e:
        return e.code
    except Exception:
        return None


TYPES = {".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8", ".css": "text/css; charset=utf-8",
         ".woff2": "font/woff2", ".png": "image/png", ".svg": "image/svg+xml", ".txt": "text/plain; charset=utf-8"}
STATIC = {}


def load_static():
    d = os.path.join(HERE, "static")
    for n in os.listdir(d):
        ext = os.path.splitext(n)[1]
        if ext in TYPES:
            with open(os.path.join(d, n), "rb") as f:
                STATIC["/" + n] = (TYPES[ext], f.read())
    colours = {k: "rgb(%d,%d,%d)" % v for k, v in knit.PALETTE.items()}
    heroes = json.dumps({"wide": knit.hero(True), "narrow": knit.hero(False),
                         "pocket": [knit.pocket("KEYS"), knit.pocket("LINT")],
                         "palette": colours})
    kind, page = STATIC["/index.html"]
    page = page.decode().replace("/*KNIT*/", "window.KNIT=%s;" % heroes).replace("{{REPO}}", REPO).replace("{{BOT}}", BOT)
    STATIC["/"] = STATIC["/index.html"] = (kind, page.encode())
    kind, lost = STATIC["/404.html"]
    STATIC["/404.html"] = (kind, lost.replace(b"/*KNIT*/", ("window.KNIT={palette:%s};window.HOLE=%s;" % (json.dumps(colours), json.dumps(
        knit.garment(knit.sweater([("broken", 1, "NOTHING")], "hurt", False))))).encode()))
    pics = {"hero": (knit.hero(True), None), "og": (knit.poster(), None), "icon": (knit.icon(), None), "avatar": (knit.avatar(), None),
            "wool": ([["w"]], 0.22), "pink": ([["p"]], 0.3), "acid": ([["a"]], 0.3), "busy": (knit.candy("r", "k"), 0.8),
            "zig": (knit.zigzag("r", "w", 4), 0.22), "fuse": (knit.zigzag("r", "t", 4), 0.8), "edge-hole": (knit.edge("y", "k"), 0.8),
            "edge-lit": (knit.edge("p", "k"), 0.8), "edge-say": (knit.edge("k", "p"), 0.5), "edge-bad": (knit.edge("k", "a"), 0.5)}
    pics.update({"yarn-" + c: ([[c]], None) for c in "kgrtp"})
    pics.update({"edge-" + c: (knit.edge(c, "w"), 0.6) for c in "rgtp"})
    pics.update({"button-" + a: (knit.edge("w", a, 2), 0.8) for a in "rgp"})
    for name, (grid, depth) in pics.items():
        STATIC["/%s.png" % name] = ("image/png", knit.png(grid, depth))
    for name, svg in {"lights": knit.lights(), "mitten": knit.mitten(), "pom-w": knit.pompom("w"), "pom-r": knit.pompom("r"),
                      "pom-p": knit.pompom("p"), "pom-y": knit.pompom("y")}.items():
        STATIC["/%s.svg" % name] = ("image/svg+xml", svg.encode())
    STATIC["/hero-m.png"] = ("image/png", knit.png(knit.hero(False)))


def make_handler(app, hook_secret):
    class H(BaseHTTPRequestHandler):
        server_version, sys_version, protocol_version = "Itchy", "", "HTTP/1.1"
        timeout = 20

        def log_message(self, *a):
            pass

        def out(self, code, body, kind="application/json", cookie=None, cache="no-store"):
            if not isinstance(body, bytes):
                body = json.dumps(body).encode()
            self.send_response(code)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", cache)
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("Content-Security-Policy", "default-src 'self'; script-src 'self' 'unsafe-inline'; "
                             "style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; frame-ancestors 'none'; "
                             "base-uri 'none'; form-action 'self'")
            if cookie:
                self.send_header("Set-Cookie", "itchy=%s; Path=/; Max-Age=5184000; HttpOnly; Secure; SameSite=Lax" % cookie)
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(body)

        def wearer(self, make=False):
            """The cookie is the only name a web wearer has. We store its hash."""
            c = SimpleCookie(self.headers.get("Cookie", "")).get("itchy")
            tok = c.value if c and re.fullmatch(r"[A-Za-z0-9_-]{32}", c.value) else None
            fresh = None
            if not tok:
                if not make:
                    return None, None
                tok = fresh = secrets.token_urlsafe(24)
            key = "web:" + hashlib.sha256(tok.encode()).hexdigest()[:40]
            if not make:
                r = app.s.q("select * from sweater where key=?", key)
                return (r[0] if r else None), None
            return app.s.sweater("web", key), fresh

        def ip(self):
            return (self.headers.get("Fly-Client-IP") or self.headers.get("X-Forwarded-For", "").split(",")[0]
                    or self.client_address[0]).strip()[:60]

        def doorbell(self):
            """Who woke me? The first callers after a nap go to the log, without addresses."""
            if time.time() - app.woke < 4:
                print("rang:", self.command, self.path.split("?")[0][:60], "|", self.headers.get("User-Agent", "")[:90], flush=True)

        def do_HEAD(self):
            self.do_GET()

        def do_GET(self):
            self.doorbell()
            path = self.path.split("?")[0]
            if path in STATIC:
                kind, body = STATIC[path]
                return self.out(200, body, kind, cache="public, max-age=%d" % (86400 if path.endswith((".png", ".woff2", ".svg")) else 300))
            if path == "/api/me":
                sw, _ = self.wearer()
                return self.out(200, app.view(sw) if sw else {"now": time.time(), "mood": "calm",
                                                              "grid": knit.garment(knit.sweater([], pupils=False)), "open": [], "closed": []})
            if path == "/api/house":
                return self.out(200, dict(app.view(app.s.sweater("house", "house", "America/Toronto")), sleep=app.sleep()))
            if path == "/tick":
                # Only the alarm clock inside the Sprite calls this. From outside it is just a health check.
                inside = self.client_address[0] in ("127.0.0.1", "::1") and self.headers.get("Host", "").startswith("localhost")
                return self.out(200, {"ok": True, "did": app.tick() if inside else 0})
            if "text/html" in self.headers.get("Accept", ""):
                kind, body = STATIC["/404.html"]
                return self.out(404, body, kind)
            self.out(404, {"error": "There is a hole in the wool here. Nothing else."})

        def do_POST(self):
            self.doorbell()
            try:
                n = int(self.headers.get("Content-Length") or 0)
            except ValueError:
                n = -1
            if not 0 <= n <= 65536:
                self.close_connection = True
                return self.out(413, {"error": "That is too much yarn at once. Shorter, please."})
            raw, path = self.rfile.read(n), self.path.split("?")[0]
            if not self.headers.get("Content-Type", "").startswith("application/json"):
                return self.out(415, {"error": "I only knit with JSON."})
            try:
                body = json.loads(raw or b"{}")
                assert isinstance(body, dict)
            except Exception:
                return self.out(400, {"error": "That arrived in a tangle. Pull again."})
            if path == "/tg":
                if not hmac.compare_digest(self.headers.get("X-Telegram-Bot-Api-Secret-Token", ""), hook_secret):
                    return self.out(403, {"error": "Not your sleeve."})
                try:
                    app.telegram(body)
                except Exception as e:
                    print("tg:", repr(e)[:200], flush=True)
                return self.out(200, {})
            if path == "/api/heist":
                return self.out(200, app.heist())
            if path == "/api/say":
                text = clean(body.get("text", ""), 240)
                if not text:
                    return self.out(400, {"error": "Say something. I am a sweater, not a mind reader."})
                if app.busy(self.ip(), 40):
                    return self.out(429, {"error": "You talk faster than I can knit. Give my needles an hour."})
                sw, fresh = self.wearer(True)
                tz = str(body.get("tz", ""))[:64]
                if tz and tz != sw.get("tz") and re.fullmatch(r"[A-Za-z_]+(/[A-Za-z0-9_+-]+){0,2}", tz):
                    try:
                        zoneinfo.ZoneInfo(tz)
                        app.s.x("update sweater set tz=? where id=?", tz, sw["id"])
                        sw["tz"] = tz
                    except Exception:
                        pass
                reply, p, kind = app.say(sw, text)
                return self.out(200, dict(app.view(sw), reply=reply, kind=kind), cookie=fresh)
            sw, _ = self.wearer()
            if path == "/api/scratch" and sw and isinstance(body.get("id"), int):
                line, ok = app.scratch(sw, body["id"])
                return self.out(200, dict(app.view(sw), reply=line, ok=ok))
            if path == "/api/unravel" and sw:
                app.s.x("delete from sweater where id=?", sw["id"])
                return self.out(200, {"ok": True})
            self.out(404, {"error": "There is a hole in the wool here. Nothing else."})

    return H


def main():
    os.makedirs(DATA, exist_ok=True)
    db = os.path.join(DATA, "itchy.db")
    if len(sys.argv) > 1:
        s = Store(db)
        house = s.sweater("house", "house", "America/Toronto")
        if sys.argv[1] == "promise":
            now = dt.datetime.now(zoneinfo.ZoneInfo("America/Toronto"))
            due, _ = due_from_text(sys.argv[3], now)
            print(s.x("insert into promise(sweater,what,tag,created,due) values(?,?,?,?,?)", house["id"],
                      clean(sys.argv[2], 80), knit.label(sys.argv[4] if len(sys.argv) > 4 else strip_time(sys.argv[2])),
                      time.time(), due.timestamp()), due)
        elif sys.argv[1] == "kept":
            print(s.close(int(sys.argv[2]), "kept"))
        return
    f = os.path.join(DATA, "hook_secret")
    if not os.path.exists(f):
        with open(os.open(f, os.O_WRONLY | os.O_CREAT, 0o600), "w") as h:
            h.write(secrets.token_urlsafe(32))
    secret = open(f).read().strip()
    app = Itchy(db, gateways(), on_sprite=bool(shutil.which("sprite-env")))
    load_static()
    url = os.environ.get("ITCHY_URL")
    if app.tg and url and app.s.get("hook") != url:
        r = app.call("setWebhook", {"url": url + "/tg", "secret_token": secret, "allowed_updates": ["message", "callback_query"],
                                    "max_connections": 5})
        if r and r.get("ok"):
            app.s.put("hook", url)
    manners = hashlib.sha256(json.dumps(MANNERS).encode()).hexdigest()
    if app.tg and app.s.get("manners") != manners and all((app.call(m, b) or {}).get("ok") for m, b in MANNERS):
        app.s.put("manners", manners)
    threading.Thread(target=app.beat, daemon=True).start()
    print("itchy on", PORT, "| connectors:", ", ".join(app.gw) or "none", flush=True)
    srv = ThreadingHTTPServer(("0.0.0.0", PORT), make_handler(app, secret))
    srv.daemon_threads = True
    srv.serve_forever()


if __name__ == "__main__":
    main()
