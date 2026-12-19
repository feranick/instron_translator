"""What the template's tests need to know about the Instron: studies of instront's kinds, and how its simulator is set.

labt's `copier update` never overwrites this file (copier.yml: _skip_if_exists), so the template's tests (test_guards,
test_requests, test_session, test_facility, test_bridge) take their kinds from here and come through each update with
no conflict. Change it when the kinds or the simulator change. A name set to None: the Instron has nothing like it,
and the tests that need it skip, naming it. instront's own tests are in test_instront.py and test_bluehill.py.
"""
from instron_translator import bluehill


def lasting(seconds: float) -> dict:
    """A study that takes about `seconds`, needs no go-ahead, sets nothing, and ends within a second of a STOP: a read,
    one reading a second."""
    return {"kind": "read", "seconds": seconds, "every_s": 1}


QUICK = {"kind": "read"}                # one reading; read is among studies.DEFAULT_KINDS

# A study that needs the go-ahead (studies.GO_AHEAD_KINDS: test_settings, balance; not in DEFAULT_KINDS), and the
# words its question names. instront moves nothing, and what it sets in Bluehill stays (planning.md 7): SETS None,
# "the go-ahead kinds set things meant to stay" (labt 2026.12.15.5), so only the put-back test skips.
GO_AHEAD = {"kind": "balance", "channel": "Force"}
GO_AHEAD_ASKS = "balance Force"         # in the go-ahead's question
SETS = None

# Studies of its kinds refused, each with a part of what the refusal says (an unknown kind is tested anyway).
INVALID = [({"kind": "read", "every_s": 0.5}, "every_s: a number, 1 or more"),
           ({"kind": "read", "seconds": -1}, "seconds: a number, 0 or more"),
           ({"kind": "read", "channels": "Force"}, "channels: a list of channel names"),
           ({"kind": "results", "table": 3}, "table: 1 or 2"),
           ({"kind": "results", "which": "all"}, "which: one of results, statistics, both"),
           ({"kind": "read", "speed": 2}, "unknown keys speed")]

# Every number a chat can send, as (a study, its field): NaN and Infinity must be refused in each.
NUMBERS = [({"kind": "read", "seconds": 2}, "seconds"), ({"kind": "read", "every_s": 1}, "every_s"),
           ({"kind": "results", "table": 1}, "table")]

# The limit set both by the profile (limits.study_minutes_max) and by the facility admin: a read within it, one beyond
# it (but within the profile's default, 30 min), and a part of the refusal.
LIMIT = {"name": "study_minutes_max", "value": 1, "within": {"kind": "read", "seconds": 60},
         "beyond": {"kind": "read", "seconds": 120}, "says": "1 min"}

# A study whose result names a plot page (labt 2026.12.17.5): a read over 2 s draws its channels against time.
PLOT = {"kind": "read", "channels": ["Force", "Displacement"], "seconds": 2, "every_s": 1}

# The simulator (bluehill.SimBluehill, through instrument.Instron).
READING = ("state", "BluehillHome")     # a value status() and snapshot() report, as sim() sets it
# A STOP ends a read between two readings and sends nothing to Bluehill: it changes nothing there.
STOP_LEAVES = None
HEAVY = ()                              # modules instront-mcp must start without (with instron_translator.instrument)


def sim(**state) -> None:
    """Set the simulated Bluehill (bluehill.sim_set): READING's key, `dialogs` (below), running, specimens..."""
    bluehill.sim_set(**state)


def dialogs(*titles: str) -> None:
    """Bluehill's open dialogs, by their prompts; none: closed. Only the simulator can say a dialog is open: Bluehill's
    API calls back when one opens, never when it closes (Instron.dialogs), so the real helper reports none yet."""
    sim(dialogs=list(titles))
