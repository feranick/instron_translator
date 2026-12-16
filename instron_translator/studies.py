"""studies.py: the study format: what a chat may ask, how it is checked, how long it takes.

A request is {name: study}; each study has a `kind` (planning.md 7):

  read           live readings of Bluehill's channels (force, displacement, strain...), once or for a while
  results        the results table of the sample open in Bluehill
  methods        the methods instront may load (the profile's folders), each in Bluehill's own words; or one in full
  samples        the saved samples instront may continue, newest first
  load           a new sample from a method, or a saved sample continued, in Bluehill (none may be open)
  specimen       a sample's or a specimen's settings: dimensions, label, notes, text and choice inputs; each read back
  test_settings  test rates, hold values, temperatures, grip pressure (where the method enables them): the go-ahead
  save           the open sample saved into the profile's save_to folder, never over a file
  balance        a channel zeroed (Bluehill's balance): the go-ahead

instront moves nothing: the operator runs the frame and every test, in Bluehill and at the frame. A kind that changes
what the next test does (test_settings) or what a channel reads (balance) waits for a person's go-ahead at the PC.
Every error says the fix.

`diagnostics` (labt's template): the admin's, read only (everything Bluehill shows: Instron.snapshot(), and its
dialogs), never a facility user's (facility.py) nor in a user's study_format.
"""
from __future__ import annotations

import math
import re

ADMIN_KINDS = ("diagnostics",)              # the instrument admin's only (read only): never a facility user's
KINDS = ("read", "results", "methods", "samples", "load", "specimen", "test_settings", "save", "balance") + ADMIN_KINDS
DEFAULT_KINDS = ("read", "results", "methods", "samples")   # a facility user's until an admin allows more: read only
GO_AHEAD_KINDS: tuple = ("test_settings", "balance")        # a person allows these first, at the PC
# What a chat gets of the results (labt's compact): lists over 30 items cut to 30 evenly spaced ones, unless named here.
# A results table stays whole: its rows are specimens, its last ones the statistics (with which: both), which evenly
# spaced rows would drop. A read's readings are cut (the count is readings_total; the statistics use them all).
WHOLE_IN_CHAT: tuple = ("results.*.formatted", "results.*.values", "results.*.specimens")
CUT_IN_CHAT = "all"
EVERY_S_MIN = 1.0                           # each reading crosses the bridge (0.8 s at the PC, planning.md P6) and Bluehill's API
CHANNELS_MAX = 20
TABLES = (1, 2)
WHICH = ("results", "statistics", "both")
SET_MAX = 50                                # settings in one specimen or test_settings study


def _range(prefix: str, n: int, first: int = 1) -> list[str]:
    return [f"{prefix}{i}" for i in range(first, n + 1)]


# Bluehill's parameters (Bluehill_API.pdf, EnumParams*), by the type its API sets them with. `specimen`'s: what the
# specimen is and how it is labelled; `test_settings`': what the next test does (a person's go-ahead).
DIMENSIONS = (_range("SampleNumberInput", 50) + _range("SpecimenNumberInput", 50) + [
    "SpecimenArea", "SpecimenCalculatedArea", "SpecimenCalculatedFinalArea", "SpecimenDiameter", "SpecimenFinalArea",
    "SpecimenFinalDiameter", "SpecimenFinalInnerDiameter", "SpecimenFinalInnerRadius", "SpecimenFinalLength",
    "SpecimenFinalDensity", "SpecimenFinalOuterDiameter", "SpecimenFinalOuterRadius", "SpecimenFinalThickness",
    "SpecimenFinalWallThickness", "SpecimenFinalWidth", "SpecimenFixtureSeparation", "SpecimenInnerDiameter",
    "SpecimenInnerRadius", "SpecimenLength", "SpecimenLoadingSpan", "SpecimenDensity", "SpecimenOuterDiameter",
    "SpecimenOuterRadius", "SpecimenPitch", "SpecimenSledWeight", "SpecimenSupportSpan",
    "SpecimenSyncFixtureSeparation", "SpecimenThickness", "SpecimenThreadsPerInch", "SpecimenWallThickness",
    "SpecimenWidth", "SpecimenInitialMarkSeparation", "SpecimenFinalMarkSeparation", "SpecimenNominalModulus"])
TEST_DIMENSIONS = (_range("SpecimenTestRate", 4) + ["SpecimenTestStartOfHoldValue", "SpecimenTestEndOfHoldDelta",
                   "TemperatureSoakTime"] + _range("TemperatureSetPoint", 3) + ["GripTestPressure"])
STRINGS = _range("SampleTextInput", 50) + _range("SpecimenNote", 3) + _range("SpecimenTextInput", 50) + ["SpecimenLabel"]
LISTS = _range("SpecimenChoiceInput", 10) + ["SpecimenGeometry", "SpecimenSpanRatio", "SpecimenFixtureType"]
BOOLS = ["SpecimenExcludedState"]
PARAM_TYPES = {**{n: "dimension" for n in DIMENSIONS + TEST_DIMENSIONS}, **{n: "string" for n in STRINGS},
               **{n: "list" for n in LISTS}, **{n: "bool" for n in BOOLS}}
SPECIMEN_PARAMS = set(DIMENSIONS + STRINGS + LISTS + BOOLS)
TEST_PARAMS = set(TEST_DIMENSIONS)

# A line of this instrument's own after labt's reporting note, in every `instrument` and `study_status` answer
# (labt 2026.12.16.1: chats linked values of their own accord despite the instructions; the note travels with them).
REPORTING = ("Values in Bluehill's units, as on its screen; a setting as Bluehill read it back; what to do in "
             "Bluehill only as instront's answers say.")
# This instrument's own reporting rules, as bullets ("- ..."), put after the template's in the MCP server's instructions
# (its software's names and units, what never to rename): write them here, not in mcp_server.py, so the template's
# own bullets merge at each `copier update` (labt 2026.12.16.2).
REPORTING_RULES = """\
- Results as Bluehill gives them (formatted: its first row the headings; values: unformatted): never recompute or
  round them into new results without saying so. A results table is never compacted; a read's count is
  readings_total, and the statistics in channels use every reading.
- A setting's read_back: the value Bluehill holds after it was set, in the unit given. Report it, not the value sent.
- left_changed also lists the request's own changes (a sample opened by load); anything else is the operator's.
- A method's description, rates and results columns: Bluehill's summary in the method's file, as returned; never
  invent what a method does beyond it. Bluehill's menus and a method's procedure (balancing, zeroing, mounting) are
  not known to instront."""

FORMAT = {
    "kinds": {
        "read": {
            "channels": "Bluehill's channel names, as `instrument` lists them (e.g. Force, Displacement); default: "
                        "every physical channel",
            "seconds": "how long to keep reading, s (0, the default: one reading; at most the profile's "
                       "study_minutes_max)",
            "every_s": f"time between readings, s ({EVERY_S_MIN:g} or more; default 1)",
            "returns": "each channel's unit (as Bluehill shows it), last, mean, std, min, max; the readings",
            "example": {"kind": "read", "channels": ["Force", "Displacement"], "seconds": 10, "every_s": 1},
        },
        "results": {
            "table": "1 or 2: Bluehill's results table (default 1)",
            "which": "results (default), statistics, or both",
            "returns": "the table as Bluehill shows it (formatted: its first row the headings) and its values "
                       "(unformatted), each tested specimen's label, whether it ended by the method's end "
                       "condition, and whether it is excluded",
            "needs": "a sample open in Bluehill (the operator opens it), no test running",
            "example": {"kind": "results", "table": 1, "which": "both"},
        },
        "methods": {
            "match": "words that must all be in a method's file name, test type, description or ramp rates "
                     "(optional)",
            "method": "one method's path, as listed: it in full (Bluehill's whole summary, its results tables) "
                      "(optional)",
            "returns": "each method instront may load: its path, test type, description, ramp rates, the Bluehill "
                       "version it was saved with; all in Bluehill's words, from the method's file",
            "example": {"kind": "methods", "match": "compression"},
        },
        "samples": {
            "match": "words that must all be in a sample's path (optional)",
            "returns": "the saved samples instront may continue, newest first: path, test type, modified",
            "example": {"kind": "samples", "match": "PLA"},
        },
        "load": {
            "method": "a method's path, as `methods` lists it: Bluehill opens a new sample from it",
            "sample": "or a saved sample's path, as `samples` lists it: Bluehill continues it",
            "returns": "Bluehill's state after it (ReadyToStartTest when it is ready), tested specimens",
            "needs": "no sample open in Bluehill (the operator saves or closes it first)",
            "example": {"kind": "load", "method": "Templates/Instron Examples/Compression Example.im_comp"},
        },
        "specimen": {
            "specimen": "0 (default): the sample's and the default specimen's settings; n: specimen n's",
            "set": "{parameter: value}: a dimension (Specimen* sizes, SampleNumberInputN, SpecimenNumberInputN) as "
                   "{value, unit} (unit: Bluehill's unit name, as `instrument` gives them, e.g. Millimeters); a text "
                   "(SpecimenLabel, SpecimenNote1-3, SampleTextInputN, SpecimenTextInputN) as a string; a choice "
                   "(SpecimenChoiceInput1-10, SpecimenGeometry, SpecimenSpanRatio, SpecimenFixtureType) as its index, "
                   "from `choices`; SpecimenExcludedState as true or false. Only what the method enables",
            "choices": "instead of set: a choice parameter's name: its choices (index and name)",
            "returns": "each parameter read back from Bluehill after it was set",
            "needs": "a sample open in Bluehill",
            "example": {"kind": "specimen", "specimen": 1, "set": {"SpecimenWidth": {"value": 12.7, "unit":
                        "Millimeters"}, "SpecimenThickness": {"value": 3.2, "unit": "Millimeters"},
                        "SpecimenLabel": "A1"}},
        },
        "test_settings": {
            "specimen": "0 (default): the sample's and the default specimen's; n: specimen n's",
            "set": "{parameter: {value, unit}}: SpecimenTestRate1-4, SpecimenTestStartOfHoldValue, "
                   "SpecimenTestEndOfHoldDelta, TemperatureSoakTime, TemperatureSetPoint1-3, GripTestPressure; only "
                   "what the method enables",
            "go_ahead": "a person at the PC allows it first: it changes what the next test does",
            "returns": "each parameter read back from Bluehill after it was set",
            "example": {"kind": "test_settings", "set": {"SpecimenTestRate1": {"value": 5, "unit":
                        "MillimetersPerMinute"}}},
        },
        "save": {
            "name": "the sample's file name, without folder or extension: saved into the profile's save_to folder "
                    "(never over a file)",
            "type": "the sample's test type (tens, comp, flex...), when instront did not load it",
            "returns": "the saved sample's path",
            "needs": "a sample open in Bluehill",
            "example": {"kind": "save", "name": "PLA tensile 2026-12-15"},
        },
        "balance": {
            "channel": "a physical channel's name, as `instrument` lists it (Force, Displacement...)",
            "go_ahead": "a person at the PC allows it first: the channel's reading is set to zero",
            "example": {"kind": "balance", "channel": "Force"},
        },
        "diagnostics": {"what": "the admin's only, read only: everything Bluehill shows (its state, the sample, "
                                "each channel's unit), and its dialogs",
                        "example": {"kind": "diagnostics"}},
    },
    "conventions": ("A request is {name: study}; studies run in `order` (run_studies' list of the names), else in "
                    "the order the names arrive, which on the way from a chat may be sorted alphabetically: give "
                    "order whenever it matters. Units: s; a channel's value is in the unit Bluehill shows (returned "
                    "with it); a setting's in the unit given with it. instront starts no test and moves nothing: the "
                    "operator runs every test at the frame and answers Bluehill's dialogs. Methods stay Bluehill's: "
                    "instront lists them, loads them and sets what Bluehill's API allows, each read back."),
}


def _num(v) -> bool:
    """A real, finite number: not a bool, not NaN or Infinity (JSON from a chat can carry them, and every comparison
    with NaN is false, so `s < 0.1` and `s > max` both let it through: instront, ftirt, 2026-12-12)."""
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def describe(kind: str | None = None, allowed_kinds=None) -> dict:
    """FORMAT filtered by facility policy (`allowed_kinds`) and optional `kind` (single or comma-separated)."""
    all_kinds = FORMAT["kinds"]
    avail = [k for k in all_kinds if allowed_kinds is None or k in allowed_kinds]
    extra: dict = {}
    if kind:
        req = [x.strip() for x in re.split(r"[,\s]+", str(kind)) if x.strip()]
        picked = [k for k in req if k in avail]
        unknown = [k for k in req if k not in avail]
        kinds_out = {k: all_kinds[k] for k in picked}
        extra["all_kinds"] = avail
        if unknown:
            extra["unknown_kinds"] = unknown
    else:
        kinds_out = {k: all_kinds[k] for k in avail}
    return {"kinds": kinds_out, **extra, "conventions": FORMAT["conventions"]}


def estimate_s(study: dict) -> float:
    k = study.get("kind")
    if k == "read":
        s = study.get("seconds") or 0
        return (float(s) if _num(s) else 0.0) + 2.0
    if k == "results":
        return 5.0
    if k in ("diagnostics", "methods", "samples"):
        return 2.0
    if k == "load":
        return 30.0
    if k in ("specimen", "test_settings"):
        n = len(study.get("set") or {}) if isinstance(study.get("set"), dict) else 1
        return 2.0 + 1.0 * n
    if k in ("save", "balance"):
        return 10.0
    return 0.0


KEYS = {"read": {"channels", "seconds", "every_s"}, "results": {"table", "which"}, "diagnostics": set(),
        "methods": {"match", "method"}, "samples": {"match"}, "load": {"method", "sample"},
        "specimen": {"specimen", "set", "choices"}, "test_settings": {"specimen", "set"}, "save": {"name", "type"},
        "balance": {"channel"}}


def _text(v, max_len: int = 500) -> bool:
    return isinstance(v, str) and 0 < len(v.strip()) <= max_len


def _settings(name: str, study: dict, allowed: set, kind: str) -> list[str]:
    errors = []
    sp = study.get("specimen", 0)
    if not isinstance(sp, int) or isinstance(sp, bool) or not 0 <= sp <= 1000:
        errors.append(f"{name}: specimen: 0 (the sample's and the default specimen's) or a specimen's number")
    if kind == "specimen" and "choices" in study:
        if "set" in study:
            errors.append(f"{name}: set or choices, not both")
        if study["choices"] not in LISTS:
            errors.append(f"{name}: choices: one of {', '.join(LISTS)}")
        return errors
    st = study.get("set")
    if not isinstance(st, dict) or not st:
        return errors + [f"{name}: set: {{parameter: value}}, at least one (study_format says which)"]
    if len(st) > SET_MAX:
        errors.append(f"{name}: set: at most {SET_MAX} settings in a study")
    other = "test_settings" if kind == "specimen" else "specimen"
    for p, v in st.items():
        if p not in allowed:
            where = f" (a {other} setting)" if p in (TEST_PARAMS if kind == "specimen" else SPECIMEN_PARAMS) else ""
            errors.append(f"{name}: set: {p!r} is not a {kind} setting{where}")
            continue
        t = PARAM_TYPES[p]
        if t == "dimension" and not (isinstance(v, dict) and set(v) == {"value", "unit"} and _num(v["value"])
                                     and _text(v["unit"], 80)):
            errors.append(f"{name}: set: {p}: {{\"value\": a number, \"unit\": Bluehill's unit name, e.g. "
                          "Millimeters}")
        elif t == "string" and not (isinstance(v, str) and len(v) <= 500):
            errors.append(f"{name}: set: {p}: a text, at most 500 characters")
        elif t == "list" and not (isinstance(v, int) and not isinstance(v, bool) and v >= 0):
            errors.append(f"{name}: set: {p}: a choice's index (0 or more), as `specimen` with choices lists them")
        elif t == "bool" and not isinstance(v, bool):
            errors.append(f"{name}: set: {p}: true or false")
    return errors


def check(name: str, study, prof: dict) -> list[str]:
    """Every error in one study, each saying the fix."""
    if not isinstance(study, dict):
        return [f"{name}: a study is an object with a kind ({', '.join(KINDS)})"]
    k = study.get("kind")
    if k not in KINDS:
        return [f"{name}: kind {k!r} is not one of {', '.join(KINDS)}"]
    lim = prof["limits"]
    errors = []
    if k == "read":
        ch = study.get("channels")
        if ch is not None and (not isinstance(ch, list) or not all(isinstance(c, str) and c.strip() for c in ch)):
            errors.append(f"{name}: channels: a list of channel names (instrument lists them), or leave it out for "
                          "every physical channel")
        elif ch is not None and len(ch) > CHANNELS_MAX:
            errors.append(f"{name}: channels: at most {CHANNELS_MAX}")
        s = study.get("seconds", 0)
        if not _num(s) or s < 0:
            errors.append(f"{name}: seconds: a number, 0 or more (0: one reading)")
        elif s > lim["study_minutes_max"] * 60:
            errors.append(f"{name}: seconds {s:g} is over the longest study ({lim['study_minutes_max']:g} min, the "
                          "profile's study_minutes_max): split it")
        e = study.get("every_s", 1)
        if not _num(e) or e < EVERY_S_MIN:
            errors.append(f"{name}: every_s: a number, {EVERY_S_MIN:g} or more (s between readings)")
        elif e > 3600:
            errors.append(f"{name}: every_s: at most 3600")
    if k in ("methods", "samples") and "match" in study and not _text(study["match"], 200):
        errors.append(f"{name}: match: words to look for (a text)")
    if k == "methods" and "method" in study and not _text(study["method"]):
        errors.append(f"{name}: method: a method's path, as `methods` lists it")
    if k == "load" and (("method" in study) == ("sample" in study) or not _text(study.get("method",
                                                                                     study.get("sample")))):
        errors.append(f"{name}: method (a method's path) or sample (a saved sample's path), one of them, as `methods` "
                      "or `samples` lists it")
    if k == "specimen":
        errors += _settings(name, study, SPECIMEN_PARAMS, k)
    if k == "test_settings":
        errors += _settings(name, study, TEST_PARAMS, k)
    if k == "save":
        if not _text(study.get("name"), 120):
            errors.append(f"{name}: name: the sample's file name (without folder or extension)")
        if "type" in study and not (isinstance(study["type"], str) and re.fullmatch(r"[a-z]{3,10}", study["type"])):
            errors.append(f"{name}: type: the sample's test type as in its extension (tens, comp, flex...)")
    if k == "balance" and not _text(study.get("channel"), 80):
        errors.append(f"{name}: channel: a physical channel's name, as `instrument` lists it (e.g. Force)")
    if k == "results":
        t = study.get("table", 1)
        if t not in TABLES or isinstance(t, bool):
            errors.append(f"{name}: table: 1 or 2 (Bluehill's results tables)")
        w = study.get("which", "results")
        if w not in WHICH:
            errors.append(f"{name}: which: one of {', '.join(WHICH)}")
    extra = set(study) - {"kind"} - KEYS[k]
    if extra:
        errors.append(f"{name}: unknown keys {', '.join(sorted(extra))} ({k} takes {', '.join(sorted(KEYS[k]))})")
    return errors


def order_errors(studies: dict, order) -> list:
    """`order`, when given: every study's name once, nothing else (ftirt 2026.12.11.49)."""
    if order is None or order == []:
        return []
    if not isinstance(order, list) or not all(isinstance(n, str) for n in order):
        return ["order: a list of the studies' names"]
    errs = []
    if len(set(order)) != len(order):
        errs.append("order: each name once")
    missing, extra = [n for n in studies if n not in order], [n for n in order if n not in studies]
    if missing:
        errs.append(f"order: missing {', '.join(missing)}")
    if extra:
        errs.append(f"order: no study named {', '.join(extra)}")
    return errs


def validate(studies, prof: dict, order=None) -> dict:
    """{ok, studies: {name: {ok, kind, errors, estimate_s}}, order, minutes, errors}. order: the names in the order
    they run (a chat's {name: study} may reach instront with its names sorted); else the order they came in."""
    if not isinstance(studies, dict) or not studies:
        return {"ok": False, "studies": {}, "order": [], "minutes": 0, "errors": ["studies: {name: study}, at least one"]}
    oerr = order_errors(studies, order)
    out, total = {}, 0.0
    for name, s in studies.items():
        errs = check(name, s, prof)
        est = estimate_s(s) if isinstance(s, dict) else 0
        total += est
        out[name] = {"ok": not errs, "kind": s.get("kind") if isinstance(s, dict) else None, "errors": errs,
                     "estimate_s": round(est, 1)}
    return {"ok": all(r["ok"] for r in out.values()) and not oerr, "studies": out,
            "order": list(order) if order and not oerr else list(studies),
            "minutes": round(total / 60.0, 2), "errors": oerr}


def question_text(names: list[str], studies: dict) -> str:
    """The go-ahead's question: what each study changes in Bluehill. Nothing moves; the next test runs as set."""
    parts = []
    for n in names:
        s = studies[n]
        if s.get("kind") == "balance":
            parts.append(f"{n}: balance {s.get('channel')} (its reading set to zero)")
        else:
            sp = s.get("specimen", 0)
            what = ", ".join(f"{p} = {v['value']:g} {v['unit']}" if isinstance(v, dict) else f"{p} = {v!r}"
                             for p, v in (s.get("set") or {}).items())
            parts.append(f"{n}: {what} ({'the sample and default specimen' if not sp else f'specimen {sp}'})")
    return ("instront will change in Bluehill: " + "; ".join(parts) + ". Nothing moves; the next test runs with "
            "these settings. May it go ahead? Answer yes or no.")
