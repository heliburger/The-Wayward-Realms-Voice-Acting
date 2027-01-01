"""Works out who is talking and remembers which voice they were given."""
import hashlib
import json
import os
import random
import re
import threading
import time
import unicodedata
from pathlib import Path

RACES = ["Human", "Elf", "Dwarf", "Ork", "Ogre", "Goblin", "Cambion", "Fey"]
SEXES = ["Male", "Female"]
NARRATOR = "Narrator"

# Base voices: F1-F5 are women, M1-M5 are men. Each person is a mix of two of them.
# "pitch" is a range (1 = normal, lower = deeper). "pace" is how fast they talk.
PROFILES = {
    "Human": {"Male": ["M1", "M2", "M3", "M4", "M5"], "Female": ["F1", "F2", "F3", "F4", "F5"],
              "pitch": {"Male": (0.92, 1.08), "Female": (0.94, 1.10)}, "pace": 0.84,
              "quick": {"M3": 1.12, "F4": 1.12}},  # these two talk faster than the rest
    # High elves: calm, noble and British, so they use the other voice program.
    # The first voice always leads the mix.
    "Elf": {"Male": ["bm_george", "bm_daniel", "bm_fable"], "Female": ["bf_emma", "bf_alice", "bf_lily"],
            "pitch": {"Male": (0.95, 0.99), "Female": (0.95, 0.99)}, "pace": 0.90, "lead": True},
    # Dwarfs have a thick Scottish accent, which only the other voice program can do.
    "Dwarf": {"Male": ["bm_lewis", "am_fenrir", "am_santa"], "Female": ["af_kore", "af_nova", "af_bella"],
              "pitch": {"Male": (0.86, 0.91), "Female": (0.90, 0.95)}, "pace": 0.92},
    "Ork": {"Male": ["M2", "M5"], "Female": ["F5", "F2", "F3"],
            "pitch": {"Male": (0.85, 0.90), "Female": (0.88, 0.93)}, "pace": 1.03},
    "Ogre": {"Male": ["M5", "M4", "M3"], "Female": ["F5", "F1", "F4"],
             "pitch": {"Male": (0.68, 0.73), "Female": (0.78, 0.83)}, "pace": 0.92},
    "Goblin": {"Male": ["M1", "M4", "M2"], "Female": ["F2", "F4", "F1"],
               "pitch": {"Male": (1.24, 1.32), "Female": (1.24, 1.34)}, "pace": 1.08},
    "Cambion": {"Male": ["M3", "M4", "M5"], "Female": ["F1", "F4", "F2"],
                "pitch": {"Male": (0.86, 0.91), "Female": (0.88, 0.93)}, "pace": 0.96},
    # Fey: dark and smoky, like the dark elves of other games.
    "Fey": {"Male": ["bm_lewis", "bm_daniel"], "Female": ["bf_isabella", "bf_emma"],
            "pitch": {"Male": (0.94, 0.98), "Female": (0.83, 0.87)}, "pace": 0.95, "lead": True},
}
# These pairs come out flat, so they are not mixed unless there is nothing else.
FLAT = ({"F1", "F4"}, {"F1", "F5"}, {"F4", "F5"})
NARRATOR_VOICE = {"voices": ["M3", "M1"], "pitch": 1.0, "pace": 1.0}

# Characters named in the game's published lore.
KNOWN = {
    "bhectra": ("Ork", "Female"), "coinnach": ("Ork", "Male"), "nikti": ("Ork", "Female"),
    "sarkanya": ("Ork", "Female"), "wotyr": ("Elf", "Male"), "davros": ("Elf", "Male"),
    "basilius": ("Elf", "Male"), "culex": ("Elf", "Male"), "lugh": ("Fey", "Male"),
    "nia": ("Fey", "Female"), "maeb": ("Fey", "Female"), "isaac": ("Cambion", "Male"),
    "goodfellow": ("Cambion", "Male"), "elise": ("Human", "Female"), "berenise": ("Human", "Female"),
    "alexandro": ("Human", "Male"), "gohrda": ("Ogre", None),
}
RACE_WORDS = {
    "human": "Human", "elf": "Elf", "elven": "Elf", "elvish": "Elf", "dwarf": "Dwarf",
    "dwarven": "Dwarf", "dwarvish": "Dwarf", "ork": "Ork", "orc": "Ork", "orkish": "Ork",
    "orcish": "Ork", "ogre": "Ogre", "ogress": "Ogre", "goblin": "Goblin", "cambion": "Cambion",
    "fey": "Fey", "fae": "Fey",
}
# Clan and house names that give the race away.
CLANS = {"anguz": "Ork", "wraecca": "Ork", "deoful": "Ork", "graedig": "Ork", "beorgan": "Ork",
         "phaethon": "Elf"}
FEMALE_WORDS = set("""lady queen princess madam madame mistress miss mrs dame duchess countess baroness
empress sister mother priestess abbess witch sorceress enchantress huntress seamstress waitress barmaid
maid woman girl wife widow daughter aunt grandmother matron goodwife ogress heroine hostess nun
abbess matriarch""".split())
MALE_WORDS = set("""lord king prince sir mister mr duke count baron emperor brother father priest abbot
monk wizard man boy husband widower son uncle grandfather goodman friar squire patriarch""".split())

# Sound patterns, only a hint. Two points are needed to beat "Human".
RACE_SOUNDS = [
    ("Ork", 2, r"^(gr[aou]|gh|bh|ur[gz]|az[go]|mog|sn?ag|dr[ou]g|kr[aou]|thr?[ao]k|uz)|(uz|ug|ak|rg|zg|okh?|urk|ash|nak|gash)$"),
    ("Ogre", 2, r"^(goh|boh|ohg|mo[ou]h|dum|bru[mn]|hru|um[bg]|gro[om])|(ohr?da|umb|oom|ogg|mog|unk|dum)$"),
    ("Dwarf", 2, r"^(thor|dur|bal[id]|bro[kn]|gim|thra|dwal|bof|nor[iv]|hjal|sig|ulf|tor[bg])|(grim|dur|rik|rin|din|gar|var|mir|dottir|sson|nir|li[nf])$"),
    ("Elf", 2, r"^(ae[lr]|el[aeo]|fae|cae|syl|ith|lae|thal|phae|ili|gal[ae])|(iel|yr|ion|ias|ius|oril|wyn|wen|ael|ros|thas|eth|riel|anor)$"),
    ("Goblin", 2, r"^(sni|skr|ni[xkg]|zi[pgk]|gri[zx]|spri|tik|squi|kri[zk]|piz|fiz|bli[xzk])|(izz?|ixx?|zzo|ick|zle|ikk?|nik|zzik|gle|bit|kin)$"),
    ("Cambion", 2, r"^(zar|mal[aeip]|bael|az[ae]z|lil[iu]|mor[dt]|ash[mt]|xa|damo)|(oth|eus|azar|ael?zar|moth|phis|xis|xas)$"),
    ("Fey", 2, r"^(oona|aoi|nia[mv]|sio|ois|fin[nv]|tita|ober|puck|bri[dg]|mae|aisl)|(mh|dh|bhe|aoise|ainn|ann[oa]n)$"),
]
FEMALE_END = re.compile(r"(a|ia|ie|elle|ette|ine|wyn|wen|iel|dottir|ess|lyn|eth|ith|ice|ise|ora|ey)$")
MALE_END = re.compile(r"(us|os|or|ar|ric|ik|ald|ard|ulf|grim|on|yr|ug|uz|ak|sson|o|im|rok|mir)$")

_gender = None


def fold(s):
    s = s.replace("æ", "ae").replace("Æ", "Ae").replace("ø", "o").replace("ß", "ss")
    s = unicodedata.normalize("NFKD", s)
    return "".join(c for c in s if not unicodedata.combining(c)).lower()


def name_key(name):
    """Key that stays the same when the screen reader mixes up look-alike letters."""
    k = re.sub(r"[^a-z0-9|!]", "", fold(name))
    for a, b in (("vv", "w"), ("rn", "m"), ("|", "i"), ("!", "i"), ("1", "i"), ("l", "i"), ("0", "o")):
        k = k.replace(a, b)
    return k


def guess_sex(words):
    for w in words:
        if w in FEMALE_WORDS:
            return "Female", True
        if w in MALE_WORDS:
            return "Male", True
    global _gender
    if _gender is None:
        import gender_guesser.detector as gd
        _gender = gd.Detector(case_sensitive=False)
    for w in words:
        if w in RACE_WORDS or w in ("the", "of"):
            continue
        g = _gender.get_gender(w)
        if g in ("male", "mostly_male"):
            return "Male", g == "male"
        if g in ("female", "mostly_female"):
            return "Female", g == "female"
    for w in words:
        if w in RACE_WORDS or w in ("the", "of"):
            continue
        if FEMALE_END.search(w):
            return "Female", False
        if MALE_END.search(w):
            return "Male", False
    h = hashlib.sha256(" ".join(words).encode()).digest()[0]
    return SEXES[h % 2], False


def guess(name, speech=""):
    """Returns race, sex, and whether we are sure about both."""
    words = re.findall(r"[a-z]+", fold(name))
    race = sex = None
    race_sure = sex_sure = False
    for w in words:
        if w in RACE_WORDS:
            race, race_sure = RACE_WORDS[w], True
        elif w in KNOWN and not race_sure:
            race, race_sure = KNOWN[w][0], True
            if KNOWN[w][1]:
                sex, sex_sure = KNOWN[w][1], True
        elif w in CLANS and not race_sure:
            race, race_sure = CLANS[w], True
    if not race_sure:
        m = re.search(r"\b(?:i am|i'm|as|we are|we're) (?:an? |the )?(human|elf|dwarf|ork|orc|ogre|goblin|cambion|fey)s?\b",
                      fold(speech).replace("’", "'"))
        if m:
            race, race_sure = RACE_WORDS[m.group(1)], True
    if sex is None:
        sex, sex_sure = guess_sex(words)
    if race is None:
        scores = {}
        skip = FEMALE_WORDS | MALE_WORDS | {"the", "of"}
        for w in (w for w in words if w not in skip and len(w) > 2):
            ordinary = _gender and _gender.get_gender(w) in ("male", "female", "andy", "mostly_male", "mostly_female")
            for r, pts, pat in RACE_SOUNDS:
                hits = len(re.findall(pat, w))
                # An everyday human first name needs stronger evidence.
                scores[r] = scores.get(r, 0) + hits * (pts - (1 if ordinary else 0))
        best = max(scores, key=scores.get) if scores else None
        race = best if best and scores[best] >= 2 else "Human"
    return race, sex, race_sure and sex_sure


AGES = {"Child": (1.16, 1.0), "Young": (1.02, 1.0), "MiddleAge": (1.0, 1.0), "Elderly": (1.0, 1.0)}


def pace_of(race, voices, age=None):
    p = PROFILES[race]
    return round(p["pace"] * AGES.get(age, (1.0, 1.0))[1] / p.get("quick", {}).get(voices[0], 1.0), 3)


def tempo_of(count):
    """How fast this person talks next to the slider: 0.88 to 1.12, spread evenly so the middle is always 1."""
    return round(0.88 + 0.24 * ((0.5 + count * 0.6180339887) % 1), 3)


def cast_voice(key, race, sex, take=0, age=None):
    """Same inputs always give the same voice; 'take' moves on to another one."""
    p = PROFILES[race]
    rng = random.Random(f"{key}|{race}|{sex}|{take}")
    higher = AGES.get(age, (1.0, 1.0))[0]
    pool = p[sex]
    first = pool[0] if p.get("lead") else rng.choice(pool)
    rest = [v for v in pool if v != first]
    second = rng.choice([v for v in rest if {first, v} not in FLAT] or rest)
    return {"voices": [first, second], "pitch": round(rng.uniform(*p["pitch"][sex]) * higher, 3), "pace": pace_of(race, [first], age), "race": race}


class NpcStore:
    """The saved cast list. One JSON file, with a backup of the last good copy."""

    def __init__(self, path, how_many=lambda race, sex: 1):
        self.how_many = how_many        # acting voices for a race and sex
        self.path = Path(path)
        self.backup = self.path.with_suffix(".bak")
        self.lock = threading.RLock()
        self.npcs = {}
        for p in (self.path, self.backup):
            try:
                self.npcs = json.loads(p.read_text("utf-8"))["npcs"]
                break
            except FileNotFoundError:
                continue
            except (ValueError, KeyError, TypeError, OSError):
                try:
                    os.replace(p, p.with_suffix(p.suffix + ".damaged"))
                except OSError:
                    pass

        old = [k for k, n in self.npcs.items() if "mix" in n["voice"]]
        if old:  # saved with the first voice program: give a new voice once
            self.path.with_name("npc_voices_first_version.json").write_text(
                json.dumps({"npcs": self.npcs}, indent=1, ensure_ascii=False), "utf-8")
        # When a race is given new voices or a new pace, its people move to them once.
        changed = False
        for i, (k, n) in enumerate(self.npcs.items()):
            v = n["voice"]
            if "mix" in v or not set(v["voices"]) <= set(PROFILES[n["race"]][n["sex"]]):
                v = cast_voice(k, n["race"], n["sex"], n["take"], n.get("age"))
            v = {**v, "pace": pace_of(n["race"], v["voices"], n.get("age")),
                 "tempo": n["voice"].get("tempo") or tempo_of(i)}
            if v != n["voice"]:
                n["voice"], changed = v, True
        for n in self.npcs.values():
            if "part" not in n:       # met when there was one acting voice: they keep that one
                n.pop("actor", None)
                n["part"], changed = 0, True
        if changed:
            self.save()

    def next_part(self, race, sex):
        """New people take turns with the acting voices their race has. Nobody's voice changes later."""
        last = [n["part"] for n in self.npcs.values() if (n["race"], n["sex"]) == (race, sex)]
        return (last[-1] + 1) % max(1, self.how_many(race, sex)) if last else 0

    def save(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps({"npcs": self.npcs}, indent=1, ensure_ascii=False), "utf-8")
        if self.path.exists():
            os.replace(self.path, self.backup)
        os.replace(tmp, self.path)

    @staticmethod
    def key(name, npc_id=None):
        """Two people can share a name, so the game's own number for them is used too."""
        return name_key(name) + (f"#{npc_id}" if npc_id is not None else "")

    def meet(self, name, npc_id=None, race=None, sex=None, age=None, speech=""):
        """Finds this person, or gives them a voice and saves it. Returns (key, person)."""
        key = self.key(name, npc_id)
        told = race in RACES and sex in SEXES
        with self.lock:
            n = self.npcs.get(key)
            if n is None or (told and not n["sure"]):
                sure = told
                if not told:
                    r, s, sure = guess(name, speech)
                    race, sex = race if race in RACES else r, sex if sex in SEXES else s
                part = n["part"] if n and (n["race"], n["sex"]) == (race, sex) else self.next_part(race, sex)
                tempo = n["voice"]["tempo"] if n else tempo_of(len(self.npcs))
                n = self.npcs[key] = {"name": name, "race": race, "sex": sex, "age": age, "sure": sure,
                                      "take": 0, "part": part, "voice": {**cast_voice(key, race, sex, 0, age), "tempo": tempo}}
                self.save()
            return key, dict(n)

    def change(self, key, race=None, sex=None, another=False):
        with self.lock:
            n = self.npcs[key]
            new = (race or n["race"], sex or n["sex"]) != (n["race"], n["sex"])
            part = self.next_part(race or n["race"], sex or n["sex"]) if new else n["part"] + bool(another)
            n["part"] = part % max(1, self.how_many(race or n["race"], sex or n["sex"]))
            n["race"], n["sex"], n["sure"] = race or n["race"], sex or n["sex"], True
            n["take"] = n["take"] + 1 if another else 0
            n["voice"] = {**cast_voice(key, n["race"], n["sex"], n["take"], n.get("age")), "tempo": n["voice"]["tempo"]}
            self.save()
            return dict(n)

    def reset(self):
        """Everyone gets a fresh voice for their race and sex. Names, races and sexes stay. Returns the copy made first."""
        with self.lock:
            copy = self.path.with_name(f"npc_voices before reset {time.strftime('%Y-%m-%d %H.%M.%S')}.json")
            copy.write_text(json.dumps({"npcs": self.npcs}, indent=1, ensure_ascii=False), "utf-8")
            new, turn = json.loads(json.dumps(self.npcs)), {}
            order = list(new)
            random.shuffle(order)           # who gets which of a race's voices is up to chance, shared out evenly
            for i, k in enumerate(order):
                n = new[k]
                me = n["race"], n["sex"]
                turn[me] = turn.get(me, random.randrange(2)) + 1
                n["part"] = turn[me] % max(1, self.how_many(*me))
                n["take"] += 1
                n["voice"] = {**cast_voice(k, *me, n["take"], n.get("age")), "tempo": tempo_of(i)}
            self.npcs = new
            self.save()
            return copy

    def people(self):
        """[(key, label)] in name order. People who share a name are told apart."""
        with self.lock:
            return sorted(((k, f"{n['name']}  ({n['race']})") for k, n in self.npcs.items()),
                          key=lambda i: i[1].lower())
