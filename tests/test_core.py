import time
import numpy as np
from wayward.casting import *
from wayward.speech import sentences, tidy, Speaker


def test_guesses():
    for n, want in {"Queen Bhectra": ("Ork", "Female"), "Prince Wotyr": ("Elf", "Male"), "Goblin Merchant": ("Goblin", None),
                    "Lady Margaret": ("Human", "Female"), "Thomas": ("Human", "Male"), "Snizzik": ("Goblin", None),
                    "Urgak": ("Ork", "Male"), "Martin": ("Human", "Male"), "Catherine": ("Human", "Female"),
                    "Robert the Smith": ("Human", "Male"), "Coinnach Wræcca": ("Ork", "Male")}.items():
        r, s, _ = guess(n)
        assert r == want[0] and want[1] in (None, s), (n, r, s)
    assert guess("Tobb", "I am an ogre, friend.")[0] == "Ogre"


def test_saved_voice(tmp_path):
    p = tmp_path / "n.json"
    k, a = NpcStore(p).meet("Elise", "7", "Human", "Female", "Young")
    assert NpcStore(p).meet("Elise", "7", "Human", "Female", "Elderly")[1]["voice"] == a["voice"]
    assert NpcStore(p).meet("Elise", "8", "Human", "Female", "Young")[1]["voice"] != a["voice"]
    s = NpcStore(p); c = s.change(k, another=True); d = s.change(k, another=True)
    assert a["voice"] != c["voice"] != d["voice"]
    assert NpcStore(p).meet("Elise", "7", "Human", "Female")[1]["voice"] == d["voice"]
    p.write_text("{broken")
    assert NpcStore(p).meet("Elise", "7", "Human", "Female")[1]["voice"] == c["voice"]


def test_guess_gives_way_to_facts(tmp_path):
    s = NpcStore(tmp_path / "n.json")
    s.meet("Thomas", "1")
    assert s.meet("Thomas", "1", "Ogre", "Male")[1]["race"] == "Ogre"


def test_every_race_sex_age_has_a_voice():
    for r in RACES:
        for s in SEXES:
            for a in AGES:
                for t in range(20):
                    first, second = cast_voice("x", r, s, t, a)["voices"]
                    assert first != second and ("_" in first) == ("_" in second)
                    assert all((v[1] if "_" in v else v[0]).lower() == ("m" if s == "Male" else "f")
                               for v in (first, second))


def test_text():
    assert tidy("I\u2019m <b>sure</b>\u2014go on.") == "I'm sure, go on."
    assert sentences("Hi there. Who goes? " + "word " * 90)[0] == "Hi there. Who goes?"
    assert sentences("") == []


def test_speaker_order_and_stop():
    class S:
        def stream(self, t, v, r, mood="plain"): yield np.zeros(10, np.float32), 24000
    out = []
    sp = Speaker(S(), play=lambda turn, a, sr: (out.append(turn) if len(a) == 10 else None, time.sleep(.05)))
    sp.say(" ".join(f"This is a much longer sentence, and it is number {i}." for i in range(6)), {}); time.sleep(.08); sp.say("New.", {}); time.sleep(.4)
    assert out[-1] == 2 and out.count(2) == 1 and out.count(1) < 4


def test_old_voices_change_once(tmp_path):
    import json
    p = tmp_path / "n.json"
    k, n = NpcStore(p).meet("Graedig", "3", "Ork", "Male", "Young")
    d = json.loads(p.read_text()); d["npcs"][k]["voice"] = {"voices": ["am_onyx", "am_adam"], "mix": .7, "pitch": .84, "pace": 1, "race": "Ork"}
    p.write_text(json.dumps(d))
    assert NpcStore(p).npcs[k]["voice"] == n["voice"] == NpcStore(p).npcs[k]["voice"]
    assert (tmp_path / "npc_voices_first_version.json").exists()


def test_numbers_and_odd_letters():
    assert tidy("1,250 gold, 340 men, 12 cows, the year 1482, the 103rd") == \
        "one thousand two hundred and fifty gold, three hundred and forty men, 12 cows, the year 1482, the 103rd"
    assert tidy("\u00c6thelred \U0001f600 @ home") == "Aethelred at home"
    assert "".join(sentences("word " * 100)).count("word") == 100


def test_scottish_sounds(monkeypatch):
    from wayward import scots
    assert scots.STRENGTH == 2  # medium
    monkeypatch.setattr(scots, "STRENGTH", 1)
    plain = scots.sounds("Don't bring your king.", lambda w: f"<{w}>")
    assert plain == "<Don't> <bring> <your> <king>."
    monkeypatch.setattr(scots, "STRENGTH", 3)
    s = scots.sounds("Don't bring your king, we're talking about nothing now.", lambda w: f"<{w}>")
    assert s == "dˈɪne <bring> jɛr <king>, <we're> <talkin> <aboot> <nothing> nˈuː."


def test_new_race_voices_reach_saved_people(tmp_path):
    import json
    from wayward.casting import NpcStore, PROFILES
    f = tmp_path / "npc.json"
    who = lambda race, voices: {"name": "A", "race": race, "sex": "Female", "age": None, "sure": True, "take": 0,
                                "voice": {"voices": voices, "pitch": 1.15, "pace": 0.95, "race": race}}
    f.write_text(json.dumps({"npcs": {"fey": who("Fey", ["F4", "F2"]), "human": who("Human", ["F4", "F2"])}}))
    s = NpcStore(f)
    assert set(s.npcs["fey"]["voice"]["voices"]) <= set(PROFILES["Fey"]["Female"])
    assert s.npcs["human"]["voice"]["pitch"] == 1.15
    assert NpcStore(f).npcs == s.npcs


def test_everyone_has_their_own_speed(tmp_path):
    import json, statistics
    f = tmp_path / "n.json"
    s = NpcStore(f)
    people = [s.meet(f"P{i}", i, "Human", "Male") for i in range(30)]
    speeds = [n["voice"]["tempo"] for _, n in people]
    assert abs(statistics.median(speeds) - 1) < .02 and min(speeds) >= .88 and max(speeds) <= 1.12
    assert len(set(speeds)) == 30
    key = people[3][0]
    assert s.change(key, another=True)["voice"]["tempo"] == speeds[3]
    assert NpcStore(f).npcs == s.npcs
    for n in s.npcs.values():  # saved before speeds existed
        del n["voice"]["tempo"]
        n["voice"]["pace"] = 1.0
    s.save()
    again = NpcStore(f).npcs
    assert [n["voice"]["tempo"] for n in again.values()] == speeds
    assert all(n["voice"]["pace"] < .9 for n in again.values())


def test_closes_with_the_game_only():
    from wayward import win
    def closed(states, **k):
        left, done = list(states), []
        win.when_game_closes(lambda: done.append(len(left)), running=lambda: left.pop(0) if len(left) > 1 else left[0], wait=.002, **k)
        time.sleep(.15)
        return bool(done)
    assert not closed([False] * 5)                                  # opened first, the game not started yet
    assert closed([False, False, True, True, False, False])         # opened by hand, before the game
    assert closed([True, False, False])                             # restarted while the game runs
    assert not closed([True, False, True, True])                    # one missed look is not the end
    assert not closed([True, None, None, None])                     # Windows won't say
    assert closed([False, False], opened_by_game=True)              # the game crashed at once
