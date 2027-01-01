# Igris

Igris is the silent guard of your own home and area. This is the part that lives in your Windows laptop. The voice, his eyes and the drone come later.

## Start him

1. On this page, press **Code**, then **Download ZIP**.
2. Right-click the ZIP and choose **Extract All**. Put the folder where it can stay, for example in Documents.
3. Open the folder and double-click **Igris.bat**. If Windows shows a blue warning, press **More info**, then **Run anyway**.
4. His bar appears at the bottom of your desktop. Type `Arise` in it and press Enter. His eyes light up.
5. Type `open brain` and add a free key from Google Gemini, Groq or NVIDIA.

He needs Python 3.10 or newer. If it is missing, Igris.bat offers to install it. He needs no other packages. After the first start there is an Igris icon on your desktop.

## On your desktop

Igris is a steel visor with a red plume that floats over your other windows. He comes when he wakes and goes when he rests.

- **Ctrl+Alt+I** wakes him and lets you type, whatever you are doing. His desktop icon shows him too.
- **Esc** clears what you typed. Esc again lets him rest.
- Drag him when he is in the way. Right-click him for his workspace or to switch him off.
- What he says stands above the bar. Click it to see the next part or to close it. When he asks something, press **Yes** or **No**, or type it.

His look is drawn in one file, [`igris/paint.py`](igris/paint.py), so an animated character can take its place later.

## His workspace

The window is the inside of his helmet. While he rests, the visor is shut. When he wakes, it opens, and the whole window is kept for what he sees. His eyes (the camera) are not built yet, and the window says so.

Type `open the workspace` to see it. There is no chat and there are no buttons in it, because he is made to be used by voice.

**Esc** opens the room behind, with his keys, memory, your orders, rules, repair and settings. Esc closes it again.

## What he can do

| Say | What happens |
| --- | --- |
| `Arise` | He wakes up. `Arise, what time is it?` works too. |
| `Remember that the back door lock is broken` | He keeps it in his memory. |
| `What do you remember about the back door?` | He tells you. |
| `Every night at 10 remind me to lock the main gate` | He reminds you, also while he rests. |
| `Check yourself` and `Repair yourself` | He looks at his files, memory, backups, disk, internet and brain, and mends what he can. |
| `Update yourself` | He gets the newest version from this page, after your yes. |
| `Show me your orders` | He opens that page. It works for memory, orders, rules, repair, brain and settings. `Close it` closes it. |
| `Clear our talk` | He clears the conversation after your yes. Memories and orders stay. |
| `Rest` | He goes to sleep. Reminders still work. |

Without a key or without internet he still does all of the above. With a brain he also talks freely and understands your own words.

He cannot see, hear, speak aloud or fly yet, and he says so.

## Rules he cannot break

They are plain code in [`igris/rules.py`](igris/rules.py), and his brain cannot change them.

- He guards only your own place. Orders to follow or secretly record a person, or to watch a bedroom, a bathroom or someone else's home, are refused.
- He never hurts, chases or traps anyone.
- Passwords, PINs, OTPs, card numbers and keys are hidden before anything is saved or sent.
- Forgetting, cancelling an order, restoring a backup and updating wait for your yes.

The filters look for known words and number shapes, so they can miss an unusual sentence. Please do not type secrets to him.

## Where your things are

- Memory, settings, keys, backups and the log are in `%LOCALAPPDATA%\Igris` on your laptop, not in this folder. Keys are locked with your Windows account.
- What you write to him, and the facts and orders he keeps, go to the brain you added. Google says it may use what you send on the free plan to improve its products.
- His window talks to him only inside your laptop (127.0.0.1), with a secret made for each run.

## If something is wrong

- **The window says he is not running:** double-click the Igris icon.
- **No icon on the desktop:** open Igris.bat again, then press **Put his icon on my desktop** in Settings.
- **He does not start:** open `%LOCALAPPDATA%\Igris\igris.log`. The last lines say why.
- **An update does not start:** he puts the old version back by himself.

## For building more

- `python -m unittest discover tests` runs the tests.
- After changing files, set a new number in `VERSION` and run `python -m igris.repair`. It writes `files.json`, the list he uses to find broken files.
- [VOICE.md](VOICE.md) shows where the voice part plugs in.
