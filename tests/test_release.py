"""The release's client job: labt's client.yml@client-v1 (labt 2026.12.12.4) builds the labt pyproject.toml pins,
through labt_install, so moving the pin is pyproject.toml alone (no workflow file to copy in)."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_the_client_job_builds_the_pinned_labt():
    wf = (ROOT / ".github" / "workflows" / "release.yml").read_text(encoding="utf-8")
    assert "uses: feranick/lab_translator/.github/workflows/client.yml@client-v1" in wf
    assert "client.yml@20" not in wf
    assert "labt_install: python installer/labt.py install" in wf and "tool: instront" in wf
    assert '"lab_translator==' in (ROOT / "pyproject.toml").read_text(encoding="utf-8")
