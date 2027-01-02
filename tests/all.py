"""Runs all tests, several groups at the same time, and shows only what went wrong.
usage: python tests/all.py [how many at the same time]"""
import os
import re
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent


def classes(suite, out):
    for t in suite:
        if isinstance(t, unittest.TestSuite):
            classes(t, out)
        else:
            out.setdefault(f"{type(t).__module__}.{type(t).__name__}", 0)
            out[f"{type(t).__module__}.{type(t).__name__}"] += 1
    return out


def main():
    sys.path[:0] = [str(HERE), str(HERE.parent)]
    found = classes(unittest.defaultTestLoader.discover(str(HERE)), {})
    left, room = sorted(found, key=lambda c: (not c.startswith("test_agents"), -found[c])), int(sys.argv[1]) if len(sys.argv) > 1 else max(2, min(4, (os.cpu_count() or 2) - 1))
    env = {**os.environ, "PYTHONPATH": os.pathsep.join([str(HERE), str(HERE.parent)]), "PYTHONIOENCODING": "utf-8", "PYTHONWARNINGS": "ignore", "IGRIS_TEST_LOG": "1"}
    busy, bad, ran, began = [], [], 0, time.time()
    while left or busy:
        while left and len(busy) < room:
            name, log = left.pop(0), tempfile.TemporaryFile("w+", encoding="utf-8", errors="replace")
            busy.append((name, log, time.time(), subprocess.Popen([sys.executable, "-m", "unittest", "-v", name], cwd=HERE.parent, env=env, stdout=log, stderr=log)))
        for row in list(busy):
            name, log, since, p = row
            if p.poll() is None and time.time() - since < 300:
                continue
            if p.poll() is None:
                p.kill()
                p.wait()
            busy.remove(row)
            log.seek(0)
            text = log.read()
            m = re.search(r"^Ran (\d+) tests?", text, re.M)
            ran += int(m[1]) if m else 0
            good = p.returncode == 0 and m
            print(f"{'ok ' if good else 'BAD'} {name}: {m[0] if m else 'did not end'} in {time.time() - since:.0f} s", flush=True)
            if good:
                print("".join(f"    {line}\n" for line in text.splitlines() if "did not wake up" in line), end="")
            else:
                bad.append(name)
                print(text[-20000:], flush=True)  # with his own log between the lines
        time.sleep(.1)
    print(f"{ran} tests in {time.time() - began:.0f} s, {len(bad)} groups with mistakes: {', '.join(bad) or 'none'}")
    return 1 if bad or ran != sum(found.values()) else 0


if __name__ == "__main__":
    sys.exit(main())
