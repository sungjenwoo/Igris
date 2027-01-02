"""The sound of Igris: a bigger chest, a tone one octave below, a ghost that breathes the same words on both sides, and
an echo that comes before the word. Chosen by the Monarch by ear. Only numpy is needed.

wear(x, rate) takes one voice, loud or quiet, and gives back left and right as 16-bit sound.
"""
import numpy as np

CHEST, BELOW, GHOST, ECHO, BEFORE, BASS = .35, .30, .10, .10, .05, 4  # how much of each, BASS in dB
LOUD, LEAD, TAIL = -18.5, .5, 1.8    # loudness in dB, seconds before the first word and after the last


def rms(x):
    return float(np.sqrt((x ** 2).mean())) + 1e-9


def _size(n):
    """The next length that is quick to work with."""
    return min(m << max(0, int(np.ceil(np.log2(n / m)))) for m in (4, 5, 6, 7))


def shape(x, rate, *curves):
    """Give x other tones. curves are functions of the frequency in Hz."""
    n = _size(len(x) + rate // 4)
    f = np.fft.rfftfreq(n, 1 / rate)
    z = np.fft.rfft(x, n)
    for c in curves:
        z *= c(f, rate)
    return np.fft.irfft(z, n)[:len(x)]


def _s(f, rate):
    return np.tan(np.pi * np.minimum(f, rate * .4999) / rate)


def below(at):
    def c(f, rate):
        s = 1j * _s(f, rate) / _s(at, rate)
        return 1 / (s * s + np.sqrt(2) * s + 1)
    return c


def above(at):
    def c(f, rate):
        s = 1j * _s(f, rate) / _s(at, rate)
        return s * s / (s * s + np.sqrt(2) * s + 1)
    return c


def between(lo, hi):
    def c(f, rate):
        a, b, s = _s(lo, rate), _s(min(hi, rate * .49), rate), 1j * np.maximum(_s(f, rate), 1e-9)
        s = (s * s + a * b) / (s * (b - a))
        return 1 / (s * s + np.sqrt(2) * s + 1)
    return c


def bass(at, db):
    """More of everything below."""
    def c(f, rate):
        a, s = 10 ** (db / 40), 1j * _s(f, rate) / _s(at, rate)
        return a * (s * s + np.sqrt(2 * a) * s + a) / (a * s * s + np.sqrt(2 * a) * s + 1)
    return c


def tones(points, db):
    """A smooth line through these points: Hz and dB."""
    return lambda f, rate: 10 ** (np.interp(np.log(f + 1), np.log(points), db) / 20)


def rate_to(x, old, new):
    """The same sound with another number of samples a second."""
    if old == new or not len(x):
        return x
    want, pad = int(round(len(x) * new / old)), int(old * .02)
    x = np.concatenate([x, np.zeros(pad)])
    n = _size(len(x))
    m = int(round(n * new / old))
    z, out = np.fft.rfft(x, n), np.zeros(m // 2 + 1, complex)
    k = min(len(z), len(out)) - 1
    out[:k] = z[:k]
    return np.fft.irfft(out, m)[:want] * (m / n)


def faster(x, rate, by):
    """The same voice at another speed. Pieces of 40 ms are laid over each other where they fit best."""
    if abs(by - 1) < .005 or len(x) < rate // 10:
        return x
    w, seek = int(rate * .040) // 2 * 2, int(rate * .011)
    hop, win = w // 2, .5 - .5 * np.cos(2 * np.pi * (np.arange(w) + .5) / w)
    x = np.concatenate([np.zeros(seek), x, np.zeros(w * 2 + seek * 2)])
    count = int((len(x) - w * 2 - seek * 2) / (hop * by))
    out, at = np.zeros((count + 2) * hop), seek
    out[:w] += x[at:at + w] * win
    step, sq = 3, np.concatenate([[0.0], np.cumsum(x ** 2)])
    for i in range(1, count):
        want, near = x[at + hop:at + hop + w], int(i * hop * by) + seek
        lo = near - seek
        piece = x[lo:lo + w + 2 * seek]
        fit = np.correlate(piece[::step], want[::step], "valid")
        e = sq[lo + w:lo + w + len(fit) * step:step][:len(fit)] - sq[lo:lo + len(fit) * step:step][:len(fit)]
        at = lo + int(np.argmax(fit / np.sqrt(e + 1e-9))) * step
        out[i * hop:i * hop + w] += x[at:at + w] * win
    return out[:int((len(x) - w * 2 - seek * 3) / by)]


def deeper(x, rate, half_tones):
    """Like a tape that runs slower, but with the same length."""
    r = 2 ** (half_tones / 12)
    y = faster(rate_to(x, int(rate * r), rate), rate, 1 / r)[:len(x)]
    return np.pad(y, (0, len(x) - len(y)))


def breath(x, rate, seed, wide=9):
    """The same words without a voice, only air."""
    n = int(rate * .02322) // 4 * 4
    hop, win = n // 4, np.hanning(n + 1)[:n]
    y = np.concatenate([np.zeros(n), x, np.zeros(2 * n)])
    at = np.arange(0, len(y) - n, hop)[:, None] + np.arange(n)
    m = np.abs(np.fft.rfft(y[at] * win, axis=1))
    c = np.cumsum(np.pad(m, ((0, 0), (wide // 2 + 1, wide // 2))), axis=1)
    m = (c[:, wide:] - c[:, :-wide]) / wide
    z = np.fft.irfft(m * np.exp(2j * np.pi * np.random.default_rng(seed).random(m.shape)), n, axis=1) * win
    out, k = np.zeros((len(at) + 4) * hop), len(at)
    for j in range(4):  # every fourth piece stands free, so each group is added in one go
        part = z[j::4].reshape(-1)
        out[j * hop:j * hop + len(part)] += part
    return out[n:n + len(x)] / 1.5 if k else x * 0


def hall(x, rate, seconds, seed):
    """Long stone walls."""
    n = int(seconds * rate)
    ir = np.random.default_rng(seed).normal(size=n) * np.exp(-6 * np.arange(n) / rate / seconds)
    ir = shape(ir, rate, between(150, 2200))
    ir[:int(.025 * rate)] = 0
    m = _size(len(x) + n)
    return np.fft.irfft(np.fft.rfft(x, m) * np.fft.rfft(ir / np.sqrt((ir ** 2).sum()), m), m)[:len(x) + n]


def wear(x, rate, speed=1.0):
    """His whole sound around one voice. Returns an array of 16-bit numbers, left and right."""
    x = faster(np.asarray(x, float), rate, speed)
    lead, size = int(LEAD * rate), int(LEAD * rate) + len(x) + int(TAIL * rate)

    def put(y, late=0.0):
        out, p = np.zeros(size), lead + int(late * rate)
        n = min(len(y), size - p)
        out[p:p + n] = y[:n]
        return out

    def same(y):
        return y * (rms(x) / rms(y))

    chest = same(deeper(x, rate, -4))
    under = same(shape(deeper(x, rate, -12), rate, below(420)))
    under = same(shape(np.tanh(6 * under), rate, below(600)))  # overtones, so that small speakers carry it too
    first = np.concatenate([x[::-1], np.zeros(0)])
    back, early = hall(first, rate, 1.0, 5)[::-1], np.zeros(size)
    off = lead + len(x) - len(back)
    back = back[max(0, -off):]
    early[max(0, off):max(0, off) + len(back)] = back[:size - max(0, off)]
    mid = shape(put(x) + CHEST * put(chest, .006) + BELOW * put(under, .010), rate, bass(140, BASS)) + BEFORE * early
    sides = [mid + GHOST * 1.6 * put(same(shape(breath(x, rate, seed), rate, between(700, 7000))), late) + ECHO * put(hall(x, rate, 1.6, seed))
             for seed, late in ((1, .045), (2, .075))]
    y = np.stack(sides, 1)
    y = np.tanh(1.1 * y * (10 ** (LOUD / 20) / rms(y[lead:lead + len(x)]))) / 1.1
    y *= min(1.0, .89 / (np.abs(y).max() + 1e-9))
    return (y * 32767).astype("<i2")
