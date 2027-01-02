"""Words on their way into his mouth and out of his ears. No sound here, so it can be tested anywhere."""
import math
import re

from .. import rules, simple

# ---- what he says ---------------------------------------------------------
FIRST, MOST = 30, 420  # letters: the first piece is short, so that he starts soon


def spoken(text):
    """His words the way they are said: quiet, without signs, and without secrets."""
    t = rules.hide_secrets(str(text))
    t = re.sub(r"https?://(?:www\.)?([^\s/]+)\S*", r"\1", t)
    t = re.sub(r"\[[^\]]*\]|[\"“”„<>{}\[\]|*_#`~^]", "", t)  # a page must not give him stage directions
    t = t.replace("!", ".").replace("…", "...").replace(" & ", " and ").replace("₹", " rupees ").replace("°C", " degrees").replace("°", " degrees")
    t = re.sub(r"\b(?=[A-Z]{5,}\b)[A-Z]+\b", lambda m: m[0].lower(), t)  # he never shouts
    t = re.sub(r"\b([01]?\d|2[0-3]):([0-5]\d)\b(?!:)(?:\s*([ap])\.?m\b)?", _said_time, t)
    t = re.sub(r"\s*[\n\r]+\s*", ". ", t)
    t = re.sub(r"\s+([.,?;:])", r"\1", t)
    t = re.sub(r"([.?])(?:\s*[.,;:])+(?=\s|$)", lambda m: m[1], t)
    return " ".join(t.split())


def _said_time(m):
    """22:00 is said as 10 PM."""
    h, half = int(m[1]), (m[3] or ("p" if int(m[1]) > 11 else "a")).upper() + "M"
    return f"{h % 12 or 12}{':' + m[2] if m[2] != '00' else ''} {half}"


def pieces(text):
    """One answer cut between sentences: a short piece first, longer ones after it."""
    out = []
    for s in re.findall(r"\S.*?(?:[.?](?=\s)|$)", text, re.S):
        while len(s) > MOST:
            cut = max(s.rfind(", ", 0, MOST), s.rfind("; ", 0, MOST))
            cut = cut + 1 if cut > 80 else max(s.rfind(" ", 0, MOST), 80)
            out.append(s[:cut].strip())
            s = s[cut:].strip()
        if out and (len(out[-1]) < (FIRST if len(out) == 1 else 30) or len(out) > 1 and len(out[-1]) + len(s) < MOST):
            out[-1] += " " + s
        elif s:
            out.append(s)
    return [p for p in out if re.search(r"\w", p)]


# ---- what he hears --------------------------------------------------------
NOISE = {"", "uh", "um", "umm", "hmm", "hm", "mm", "mhm", "mmhmm", "mm hmm", "ah", "oh", "eh", "er", "huh", "ha", "haha", "the", "a", "and", "so", "you", "i", "but", "ooh", "wow", "yeah"}
STOP = re.compile(r"\b(?:stop|stopp|be quiet|quiet|silence|enough|shut up|hush)\b", re.I)
_WAKE = {"arise", "arize", "arice", "aise", "arrise", "arise it", "a rise", "i rise", "arrive", "araise", "uh rise", "our eyes", "arises", "eris", "rise", "wake up"}


def _far(a, b):
    """How many letters are different."""
    row = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        row, old = [i], row
        for j, y in enumerate(b, 1):
            row.append(min(old[j] + 1, row[-1] + 1, old[j - 1] + (x != y)))
    return row[-1]


def is_name(word):
    """Is this his name? It is no English word, so it comes as 'Igress', 'Egris' or 'Agress'."""
    w = re.sub(r"^it(?=gr)", "i", re.sub(r"^[lhdn](?=[aei]g)", "", re.sub(r"[^a-z]", "", word.lower())))  # 'Itgrees'
    if w in ("iris", "igor", "greece") or re.fullmatch(r"h?[aei]r(?:ee|i)s+", w):  # 'Arees'
        return True
    if not 4 <= len(w) <= 9 or "g" not in w or w in ("agree", "agreed", "egrees", "ages", "again", "image", "eggs", "eager", "eight", "angry"):
        return False
    w = re.sub(r"(.)\1+", r"\1", re.sub(r"[aeiouy]+", "i", w))
    return w[:2] == "ig" and _far(w, "igris") <= (2 if w.startswith("igr") and len(w) <= 7 else 1)


def _name_first(text):
    """(was he called by name, the words after it)"""
    text = re.sub(r"^\s*(?:(?:tell )?i|(?:he|it|mine)(?= agrees(?:[.,!?]|$))) (?=agrees\b)", "", text, flags=re.I)  # 'I agrees, rest.'
    m = re.match(r"\s*(?:(?:hey|hi|hello|ok|okay|oh|and|so|dear)\b[\s,.]*)?([A-Za-z]+)(?:[\s,.!?:]+|$)(.*)", text, re.S | re.I)
    if m and is_name(m[1]):
        return True, m[2].strip()
    m = re.match(r"\s*(?:hey\b[\s,.]*)?([AaEeIi][a-z]{0,2}) ([a-z]{3,6})\b[\s,.!?]*(.*)", text, re.S)  # 'ag grist', heard as two words
    if m and m[1].lower() in ("ag", "eg", "ig", "a", "e", "i", "egg") and re.fullmatch(r"g?r+[aeiy]+[sz]+t?", m[2]) and m[2] not in ("rise", "rises"):
        return True, m[3].strip()
    return False, text.strip()


def wakes(text):
    """Said while he rests: the words after Arise, '' when there are none, or None when he was not called."""
    _, t = _name_first(text)
    bare = simple.plain(t)
    if bare in _WAKE:
        return ""
    m = re.match(r"\s*(?:(ari[sz]e)|(a rise|i rise|aise|arrive))\b([\s,.!]*)(.*)", t, re.I | re.S)
    if not m:
        return None
    named, rest = _name_first(m[4])
    if m[2] and not named:  # 'a rise in prices' is not for him
        return None
    return rest if re.search(r"\w", rest) and simple.plain(rest) not in NOISE else ""


_OTHER = {"alright", "all right", "right", "advise", "otherwise", "surprise", "sunrise", "comprise", "allies", "rice", "i was", "a price", "arrived", "price", "write", "a right"}


def nearly(text):
    """So short, and no other known word: it could have been Arise in a noisy room."""
    t = simple.plain(text)
    return len(t.split()) <= 3 and t not in _OTHER


_ONES = {w: i for i, w in enumerate("zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split())}
_TENS = {"twenty": 20, "thirty": 30, "forty": 40, "fifty": 50}
_H = r"(?:one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|\d{1,2})"
_M = r"(?:(?:twenty|thirty|forty|fifty)(?:[ -](?:one|two|three|four|five|six|seven|eight|nine))?|(?:oh|o|zero) (?:one|two|three|four|five|six|seven|eight|nine)|ten|eleven|twelve|thirteen|fourteen|fifteen|sixteen|seventeen|eighteen|nineteen|[0-5]\d)"
_PART = r"(?:\s*([ap])\.?\s?m\b\.?)?"


def _number(words):
    t = 0
    for w in re.split(r"[ -]", words.lower()):
        t += int(w) if w.isdigit() else _TENS.get(w, _ONES.get(w, 0))
    return t


def _clock(h, m, half):
    return f"{h}:{m:02d}" + (f" {half.lower()}m" if half else "")


def times(text):
    """'at ten thirty' becomes 'at 10:30', so that a reminder gets the right minute."""
    def past(m):
        add = {"quarter": 15, "half": 30}.get(m[2].lower()) or _number(m[2])
        h = _number(m[4])
        if m[3].lower() == "to":
            h, add = (h - 1) or 12, 60 - add
        return m[1] + _clock(h, add, m[5])
    t = re.sub(rf"\b((?:at|by|for|until)\s+)(?:a )?(quarter|half|{_M}|five)(?: minutes?)? (past|to) ({_H}){_PART}", past, text, flags=re.I)
    t = re.sub(rf"\b((?:at|by|until)\s+)({_H})[ :.]({_M})\b(?! (?:minutes?|hours?|days?|people|percent)){_PART}", lambda m: m[1] + _clock(_number(m[2]), _number(m[3]), m[4]), t, flags=re.I)
    t = re.sub(rf"\b((?:at|by|until)\s+)({_H})\s*([ap])\.?\s?m\b\.?", lambda m: f"{m[1]}{_number(m[2])} {m[3].lower()}m", t, flags=re.I)
    return t


def heard(text, before=False):
    """Spoken words the way he would read them: (called by name, words). Noise gives ''.
    before: his name was already heard in the first words, so the first word is his name, however it is written now."""
    text = " ".join(text.split())
    named, rest = _name_first(text)
    if before and not named:
        m = re.match(r"(?:(?:hey|hi|ok|okay)\b[\s,]*)?[AEIOUaeiou][\w']*[\s,.!?]*(.*)", text, re.S | re.I)
        named, rest = True, m[1] if m else rest
    if simple.plain(rest).strip(" .") in NOISE and not (named and not rest):
        return named, ""
    return named, times(rest)


DOUBTFUL = .5  # only the small ears heard it: he asks before he does it


def sure(chances):
    """How sure the hearing was, 0 to 1, by the four pieces of the sentence that were hardest to hear."""
    row = sorted(min(0.0, c) for c in chances or [])[:4]
    return round(math.exp(sum(row) / len(row)), 2) if row else 0.0


_GO_ON = {"to", "the", "a", "an", "and", "in", "on", "for", "of", "with", "at", "my", "is", "are", "from", "that", "about", "or", "by", "your", "his", "her", "then", "please", "um", "uh", "if", "when", "because", "but", "into", "say", "saying", "called", "named"}
_ALONE = {"open", "play", "search", "search for", "find", "find me", "remind me", "write", "send", "tell me", "show me", "call", "close", "set", "remember", "what", "who", "how", "where", "when", "can you", "could you", "i want", "i want you", "go", "start", "igris", "read", "translate", "turn", "make", "take", "what is the", "send a message", "write a message", "write an email"}


def unfinished(text):
    """Does this sentence wait for more words? Somebody who thinks for a moment in the middle must not get half an order done."""
    _, t = heard(text)
    w = simple.plain(t).split()
    return not w or w[-1] in _GO_ON and not (len(w) > 1 and w[-1] in ("on", "in", "about", "for", "please")) or " ".join(w) in _ALONE or text.rstrip().endswith((",", "-", "..."))


PLACES = """Ahmedabad Amritsar Aurangabad Bangalore Bengaluru Bhopal Bhubaneswar Chandigarh Charminar Chennai Coimbatore Dehradun Delhi Gachibowli Golconda Gurugram Guwahati
Hyderabad Indore Jaipur Kanpur Karimnagar Khammam Kolkata Kurnool Lucknow Ludhiana Madhapur Madurai Mangalore Mumbai Mysore Nagpur Nellore Nizamabad Noida Patna Pune Rajahmundry
Secunderabad Srinagar Surat Telangana Tirupati Trivandrum Vadodara Varanasi Vijayawada Visakhapatnam Warangal""".split()


APPS = "YouTube WhatsApp Chrome Gmail Google Spotify Notepad Instagram Telegram Facebook Calculator Excel PowerPoint Netflix Telugu Hindi".split()


def listen_for(facts=()):
    """Names that his ears shall prefer, his own and those from his memory too."""
    mine = [w for f in facts for w in re.findall(r"(?<!^)(?<![.!?] )\b[A-Z][a-z]{2,}\b", f)]
    return list(dict.fromkeys(["Igris", *APPS, *PLACES, *mine[-60:]]))


def mend(text, facts=()):
    """Names that were heard almost right: 'Hyderabod' becomes 'Hyderabad'. Names from his memory count too."""
    names = PLACES + [w for f in facts for w in re.findall(r"(?<!^)(?<![.!?] )\b[A-Z][a-z]{4,}\b", f)]
    low = {n.lower() for n in names}

    def one(m):
        w = m[0].lower()
        if w in low:
            return m[0]
        near = min(((_far(w, n.lower()), n) for n in names if n[0].lower() == w[0] and abs(len(n) - len(w)) < 3), default=(9, ""))
        return near[1] if near[0] <= (3 if len(w) > 8 else 2 if len(w) > 7 else 1) and (m[0][0].isupper() or len(w) > 7) else m[0]
    text = re.sub(r"^(?:whether|wetter|weetather) (?=in |at |for |today|tomorrow|now)", "Weather ", text, flags=re.I)
    return re.sub(r"[A-Za-z]{5,}", one, text)


def right_or_wrong(text):
    """For "Did you say ...?": here a small word is enough, because the order itself is asked about once more where it matters."""
    t = simple.plain(text)
    return yes_or_no(text) or ("yes" if re.match(r"(?:yeah|yep|yup|ya|ok|okay|sure|right|correct|exactly|that's right|i did)\b", t) and len(t.split()) < 4 else "no" if re.match(r"(?:wrong|nah|not that|i did not|i didn't)\b", t) else "")


def yes_or_no(text):
    """For a question of his: 'yes', 'no', or '' when it was not clear. A mumbled 'yeah' from the television is no yes."""
    t = re.sub(r"[^a-z' ]", " ", text.lower()).split()
    if not t or len(t) > 7:
        return ""
    if t[0] in ("no", "nope", "nahi", "don't", "not", "stop", "cancel", "never") or t[:2] == ["do", "not"]:
        return "no"
    return "yes" if t[0] in ("yes", "haan", "confirm") or t[:2] in (["do", "it"], ["go", "ahead"]) else ""
