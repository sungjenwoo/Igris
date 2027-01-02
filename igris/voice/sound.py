"""The microphone and the speaker. Windows gives both through winmm, so no extra package is needed.

Mic(...).read() gives pieces of 32 ms, one voice, 16000 numbers a second. Out(...).write() takes 40 ms, left and right.
Speaker lays the pieces he says over each other, so that the echo of one runs into the next.
"""
import ctypes
import logging
import sys
import threading
import time

import numpy as np

log = logging.getLogger("igris")
RATE, HEAR = 24000, 16000
BLOCK, WINDOW = 960, 512


class NoSound(Exception):
    """There is no microphone or no speaker, or Windows does not give it. The message says it in simple words."""


class Speaker:
    """Plays what he says. out: makes the thing that the sound goes into."""
    def __init__(self, out, on_change=lambda speaking: None, on_play=lambda block: None):
        self.out, self.on_change, self.on_play = out, on_change, on_play
        self.sounds, self.at, self.words_end, self.talking = [], 0, 0, False
        self.more, self.closing, self.why = threading.Condition(), False, ""
        threading.Thread(target=self._run, daemon=True).start()

    def add(self, y, lead, tail, gap=.28):
        """y: left and right. lead, tail: samples without words at both ends. The words start gap seconds after the last words."""
        with self.more:
            start = self.at if not self.sounds and self.at >= self.words_end else max(self.at, self.words_end + int(gap * RATE) - lead)
            self.words_end = start + len(y) - tail
            self.sounds.append((start, y))
            self.more.notify_all()

    def stop(self):
        with self.more:
            self.sounds, self.words_end, self.cut = [], 0, True
            self.more.notify_all()

    cut = False

    def busy(self):
        """Does he still have words to say?"""
        return bool(self.sounds) and self.at < self.words_end

    def _change(self, on):
        if on != self.talking:
            self.talking = on
            try:
                self.on_change(on)
            except Exception:
                log.exception("speaker")

    def _mix(self):
        block = np.zeros((BLOCK, 2), np.int32)
        for start, y in self.sounds:
            a, b = max(0, self.at - start), min(len(y), self.at - start + BLOCK)
            if b > a:
                block[a + start - self.at:b + start - self.at] += y[a:b]
        self.at += BLOCK
        self.sounds = [(s, y) for s, y in self.sounds if s + len(y) > self.at]
        return np.clip(block, -32768, 32767).astype("<i2").tobytes()

    def _run(self):
        dev, idle = None, 0.0
        while not self.closing:
            with self.more:
                if self.cut:
                    self.cut = False
                    if dev:
                        dev.stop()
                if not self.sounds:
                    self._change(False)
                    if dev and time.time() - idle > 2:  # let go of it, so that earbuds that come later are used
                        dev.close()
                        dev = None
                    self.more.wait(.5 if dev else 30)
                    if not self.sounds:
                        continue
            try:
                if not dev:
                    dev, self.why = self.out(), ""
            except NoSound as e:
                self.why = str(e)
                log.info("speaker: %s", e)
                with self.more:
                    self.sounds, self.words_end = [], 0
                continue
            with self.more:
                block, idle = self._mix() if self.sounds else None, time.time()
                talk = self.at - BLOCK < self.words_end
            if block:
                if talk:
                    self._change(True)
                try:
                    self.on_play(block)
                    dev.write(block)
                except NoSound as e:  # the earbuds are gone: go on with the next device
                    log.info("speaker: %s", e)
                    dev.close()
                    dev = None
                if not talk:
                    self._change(False)
        if dev:
            dev.close()


if sys.platform == "win32":
    from ctypes import wintypes as w

    MM, K = ctypes.WinDLL("winmm"), ctypes.WinDLL("kernel32", use_last_error=True)
    MAPPER = ctypes.c_size_t(0xFFFFFFFF)
    V, D = ctypes.c_void_p, w.DWORD

    class Format(ctypes.Structure):
        _pack_ = 1
        _fields_ = [("tag", w.WORD), ("many", w.WORD), ("rate", D), ("bytes", D), ("block", w.WORD), ("bits", w.WORD), ("more", w.WORD)]

    class Head(ctypes.Structure):
        pass
    Head._fields_ = [("data", V), ("size", D), ("got", D), ("user", ctypes.c_size_t), ("flags", D), ("loops", D), ("next", V), ("rest", ctypes.c_size_t)]

    PH = ctypes.POINTER(Head)
    for name, args in (("Open", [ctypes.POINTER(V), ctypes.c_size_t, ctypes.POINTER(Format), ctypes.c_size_t, ctypes.c_size_t, D]), ("PrepareHeader", [V, PH, w.UINT]),
                       ("UnprepareHeader", [V, PH, w.UINT]), ("Reset", [V]), ("Close", [V]), ("Message", [V, w.UINT, ctypes.c_size_t, ctypes.c_size_t])):
        for kind in ("waveIn", "waveOut"):
            f = getattr(MM, kind + name)
            f.argtypes, f.restype = args, w.UINT
    MM.waveOutWrite.argtypes, MM.waveInAddBuffer.argtypes, MM.waveInStart.argtypes = [V, PH, w.UINT], [V, PH, w.UINT], [V]
    K.CreateEventW.restype, K.CreateEventW.argtypes = w.HANDLE, [V, w.BOOL, w.BOOL, w.LPCWSTR]
    K.WaitForSingleObject.argtypes, K.CloseHandle.argtypes = [w.HANDLE, D], [w.HANDLE]

    def device(kind):
        """(how many there are, which one Windows uses now)"""
        many, best, flags = getattr(MM, kind + "GetNumDevs")(), D(0xFFFFFFFF), D()
        getattr(MM, kind + "Message")(V(MAPPER.value), 0x2015, ctypes.addressof(best), ctypes.addressof(flags))
        return many, best.value

    class _Wave:
        DONE, QUEUED = 1, 0x10

        def __init__(self, kind, rate, many, size, count, what):
            self.kind, self.open, self.event = kind, False, K.CreateEventW(None, False, False, None)
            self.h, f = V(), Format(1, many, rate, rate * many * 2, many * 2, 16, 0)
            code = self._do("Open", ctypes.byref(self.h), MAPPER.value, ctypes.byref(f), self.event, 0, 0x50000)
            if code:
                K.CloseHandle(self.event)
                raise NoSound(f"I found no {what}" if not device(kind)[0] else f"Windows did not give me the {what} ({code})")
            self.open, self.heads, self.room, self.size = True, [], [], size
            for _ in range(count):
                b = ctypes.create_string_buffer(size)
                x = Head(ctypes.addressof(b), size)
                self._do("PrepareHeader", self.h, ctypes.byref(x), ctypes.sizeof(Head))
                self.room.append(b)
                self.heads.append(x)
            self.i = 0

        def _do(self, name, *a):
            return getattr(MM, self.kind + name)(*a)

        def _wait(self, head, seconds):
            end = time.time() + seconds
            while not head.flags & self.DONE and head.flags & self.QUEUED:
                if time.time() > end:
                    return False
                K.WaitForSingleObject(self.event, 50)
            return True

        def close(self):
            if self.open:
                self.open = False
                self._do("Reset", self.h)
                for x in self.heads:
                    self._do("UnprepareHeader", self.h, ctypes.byref(x), ctypes.sizeof(Head))
                self._do("Close", self.h)
                K.CloseHandle(self.event)

    class Out(_Wave):
        """Takes blocks of 40 ms and waits while five of them are still to be played."""
        def __init__(self):
            super().__init__("waveOut", RATE, 2, BLOCK * 4, 5, "speaker")

        def write(self, block):
            x = self.heads[self.i]
            if not self._wait(x, 3):
                raise NoSound("the speaker does not go on")
            ctypes.memmove(self.room[self.i], block, len(block))
            x.size, x.flags = len(block), x.flags & ~self.DONE
            code = MM.waveOutWrite(self.h, ctypes.byref(x), ctypes.sizeof(Head))
            if code:
                raise NoSound(f"the speaker is gone ({code})")
            self.i = (self.i + 1) % len(self.heads)

        def stop(self):
            self._do("Reset", self.h)
            self.i = 0

    class Mic(_Wave):
        """Gives pieces of 32 ms. It changes by itself when Windows uses another microphone."""
        def __init__(self):
            super().__init__("waveIn", HEAR, 1, WINDOW * 2, 96, "microphone")  # three seconds of room, for a moment when the laptop is busy
            self.uses, self.looked = device("waveIn"), time.time()
            for x in self.heads:
                MM.waveInAddBuffer(self.h, ctypes.byref(x), ctypes.sizeof(Head))
            MM.waveInStart(self.h)

        def read(self):
            x = self.heads[self.i]
            if not self._wait(x, 2):
                raise NoSound("the microphone is gone")
            data = ctypes.string_at(self.room[self.i], x.got)
            x.flags &= ~self.DONE
            if MM.waveInAddBuffer(self.h, ctypes.byref(x), ctypes.sizeof(Head)):
                raise NoSound("the microphone is gone")
            self.i = (self.i + 1) % len(self.heads)
            if time.time() - self.looked > 3:
                self.looked = time.time()
                if device("waveIn") != self.uses:
                    raise NoSound("another microphone is there")
            return np.frombuffer(data, "<i2")

    def blocked():
        """Why Windows gives no microphone, or ''."""
        import winreg
        base = r"Software\Microsoft\Windows\CurrentVersion\CapabilityAccessManager\ConsentStore\microphone"
        for root, path in ((winreg.HKEY_LOCAL_MACHINE, base), (winreg.HKEY_CURRENT_USER, base), (winreg.HKEY_CURRENT_USER, base + r"\NonPackaged")):
            try:
                with winreg.OpenKey(root, path) as k:
                    if winreg.QueryValueEx(k, "Value")[0] == "Deny":
                        return "Windows does not let apps use the microphone. Open the Windows settings, Privacy and security, Microphone, and switch on all three"
            except OSError:
                pass
        return ""

    class Meter:
        """How loud the laptop itself is at this moment: music, a video, a call. It reads only the level, never the sound."""
        def __init__(self):
            ole = ctypes.OleDLL("ole32")
            ole.CoInitializeEx.argtypes = [V, D]
            try:
                ole.CoInitializeEx(None, 0)
            except OSError:
                pass

            def guid(s):
                b = (ctypes.c_byte * 16)()
                ole.CLSIDFromString(ctypes.c_wchar_p(s), ctypes.byref(b))
                return b
            self.guid, many = guid, V()
            ole.CoCreateInstance(ctypes.byref(guid("{BCDE0395-E52F-467C-8E3D-C4579291692E}")), None, 23, ctypes.byref(guid("{A95664D2-9614-4F35-A746-DE8DB63617E6}")), ctypes.byref(many))
            self.many, self.meter, self.since = many, None, 0.0

        @staticmethod
        def _call(thing, n, kinds, *a):
            table = ctypes.cast(ctypes.cast(thing, ctypes.POINTER(V))[0], ctypes.POINTER(V))
            return ctypes.WINFUNCTYPE(ctypes.HRESULT, V, *kinds)(table[n])(thing, *a)

        def _free(self, thing):
            if thing:
                table = ctypes.cast(ctypes.cast(thing, ctypes.POINTER(V))[0], ctypes.POINTER(V))
                ctypes.WINFUNCTYPE(ctypes.c_ulong, V)(table[2])(thing)

        def level(self):
            """0.0 to 1.0"""
            try:
                if time.time() - self.since > 5:  # the speaker may have changed
                    self._free(self.meter)
                    self.meter, self.since, dev, meter = None, time.time(), V(), V()
                    self._call(self.many, 4, (ctypes.c_int, ctypes.c_int, V), 0, 1, ctypes.byref(dev))
                    try:
                        self._call(dev, 3, (V, D, V, V), ctypes.byref(self.guid("{C02216F6-8C67-4B5B-9D00-D008E73E0064}")), 23, None, ctypes.byref(meter))
                    finally:
                        self._free(dev)
                    self.meter = meter
                peak = ctypes.c_float()
                if self.meter:
                    self._call(self.meter, 3, (V,), ctypes.byref(peak))
                return peak.value
            except OSError:
                return 0.0
else:
    def Out():
        raise NoSound("I can speak only on Windows")

    def Mic():
        raise NoSound("I can listen only on Windows")

    def blocked():
        return ""

    class Meter:
        def level(self):
            return 0.0
