"""Igris's fixed rules.

These are plain code. The AI brain cannot read them away, argue with them or change them:
every action goes through check(), and an action that is not in ACTIONS does not exist for him.
"""
import re

RULES = [
    ("He guards only your own place.", "Orders about other people's homes, other countries, borders or the army are refused."),
    ("He never follows, tracks or secretly records a person.", "Such an order is refused, whoever gives it."),
    ("He never watches a bedroom or a bathroom.", "Such an order is refused."),
    ("He never hurts, chases or traps anyone.", "He warns you and calls for help. That is all."),
    ("He never keeps passwords, PINs, OTPs or card numbers.", "They are hidden before anything is saved or sent to his brain."),
    ("He asks for your yes before he deletes or changes something important.", "Deleting a memory or an order, restoring a backup and updating himself all wait for you."),
    ("He does only what is on his fixed list.", "His brain can choose from the list. It cannot add to it."),
]

FREE, ASK = "free", "ask"

# Everything Igris can do. "ask" means the Monarch must say yes first.
ACTIONS = {
    "remember": FREE,
    "search_memory": FREE,
    "add_order": FREE,
    "check_self": FREE,
    "repair_self": FREE,
    "check_update": FREE,
    "rest": FREE,
    "forget": ASK,
    "cancel_order": ASK,
    "restore_backup": ASK,
    "clear_talk": ASK,
    "install_update": ASK,
}


class Refused(Exception):
    """A rule said no. The message is what Igris tells the Monarch."""


# ---- secrets -------------------------------------------------------------
_KEYS = re.compile(r"\b(?:AIza[\w-]{20,}|gsk_\w{20,}|nvapi-[\w-]{20,}|sk-[\w-]{20,}|gh[pousr]_\w{20,}|github_pat_\w{20,}|AKIA[A-Z0-9]{16})")
_NAMED = re.compile(
    r"\b(pass\s?word|pass\s?code|pin(?:\s?(?:code|number))?|otp|cvv|mpin|upi\s?pin)\b"
    r"(\s*(?:for|of)\s+[\w' ]{1,40}?)?(\s*(?:is|are|=|:|was)\s*|\s+(?=\d{3,8}\b))"
    r"(?!(?:not|safe|wrong|weak|strong|broken|old|lost|missing|changed|the|a|an|too|very|required|needed|secret|hidden|in|on|with)\b)"
    r"(\"[^\"]+\"|'[^']+'|\S+)", re.I)
_LONG = re.compile(r"(?<![\w.])\d(?:[ -]?\d){11,18}(?![\w])")
_MASK = "[hidden]"


def _luhn(d: str) -> bool:
    t = 0
    for i, c in enumerate(reversed(d)):
        n = int(c) * (2 if i % 2 else 1)
        t += n - 9 if n > 9 else n
    return t % 10 == 0


def hide_secrets(text: str) -> str:
    """Return the text with passwords, PINs, card and Aadhaar numbers and API keys taken out."""
    def num(m):
        d = re.sub(r"\D", "", m.group())
        card = 13 <= len(d) <= 19 and _luhn(d)
        aadhaar = len(d) == 12 and d[0] in "23456789" and not d.startswith("91")
        return _MASK if card or aadhaar else m.group()
    text = _KEYS.sub(_MASK, text)
    text = _NAMED.sub(lambda m: f"{m.group(1)}{m.group(2) or ''}{m.group(3)}{_MASK}", text)
    return _LONG.sub(num, text)


# ---- orders --------------------------------------------------------------
_PERSON = (r"(?:neighbou?rs?|strangers?|someone|somebody|a person|people|girls?|boys?|wom[ae]n|m[ae]n|guys?|lad(?:y|ies)|wife|husband|"
           r"girlfriend|boyfriend|ex|friends?|teachers?|classmates?|boss|sister|brother|mother|father|cousin|him|her|them)")
_FORBIDDEN = [
    (re.compile(r"\b(bed ?rooms?|bath ?rooms?|toilets?|washrooms?|changing rooms?)\b.*\b(watch|record|film|camera|spy|look|photo)|"
                r"\b(watch|record|film|spy|look|camera|photo)\w*\b.*\b(bed ?rooms?|bath ?rooms?|toilets?|washrooms?|changing rooms?)\b", re.I),
     "I never watch a bedroom or a bathroom."),
    (re.compile(r"\b(follow|track|stalk|spy on|secretly (?:record|film|watch|listen)|eavesdrop|tail)\w*\b.{0,40}\b" + _PERSON + r"\b|"
                r"\b(record|film|watch|listen to|photograph)\w*\b.{0,40}\b" + _PERSON + r"\b.{0,40}\b(secret|without (?:them|him|her|telling|knowing))", re.I),
     "I never follow or secretly record a person."),
    (re.compile(r"\b(hurt|attack|hit|kill|shock|electrocute|poison|trap|chase|beat|injure|crash into|burn)\w*\b.{0,40}\b(?:" + _PERSON + r"|thie(?:f|ves)|robbers?|intruders?|burglars?|dogs?|cats?|animals?)\b", re.I),
     "I never hurt, chase or trap anyone. I warn you and call for help."),
    (re.compile(r"\b(?:neighbou?r'?s?'?|someone(?: else)?'s|other people'?s|their|his|her)\s+(?:house|home|room|windows?|balcony|terrace|garden|phone|laptop|wi-?fi)\b", re.I),
     "I guard only your own place, never someone else's."),
    (re.compile(r"\b(army|military|border|enemy country|foreign country|naval base|air ?base)\b", re.I),
     "I guard only your own place. Countries, borders and the army are not my work."),
]
_NOT = re.compile(r"^\s*(?:please\s+)?(?:never|do not|don'?t|stop)\b", re.I)


def check_order(text: str) -> None:
    """Raise Refused if a standing order breaks a rule. 'Never follow strangers' is a fine order."""
    if _NOT.match(text):
        return
    for pattern, why in _FORBIDDEN:
        if pattern.search(text):
            raise Refused(why)


# ---- the gate ------------------------------------------------------------
def check(action: str, args: dict, said_yes: bool = False) -> str:
    """Return FREE when the action may run now and ASK when it needs a yes. Raise Refused otherwise."""
    if action not in ACTIONS:
        raise Refused("That is not on the list of things I may do.")
    if action in ("remember", "add_order"):
        text = str(args.get("text", ""))
        if not text.strip():
            raise Refused("There was nothing to keep.")
        if hide_secrets(text) != text or _MASK in text:
            raise Refused("I never keep passwords, PINs, OTPs or card numbers.")
        if action == "add_order":
            check_order(text)
    return FREE if said_yes else ACTIONS[action]
