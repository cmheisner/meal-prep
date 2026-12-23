"""
The words of a food's name, for matching one name against another: 'Fresh tomatoes (ripe)' -> ('tomato',).
Its own module so tools (tools/imagegen/swap.py) can match names the way the server does without starting it.
"""

from __future__ import annotations

import re
from functools import lru_cache

# Words that don't change which food it is
DESCRIPTORS = set("fresh large small medium organic boneless skinless raw whole ripe baby extra virgin lean "
                  "chopped diced sliced minced shredded grated frozen unsalted salted plain low fat free "
                  "skim dry dried".split())


def clean_item(name: str) -> str:
    """'cheese (romano)' -> 'cheese', 'bread flour, plus more' -> 'bread flour' (same as ingKey in the app)."""
    # also an unclosed '(note' and a '; for table salt...' tail
    return re.sub(r"\s*\(.*$|[,;].*$", "", re.sub(r"\s*\(.*?\)\s*", " ", name or "")).strip()


@lru_cache(maxsize=20000)
def words(name: str) -> tuple:
    """The name's words in lower case, singular."""
    out = []
    for w in re.findall(r"[a-z]+", clean_item(name).lower()):
        if len(w) > 3 and w.endswith("ies"):
            w = w[:-3] + "y"
        elif len(w) > 3 and w.endswith("oes"):
            w = w[:-2]
        elif len(w) > 2 and w.endswith("s") and not w.endswith("ss"):
            w = w[:-1]
        out.append(w)
    return tuple(out)


def item_key(name: str) -> str:
    """What one food's picture belongs to: its words without the DESCRIPTORS ('White rice' -> 'white rice')."""
    w = words(name)
    return " ".join(x for x in w if x not in DESCRIPTORS) or " ".join(w)


def item_words(name: str) -> tuple:
    return tuple(item_key(name).split())
