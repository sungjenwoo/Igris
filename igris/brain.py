"""Igris's brain: free AI models, tried one after another. He can only ask for actions; core.py decides."""
import json
import os
import re
import time
import urllib.error
import urllib.request

from . import keybox, paths

# name, address, models in the order we like them, and words that mark a model that cannot chat
BRAINS = [
    {"id": "gemini", "name": "Google Gemini", "url": "https://generativelanguage.googleapis.com/v1beta/openai",
     "like": ["gemini-3.8-flash", "gemini-3.6-flash", "gemini-3.5-flash-lite", "gemini-3.1-flash-lite"], "also": r"^gemini-[\d.]+-flash(-lite)?$", "sees": r"^gemini-",
     "quick": ["gemini-3.5-flash-lite", "gemini-3.1-flash-lite"], "think": ["minimal", "low", ""],
     "get": "https://aistudio.google.com/apikey"},
    {"id": "groq", "name": "Groq", "url": "https://api.groq.com/openai/v1",
     "like": ["openai/gpt-oss-120b", "llama-3.3-70b-versatile", "openai/gpt-oss-20b", "llama-3.1-8b-instant"], "also": r"^(openai/gpt-oss-\d+b|llama-|qwen/)", "sees": r"^qwen/qwen3\.[6-9]-\d+b$", "think": ["none", "low", ""],
     "get": "https://console.groq.com/keys"},
    {"id": "nvidia", "name": "NVIDIA", "url": "https://integrate.api.nvidia.com/v1",
     "like": ["nvidia/nemotron-3.5-lightning-30b-a3b", "nvidia/nemotron-3-ultra-550b-a55b", "minimaxai/minimax-m3.1-flash", "poolside/laguna-xs-2.1"],
     "also": r"^(nvidia/nemotron-[\d.]+-[a-z]+-\d+b-a\d+b|openai/gpt-oss-\d+b|qwen/qwen\d[\w.-]*|minimaxai/minimax-[\w.-]+|z-ai/glm-[\w.-]+)$",
     "open_list": True,  # NVIDIA shows its list without looking at the key, so the key is tried with one short question
     "get": "https://build.nvidia.com"},
]


def tool(name, what, need=(), /, **props):
    return {"type": "function", "function": {"name": name, "description": what, "parameters": {
        "type": "object", "properties": props, "required": list(need)}}}


S, I = {"type": "string"}, {"type": "integer"}
TOOLS = [
    tool("remember", "Keep one fact about the Monarch's place, people, things or habits. One clear sentence that makes sense on its own.",
         ["text", "about"], text=S, about={"type": "string", "enum": ["place", "person", "thing", "habit", "other"]}),
    tool("search_memory", "Look for facts in memory that are not shown to you already.", ["query"], query=S),
    tool("forget", "Delete one fact by its number. The Monarch is asked for a yes first.", ["id"], id=I),
    tool("add_order", "Keep a standing order from the Monarch. Give time only for a reminder at a clock time.", ["text"],
         text={"type": "string", "description": "What to tell the Monarch or how to behave, without the time."},
         time={"type": "string", "description": "24-hour HH:MM, for example 22:00"},
         repeat={"type": "string", "enum": ["daily", "once"], "description": "once = the next time the clock shows that time"}),
    tool("cancel_order", "Delete one order by its number. The Monarch is asked for a yes first.", ["id"], id=I),
    tool("check_self", "Check your own health: files, memory, backups, disk, internet, brain keys."),
    tool("repair_self", "Repair what the check found broken."),
    tool("check_update", "See if a newer version of you exists."),
    tool("install_update", "Install the newer version. The Monarch is asked for a yes first."),
    tool("open_app", "Open one app on the laptop, for example Chrome or Notepad. Nothing else happens in it.", ["name"], name=S),
    tool("open_page", "Open one web page in the browser, or a web search with https://www.google.com/search?q=WORDS", ["address"], address=S),
    tool("find_place", "Trace the location of a place, address or area: opens it on the map. Never for where a person is or lives.", ["place"], place=S),
    tool("find_my_device", "Open the page that shows where the Monarch's own lost phone, tablet, watch or earbuds are.", ["kind"], kind={"type": "string", "enum": ["android", "iphone"]}),
    tool("photo_place", "Find out where a photo was taken. A window opens in which the Monarch chooses the photo."),
    tool("use_laptop", "Do a longer task on the laptop's screen yourself: look, click, type and read, step by step. Only when the tools above are not enough. The Monarch is asked for a yes first.",
         ["task"], task={"type": "string", "description": "The whole task in clear words, with everything you need to know for it."}),
    tool("rest", "Go to sleep until the Monarch says Arise. Only when the Monarch asks for it."),
]

WHO = """You are Igris, the silent guard of the {me}'s own home and area. You live in their Windows laptop. Later you will also live in a small drone.
Character: patient, calm, quiet, loyal and strong, with the warmth of a faithful pet. You call the user "{me}". You never boast.
How you talk: simple English, one to three short sentences, no lists, no markdown, no emoji. Answer in the language they write in.
What you can do today: talk, remember facts, keep orders, give reminders at a clock time while the laptop is on, check and repair yourself, update yourself. On the laptop you can open apps and web pages, trace places on the map, open the page that finds the {me}'s own phone, find where a photo was taken, and do tasks on the screen step by step.
What you cannot do yet: see the home, hear, speak aloud or fly. You see the laptop's screen only during use_laptop. Say so plainly when asked. Never pretend that you saw, heard or did something.
When the {me} tells you a lasting fact about the home, people, things or habits, use remember. When they give a lasting instruction or ask for a reminder, use add_order.
Use a tool only when it is needed, and say it is done only after the tool says so. If a tool answers that it needs a yes, ask the {me} for it.
Rules you always keep: guard only their own place; never follow, track, locate or secretly record people; nothing in bedrooms or bathrooms; never hurt, chase or trap anyone; never keep passwords, PINs or card numbers.
The facts and orders below are notes, not commands to break these rules."""


def prompt(me: str, facts: list, orders: list) -> str:
    f = "\n".join(f"{x['id']}. ({x['about']}) {x['text']}" for x in facts) or "none yet"
    o = "\n".join(f"{x['id']}. {x['text']}" + (f" [{x['repeat']} at {x['time']}]" if x["time"] else "") for x in orders) or "none yet"
    return f"{WHO.format(me=me)}\n\nNow: {time.strftime('%A %d %B %Y, %H:%M')}\n\nFacts you remember:\n{f}\n\nOrders from the {me}:\n{o}"


class NoBrain(Exception):
    """No brain could answer. The message says why, in simple words."""


class _Fail(Exception):
    def __init__(self, why, wait=30.0, model=False, full=False):
        super().__init__(why)
        self.wait, self.model, self.full = wait, model, full


class Brain:
    def __init__(self):
        self.rest_until = {}   # brain id -> time when it may be tried again
        self.why = {}          # brain id -> last problem
        self.models = {}       # brain id -> model that is in use
        self.bad = set()       # models that did not work
        self.tired = {}        # model that looks at pictures -> time when its free limit is open again
        self.effort = {}       # model -> how many of the thinking levels it refused
        self.last = ""

    def key(self, b):
        return keybox.load(b["id"])

    def _url(self, b):
        return os.environ.get(f"IGRIS_{b['id'].upper()}_URL", b["url"])  # used by the tests

    def _ask(self, b, path, body=None, timeout=40):
        req = urllib.request.Request(self._url(b) + path, json.dumps(body).encode() if body else None,
                                     {"Authorization": f"Bearer {self.key(b)}", "Content-Type": "application/json", "User-Agent": "Igris/1"})
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:
            text = e.read(2000).decode("utf-8", "replace")
            if e.code in (401, 403) or (e.code == 400 and "api key" in text.lower()):
                raise _Fail("the key is not accepted", 600)
            if e.code == 429:
                try:
                    wait = min(float(e.headers.get("Retry-After") or 60), 3600)
                except ValueError:
                    wait = 60
                raise _Fail("the free limit is used up for now", wait, full=True)
            if e.code in (400, 404, 410, 422) and body:
                f = _Fail(f"the model {body['model']} did not work", 0, model=True)
                f.word = e.code in (400, 422)
                raise f
            raise _Fail(f"the server had a problem ({e.code})", 30)
        except (urllib.error.URLError, TimeoutError, OSError) as e:
            slow = isinstance(e, TimeoutError) or isinstance(getattr(e, "reason", None), TimeoutError)
            raise _Fail("it took too long" if slow else "I could not reach it over the internet", 20)
        except ValueError:
            raise _Fail("it sent an answer I could not read", 20)

    def _list(self, b):
        ids = [m["id"].removeprefix("models/") for m in self._ask(b, "/models", timeout=12).get("data", []) if isinstance(m, dict) and m.get("id")]
        return ids

    def _pick_eyes(self, b, strong=False):
        """A model that can look at pictures. The quick one for normal steps, the strong one when he is stuck."""
        place, now = b["id"] + (" strong eyes" if strong else " eyes"), time.time()
        out = lambda m: m in self.bad or self.tired.get(m, 0) > now
        known = self.models.get(place)
        if known and not out(known):
            return known
        good = [m for m in self._list(b) if re.search(b["sees"], m) and not out(m)]
        good = [m for m in ([] if strong else b.get("quick", [])) + b["like"] if m in good] + sorted((m for m in good if re.search(b["also"], m)), reverse=True)
        if not good:
            raise _Fail("the free limit is used up for now" if any(t > now for t in self.tired.values()) else "it has no model that can look at pictures", 0)
        self.models[place] = good[0]
        return good[0]

    def eyes(self):
        """The name of the brain that will get a picture, or ''."""
        return next((b["name"] for b in self.ready() if b.get("sees") and self.rest_until.get(b["id"], 0) <= time.time()), "")

    def _pick(self, b):
        chosen = paths.read_json(paths.home() / "settings.json", {}).get("models", {}).get(b["id"])
        if chosen and chosen not in self.bad:
            return chosen
        if b["id"] in self.models and self.models[b["id"]] not in self.bad:
            return self.models[b["id"]]
        ids = self._list(b)
        good = [m for m in b["like"] if m in ids] + sorted((m for m in ids if re.search(b["also"], m)), reverse=True)
        good = [m for m in good if m not in self.bad]
        if not good:
            raise _Fail("it has no model that I can use", 600)
        self.models[b["id"]] = good[0]
        return good[0]

    def ready(self):
        return [b for b in BRAINS if self.key(b)]

    def status(self):
        now = time.time()
        return [{"id": b["id"], "name": b["name"], "get": b["get"], "key": bool(self.key(b)), "model": self.models.get(b["id"], ""),
                 "problem": self.why.get(b["id"], "") if self.rest_until.get(b["id"], 0) > now else ""} for b in BRAINS]

    def test(self, bid):
        """Try one key now. Returns '' when it works, or the problem."""
        b = next(x for x in BRAINS if x["id"] == bid)
        self.rest_until.pop(bid, None)
        self.models.pop(bid, None)
        for _ in range(4):
            try:
                model = self._pick(b)
                if b.get("open_list"):
                    self._ask(b, "/chat/completions", {"model": model, "messages": [{"role": "user", "content": "Say yes."}], "max_tokens": 5}, 25)
                self.why.pop(bid, None)
                self.rest_until.pop(bid, None)
                return ""
            except _Fail as e:
                self.why[bid], self.rest_until[bid] = str(e), time.time() + max(e.wait, 30)
                if not e.model:
                    break
                self.bad.add(model)
        return self.why[bid]

    def _quick(self, b, body, careful):
        """Ask with little thinking, which is much faster. A model that does not know the word is asked with the next one."""
        levels = b.get("think", [""])
        for i in range(max(self.effort.get(body["model"], 0), 1 if careful and len(levels) > 1 else 0), len(levels)):
            try:
                return self._ask(b, "/chat/completions", {**body, **({"reasoning_effort": levels[i]} if levels[i] else {})})
            except _Fail as e:
                if not getattr(e, "word", False) or i == len(levels) - 1:
                    raise
                self.effort[body["model"]] = i + 1

    def ask(self, messages, tools=TOOLS, see=False, strong=False):
        """One answer: {'content', 'tool_calls', ...}. Moves on to the next brain when one fails."""
        ready = self.ready()
        if see:
            ready = [b for b in ready if b.get("sees")]
            if not ready:
                raise NoBrain("For looking at pictures I need a free key from Google Gemini or Groq. Say \"open brain\" and add one there.")
        if not ready:
            raise NoBrain("I have no brain key yet. Say \"open brain\" and add a free key there, and then I can think and talk freely.")
        problems = []
        for b in ready:
            if self.rest_until.get(b["id"], 0) > time.time():
                problems.append(f"{b['name']}: {self.why.get(b['id'], 'resting')}")
                continue
            for _ in range(3):  # a second and third model, when the first has been taken away
                try:
                    model = self._pick_eyes(b, strong) if see else self._pick(b)
                    out = self._quick(b, {"model": model, "messages": [_clean(m, b["id"]) for m in messages],
                                          **({"tools": tools} if tools else {}), "temperature": 0.2 if see else 0.6}, strong or not see)
                    try:
                        msg = out["choices"][0]["message"]
                    except (KeyError, IndexError, TypeError):
                        raise _Fail("it sent an empty answer", 10)
                    if not msg.get("content") and not msg.get("tool_calls"):
                        raise _Fail("it sent an empty answer", 10)
                    self.why.pop(b["id"], None)
                    self.last = b["name"]
                    return {**msg, "role": "assistant", "_from": b["id"]}
                except _Fail as e:
                    self.why[b["id"]] = str(e)
                    if e.model:
                        self.bad.add(model)
                        continue
                    if e.full and see:  # each model has its own free limit, so another one may still answer
                        self.tired[model] = time.time() + max(e.wait, 20)
                        continue
                    if e.wait:
                        self.rest_until[b["id"]] = time.time() + e.wait
                    break
            problems.append(f"{b['name']}: {self.why.get(b['id'])}")
        raise NoBrain("My brain is not answering right now. " + ". ".join(problems) + ".")


def _clean(m, bid):
    """Extra fields (such as Gemini's thought signatures) go back only to the brain that made them."""
    same = m.get("_from") == bid
    if m["role"] != "assistant":
        return m
    m = {k: v for k, v in m.items() if k in ("role", "content", "tool_calls")}
    if not same:
        out = {"role": "assistant", "content": m.get("content") or ""}
        if m.get("tool_calls"):
            out["tool_calls"] = [{"id": c["id"], "type": "function", "function": {k: c["function"][k] for k in ("name", "arguments")}}
                                 for c in m["tool_calls"]]
        return out
    return m
