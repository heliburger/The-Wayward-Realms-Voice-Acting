import time

from wayward.moods import mood_of

WANT = {
    "weep": ["My son is gone. I waited all night, and he never came home.", "They took my daughter. I've hardly slept.",
             "My poor old father died in the winter.", "We buried our little girl last week.", "My husband is missing.",
             "My brother went up the hill. He never came back."],
    "sad": ["We lost the farm this winter. I don't know how we will feed the children.", "I miss him every day."],
    "angry": ["Careful, I woke in a foul temper.", "I lent him my boat, and I'm still angry.", "Get out of my house!"],
    "excited": ["You found her! I can hardly believe it! Oh, thank you, thank you!", "I am glad of heart this morning."],
    "afraid": ["Please, don't hurt me.", "I'm afraid of what comes out of the caves at night."],
    "plain": ["The bridge is open again. You can reach the mill before dark.", "My son is gone to market. He will be back by noon.",
              "My wife has gone off to the harbour.", "The old king died a hundred years ago.", "My brother keeps the inn.",
              "The swallows come in spring, and by winter they're gone.", "You killed Harl? Be careful.",
              "People say old Harl is dead.", "My son is not dead. Do not say such things."],
}


def test_words():
    wrong = [(m, t, mood_of(t)) for m, lines in WANT.items() for t in lines if mood_of(t) != m]
    assert not wrong


def test_game_feelings():
    hello = "Good morning. What can I get you?"
    assert mood_of(hello, "Angry", "30") == "angry" and mood_of(hello, "Angry", "5") == "plain"
    assert mood_of(hello, "Trusting", "40") == "plain" and mood_of(hello, "Low", "20") == "sad"
    assert mood_of(hello, mourning=True) == "sad"                     # quiet, but not weeping over the bread
    took = "Since they took Osric, nothing feels right."
    assert mood_of(took, "Low", "20", "ResidentTaken") == "weep" == mood_of(took, mourning=True)
    assert mood_of("You found my son! He is alive!", "Low", "30", "ResidentTaken") == "excited"
    assert mood_of(hello, "Angry", "odd") == "plain"


def test_acting_falls_back(tmp_path):
    """The acting voice is used when ready, the light one when it fails or isn't there."""
    import numpy as np
    from wayward.speech import Synth
    tone = (.3 * np.sin(np.arange(24000) / 20)).astype(np.float32)

    class A:
        def sounds(self, *a): return None
        ready, said, fixed = True, [], 0

        def has(self, race, sex): return race != "Fey"
        def effect(self, race, sex, actor=0): return "Cambion" if race == "Cambion" else None
        def revive(self): A.fixed += 1

        def make(self, text, race, sex, mood, actor=0):
            self.said.append((race, sex, mood))
            if text == "bad":
                raise ValueError
            return tone, 24000

    class Light:
        def make(self, text, voices, speed): return np.tile(tone, 2), 24000
    s = Synth.__new__(Synth); s.actors, s.main = A(), Light()
    v = {"voices": ["M1", "M2"], "pitch": 1, "pace": 1, "race": "Ork", "sex": "Male", "tempo": .8}
    slow, sr = s.make("Hello.", v, 1.0, "angry")
    assert s.actors.said == [("Ork", "Male", "angry")] and 1.1 < len(slow) / sr < 1.35
    assert abs(len(s.make("Hello.", {**v, "tempo": 1.25}, 1.0)[0]) / sr - .8) < .1
    assert len(s.make("bad", v)[0]) > 24000
    time.sleep(.05); assert A.fixed == 1
    n = len(s.actors.said); s.make("Hello.", {**v, "race": "Goblin"}); assert len(s.actors.said) == n + 1
    assert not s.acts({**v, "race": "Fey"}) and s.acts(v)                 # a race that isn't ready stays light
    a, b = (s.make("Hello.", {**v, "race": r})[0] for r in ("Cambion", "Goblin"))
    assert len(a) > 9000 and np.abs(a[:9000] - b[:9000]).max() > .02      # only the Cambion gets the second voice
    del s.actors.said[3:]
    v.pop("sex"); s.make("Hello.", v); assert len(s.actors.said) == 3       # the narrator stays light


def test_more_words():
    for line, want in {
        "My friend, the bridge is gone.": "plain", "The old road is gone, my friend.": "plain",
        "My son, he died last night.": "weep", "My daughter! They took her in the night!": "weep",
        "My grandfather built this inn. He died forty years ago.": "sad", "My mother died when I was a child.": "sad",
        "You killed my brother!": "angry", "You murdered our father. I will never forgive you.": "angry",
        "My wife hasn't come home.": "weep", "Have you seen my boy? He vanished three days ago.": "weep",
        "My friend was killed by wolves.": "weep",
        "My cousin is taken with the barmaid.": "plain", "My husband has gone fishing.": "plain",
        "You found my daughter! Thank you!": "excited", "My sister died, and you did nothing!": "weep",
    }.items():
        assert mood_of(line) == want, (line, mood_of(line))


def test_a_take_that_sounds_like_someone_else_is_made_again(tmp_path):
    import numpy as np
    from wayward.acting import Actors, RATE, pitch_of
    voice = lambda hz: (sum(np.sin(2 * np.pi * hz * k * np.arange(RATE * 2) / RATE) / k for k in range(1, 9)) * 8000).astype("<i2")
    assert abs(pitch_of(voice(103) / 32768, RATE) - 103) < 3 and abs(pitch_of(voice(338) / 32768, RATE) - 338) < 9
    a = Actors.__new__(Actors)
    a.cast = {"people": {"human-man": {"words": "A man.", "plain": "human-man", "pitch": 103}}, "moods": {}}
    def server(*takes):
        takes = [voice(t).tobytes() if t else b"\0\0" * 9 for t in takes]
        a._post = lambda path, body, wait: takes[body["seed"] - 5]
    make = lambda: pitch_of(a.make("Hello there, friend.", "Human", "Male", "excited")[0], RATE)
    server(150, 1, 1); assert abs(make() - 150) < 4
    server(338, 180, 1); assert abs(make() - 180) < 4
    server(340, 0, 280); assert abs(make() - 280) < 8


def test_two_voices_are_shared_and_remembered(tmp_path):
    import json
    from wayward.acting import Actors, how_many
    from wayward.casting import NpcStore
    f = tmp_path / "n.json"; (tmp_path / "voices").mkdir(); cast = tmp_path / "voices" / "cast.json"
    def actors(*names):
        cast.write_text(json.dumps({"people": {k: {} for k in names}}))
        a = Actors(tmp_path); a.ready = True
        return a, NpcStore(f, how_many(tmp_path))
    sound = lambda a, n: a.who(n["race"], n["sex"], n["part"])
    a, s = actors("human-man", "fey-man", "fey-man-2")
    old = [s.meet(f"H{i}", i, "Human", "Male") for i in range(5)]
    fey = [s.meet(f"F{i}", i, "Fey", "Male") for i in range(6)]
    assert {sound(a, n) for _, n in old} == {"human-man"}
    assert [sound(a, n) for _, n in fey] == ["fey-man", "fey-man-2"] * 3
    d = json.loads(f.read_text())
    for i, (k, _) in enumerate(old): d["npcs"][k].pop("part"); d["npcs"][k]["actor"] = i     # the version before this one
    f.write_text(json.dumps(d))
    a, s = actors("human-man", "human-man-2", "fey-man", "fey-man-2")          # a second human man arrives
    assert {sound(a, s.npcs[k]) for k, _ in old} == {"human-man"}              # nobody already met changes
    new = [s.meet(f"N{i}", i, "Human", "Male")[1] for i in range(4)]
    assert [sound(a, n) for n in new] == ["human-man-2", "human-man"] * 2      # new people take turns
    again = NpcStore(f, how_many(tmp_path)); assert again.npcs == s.npcs
    assert sound(a, again.change(old[0][0], another=True)) == "human-man-2"
    assert sound(a, again.change(old[0][0], another=True)) == "human-man"
    assert not a.has("Elf", "Male")
    assert NpcStore(f).meet("Z", 9, "Elf", "Male")[1]["part"] == 0             # no acting voices at all


def test_a_mans_line_becomes_a_womans():
    import numpy as np
    from wayward.acting import pitch_of
    from wayward.womanize import womanize
    sr = 24000; t = np.arange(sr * 2) / sr
    man = (sum(np.sin(2 * np.pi * 100 * k * t) / k for k in range(1, 12)) * .2).astype(np.float32)
    her = womanize(man, sr)
    assert len(her) == len(man) and abs(pitch_of(her, sr) - 170) < 8 and np.abs(her).max() < 1.5


def test_small_sounds_go_before_the_words(tmp_path):
    import wave
    import numpy as np
    from wayward.between import Between
    for i in range(1, 8):
        with wave.open(str(tmp_path / f"{i}.wav"), "wb") as w:
            w.setparams((1, 2, 24000, 0, "NONE", ""))
            w.writeframes(np.full(4800, 1000, "<i2").tobytes())
    b, words = Between(tmp_path, seed=3), np.full(24000, .1, np.float32)
    ork = {"grunt": {"clips": ["1.wav", "2.wav", "3.wav"], "per_line": .29, "skip": ["weep"]},
           "inhale": {"clips": ["4.wav", "5.wav", "6.wav", "7.wav"], "per_line": .57}}
    kinds, picked = [], []
    real = b._clip
    def spy(who, kind, names, sr):
        x = real(who, kind, names, sr); kinds.append(kind); picked.append((kind, b.last[who, kind])); return x
    b._clip = spy
    for _ in range(3000):
        x = b.add(words, 24000, "Sit.", "Ork", ork)
        assert np.array_equal(x[-24000:], words) and np.abs(x[:-24000]).max(initial=0) < .06        # the words stay whole
    assert abs(kinds.count("grunt") / 3000 - .29) < .03 and abs(kinds.count("inhale") / 3000 - .57) < .04
    for k in ork:
        names = [n for kind, n in picked if kind == k]
        assert all(a != c for a, c in zip(names, names[1:]))
    kinds.clear()
    for _ in range(200):
        b.add(words, 24000, "Sit.", "Ork", ork, "weep")
    assert set(kinds) == {"inhale"}
    from wayward.between import pauses
    two = np.concatenate([words, np.zeros(6000, np.float32), words, np.zeros(1800, np.float32), words])
    assert pauses(two, 24000, "Sit by the fire. Eat with us, brother.") == [24000 + 6000 - 720]      # not the comma
    x = b.add(two, 24000, "Sit by the fire. Eat with us, brother.", "Ork", {"inhale": {**ork["inhale"], "per_line": 9}})
    assert np.sum(x == words[0]) == 72000 and len(x) > len(two) + 9000                 # one before each sentence
    assert len(b.add(words, 24000, "Sit.", "x", {"grunt": {"clips": ["missing.wav"], "per_line": 2}})) == 24000


def test_gossip_is_not_the_speakers_own_mood():
    for line in ("I've heard the bad blood Mara bears Edric.", "Ive heard the bad blood mara vane bears edric vale",
                 "They say Harl is furious with the crown.", "Word is that Harl hates him. He will never forgive the raid.".split(". ")[0] + ".",
                 "It's the bad blood Mara bears Edric. Will you help me?", "Folk say the weaver is heartbroken.",
                 "Have you heard of the feud Harl has sworn against Edric?", "I hear the captain is terrified of the caves.",
                 "They say there's good news from the north.", "I'd thank you for any help."):
        assert mood_of(line) == "plain", (line, mood_of(line))
        assert mood_of(line, "Angry", "30") == "angry" and mood_of(line, mourning=True) == "sad"       # their own feeling counts
    for line, want in {"They say my son is dead.": "weep", "I've heard my brother was killed in the raid.": "weep",
                       "Word came that our daughter is missing.": "weep", "I've heard what you did, and I'm furious.": "angry",
                       "I've heard enough! Get out!": "angry", "I heard you killed my father!": "angry",
                       "There's bad blood between us.": "angry", "Did you hear? You found my daughter! Thank you!": "excited",
                       "They say the raiders are near. I'm afraid.": "afraid", "Please, help me!": "afraid"}.items():
        assert mood_of(line) == want, (line, mood_of(line))


def test_reset_gives_everyone_a_fresh_voice(tmp_path):
    import json
    from wayward.casting import NpcStore
    f = tmp_path / "npc_voices.json"
    two = lambda race, sex: 2 if race == "Human" else 1
    s = NpcStore(f)                                               # met when there was one voice each
    for i in range(20):
        s.meet(f"H{i}", i, "Human", "Male")
    k, _ = s.meet("Pib", 50, "Human", "Male"); s.change(k, "Goblin", "Female")
    s = NpcStore(f, two); old = json.loads(f.read_text())
    copy = s.reset(); new = json.loads(f.read_text())
    assert json.loads(copy.read_text()) == old and NpcStore(f, two).npcs == s.npcs == new["npcs"]
    assert sorted(n["part"] for n in new["npcs"].values() if n["race"] == "Human") == [0] * 10 + [1] * 10
    assert all(new["npcs"][k][w] == old["npcs"][k][w] for k in old["npcs"] for w in ("name", "race", "sex", "sure", "age"))
    assert new["npcs"][k]["race"] == "Goblin" and new["npcs"][k]["part"] == 0
