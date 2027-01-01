"""Turns plain English into the sounds of a thick Scottish accent."""
import re

import numpy as np

WORDS = {"you": "ye", "your": "yer", "yours": "yers", "you're": "yer", "my": "ma", "myself": "masel", "to": "tae", "do": "dae",
         "of": "o", "and": "an", "down": "doon", "town": "toon", "out": "oot", "about": "aboot", "without": "withoot",
         "house": "hoose", "houses": "hooses", "now": "noo", "how": "hoo", "our": "oor", "around": "aroon",
         "round": "roon", "ground": "groond", "found": "foond", "mouth": "mooth", "south": "sooth", "cow": "coo", "old": "auld",
         "cold": "cauld", "told": "telt", "over": "ower", "from": "fae", "with": "wi", "good": "guid", "more": "mair",
         "home": "hame", "stone": "stane", "none": "nane", "don't": "dinnae", "can't": "cannae", "cannot": "cannae",
         "won't": "willnae", "didn't": "didnae", "doesn't": "doesnae", "isn't": "isnae", "wasn't": "wasnae",
         "wouldn't": "wouldnae", "couldn't": "couldnae", "shouldn't": "shouldnae", "haven't": "havenae",
         "hasn't": "hasnae", "aren't": "arenae", "yes": "aye", "head": "heid", "dead": "deid", "night": "nicht",
         "right": "richt", "light": "licht", "fight": "fecht", "daughter": "dochter"}
# How strong the accent is: 1 keeps every word as written, 2 adds a few easy Scottish words, 3 is thick.
STRENGTH = 2
EASY = {"you", "your", "you're", "my", "don't", "can't", "didn't", "yes"}
ROLL = {1: .55, 2: .7, 3: .85}
# Words the sound maker would otherwise say wrongly.
SOUNDS = {"ye": "jˈiː", "yer": "jɛr", "yers": "jˈɛrz", "ma": "mɑ", "masel": "mɑsˈɛl", "tae": "te", "dae": "dˈeː", "o": "ə", "an": "ən",
          "noo": "nˈuː", "hoo": "hˈuː", "oor": "ˈuːr", "coo": "kˈuː", "auld": "ˈɔːld", "cauld": "kˈɔːld", "ower": "ˈʌur",
          "fae": "fe", "wi": "wɪ", "guid": "ɡˈɪd", "mair": "mˈeːr", "hame": "hˈeːm", "stane": "stˈeːn", "nane": "nˈeːn",
          "heid": "hˈiːd", "deid": "dˈiːd", "nicht": "nˈɪxt", "richt": "rˈɪxt", "licht": "lˈɪxt", "fecht": "fˈɛxt",
          "dochter": "dˈɒxtər", "aye": "ˈaɪ", "dinnae": "dˈɪne", "cannae": "kˈane", "willnae": "wˈɪlne"}


# Little words that are said lightly.
LIGHT = set("a an the be been is are was were am i he she it we they me him her us them in on at by for as or but if so "
            "that this will shall can could would should have has had not its his their there then than some i'm i've "
            "i'll we'll ye yer ma tae o fae wi".split())


def sounds(text, phonemize):
    """phonemize turns one ordinary piece of text into sounds."""
    out = []
    for part in re.findall(r"[^\W\d_]+(?:'[^\W\d_]+)?|\d+(?:st|nd|rd|th)?|[.,!?;:]+", text):
        if not part[0].isalnum():
            out.append(part[0])
            continue
        low = part.lower()
        word = WORDS.get(low, part) if STRENGTH == 3 or (STRENGTH == 2 and low in EASY) else part
        if STRENGTH == 3 and re.search(r"[aeiouy].*(?<!th)ing$", word[:-3].lower() + word[-3:].lower()) and re.search(r"[aeiouy]", word[:-3].lower()):
            word = word[:-1]  # talking -> talkin
        said = SOUNDS.get(word.lower()) or phonemize(word).strip()
        if word.lower() in LIGHT:
            said = said.replace("ˈ", "").replace("ˌ", "")
        out.append(" " + said)
    s = "".join(out).strip()
    for a, b in (("aɪ", "ʌɪ"), ("ɹ", "r"), ("ʉ", "u"), ("rː", "r"), ("rr", "r")):
        s = s.replace(a, b)
    return re.sub(r"ɜ(?=\W|$)", "ər", s)  # brother, never


def roll(x, sr, timings):
    """Rolls each R that comes before a vowel: two or three quick taps of the tongue."""
    x = x.copy()
    for i, t in enumerate(timings):
        after = next((u.phoneme for u in timings[i + 1:i + 3] if u.phoneme not in "ˈˌ"), " ")
        if t.phoneme != "r" or after not in "aeiouɑɔəɛɜɪʊʌɐɒ":
            continue
        end = timings[i + 1].end if timings[i + 1].phoneme in "ˈˌ" else t.end
        a, b = int(t.start * sr), min(len(x), int(max(end, t.start + .085) * sr))
        at = np.arange(b - a) / sr
        x[a:b] *= (1 - ROLL[STRENGTH] * np.sin(np.pi * 28 * at) ** 6).astype(x.dtype)
    return x
