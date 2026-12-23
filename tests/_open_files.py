"""What this process holds open, for the tests that say a rig closes what it opened.

Chroma closes its own file from a thread of its own, a moment after its client is collected, so on a busy machine a count
can hold files that an earlier store, or an earlier test, has yet to close: too high afterwards, and too high before, which
hides what the test opened. `under` names the files in one folder, so a test that gives each store a folder of its own
counts its own files alone; `under_at_last` gives them time to close. `held` counts everything, an event loop's too, and
is an upper bound only. A file that nothing closes is counted however long is waited: `tests/test_cl3_rig.py` plants some.
"""
import os
import time

LISTED = os.path.isdir("/proc/self/fd")          # where the system lists a process's open files


def under(folder) -> list:
    """The files in `folder` this process holds open, one for each time each is open."""
    inside, names = os.path.realpath(folder) + os.sep, []
    for n in os.listdir("/proc/self/fd") if LISTED else ():
        try:
            names.append(os.readlink(os.path.join("/proc/self/fd", n)))
        except OSError:                             # closed since it was listed
            continue
    return sorted(name for name in names if name.startswith(inside))


def under_at_last(folder, seconds: float = 20.0) -> list:
    """`under(folder)`, once it is empty, or when the time is up."""
    until = time.monotonic() + seconds
    while under(folder) and time.monotonic() < until:
        time.sleep(0.05)
    return under(folder)


def held() -> int:
    return len(os.listdir("/proc/self/fd")) if LISTED else 0


def held_at_last(most: int, seconds: float = 20.0) -> int:
    """`held()`, once it is `most` or under, or when the time is up."""
    until = time.monotonic() + seconds
    while held() > most and time.monotonic() < until:
        time.sleep(0.05)
    return held()
