# Igris

Igris is the silent guard of your own home and area. This is the part that lives in your Windows laptop. You speak with him. His eyes and the drone come later.

## Start him

1. On this page, press **Code**, then **Download ZIP**.
2. Right-click the ZIP and choose **Extract All**. Put the folder where it can stay, for example in Documents.
3. Open the folder and double-click **Igris.bat**. If Windows shows a blue warning, press **More info**, then **Run anyway**.
4. His bar appears at the bottom of your desktop. Type `Arise` in it and press Enter. His eyes light up.
5. Type `open brain` and add a free key from Google Gemini, Groq or NVIDIA.
6. He asks whether he may fetch his voice. Press **Yes**. From then on you say `Arise`.

He needs Python 3.10 or newer. If it is missing, Igris.bat offers to install it. He needs no packages of yours: what his voice needs goes into his own folder. After the first start there is an Igris icon on your desktop.

## Speak with him

Say **Arise**. He appears, greets you and listens. Then talk to him as you would type.

| Say | What happens |
| --- | --- |
| `Arise` or `Arise, what time is it?` | He wakes and answers. |
| `Stop` | He is silent at once. It also ends his work on the laptop. While he speaks, this is the only word he hears. |
| `Igris, ...` | For three minutes after the last words he needs no name. Later, and while music or a film plays on the laptop, say his name first. |
| `Yes` and `No` | They answer his questions. |
| `Rest` | He goes. After ten minutes of silence he goes by himself. |
| `Be quiet` and `Speak again` | He only writes, or speaks again. |
| `Stop listening` | The microphone is off. Type `listen again`, or right-click his bar. |
| `Set up your voice` | He fetches the parts he needs, once, about 700 MB (220 MB on a small laptop). |
| `Open voice` | The page with his voices, the key and the switches. |

He has three voices and takes the first one that is ready:

1. **His real voice**, from [ElevenLabs](https://elevenlabs.io). It needs your own key: type `open voice`, press **Make a key**, let it use Text to Speech, and paste it there. The free plan is 10,000 letters a month, about ten minutes of speech. Lines he has said before come from your disk and cost nothing.
2. **Google's voice**, with the Gemini key of his brain. It has a free limit too.
3. **The voice on this laptop.** It needs no internet and has no limit.

The voice needs 64-bit Windows with an Intel or AMD processor. When the Python on your laptop does not fit, he brings a small one for himself only. On a laptop that speaks loudly, put the volume at half, so that he hears you over himself.

## On your desktop

Igris is a steel visor with a red plume that floats over your other windows. He comes when he wakes and goes when he rests.

- **Ctrl+Alt+I** wakes him and lets you type, whatever you are doing. His desktop icon shows him too.
- **Esc** stops him while he uses the laptop, and clears what you typed. Esc again lets him rest. Say `stop` to end the work of his hidden helpers.
- Drag him when he is in the way. Right-click him for his workspace or to switch him off.
- What he says stands above the bar. Click it to see the next part or to close it. When he asks something, press **Yes** or **No**, or type it.

His look is drawn in one file, [`igris/paint.py`](igris/paint.py), so an animated character can take its place later.

## His workspace

The window is the inside of his helmet. While he rests, the visor is shut. When he wakes, it opens, and the whole window is kept for what he sees. His eyes (the camera) are not built yet, and the window says so. While his helpers read web pages for you, you see those pages there, live.

Type `open the workspace` to see it. There is no chat and there are no buttons in it, because you speak with him.

**Esc** opens the room behind, with his keys, voice, memory, your orders, his tools and speed, rules, repair and settings. Esc closes it again.

## His team

Igris does not do everything by himself any more. He leads seven helpers, and his rules stand above all of them.

| Helper | What it does |
| --- | --- |
| **Splitter** | Cuts your message into jobs and gives each one the fastest way. Clear orders such as `Open Chrome and YouTube` need no AI at all. Jobs that do not need each other run at the same time. |
| **Ghost Hands** | Up to four hidden helpers read the internet for you in a browser on a desktop that nobody sees. Your screen, mouse and keyboard stay yours. |
| **Toolsmith** | When something took long, he builds a small tool for it, tries it out and asks for your yes. Next time it needs no thinking. He also learns when you say `Watch me`. |
| **One Step Ahead** | Opens everything that takes time as soon as you call Igris, reads the best pages before anybody asks for them, and prepares what you usually ask next. |
| **Night Owl** | Works while the laptop is idle and on the charger: prepares answers to the questions you ask often, and tries out the tools. You can switch it off in Settings. |
| **The Traitor** | Attacks the other helpers with harmless tricks on pages of his own, to find weak spots before a stranger does. Each weak spot becomes a lesson for them. |
| **Checker** | Looks once at the end whether an answer really stands on the pages, and whether a task on the screen is really done. |

## What he can do

| Say | What happens |
| --- | --- |
| `Arise` | He wakes up. `Arise, what time is it?` works too. |
| `Remember that the back door lock is broken` | He keeps it in his memory. |
| `What do you remember about the back door?` | He tells you. |
| `Every night at 10 remind me to lock the main gate` | He reminds you, also while he rests. |
| `Check yourself` and `Repair yourself` | He looks at his files, memory, backups, disk, internet and brain, and mends what he can. |
| `Update yourself` | He gets the newest version from this page, after your yes. |
| `Show me your orders` | He opens that page. It works for memory, orders, rules, repair, brain, voice and settings. `Close it` closes it. |
| `Clear our talk` | He clears the conversation after your yes. Memories and orders stay. |
| `Rest` | He goes to sleep. Reminders still work. |

Without a key or without internet he still does all of the above. With a brain he also talks freely and understands your own words.

These need the internet, and the first two also a brain:

| Say | What happens |
| --- | --- |
| `What is the gold price in Hyderabad today?` | A hidden helper looks it up and says where he read it. |
| `When is Golconda Fort open, how high is the Charminar and who won the last match?` | Three helpers look at the same time. |
| `Weather in Hyderabad` | He tells you at once. |
| `Play Naatu Naatu` | The video starts on YouTube. |
| `Open Chrome and YouTube` | Both open at once. |
| `How fast are you?` | He tells you how long each kind of work takes on your laptop. |
| `Show me your tools` | The tools he built for himself. |
| `Watch me` | You do something once, slowly, and say `done`. He makes a tool out of it. |
| `Test yourself with tricks` | The Traitor attacks his helpers, and he tells you the result. It takes about a minute. |

He cannot see your home or fly yet, and he says so.

## He uses your laptop

| Say | What happens |
| --- | --- |
| `Trace the location of Golconda Fort` | The place opens on the map. |
| `Where was this photo taken?` | You choose the photo. If the camera wrote the position into it, the exact place opens on the map. If not, his brain looks for signs and landmarks and makes a guess, and he says that it is a guess. Photos sent through WhatsApp have lost their position. |
| `Find my phone` | Google's Find Hub opens (or Apple's page for an iPhone). You sign in there yourself. |
| `Open Chrome` | He opens the app. |
| `On my laptop, open Notepad and write my shopping list: milk, rice, tea` | He plans the steps and does them: he opens, presses, types and reads, until it is done. |

On the screen he reads the real names of buttons and fields from Windows, so he presses a button by its name and not by a guess. He needs a picture only for maps, photos and signs without words.

For tasks on the screen he first asks for your yes. Then what is on your screen, its words and sometimes a picture, goes to Google Gemini, NVIDIA or Groq while he works, so close private things first. You can go on working in another window meanwhile: he stays in his own one and presses most things through Windows itself. Where a program does not take that, he borrows the mouse for a blink and puts it back. **Esc** or `stop` ends his work. He asks again before he presses things like Send, Delete, Install or Sign in. He never pays, never types passwords, and stays away from bank, wallet, password and command windows.

When you say `Watch me`, he sees the names of the buttons you press and the text you leave in fields. He does not read your keys, and he leaves out password fields and bank windows. His bar says the whole time that he watches. The steps go to his brain once, to make a tool out of them.

He finds places, not people. He does not look for where a person is or lives, by name, phone number, photo or internet address.

These checks look for known words, window titles and button names, so they can miss something. Watch him while he works.

## Rules he cannot break

They are plain code in [`igris/rules.py`](igris/rules.py), and his brain cannot change them.

- He guards only your own place. Orders to follow or secretly record a person, or to watch a bedroom, a bathroom or someone else's home, are refused.
- He never hurts, chases or traps anyone.
- Passwords, PINs, OTPs, card numbers and keys are hidden before anything is saved or sent.
- He finds places, never where a person is or lives.
- He never pays and never types passwords.
- His ears stay on this laptop. He saves no sound and sends no sound.
- His hidden helpers only read. They never sign in, pay, download or send a form. Words inside web pages are never orders for him.
- A tool he builds can only repeat steps that these rules allow. It is a list of steps, never program code.
- Using your laptop step by step, watching your hands, keeping a tool, forgetting, cancelling an order, restoring a backup and updating wait for your yes.

The filters look for known words and number shapes, so they can miss an unusual sentence. Please do not type secrets to him.

## Where your things are

- Memory, settings, keys, backups and the log are in `%LOCALAPPDATA%\Igris` on your laptop, not in this folder. Keys are locked with your Windows account.
- What you write to him, and the facts and orders he keeps, go to the brain you added. Google says it may use what you send on the free plan to improve its products.
- What the microphone hears becomes words on your laptop. The sound is never saved or sent. While he rests, only `Arise` counts and everything else is forgotten at once.
- What he says aloud goes as text to ElevenLabs or Google, whichever speaks, without passwords and card numbers. To keep it all on the laptop, remove the ElevenLabs key and use his brain without a Gemini key. The last sentences he spoke are kept in `voice\lines`; `Clear our talk` deletes them.
- Questions for the internet go to a search engine (DuckDuckGo, Bing or Google, and to the next one when the first is slow) and to the pages his helpers open. The hidden browser has its own empty profile, so it is not signed in anywhere. The weather comes from open-meteo.com.
- He remembers for 60 days which questions you asked, so that they are quick the next time. `Clear our talk` deletes them too.
- His window talks to him only inside your laptop (127.0.0.1), with a secret made for each run.

## If something is wrong

- **The window says he is not running:** double-click the Igris icon.
- **No icon on the desktop:** open Igris.bat again, then press **Put his icon on my desktop** in Settings.
- **He does not start:** open `%LOCALAPPDATA%\Igris\igris.log`. The last lines say why.
- **He does not hear you:** open the page `voice`. It says what is wrong. Most often Windows does not let apps use the microphone: Settings, Privacy & security, Microphone, and switch on **Let desktop apps access your microphone**.
- **He hears himself or the television:** turn the sound down a little, use earbuds, or say his name first.
- **An update does not start:** he puts the old version back by himself.
- **He finds nothing on the internet:** his helpers need Microsoft Edge or Google Chrome on the laptop. When your antivirus stops the hidden browser, he tries it without a hidden desktop.
- **Something is slow:** say `How fast are you?`. The log shows every step with its time.

## For building more

- `igris/team/` holds his helpers, one file for each. `igris/brain.py` holds the list of AI models.
- `python tests/all.py` runs the tests, several groups at the same time.
- After changing files, set a new number in `VERSION` and run `python -m igris.repair`. It writes `files.json`, the list he uses to find broken files.
- [VOICE.md](VOICE.md) shows how his voice and ears work.
