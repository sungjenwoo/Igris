"""Things Igris understands by himself, without his brain. These always work, also with no internet."""
import re

_NUM = {w: i for i, w in enumerate("zero one two three four five six seven eight nine ten eleven twelve".split())}


def plain(text: str) -> str:
    t = re.sub(r"[^\w\s:']", " ", text.lower())
    t = re.sub(r"\b(igris|please|hey|ok|okay|now|sir)\b", " ", t)
    return " ".join(t.split())


_EXACT = {
    "wake": {"arise", "arise igris", "wake up", "rise"},
    "rest": {"rest", "go to sleep", "sleep", "go and rest", "take rest", "you can rest", "good night", "take a rest", "go rest"},
    "yes": {"yes", "yes do it", "do it", "yes i am sure", "sure", "yep", "yeah", "haan", "ha", "confirm", "go ahead", "yes go ahead"},
    "no": {"no", "nope", "do not", "don't", "stop", "cancel", "no don't", "leave it", "nahi", "never mind"},
    "check": {"check yourself", "check your self", "self check", "how is your health", "status", "are you okay", "check", "are you fine"},
    "repair": {"repair yourself", "repair your self", "repair", "fix yourself", "heal yourself", "heal"},
    "check_update": {"check for updates", "check for update", "any update", "any updates", "is there an update"},
    "clear": {"clear our talk", "clear the talk", "clear the chat", "clear chat", "delete the chat", "delete our talk"},
    "update": {"update yourself", "update your self", "update", "install the update", "install update"},
}


def command(text: str) -> str:
    t = plain(text)
    return next((k for k, v in _EXACT.items() if t in v), "")


PAGES = {"memory": "memory", "memories": "memory", "orders": "orders", "order": "orders", "rules": "rules", "repair": "repair", "health": "repair",
         "brain": "brain", "settings": "settings", "setting": "settings", "workspace": "workspace", "window": "workspace", "eyes": "workspace"}


def page(text: str):
    """The page the Monarch wants to see, '' to close it, or None."""
    t = plain(text)
    if t in ("close", "close it", "close this", "close that", "go back", "hide it", "hide this"):
        return ""
    if t in ("show what you see", "show me what you see", "what do you see", "what are you seeing"):
        return "workspace"
    m = re.fullmatch(r"(?:open|show)(?: me)?(?: your| the| my| his)? (\w+)(?: page)?", t)
    return PAGES.get(m[1]) if m else None


def find_time(text: str):
    """('22:00', text without the time) or (None, text)."""
    m = re.search(r"\b(?:at|by)\s+(\d{1,2}|" + "|".join(_NUM) + r")(?:[:.](\d{2}))?\s*(a\.?m\b\.?|p\.?m\b\.?|o'?clock)?(?:\s+in the (morning|afternoon|evening)|\s+at night)?", text, re.I)
    if not m:
        return None, text
    h = _NUM.get(m[1].lower(), None) if not m[1].isdigit() else int(m[1])
    mi, half, low = int(m[2] or 0), (m[3] or "").lower().replace(".", ""), text.lower()
    late = half == "pm" or (half != "am" and h < 12 and re.search(r"\b(night|tonight|evening|afternoon)\b", low))
    if h is None or h > 23 or mi > 59 or (half in ("am", "pm") and h > 12):
        return None, text
    if h == 12 and (half == "am" or (not half and re.search(r"\bnight|midnight\b", low))):
        h = 0
    elif late and h < 12:
        h += 12
    return f"{h:02d}:{mi:02d}", " ".join((text[:m.start()] + " " + text[m.end():]).split())


def answer(text: str, mem, me: str):
    """Used when no brain can answer. Returns ('say', words), ('do', action, args) or None."""
    t = plain(text)
    if m := re.match(r"\s*(?:igris[, ]*)?(?:please )?remember (?:that |this[:,]? )?(.{3,})", text, re.I | re.S):
        kept = m[1].strip()
        return "do", "remember", {"text": kept[0].upper() + kept[1:], "about": "other"}
    if re.search(r"\b(remind me|every (?:day|night|morning|evening))\b", t):
        at, rest = find_time(text)
        if at:
            daily = bool(re.search(r"\b(every|daily|each)\b", t))
            rest = re.sub(r"(?i)\b(igris|please|remind me|every (day|night|morning|evening)|daily|tell me|tonight|today|tomorrow)\b[,:]?", " ", rest)
            rest = re.sub(r"(?i)^[\s,.]*(to|that)\s+", "", " ".join(rest.split())).strip(" ,.")
            if rest:
                return "do", "add_order", {"text": rest[0].upper() + rest[1:], "time": at, "repeat": "daily" if daily else "once"}
    if re.search(r"\b(my orders|your orders|what orders)\b", t):
        o = mem.orders()
        return "say", ("Your orders: " + " ".join(f"{x['id']}. {x['text']}" + (f" at {x['time']}." if x["time"] else ".") for x in o)) if o else "You have given me no orders yet."
    if re.search(r"\b(?:find|trace|where is|locate) my (?:lost )?(?:phone|mobile|iphone|android|tablet)\b", t):
        return "do", "find_my_device", {"kind": "iphone" if "iphone" in t else "android"}
    if re.search(r"\bwhere was (?:this|that|the|my) (?:photo|picture|image) taken\b|\btrace (?:this|that|the|my|a) (?:photo|picture|image)\b", t):
        return "do", "photo_place", {}
    if m := re.match(r"(?:trace|locate|find|show)(?: me)?(?: the)?(?: location (?:of|for))? (.+?)(?: on (?:the |a )?(?:google )?maps?)?$", t):
        if re.search(r"\bmaps?$|^(?:trace|locate)\b|\blocation\b", t):
            return "do", "find_place", {"place": m[1]}
    if m := re.fullmatch(r"(?:open|start|launch) ([\w .+-]{2,40})", t):
        return "do", "open_app", {"name": m[1]}
    if re.search(r"\bwhat (?:do|did) you (?:remember|know)\b|\bwho is\b|\bwhere is\b", t):
        hits = mem.search(t) or (mem.facts()[-12:] if re.search(r"\bremember\b", t) else [])
        return "say", " ".join(f["text"].rstrip(".") + "." for f in hits) if hits else "I remember nothing about that yet."
    if re.search(r"\bwhat(?:'s| is)?(?: the)? time\b|\btime is it\b", t):
        import time
        return "say", time.strftime("It is %H:%M, ") + me + "."
    return None
