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

- When your file loads without an error, the visor says "Say Arise" in place of "Type Arise".
- You can test without a microphone: type anywhere in the window and press Enter. It goes through the same `igris.hear(text)`.
- Everything can be reached by voice: "show me your orders", "open settings", "close it", "yes", "no", "rest", "check yourself", "update yourself".
- `igris.awake` is True after Arise and False while he rests.
- `mouth` counts as an open window, so a reminder will no longer open the window by itself.
- Do not listen while he is speaking, or he will hear himself.
- Files you add stay in place when Igris updates himself.
