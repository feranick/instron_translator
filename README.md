# instront: the Instron for LLM-based tools

instront (instron_translator) lets a chat run studies on the Instron (Instron 68TM-50): it writes `{name: study}`,
instront checks it against the limits a person set, runs it one request at a time with a person's go-ahead before
anything moves, and reports what it read back. On a shared facility PC it runs on labt (lab_translator): each
account's limits, usage, sessions paired from the user's own computer, the admin page.

TEMPLATE: what the Instron is, what instront does with it today, and what it does not do yet.

## Install (development)

```
python installer/labt.py install
pip install -e ".[mcp,test]"
pytest -q tests                     # on the simulated instrument
```

## Use

| | |
|---|---|
| a chat on the instrument PC or over SSH | `instront-mcp` (stdio) |
| a facility user's chat | `instront session` at the PC, then labt-client pairs (labt's USER_GUIDE) |
| the command line | `instront --help` |
| the simulator | `INSTRONT_MODE=sim` |

## Documents

`GUIDE.md` (how to build instront for the instrument), `CHANGELOG.md`, `planning.md`.

Generated from labt's translator template (labt 2026.12.10.20); `copier update` brings its later changes.
