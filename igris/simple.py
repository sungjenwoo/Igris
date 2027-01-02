"""Things Igris understands by himself, without his brain. These always work, also with no internet."""
import re
import time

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
    "speed": {"how fast are you", "how quick are you", "show me your speed", "show your speed", "your speed", "speed report", "how fast is igris"},
    "tricks": {"test yourself", "test yourself with tricks", "test your guard", "attack yourself", "let the traitor attack", "let the traitor attack you", "start the traitor", "run the traitor", "traitor", "traitor attack"},
    "owl_on": {"night owl on", "switch the night owl on", "turn on the night owl", "turn the night owl on", "start the night owl"},
    "owl_off": {"night owl off", "switch the night owl off", "turn off the night owl", "turn the night owl off", "stop the night owl"},
    "quiet": {"be quiet", "quiet", "mute", "mute yourself", "do not speak", "don't speak", "stop speaking", "stop talking", "voice off", "switch your voice off", "turn off your voice"},
    "speak": {"speak again", "speak", "talk again", "unmute", "unmute yourself", "voice on", "switch your voice on", "turn on your voice", "you can speak", "you can speak again"},
    "deaf": {"stop listening", "do not listen", "don't listen", "microphone off", "mic off", "switch the microphone off", "turn off the microphone"},
    "listen": {"listen again", "listen", "listen to me", "start listening", "microphone on", "mic on", "switch the microphone on", "turn on the microphone"},
    "set_up_voice": {"set up your voice", "setup your voice", "set your voice up", "install your voice", "fetch your voice", "get your voice", "download your voice"},
    "watched": {"done", "i am done", "i'm done", "finished", "i am finished", "that is it", "that's it", "that is all", "that's all", "stop watching", "stop watching me"},
}
ACTIONS = {"check": ("check_self", {}), "repair": ("repair_self", {}), "check_update": ("check_update", {}), "update": ("install_update", {}), "clear": ("clear_talk", {}), "speed": ("speed", {}),
           "tricks": ("test_tricks", {}), "owl_on": ("night_work", {"on": True}), "owl_off": ("night_work", {"on": False}),
           "quiet": ("voice_talk", {"on": False}), "speak": ("voice_talk", {"on": True}), "deaf": ("voice_listen", {"on": False}), "listen": ("voice_listen", {"on": True}), "set_up_voice": ("set_up_voice", {})}


def command(text: str) -> str:
    t = plain(text)
    return next((k for k, v in _EXACT.items() if t in v), "")


PAGES = {"memory": "memory", "memories": "memory", "orders": "orders", "order": "orders", "rules": "rules", "repair": "repair", "health": "repair",
         "brain": "brain", "tools": "tools", "tool": "tools", "settings": "settings", "setting": "settings", "voice": "voice", "voices": "voice", "ears": "voice", "workspace": "workspace", "window": "workspace", "eyes": "workspace"}


def page(text: str):
    """The page the Monarch wants to see, '' to close it, or None."""
    t = plain(text)
    if t in ("close", "close it", "close this", "close that", "go back", "hide it", "hide this"):
        return ""
    if t in ("show what you see", "show me what you see", "what do you see", "what are you seeing"):
        return "workspace"
    m = re.fullmatch(r"(?:open|show)(?: me)?(?: your| the| my| his)? (\w+)(?: page)?", t)
    return PAGES.get(m[1]) if m else None


def _day(iso: str) -> str:
    d = time.strptime(iso, "%Y-%m-%d")
    return f"{d.tm_mday} {time.strftime('%B', d)}"


def know(text: str, mem, me: str) -> str:
    """Small questions that need no brain, or ''."""
    t = plain(text)
    if re.fullmatch(r"(?:tell me )?(?:what(?:'s| is)?(?: the)? time(?: is it)?(?: right)?|the time|time)", t):
        return time.strftime("It is %H:%M, ") + me + "."
    if re.fullmatch(r"(?:tell me )?what(?:'s| is)?(?: the)? (?:date|day)(?: is it| is)?(?: today| it)?|(?:what(?:'s| is)? )?today's date|the date", t):
        return f"Today is {time.strftime('%A')}, {int(time.strftime('%d'))} {time.strftime('%B %Y')}."
    if re.fullmatch(r"(?:what are |tell me |read |read me |list )?(?:my|your|all my|all your) (?:orders|reminders)", t):
        o = mem.orders()
        return "Your orders: " + " ".join(f"{x['id']}. {x['text'].rstrip('.')}" + (f", {'every day' if x['repeat'] == 'daily' else 'on ' + _day(x['day']) if x['day'] else 'once'} at {x['time']}." if x["time"] else ".") for x in o) if o else "You have given me no orders yet."
    return ""


def special(text: str, mem):
    """'Watch me' and 'forget the tool': (action, arguments), or words to say, or None."""
    t = plain(text)
    if m := re.fullmatch(r"(?:watch|learn from|look at) (?:me|my hands)(?: (?:and learn|closely|how i(?: do)?|how to|while i|when i|do(?:ing)?|to))*(?: (.+))?|learn this(?: from me)?|i (?:will )?show you (?:how to (.+)|how i (.+)|something)", t):
        return "watch_me", {"said": m[1] or m[2] or m[3] or ""}
    if m := re.fullmatch(r"(?:forget|delete|remove|throw away|drop) (?:the |my |your |this )?tool(?: for| number)? ?(.*)", t):
        rows = mem.tools()
        hit = next((r for r in rows if m[1] and (m[1] == str(r["id"]) or m[1] in plain(r["name"]))), rows[0] if len(rows) == 1 and not m[1] else None)
        return ("forget_tool", {"id": hit["id"]}) if hit else "Which tool do you mean? Say \"show me your tools\" to see them."
    return None


def changes_fast(t: str) -> bool:
    """Is this about something that is different every few minutes?"""
    return bool(re.search(r"\b(?:score|live|price|prices|rate|rates|stock|share|traffic|train|flight|bus|status|running|cricket|match|bitcoin|news)\b", t))


def stands_alone(t: str) -> bool:
    """Does the sentence mean the same without the talk before it? 'And what about tomorrow' does not."""
    return len(t.split()) > 2 and not re.search(r"\b(?:it|its|that|this|these|those|there|them|they|he|she|him|her|his|again|same|more|another|also|too|instead|else|first|second|last one|other one|what about|and)\b", t)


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
        return "say", time.strftime("It is %H:%M, ") + me + "."
    return None
