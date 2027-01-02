# His voice and ears

Everything about sound is in `igris/voice/`.

| File | What it does |
| --- | --- |
| `__init__.py` | Igris's side. Decides which words were meant for him, and what is said aloud. |
| `box.py` | A process of its own that does the work with sound. When it falls, Igris goes on and starts it again. |
| `ears.py` | Turns sound into words, and takes his own voice out of the microphone. |
| `mouth.py` | His three voices and the stock of lines he has said before. |
| `effect.py` | The sound of the shadow on top of each voice: deeper chest, ghost whisper, echo. |
| `sound.py` | Microphone, speaker and loudness of Windows. |
| `words.py` | "Arise", his name, yes and no, times and place names, and how numbers are said aloud. |
| `fetch.py` | Brings the parts onto the laptop, each one checked by its fingerprint. |

## How he hears

- All hearing happens on the laptop, without internet. Nothing that the microphone hears is saved or sent as sound. The words of an order go to his brain, as when you type.
- While he rests, only "Arise" counts. Two small programs listen for it, and a word that is only close to it needs both.
- For three minutes after the last words he needs no name. After that, and always while the laptop plays sound, say "Igris" first.
- "Stop" ends what he is saying. After ten minutes of silence he rests.

## His voices

He takes the first one that is ready:

1. The voice "Igris" from ElevenLabs, with the key of the account that made it.
2. Google's voice Algenib, with the Gemini key of his brain.
3. A voice on the laptop that needs no internet.

## For building more

- An animated character can use `igris.speech.talking` (True while he speaks), `igris.awake`, `igris.ear` (what the bar says while he listens) and the events of `igris.listen()`: `"hearing"` has the words so far, `"talk"` what was said, `"state"` that something changed.
- Without `igris/voice/` he works as before, by typing.
- He uses the microphone and the speaker that Windows has as its own choice, so earbuds work as soon as Windows uses them.
- `python -m unittest tests.test_voice` tests the rules. The parts that need sound want numpy and are left out without it. `python tests/voice.py parts` tries the real voice on a Windows computer, and [`voice.yml`](.github/workflows/voice.yml) also talks with the running Igris through a sound cable.
