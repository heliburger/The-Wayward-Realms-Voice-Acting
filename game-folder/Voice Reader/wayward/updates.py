"""Looks once, when the reader opens, whether there is a newer version. It never downloads or changes anything."""
import logging
import re
import urllib.request

VERSION = "1.1"
PAGE = "https://github.com/heliburger/The-Wayward-Realms-Voice-Acting"
LATEST = "https://raw.githubusercontent.com/heliburger/The-Wayward-Realms-Voice-Acting/download/version.txt"
log = logging.getLogger("wayward")


def number(text):
    """"1.10" becomes (1, 10), so it counts as newer than "1.9". Anything odd becomes None."""
    text = text.strip()
    return tuple(int(n) for n in text.split(".")) if re.fullmatch(r"\d{1,4}(\.\d{1,4}){1,2}", text, re.A) else None


def newer(url=LATEST, mine=VERSION):
    """The number of a newer version, or None. No internet is fine."""
    try:
        with urllib.request.urlopen(url, timeout=10) as r:
            text = r.read(50).decode("ascii", "replace").strip()
    except (OSError, ValueError) as e:
        log.info("no look for a new version: %s", e)
        return None
    found = number(text)
    return text if found and found > number(mine) else None
