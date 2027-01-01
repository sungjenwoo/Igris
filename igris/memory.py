"""Igris's memory: facts about the place, the Monarch's orders, the talk, what is asked often, and his tools. One SQLite file on this laptop."""
import json
import re
import sqlite3
import threading
import time
from datetime import date, datetime, timedelta
from pathlib import Path

from . import paths

ABOUT = ("place", "person", "thing", "habit", "other")
KEEP_BACKUPS = 7
_WORDS = re.compile(r"[a-z0-9\u0900-\u0dff]{2,}")
_SKIP = set("the and for that this with what who are was you your my is in on at of to it do me he she we about remember know tell igris".split())


def healthy(path: Path) -> bool:
    try:
        con = sqlite3.connect(f"{path.as_uri()}?mode=ro", uri=True)
        try:
            return con.execute("PRAGMA integrity_check").fetchone()[0] == "ok" and \
                con.execute("SELECT count(*) FROM sqlite_master WHERE name IN ('facts','orders','talk')").fetchone()[0] == 3
        finally:
            con.close()
    except sqlite3.Error:
        return False


def backups() -> list[Path]:
    return sorted(paths.sub("backups").glob("memory-*.db"), reverse=True)


class Memory:
    def __init__(self):
        self.path = paths.home() / "memory.db"
        self.lock = threading.RLock()
        self.note = ""  # something the Monarch should be told about the start
        if self.path.exists() and self.path.stat().st_size and not healthy(self.path):
            self._rescue()
        self._open()

    def _open(self):
        self.db = sqlite3.connect(self.path, check_same_thread=False)
        self.db.row_factory = sqlite3.Row
        with self.lock, self.db:
            self.db.executescript("""
              CREATE TABLE IF NOT EXISTS facts(id INTEGER PRIMARY KEY, text TEXT NOT NULL, about TEXT NOT NULL, at REAL NOT NULL);
              CREATE TABLE IF NOT EXISTS orders(id INTEGER PRIMARY KEY, text TEXT NOT NULL, time TEXT, repeat TEXT NOT NULL,
                at REAL NOT NULL, last TEXT);
              CREATE TABLE IF NOT EXISTS talk(id INTEGER PRIMARY KEY, who TEXT NOT NULL, text TEXT NOT NULL, at REAL NOT NULL);
              CREATE TABLE IF NOT EXISTS asked(text TEXT PRIMARY KEY, words TEXT NOT NULL, jobs TEXT NOT NULL, times INTEGER NOT NULL, last REAL NOT NULL, hours TEXT NOT NULL,
                seconds REAL NOT NULL, said TEXT, said_at REAL, before TEXT);
              CREATE TABLE IF NOT EXISTS tools(id INTEGER PRIMARY KEY, name TEXT NOT NULL, recipe TEXT NOT NULL, kept INTEGER NOT NULL, uses INTEGER NOT NULL, seconds REAL NOT NULL,
                before REAL NOT NULL, bad INTEGER NOT NULL, at REAL NOT NULL);
            """)
            if "day" not in [r["name"] for r in self.db.execute("PRAGMA table_info(orders)")]:  # older memories know no dates
                self.db.execute("ALTER TABLE orders ADD COLUMN day TEXT")

    def _rescue(self):
        """The memory file is broken. Put it aside (never delete it) and bring back the newest good copy."""
        aside = self.path.with_name(f"memory-broken-{int(time.time())}.db")
        self.path.replace(aside)
        for extra in ("-journal", "-wal", "-shm"):
            Path(str(self.path) + extra).unlink(missing_ok=True)
        for b in backups():
            if healthy(b):
                self.path.write_bytes(b.read_bytes())
                when = datetime.fromtimestamp(b.stat().st_mtime).strftime("%d %b, %H:%M")
                self.note = f"My memory file was broken, so I brought back the copy from {when}. The broken file is kept beside it."
                return
        self.note = "My memory file was broken and there was no good copy, so I started a new one. The broken file is kept."

    def _all(self, sql, *a):
        with self.lock:
            return [dict(r) for r in self.db.execute(sql, a)]

    def _run(self, sql, *a):
        with self.lock, self.db:
            return self.db.execute(sql, a)

    # facts
    def remember(self, text: str, about: str = "other") -> int:
        text = " ".join(text.split())[:500]
        about = about if about in ABOUT else "other"
        for f in self.facts():
            if f["text"].lower() == text.lower():
                return f["id"]
        return self._run("INSERT INTO facts(text,about,at) VALUES(?,?,?)", text, about, time.time()).lastrowid

    def facts(self):
        return self._all("SELECT * FROM facts ORDER BY id")

    def fact(self, i):
        return next(iter(self._all("SELECT * FROM facts WHERE id=?", i)), None)

    def forget(self, i) -> bool:
        return self._run("DELETE FROM facts WHERE id=?", i).rowcount > 0

    def search(self, query: str, limit: int = 12):
        want = set(_WORDS.findall(query.lower())) - _SKIP
        def score(f):
            have = set(_WORDS.findall(f["text"].lower())) | {f["about"]}
            return sum(any(h == w or (len(w) > 3 and h.startswith(w[:-1])) for h in have) for w in want)
        hits = [(score(f), f["id"], f) for f in self.facts()]
        return [f for s, _, f in sorted(hits, key=lambda x: x[:2], reverse=True) if s][:limit]

    def for_brain(self, text: str, limit: int = 60):
        """Every fact while there are few. Later: the ones that fit the question, then the newest."""
        facts = self.facts()
        if len(facts) <= limit:
            return facts
        best = self.search(text, limit // 2)
        ids = {f["id"] for f in best}
        return best + [f for f in reversed(facts) if f["id"] not in ids][:limit - len(best)]

    # orders
    def add_order(self, text: str, at_time: str | None = None, repeat: str = "always", day: str | None = None) -> int:
        text, on = " ".join(text.split())[:500], None
        if at_time:
            m = re.fullmatch(r"([01]?\d|2[0-3]):([0-5]\d)", at_time.strip())
            if not m:
                raise ValueError("I need the time as hours and minutes, like 22:00.")
            at_time = f"{int(m[1]):02d}:{m[2]}"
            repeat = "once" if repeat == "once" or day else "daily"
            if day:
                on = date.fromisoformat(str(day).strip()[:10])
                if datetime.fromisoformat(f"{on}T{at_time}") < datetime.now() - timedelta(minutes=1):
                    raise ValueError("That moment is already over.")
        else:
            at_time, repeat = None, "always"
        return self._run("INSERT INTO orders(text,time,repeat,at,day) VALUES(?,?,?,?,?)", text, at_time, repeat, time.time(), on and on.isoformat()).lastrowid

    def orders(self):
        return self._all("SELECT * FROM orders ORDER BY id")

    def order(self, i):
        return next(iter(self._all("SELECT * FROM orders WHERE id=?", i)), None)

    def cancel_order(self, i) -> bool:
        return self._run("DELETE FROM orders WHERE id=?", i).rowcount > 0

    def due(self, now: datetime | None = None):
        """Timed orders whose moment has come. Each is given out once per day, late ones included."""
        now = now or datetime.now()
        out = []
        for o in self.orders():
            if not o["time"]:
                continue
            h, m = map(int, o["time"].split(":"))
            moment = now.replace(hour=h, minute=m, second=0, microsecond=0)
            if o["day"]:
                moment = datetime.fromisoformat(f"{o['day']}T{o['time']}")
                if moment > now:
                    continue
            elif moment > now:  # today's is still to come, so yesterday's is the last one
                moment -= timedelta(days=1)
            day = moment.date().isoformat()
            if o["at"] > moment.timestamp() or (o["last"] or "") >= day:
                continue
            o["late"] = (now - moment) > timedelta(minutes=5)
            o["moment"] = moment
            if o["repeat"] == "once":
                self.cancel_order(o["id"])
            else:
                self._run("UPDATE orders SET last=? WHERE id=?", day, o["id"])
            out.append(o)
        return out

    def next_order(self, now: datetime | None = None):
        """The reminder that comes next, with its moment, or None."""
        now, out = now or datetime.now(), []
        for o in self.orders():
            if o["time"]:
                moment = datetime.fromisoformat(f"{o['day'] or now.date()}T{o['time']}")
                out.append({**o, "moment": moment + timedelta(days=1) if moment <= now and not o["day"] else moment})
        return min((o for o in out if o["moment"] > now), key=lambda o: o["moment"], default=None)

    # talk
    def say(self, who: str, text: str) -> dict:
        at = time.time()
        i = self._run("INSERT INTO talk(who,text,at) VALUES(?,?,?)", who, text, at).lastrowid
        self._run("DELETE FROM talk WHERE id<=?", i - 2000)
        return {"id": i, "who": who, "text": text, "at": at}

    def talk(self, limit=80):
        return self._all("SELECT * FROM talk ORDER BY id DESC LIMIT ?", limit)[::-1]

    def clear_talk(self):
        self._run("DELETE FROM talk")
        self._run("DELETE FROM asked")

    # what is asked often, so that it can be quick or even ready the next time
    def asked(self, text: str, words: str, jobs: list, seconds: float, said: str = "", before: str = ""):
        """text: the message in plain small letters. words: as it was written. jobs: how it was split. before: the message before this one."""
        now, old = time.time(), self.known(text)
        hours = ((old["hours"] if old else []) + [datetime.now().hour])[-30:]
        self._run("INSERT OR REPLACE INTO asked VALUES(?,?,?,?,?,?,?,?,?,?)", text, words, json.dumps(jobs), (old["times"] if old else 0) + 1, now, json.dumps(hours),
                  round(seconds, 1), said or None, now if said else None, json.dumps(((old["before"] if old else []) + [before])[-10:]))
        self._run("DELETE FROM asked WHERE last<?", now - 60 * 86400)

    @staticmethod
    def _asked_row(r):
        return {**r, "jobs": [(n, a) for n, a in json.loads(r["jobs"])], "hours": json.loads(r["hours"]), "before": json.loads(r["before"] or "[]")}

    def known(self, text: str):
        return next((self._asked_row(r) for r in self._all("SELECT * FROM asked WHERE text=?", text)), None)

    def often(self, times=2, days=14):
        return [self._asked_row(r) for r in self._all("SELECT * FROM asked WHERE times>=? AND last>? ORDER BY times DESC, last DESC LIMIT 40", times, time.time() - days * 86400)]

    def ready(self, text: str, said: str):
        """An answer that was prepared while nobody asked."""
        self._run("UPDATE asked SET said=?, said_at=? WHERE text=?", said, time.time(), text)

    # tools
    def add_tool(self, name: str, recipe: dict, seconds: float, before: float) -> int:
        return self._run("INSERT INTO tools(name,recipe,kept,uses,seconds,before,bad,at) VALUES(?,?,0,0,?,?,0,?)", name, json.dumps(recipe), seconds, before, time.time()).lastrowid

    def tools(self, kept=1):
        """kept: 1 those he may use, 0 those that wait for a yes, None all of them, also the ones the Monarch did not want."""
        return [{**r, "recipe": json.loads(r["recipe"])} for r in self._all("SELECT * FROM tools WHERE ? IS NULL OR kept=? ORDER BY uses DESC, id", kept, kept)]

    def tool(self, i):
        return next(({**r, "recipe": json.loads(r["recipe"])} for r in self._all("SELECT * FROM tools WHERE id=?", i)), None)

    def change_tool(self, i, **change):
        self._run(f"UPDATE tools SET {', '.join(k + '=?' for k in change)} WHERE id=?", *change.values(), i)

    def drop_tool(self, i) -> bool:
        return self._run("DELETE FROM tools WHERE id=?", i).rowcount > 0

    # backups
    def backup(self) -> Path:
        dest = paths.sub("backups") / f"memory-{datetime.now():%Y%m%d-%H%M%S}.db"
        tmp = dest.with_suffix(".tmp")
        tmp.unlink(missing_ok=True)
        with self.lock:
            out = sqlite3.connect(tmp)
            try:
                self.db.backup(out)
            finally:
                out.close()
        tmp.replace(dest)
        for old in backups()[KEEP_BACKUPS:]:
            old.unlink(missing_ok=True)
        return dest

    def backup_today(self):
        if not any(date.fromtimestamp(b.stat().st_mtime) == date.today() for b in backups()):
            self.backup()

    def restore(self) -> str:
        """Bring back the newest good copy. The present memory is kept aside first."""
        good = next((b for b in backups() if healthy(b)), None)
        if not good:
            raise RuntimeError("I have no good copy to bring back.")
        with self.lock:
            self.db.close()
            if self.path.exists():
                self.path.replace(self.path.with_name(f"memory-before-restore-{int(time.time())}.db"))
            self.path.write_bytes(good.read_bytes())
            self._open()
        return datetime.fromtimestamp(good.stat().st_mtime).strftime("%d %b, %H:%M")

    def close(self):
        with self.lock:
            self.db.close()
