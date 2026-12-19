"""methods.py: Bluehill's method and sample files at the PC: which ones instront may use (the profile's folders), and
what a method is, in Bluehill's own words.

A method (`.im_tens`, `.im_comp`...) is the procedure Bluehill runs: its control, end conditions, calculations,
results tables and export. People write and check methods in Bluehill; instront never runs a procedure itself. It
lists the methods in the profile's folders, describes one from the summary Bluehill writes into the file when it saves
it (the XML's `Preview`: test type, description, ramp rates, results columns; planning.md 7), and has Bluehill open a
new sample from it (`load`), which the operator then tests at the frame. A sample (`.is_*`) is a method's tests and
results; instront continues a saved one, or saves the open one into the profile's `save_to` folder, never over a file.

Paths in a study are relative to the profile's `bluehill.root` (C:\\Users\\Public\\Documents\\Instron\\Bluehill
Universal at the Instron PC), with / or \\; a path outside the allowed folders, or under one of `never` (Templates/Service:
the calibration-verification methods), is refused with the fix. INSTRONT_BLUEHILL_ROOT overrides the root (the tests;
the simulator, whose default root is <home>/sim_bluehill).
"""
from __future__ import annotations

import os
import re
import time
import xml.etree.ElementTree as ET
from pathlib import Path, PurePosixPath

from . import config

METHOD = ".im_"
SAMPLE = ".is_"
TYPES = {"tens": "tension", "comp": "compression", "flex": "flexure", "metal": "metals tension",
         "tcyclic": "tension cyclic", "ccyclic": "compression cyclic", "tscyclic": "tension-compression cyclic",
         "crelax": "compression relaxation", "trelax": "tension relaxation", "frelax": "flexure relaxation",
         "tsrelax": "tension-compression relaxation", "ptf": "peel, tear and friction", "torsion": "torsion",
         "qtest": "QTest"}
LISTED_MAX = 100                            # a listing longer than this says how many matched and shows the first


class Refused(ValueError):
    """A file instront may not use, or that is not there: the message says the fix."""


def root(prof: dict) -> Path:
    env = os.environ.get("INSTRONT_BLUEHILL_ROOT", "").strip()
    if env:
        return Path(env).expanduser()
    if config.simulated():
        return config.home() / "sim_bluehill"
    return Path(prof["bluehill"]["root"])


def _rel(p: str) -> PurePosixPath:
    return PurePosixPath(str(p).replace("\\", "/").strip("/"))


def _under(rel: PurePosixPath, folder: str) -> bool:
    """Case-insensitive folder check: Bluehill's files live on Windows (NTFS)."""
    r, f = PurePosixPath(str(rel).lower()), PurePosixPath(str(_rel(folder)).lower())
    return r == f or f in r.parents


def _has_ext(name: str, ext: str) -> bool:
    """True when `name` has a non-empty stem and ends with Bluehill's `<ext><type>` extension."""
    return bool(re.fullmatch(r".+" + re.escape(ext) + r"[a-z]+", name.lower()))


def folders(prof: dict, key: str) -> list[str]:
    v = prof["bluehill"][key]
    return [v] if isinstance(v, str) else list(v)


def file_type(name: str) -> str | None:
    """`tens` for `x.im_tens` or `x.is_tens`; None for any other file."""
    m = re.search(r"\.i[ms]_([a-z]+)$", name.lower())
    return m.group(1) if m else None


def allowed(rel: str, prof: dict, kind: str = "method") -> Path:
    """The file at `rel` (a method, or a sample), checked: under the profile's folders for it and none of `never`,
    the right extension, there. Its full path at the PC."""
    r = _rel(rel)
    if not str(r) or ".." in r.parts or re.match(r"^[A-Za-z]:", str(r)):
        raise Refused(f"{rel!r}: a path inside Bluehill's folder, as `methods` or `samples` lists it")
    ext = METHOD if kind == "method" else SAMPLE
    if not _has_ext(r.name, ext):
        raise Refused(f"{rel!r} is not a Bluehill {kind} ({ext}tens, {ext}comp...)")
    key = "methods" if kind == "method" else "samples"
    if not any(_under(r, f) for f in folders(prof, key)):
        raise Refused(f"{rel!r} is outside the {key} folders instront may use ({', '.join(folders(prof, key))}): "
                      "the profile's bluehill." + key + " (an administrator sets it)")
    if any(_under(r, f) for f in folders(prof, "never")):
        raise Refused(f"{rel!r} is in a folder instront never uses ({', '.join(folders(prof, 'never'))})")
    p = root(prof).joinpath(*r.parts)
    if not p.is_file():
        raise Refused(f"no {kind} {rel!r} at the PC: list them with the `{key}` kind")
    return p


def save_path(prof: dict, name: str, type_: str) -> Path:
    """Where `save` puts the open sample: the profile's save_to folder, `name` and the sample's extension; never a
    file that exists."""
    n = str(name or "").strip()
    if not n or re.search(r'[\\/:*?"<>|]', n) or n.startswith(".") or len(n) > 120:
        raise Refused(f"name {name!r}: a file name, without folders or any of \\ / : * ? \" < > |")
    n = re.sub(r"\.is_[a-z]+$", "", n, flags=re.I)
    p = root(prof).joinpath(*_rel(prof["bluehill"]["save_to"]).parts) / f"{n}.is_{type_}"
    if p.exists():
        raise Refused(f"{p.name} exists in {prof['bluehill']['save_to']}: instront never saves over a file; "
                      "give another name")
    return p


def preview(path: Path) -> dict:
    """The summary Bluehill writes into a method or sample when it saves it: {name: value}, in its own words
    (Method description, Ramp rates, Results Table 1, Saved with version...)."""
    try:
        r = ET.parse(path).getroot()
    except (ET.ParseError, OSError) as ex:
        raise Refused(f"{path.name}: Bluehill's file could not be read ({type(ex).__name__})") from ex
    out, key = {}, None
    pv = next((c for c in r if c.tag.split("}")[-1] == "Preview"), None)
    for c in list(pv) if pv is not None else []:
        tag = c.tag.split("}")[-1]
        if tag == "Name":
            key = (c.text or "").strip()
        elif tag == "Value" and key is not None:
            out[key] = (c.text or "").strip()
            key = None
    return out


def describe(path: Path, rel: str, full: bool = True) -> dict:
    pv = preview(path)
    t = file_type(path.name)
    d = {"method" if _has_ext(path.name, METHOD) else "sample": rel, "type": t,
         "test": TYPES.get(t, t),
         "description": pv.get("Method description") or None,
         "ramp_rates": [x.strip() for x in (pv.get("Ramp rates") or "").splitlines() if x.strip()],
         "saved_with": pv.get("Saved with version"), "saved": pv.get("Method saved date")}
    if full:
        d["results_table_1"] = [x.strip() for x in (pv.get("Results Table 1") or "").splitlines() if x.strip()]
        d["results_table_2"] = [x.strip() for x in (pv.get("Results Table 2") or "").splitlines() if x.strip()]
        d["bluehill_summary"] = {k: v for k, v in pv.items() if not k.startswith("image_")}
    elif d["description"] and len(d["description"]) > 200:
        d["description"] = d["description"][:200] + "..."
    return d


def _files(prof: dict, key: str, ext: str):
    base = root(prof)
    for f in folders(prof, key):
        top = base.joinpath(*_rel(f).parts)
        if not top.is_dir():
            continue
        for dirpath, dirnames, filenames in os.walk(top):
            here = PurePosixPath(Path(dirpath).relative_to(base).as_posix())
            dirnames[:] = sorted(d for d in dirnames if not any(_under(here / d, n) for n in folders(prof, "never")))
            for fn in sorted(filenames):
                if _has_ext(fn, ext):
                    yield Path(dirpath) / fn, str(here / fn)


def listing(prof: dict, match: str | None = None, what: str = "methods") -> dict:
    """The methods (or samples) instront may use, each with Bluehill's summary (samples: newest first)."""
    ext = METHOD if what == "methods" else SAMPLE
    words = [w for w in str(match or "").lower().split() if w]
    found, unreadable = [], []
    for p, rel in _files(prof, what, ext):
        if what == "methods":
            try:
                d = describe(p, rel, full=False)
            except Refused as ex:
                unreadable.append(str(ex))
                continue
            text = " ".join(str(v) for v in (rel, d["test"], d["description"] or "", *d["ramp_rates"])).lower()
        else:
            st = p.stat()
            d = {"sample": rel, "type": file_type(p.name), "test": TYPES.get(file_type(p.name)),
                 "modified": st.st_mtime, "bytes": st.st_size}
            text = rel.lower()
        if all(w in text for w in words):
            found.append(d)
    if what == "methods":
        found.sort(key=lambda d: d["method"].lower())
    if what == "samples":
        found.sort(key=lambda d: -d["modified"])
        for d in found:
            d["modified"] = time.strftime("%Y-%m-%d %H:%M", time.localtime(d["modified"]))
    out = {"folders": folders(prof, what), "never": folders(prof, "never"), "matched": len(found),
           what: found[:LISTED_MAX]}
    if len(found) > LISTED_MAX:
        out["note"] = f"the first {LISTED_MAX} of {len(found)}: give `match` (words in the name, test or description)"
    if unreadable:
        out["unreadable"] = unreadable
    return out
