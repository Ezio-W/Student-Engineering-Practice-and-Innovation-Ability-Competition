"""Offline dependency vendoring: download pinned wheels from PyPI and unpack into _vendor/.

No pip / no admin rights / no system pollution. Wheels are plain zip archives.
Usage:  python tools/vendor.py
"""
import json
import os
import sys
import urllib.request
import zipfile

PINS = [
    ("fastapi", "0.115.6"),
    ("starlette", "0.41.3"),
    ("pydantic", "2.10.4"),
    ("pydantic_core", "2.27.2"),
    ("annotated-types", "0.7.0"),
    ("typing-extensions", "4.12.2"),
    ("anyio", "4.7.0"),
    ("idna", "3.10"),
    ("sniffio", "1.3.1"),
    ("uvicorn", "0.34.0"),
    ("click", "8.1.8"),
    ("colorama", "0.4.6"),
    ("h11", "0.14.0"),
    ("websockets", "14.1"),
]

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
VENDOR = os.path.join(ROOT, "_vendor")
CACHE = os.path.join(ROOT, "_tmp", "wheels")


def pick(urls):
    names = {u["filename"]: u for u in urls}
    for fn, u in names.items():
        if fn.endswith("-py3-none-any.whl"):
            return u
    for fn, u in names.items():
        if "cp312" in fn and "win_amd64" in fn and fn.endswith(".whl"):
            return u
    for fn, u in names.items():
        if fn.endswith(".whl"):
            return u
    raise RuntimeError("no wheel found")


def main():
    os.makedirs(VENDOR, exist_ok=True)
    os.makedirs(CACHE, exist_ok=True)
    for name, ver in PINS:
        meta_url = f"https://pypi.org/pypi/{name}/{ver}/json"
        with urllib.request.urlopen(meta_url, timeout=30) as r:
            meta = json.load(r)
        whl = pick(meta["urls"])
        dest = os.path.join(CACHE, whl["filename"])
        if not os.path.exists(dest):
            sys.stdout.write(f"download {whl['filename']}\n")
            sys.stdout.flush()
            with urllib.request.urlopen(whl["url"], timeout=120) as r, open(dest, "wb") as f:
                f.write(r.read())
        with zipfile.ZipFile(dest) as z:
            z.extractall(VENDOR)
        print(f"unpacked {whl['filename']}")
    print("done ->", VENDOR)


if __name__ == "__main__":
    main()