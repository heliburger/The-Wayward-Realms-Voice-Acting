"""Works out how a line should be said: from its words first, then from what the game says the person feels."""
import re

MOODS = ("plain", "excited", "sad", "weep", "angry", "afraid")

KIN = r"(?:son|daughter|boy|girl|child|children|husband|wife|father|mother|da|ma|brother|sister|uncle|aunt|" \
      r"grandfather|grandmother|nephew|niece|cousin|baby|little one|family|friend|betrothed|love|sweetheart|beloved)"
# "my son", "our youngest daughter", "my poor old father"
MINE = rf"\b(?:my|our)\s+(?:\w+\s+){{0,2}}{KIN}s?\b"
LOST = r"\b(?:is|are|was|were|be|been|'s|lies?|found)\s+(?:\w+\s+)?(?:dead|killed|slain|murdered|missing|taken(?! (?:with|up|in|aback|ill|by surprise)\b)|buried|lost)\b|" \
       r"\b(?:died|drowned|perished|vanished|disappeared)\b|\b(?:is|are|'s|has|have) (?:all |both )?gone\b(?! (?:(?!missing)\w+ing|to|for|off|back|out|into|up|down|ahead)\b)|" \
       r"\bnever (?:came|come|comes|returned|made it) (?:home|back)|\bnever returned\b|\b(?:did not|didn't|hasn't|has not|haven't) " \
       r"(?:come|came|returned?) (?:home|back)|\bthey (?:took|killed|murdered)\b|\b(?:i|we)(?:'ve| have)? (?:\w+ )?(?:buried|lost)\b|\bno sign of\b"
GRIEF = r"\b(?:weep|weeping|wept|mourn|mourning|grieve|grieving|grief|i can think of nothing else|hardly slept|" \
        r"nothing feels right|not been myself|can't stop crying|his grave|her grave|their graves?)\b"
SAFE = r"\b(?:not|n't|never) (?:\w+ )?(?:dead|lost|gone|missing|killed)\b|\b(?:alive|safe and sound|found (?:him|her|them)|came (?:home|back) safe|" \
       r"(?:is|are|'s) safe|brought (?:him|her|them) (?:back|home)|avenged)\b"
# "My friend, the bridge is gone" talks to somebody, not about them.
CALLED = r"\b(?:my|our) (?:\w+ )?(?:friend|love)s?(?=\s*[!?])|" \
         r"\b(?:my|our) (?:\w+ )?(?:friend|love|boy|girl|child|son|daughter|brother|sister|family)s?(?=,(?! (?:he|she|they|who|is|was|and)\b))|" \
         r"(?<=, )(?:my|our) (?:\w+ )?(?:friend|love|boy|girl|child|son|daughter|brother|sister)s?(?=\s*[.,!?]|$)"
LONG_AGO = r"\b(?:years|winters|summers) (?:ago|back|since|past)\b|\blong (?:ago|since|before)\b|\bwhen (?:i|we) (?:was|were) (?:\w+ )?(?:a |but )?" \
           r"(?:young|small|little|child|children|boy|girl|lad|lass|babe)\b|\bbefore i was born\b"
BLAME = r"\byou(?:'ve| have)? (?:killed|murdered|slew|slaughtered|took) (?:my|our)\b"
ANGRY = r"\b(?:angry|furious|foul temper|my temper|rage|how dare|get out|liar|traitor|thief|damn|curse you|you fool|not forgive|" \
        r"never forgive|you'll pay|you will pay|sick of|had enough|some nerve|bad blood between (?:us|me|\w+ and (?:me|i))|hate (?:you|him|her|them))\b"
AFRAID = r"\b(?:afraid|scared|terrified|frightened|fear for|please,? don't|don't hurt|(?<!you )help me|run for|hide|they're coming|they are coming|" \
         r"i dread|trembling|for your life)\b"
GLAD = r"\b(?:(?<!i'd )(?<!i would )thank you|thanks to you|bless you|wonderful|marvellous|splendid|glad of heart|so glad|overjoyed|delighted|" \
       r"good news|hurrah|huzzah|we did it|you did it|you found|can hardly believe|best news|congratulations)\b"
SAD = r"\b(?:sorrow|sorrowful|heartbroken|broken heart|sadly|i miss|we miss|miss (?:him|her|them)|alone now|starv\w+|no hope|" \
      r"lost (?:the|our|my) \w+|ruined|hard winter|nothing left|i weary|so tired|regret)\b"

# News and gossip: "I've heard the bad blood Mara bears Edric". The feelings in it belong to others, not to the speaker.
HEARSAY = r"\b(?:i|we)(?:'ve| have|'d| had)? (?:\w+ )?(?:heard?|hear)\b(?! (?:you(?! (?:\w+ )?(?:\w+ed|did|were|are|have|had))|enough|that from you)\b)|" \
          r"\b(?:you|ye)(?:'ve| have)? (?:\w+ )?heard?\b|\bheard tell\b|\b(?:they|folk|people|some|everyone|men|traders|sailors)(?:'re| are)? " \
          r"(?:\w+ )?(?:say|saying|claim|whisper|whispering|talk|talking|speak|speaking|reckon|swear)\b|" \
          r"\b(?:word|talk|news|the story|rumou?r|gossip|tidings?)(?: \w+){0,4}? (?:is|has it|goes|came|reached)\b|\b(?:the )?(?:rumou?rs?|gossip|news of|tidings of|word of)\b|" \
          r"\bi(?:'m| am| was) told\b|\b(?:so|from what) i(?:'ve| have)? (?:hear|heard|am told|'m told)\b"
OWN = r"\b(?:i'm|i am|i feel|i was|i can't|i cannot|i will|i'll|makes me|made me|breaks my|my heart)\b(?! told)"

FELT = {"Afraid": "afraid", "Angry": "angry", "Disgusted": "angry", "Low": "sad", "Shaken": "afraid",
        "Glad": "excited", "Hopeful": "excited"}
LOSS = ("Murder", "ResidentTaken")      # what the game says caused the feeling


def has(pattern, text):
    return re.search(pattern, text, re.I) is not None


def mood_of(text, feeling=None, strength=0, cause=None, mourning=False):
    """One mood for the whole line, so the voice never jumps about in the middle of it."""
    t = text.replace("\u2019", "'")
    parts = re.split(r"(?<=[.!?])\s+", t)
    about = [re.sub(CALLED, "", p, flags=re.I) for p in parts]
    safe = has(SAFE, t)
    lost = any(has(LOST, p) for p in parts)
    grieving = mourning or (cause in LOSS and feeling in ("Low", "Shaken", "Afraid", "Angry"))
    if has(BLAME, t):
        return "angry"
    heard = [has(HEARSAY, p) and not has(OWN, p) for p in parts]
    if not safe:
        # Somebody of their own is dead or missing. The two halves may be in neighbouring sentences.
        if any(has(MINE, a) and has(LOST, a + " " + b) for a, b in zip(about, about[1:] + [""])):
            return "sad" if has(LONG_AGO, t) else "weep"
    t = " ".join(p for p, h in zip(parts, heard) if not h)          # from here on only the speaker's own feelings count
    lost = lost and has(LOST, t)
    if not safe:
        if grieving and (lost or has(GRIEF, t)) and not has(ANGRY, t):
            return "weep"
    if has(ANGRY, t):
        return "angry"
    if has(AFRAID, t) and not safe:
        return "afraid"
    if has(GLAD, t):
        return "excited"
    if has(SAD, t) or (has(GRIEF, t) and not safe):
        return "sad"
    if mourning:
        return "sad"
    try:
        strong = abs(float(strength or 0)) >= 15
    except ValueError:
        strong = False
    if strong and feeling in FELT:
        return FELT[feeling]
    return "excited" if text.count("!") >= 2 else "plain"
