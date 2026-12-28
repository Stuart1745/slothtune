"""Files that survive a laptop dying mid-save (decision 583).

A pit laptop's battery runs out, or someone holds the power button. Written straight over, a file can
be left empty or cut short; written beside and swapped in, but never pushed to the disk, it can come
back the right length and all zeros. So a save here is written beside the file, pushed to the disk,
then swapped in: after a power cut the file is the old one or the new one, never half of either.

And a file that can't be read is moved aside, not read as empty: read as empty, the next save wrote
over it, and a season of battery measurements was gone with nothing said."""
import json
import os
import threading
import time

BUSY_TRIES, BUSY_WAIT_S = 40, 0.025
_LOCK = threading.Lock()
# What was moved aside since this app started, oldest first: the page says each one once.
ASIDE = []


def busy(fn):
    """Runs fn, waiting out a file another process holds open for a moment (Windows' PermissionError)."""
    for i in range(BUSY_TRIES):
        try:
            return fn()
        except PermissionError:
            if i == BUSY_TRIES - 1:
                raise
            time.sleep(BUSY_WAIT_S)


def write_text(path, text, newline=None, insist=False):
    """``text`` in ``path``, whole or not at all. ``newline`` as open() takes it. ``insist``: a file an
    editor or a build holds open can't be swapped, so it is written straight over rather than not saved."""
    folder = os.path.dirname(path)
    if folder:
        os.makedirs(folder, exist_ok=True)
    # A temp file of its own: two processes (the app and the command line) never share one.
    tmp = f"{path}.{os.getpid()}.{threading.get_ident()}.tmp"
    try:
        with open(tmp, "w", encoding="utf-8", newline=newline) as fh:
            fh.write(text)
            fh.flush()
            os.fsync(fh.fileno())
        try:
            busy(lambda: os.replace(tmp, path))
        except PermissionError:
            if not insist:
                raise
            with open(path, "w", encoding="utf-8", newline=newline) as fh:
                fh.write(text)
                fh.flush()
                os.fsync(fh.fileno())
            os.remove(tmp)
    except BaseException:
        try:
            os.remove(tmp)
        except OSError:
            pass
        raise


def write_json(path, data, newline=None, **dump):
    write_text(path, json.dumps(data, **dump), newline)


def append(path, text):
    """Adds whole lines to a record. A line the laptop never finished gets its end first, or the next
    one would be glued to it and both lost."""
    folder = os.path.dirname(path)
    if folder:
        os.makedirs(folder, exist_ok=True)
    with _LOCK, open(path, "ab+") as fh:
        size = fh.seek(0, os.SEEK_END)
        if size:
            fh.seek(size - 1)
            if fh.read(1) != b"\n":
                text = "\n" + text
        fh.write(text.encode("utf-8"))


def set_aside(path, what):
    """Moves a file that can't be read out of the way of the next save. Its new name, or None."""
    to = path + time.strftime(".unreadable-%Y%m%d-%H%M%S")
    try:
        os.replace(path, to)
    except OSError:
        return None
    ASIDE.append({"what": what, "file": os.path.basename(to), "folder": os.path.dirname(to), "t": time.time()})
    del ASIDE[:-20]
    return to


def read_json(path, default, what, kind=None):
    """The JSON in ``path``; ``default()`` when there is none yet, or when it can't be read (then the
    file is kept aside, and the page says so). ``what`` names it for a person: "The battery history".

    A file held by something else is waited for, and raises if it stays held: read as empty, it would
    be written over."""
    def text():
        with open(path, encoding="utf-8") as fh:
            return fh.read()
    try:
        d = json.loads(busy(text))
    except FileNotFoundError:
        return default()
    except ValueError:
        set_aside(path, what)
        return default()
    if not isinstance(d, kind or type(default())):
        set_aside(path, what)
        return default()
    return d
