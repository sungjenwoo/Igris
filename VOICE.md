# Where the voice part plugs in

Put the voice in one new file, `igris/voice.py`, with one function, `start(igris)`. Igris loads it by himself when he starts. If it fails, he still works without it.

```python
import threading

def start(igris):
    threading.Thread(target=ears, args=(igris,), daemon=True).start()
    threading.Thread(target=mouth, args=(igris,), daemon=True).start()

def ears(igris):
    while not igris.stopping.is_set():
        text = ...            # listen, and turn speech into words
        igris.hear(text)      # "Arise" wakes him, and the rest works as when you type

def mouth(igris):
    q = igris.listen()
    while not igris.stopping.is_set():
        kind, data = q.get()
        if kind == "talk" and data["who"] in ("igris", "reminder"):
            ...               # say data["text"] aloud
```

- When your file loads without an error, the bar and the visor say "Say Arise" in place of "Type Arise", and the bar says "Listening".
- `igris.hear("Arise")` brings his bar onto the desktop with his greeting. It does not take the keyboard away from what you are doing.
- You can test without a microphone: type in his bar and press Enter. It goes through the same `igris.hear(text)`.
- Everything can be reached by voice: "show me your orders", "open settings", "close it", "yes", "no", "rest", "check yourself", "update yourself".
- When you ask several things at once, the answers that are ready early also come as `kind == "part"` with the words in `data`. The last `"talk"` then has `data["new"]`, which is only what was not shown yet. To speak as early as possible, say every part, and at the end say `data.get("new", data["text"])`. This is optional.
- While you still listen, call `igris.hearing("open chr")` with the words so far. They appear live in his bar on the desktop. This is optional.
- `igris.awake` is True after Arise and False while he rests.
- Do not listen while he is speaking, or he will hear himself.
- Files you add stay in place when Igris updates himself.
