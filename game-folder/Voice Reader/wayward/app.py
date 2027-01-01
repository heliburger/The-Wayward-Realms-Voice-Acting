"""The small control window."""
import json
import logging
import os
import queue
import sys
import threading
import time
import tkinter as tk
import webbrowser
from pathlib import Path
from tkinter import ttk

import get_voices

from . import updates, win
from .acting import Actors, how_many
from .casting import NARRATOR_VOICE, RACES, SEXES, NpcStore
from .link import GameLink
from .moods import mood_of
from .speech import Speaker, Synth

HOME = Path(__file__).resolve().parent.parent
DATA = HOME / "data"
log = logging.getLogger("wayward")
RATE = 1.185         # where the speed slider starts: 65% of the way along
BG, CARD, INK, SOFT, GOLD = "#1d1a17", "#2a2622", "#f3ece0", "#b9ad9b", "#d9a441"


class App:
    def __init__(self, root, game=None):
        self.root, self.inbox = root, queue.Queue()
        DATA.mkdir(exist_ok=True)
        self.store = NpcStore(DATA / "npc_voices.json", how_many(HOME / "acting"))
        try:
            self.settings = json.loads((DATA / "settings.json").read_text("utf-8"))
        except (OSError, ValueError):
            self.settings = {}
        self.speaker = None
        self.on = True
        self.last = None      # (words, voice, person, mood) for "say again"
        self.choices = []     # what the player can answer
        self.editing = None   # key of the person shown in the window
        self.heard = 0        # when the game last got in touch
        self.trouble = None
        self.acting = None    # None = still opening or not here, True = in use
        self.link = self.listen(game)
        self.build()
        root.protocol("WM_DELETE_WINDOW", self.close)
        if game and not get_voices.missing(get_voices.LIGHT):     # opened by the game: stay out of its way
            root.iconify()
        root.after(50, self.pump)
        root.after(500, self.tick)
        if not self.link:
            self.trouble = "The voice reader is already open. Please close this one."
            return
        win.when_game_closes(lambda: self.inbox.put(("close", None)), opened_by_game=bool(game))
        self.link.start()
        threading.Thread(target=self.load, daemon=True).start()
        win.hotkeys({0x76: lambda: self.inbox.put(("answers", None)),
                     0x77: lambda: self.inbox.put(("toggle", None)),
                     0x78: lambda: self.inbox.put(("again", None)),
                     0x79: lambda: self.inbox.put(("stop", None))},
                    lambda vk: self.inbox.put(("note", f"Another program is using Ctrl + F{vk - 0x6F}.")))

    def listen(self, game):
        """None when another voice reader is already open. One that is just closing gets a moment to finish."""
        for _ in range(20 if game else 1):
            try:
                return GameLink(lambda m: self.inbox.put(("game", m)))
            except OSError:
                if game:
                    time.sleep(.5)
        if game:
            self.root.destroy()
            raise SystemExit

    def save_settings(self):
        tmp = DATA / "settings.tmp"
        tmp.write_text(json.dumps(self.settings, indent=1), "utf-8")
        os.replace(tmp, DATA / "settings.json")

    # ---- window ----
    def build(self):
        r = self.root
        r.title("Wayward Voice Reader")
        r.configure(bg=BG, padx=18, pady=14)
        st = ttk.Style(r)
        st.theme_use("clam")
        st.configure(".", background=BG, foreground=INK, font=("Segoe UI", 13))
        st.configure("TButton", background=CARD, foreground=INK, padding=9, borderwidth=0)
        st.map("TButton", background=[("active", "#3a342e")])
        st.configure("TCombobox", fieldbackground=CARD, background=CARD, foreground=INK, arrowcolor=INK, padding=5)
        st.map("TCombobox", fieldbackground=[("readonly", CARD)], foreground=[("readonly", INK)])
        st.configure("Horizontal.TScale", background=GOLD, troughcolor=CARD)
        r.option_add("*TCombobox*Listbox.font", ("Segoe UI", 13))

        def label(parent, text="", color=INK, size=13, bold=False, **kw):
            return tk.Label(parent, text=text, bg=parent["bg"], fg=color, anchor="w", justify="left",
                            font=("Segoe UI", size, "bold" if bold else "normal"), **kw)
        self.status = label(r, "Starting up...", GOLD, 14, True, wraplength=440)
        self.status.pack(fill="x", pady=(0, 10))
        self.update = ttk.Button(r, text="Get the new version", command=lambda: webbrowser.open(updates.PAGE))   # shown when there is one

        card = tk.Frame(r, bg=CARD, padx=14, pady=12)
        card.pack(fill="x")
        label(card, "Character", SOFT, 11).grid(row=0, column=0, columnspan=2, sticky="w")
        self.who = ttk.Combobox(card, state="readonly", width=32, values=[])
        self.who.grid(row=1, column=0, columnspan=2, sticky="ew", pady=(2, 8))
        self.who.bind("<<ComboboxSelected>>", lambda e: self.show(self.people[self.who.current()][0]))
        label(card, "Race", SOFT, 11).grid(row=2, column=0, sticky="w")
        label(card, "Sex", SOFT, 11).grid(row=2, column=1, sticky="w", padx=(10, 0))
        self.race = ttk.Combobox(card, state="readonly", width=15, values=RACES)
        self.sex = ttk.Combobox(card, state="readonly", width=15, values=SEXES)
        self.race.grid(row=3, column=0, sticky="ew")
        self.sex.grid(row=3, column=1, sticky="ew", padx=(10, 0))
        for c in (self.race, self.sex):
            c.bind("<<ComboboxSelected>>", lambda e: self.change())
        self.hint = label(card, "", SOFT, 11)
        self.hint.grid(row=4, column=0, columnspan=2, sticky="w", pady=(6, 6))
        self.another = ttk.Button(card, text="Try another voice", command=lambda: self.change(another=True))
        self.another.grid(row=5, column=0, columnspan=2, sticky="ew")
        card.columnconfigure((0, 1), weight=1)
        self.reset = ttk.Button(card, text="Reset voices", command=self.ask_reset)
        self.reset.grid(row=6, column=0, columnspan=2, sticky="ew", pady=(6, 0))
        self.yes = ttk.Button(card, text="Yes, new voices", command=self.do_reset)
        self.no = ttk.Button(card, text="No", command=lambda: self.end_reset("Nothing was changed."))
        self.asking = None

        for text, key, lo, hi, start in (("Talking speed", "rate", .6, 1.5, RATE), ("Loudness", "volume", 0, 1.5, 1.0)):
            label(r, text, SOFT, 11).pack(fill="x", pady=(10, 0))
            s = ttk.Scale(r, from_=lo, to=hi, value=self.settings.get(key, start),
                          command=lambda v, k=key: self.slide(k, float(v)))
            s.bind("<ButtonRelease-1>", lambda e: self.save_settings())
            s.pack(fill="x")
        row = tk.Frame(r, bg=BG)
        row.pack(fill="x", pady=(14, 8))
        for i, (t, a) in enumerate((("Pause", "toggle"), ("Say again", "again"), ("Stop", "stop"))):
            b = ttk.Button(row, text=t, command=lambda a=a: self.act(a, None))
            b.grid(row=0, column=i, sticky="ew", padx=(0 if i == 0 else 6, 0))
            row.columnconfigure(i, weight=1)
            if a == "toggle":
                self.pause = b
        label(r, "Keys to use in the game:\nCtrl + F7   read my answers\nCtrl + F8   pause or start\nCtrl + F9   say it again\nCtrl + F10  stop talking",
              SOFT, 11).pack(fill="x")

    def show(self, key):
        n = self.store.npcs[key]
        self.editing = key
        self.people = self.store.people()
        self.who["values"] = [label for _, label in self.people]
        self.who.current([k for k, _ in self.people].index(key))
        self.race.set(n["race"])
        self.sex.set(n["sex"])
        self.hint["text"] = "Saved." if n["sure"] else "This is my best guess. Change it if it is wrong."
        # Most races have one acting man and one acting woman, so there is no other voice to try.
        self.another.state(["disabled" if self.synth and self.synth.one_voice(self.voice(n)) else "!disabled"])

    def change(self, another=False):
        if not self.editing:
            return
        n = self.store.change(self.editing, self.race.get(), self.sex.get(), another)
        self.show(self.editing)
        if self.last and self.last[2] == self.editing:
            self.last = (self.last[0], self.voice(n), self.editing, self.last[3])
        if self.speaker:
            self.speaker.say(f"Hello. I am {n['name']}, and this is how I sound.", self.voice(n))

    def ask_reset(self):
        """Asks first. The two answers take the place of the button."""
        self.reset.grid_remove()
        self.yes.grid(row=6, column=0, sticky="ew", pady=(6, 0))
        self.no.grid(row=6, column=1, sticky="ew", padx=(10, 0), pady=(6, 0))
        self.asking = self.root.after(30000, self.end_reset)
        self.act("note", "Give everyone a new voice?")
        self.tell("This gives everyone a new voice. Are you sure? Press yes or no.")

    def end_reset(self, words=None):
        if self.asking:
            self.root.after_cancel(self.asking)
            self.asking = None
        self.yes.grid_remove()
        self.no.grid_remove()
        self.reset.grid()
        if words:
            self.act("note", words)
            self.tell(words)

    def do_reset(self):
        try:
            self.store.reset()
        except OSError:
            log.exception("reset")
            self.end_reset("That did not work. Nothing was changed.")
            return
        if self.last and self.last[2] in self.store.npcs:
            self.last = (self.last[0], self.voice(self.store.npcs[self.last[2]]), *self.last[2:])
        if self.editing:
            self.show(self.editing)
        self.end_reset("Done. Everyone has a new voice.")

    @staticmethod
    def voice(n):
        """Their saved voice, and who they are, which is what the acting voices go by."""
        return {**n["voice"], "race": n["race"], "sex": n["sex"], "age": n.get("age"), "actor": n["part"]}

    def slide(self, key, value):
        self.settings[key] = value
        if self.speaker:
            setattr(self.speaker, key, value)

    def close(self):
        if self.synth:
            self.synth.close()
        self.root.destroy()

    # ---- work ----
    synth = None

    def load(self):
        try:
            if get_voices.missing(get_voices.LIGHT):
                self.getting = "Getting the voices, this one time."
                get_voices.light(lambda how_far: setattr(self, "getting", f"Getting the voices, this one time: {how_far}"))
                self.getting = None
            try:
                get_voices.engine()
            except OSError:
                log.exception("the voice engine could not be unpacked")
            synth = self.synth = Synth(HOME / "models", HOME / "acting")
            sp = Speaker(synth, on_error=lambda m: self.inbox.put(("note", m)))
            sp.rate, sp.volume = self.settings.get("rate", RATE), self.settings.get("volume", 1.0)
            more = not synth.actors and get_voices.acting_wanted()
            self.acting = None if synth.actors or more else False
            self.inbox.put(("loaded", sp))
            threading.Thread(target=self.look_for_update, daemon=True).start()
            if more:
                self.get_acting(synth)
            self.inbox.put(("acting", synth.start_actors()))
        except get_voices.Trouble as e:
            log.warning("%s", e)
            self.inbox.put(("broken", str(e)))
        except Exception as e:
            log.exception("start up")
            self.inbox.put(("broken", f"I could not start: {e}"))

    def look_for_update(self):
        if not (DATA / "do not check for updates.txt").exists():
            self.inbox.put(("update", updates.newer()))

    def get_acting(self, synth):
        """The big download, while the simpler voices already read. They stay in use if it fails."""
        try:
            self.getting = "I can read to you now. Getting the best voices."
            get_voices.acting(lambda how_far: setattr(self, "getting", f"I can read to you now. Getting the best voices: {how_far}"))
            synth.actors = Actors(HOME / "acting")
        except (get_voices.Trouble, OSError) as e:
            log.warning("no acting voices yet: %s", e)
            self.inbox.put(("note", "I could not get the best voices. I will try again next time."))
        finally:
            self.getting = None

    def pump(self):
        try:
            while True:
                try:
                    self.act(*self.inbox.get_nowait())
                except queue.Empty:
                    break
                except Exception:
                    log.exception("window")
        finally:
            self.root.after(15, self.pump)

    def tell(self, words):
        if self.speaker:
            self.speaker.say(words, NARRATOR_VOICE)

    def act(self, what, data):
        if what == "note":
            self.note, self.note_until = data, time.monotonic() + 8
        elif what == "broken":
            self.trouble = data
        elif what == "update":
            if data:
                self.update.pack(fill="x", pady=(0, 10), after=self.status)
                if self.settings.get("told") != data:         # said once, the button stays
                    self.settings["told"] = data
                    self.save_settings()
                    if self.speaker and self.on:
                        self.speaker.say("There is a new version of the voice reader. Press the button in my window to get it.",
                                         NARRATOR_VOICE, interrupt=False)
        elif what == "close":
            self.close()
        elif what == "acting":
            self.acting = data
            if self.editing:
                self.show(self.editing)
        elif what == "loaded":
            self.speaker = data
            self.tell("I am ready.")
        elif what == "game":
            self.game(data)
        elif not self.speaker:
            return
        elif what == "toggle":
            self.on = not self.on
            self.pause["text"] = "Pause" if self.on else "Start"
            self.tell("Reading is on." if self.on else "Paused.")
        elif what == "again" and self.last:
            self.speaker.say(*self.last[:2], mood=self.last[3])
        elif what == "answers":
            self.tell(" ".join(c.rstrip(".") + "." for c in self.choices) or "There is nothing to answer right now.")
        elif what == "stop":
            self.speaker.stop()

    note, note_until = "", 0
    saying = None         # what the game last asked for
    getting = None        # how far the first download is

    def tick(self):
        now = time.monotonic()
        if self.trouble:
            text = self.trouble
        elif self.getting and not (self.speaker and now < self.note_until):
            text = self.getting
        elif not self.speaker:
            text = "Starting up..."
        elif now < self.note_until:
            text = self.note
        elif not self.on:
            text = "Paused. Press Ctrl + F8 to start again."
        elif now - self.heard > 7:
            text = "Ready. Waiting for the game to open."
        elif self.acting is None:
            text = "Ready. The acting voices are still warming up."
        else:
            text = "Connected to the game. I will read to you."
        if self.status["text"] != text:
            self.status["text"] = text
        self.root.after(300, self.tick)

    def game(self, m):
        self.heard = time.monotonic()
        if m["kind"] == "end":
            self.choices, self.saying = [], None
            if self.speaker:
                self.speaker.stop()
        elif m["kind"] == "line":
            self.choices = m["choices"]
            key, n = self.store.meet(m["name"], m["id"], m["race"], m["sex"], m["age"], m["text"])
            self.show(key)
            voice = self.voice(n)
            mood = mood_of(m["text"], m["feeling"], m["strength"], m["cause"], bool(m["mourning"]))
            if m["text"]:
                self.last = (m["text"], voice, key, mood)
            same, self.saying = self.saying == (key, m["text"], m["notice"]), (key, m["text"], m["notice"])
            if same and self.speaker and self.speaker.talking:
                return            # the game repeated itself: carry on instead of starting over
            if self.on and self.speaker:
                self.speaker.say(m["text"], voice, mood=mood, asked=m.get("at"))
                if m["notice"]:
                    self.speaker.say(m["notice"], NARRATOR_VOICE, interrupt=False)


def main():
    DATA.mkdir(exist_ok=True)
    logging.basicConfig(filename=DATA / "log.txt", level=logging.WARNING, format="%(asctime)s %(message)s")
    win.sharp_pixels()
    root = tk.Tk()
    game = int(sys.argv[sys.argv.index("--with-game") + 1]) if "--with-game" in sys.argv[:-1] else None
    App(root, game)
    root.mainloop()


if __name__ == "__main__":
    main()
