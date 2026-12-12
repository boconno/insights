"""Checks on the Raspberry Pi deployment files (they can't run here, so check what we can)."""

import shutil
import subprocess
from pathlib import Path

import pytest

from insights import cli

DEPLOY = Path(__file__).resolve().parents[1] / "deploy" / "raspberry-pi"
SERVICE = DEPLOY / "insights-api.service"
SCRIPTS = ["setup.sh", "update.sh"]


def settings(path: Path) -> dict[str, list[str]]:
    out: dict[str, list[str]] = {}
    for line in path.read_text().splitlines():
        if "=" in line and not line.lstrip().startswith("#") and not line.startswith("["):
            key, _, value = line.partition("=")
            out.setdefault(key.strip(), []).append(value.strip())
    return out


def test_service_runs_sandboxed_as_its_own_user():
    unit = settings(SERVICE)
    assert unit["User"] == ["insights"] and unit["Group"] == ["insights"]
    assert unit["SupplementaryGroups"] == ["platform-export"]
    for key, value in {
        "NoNewPrivileges": "yes",
        "ProtectSystem": "strict",
        "ProtectHome": "yes",
        "PrivateTmp": "yes",
        "PrivateDevices": "yes",
        "UMask": "0077",
        "CapabilityBoundingSet": "",
        "StateDirectory": "insights",
        "StateDirectoryMode": "0700",
        "IPAddressAllow": "localhost",
        "IPAddressDeny": "any",
        "SystemCallFilter": "@system-service",
    }.items():
        assert unit[key] == [value], key
    assert unit["ReadWritePaths"] == [
        "/opt/insights/transform/target",
        "-/var/lib/pipeline-status/insights",
    ]
    assert unit["MemoryMax"] == ["600M"] and int(unit["Nice"][0]) > 0
    assert "time-sync.target" in unit["After"][0]


def test_build_runs_in_its_own_process_before_serving_on_loopback():
    unit = settings(SERVICE)
    assert unit["ExecStartPre"] == ["/opt/insights/.venv/bin/insights build"]
    assert unit["ExecStart"] == [
        "/opt/insights/.venv/bin/insights serve --port ${INSIGHTS_API_PORT}"
    ]


def test_settings_point_at_the_platform_folders_and_hold_no_secrets():
    env = settings(DEPLOY / "settings.env")
    assert env["INSIGHTS_PARQUET_ROOT"] == ["/var/lib/platform-export"]
    assert env["INSIGHTS_STATUS_DIR"] == ["/var/lib/pipeline-status/insights"]
    assert env["INSIGHTS_API_PORT"] == ["8765"]
    assert not [k for k in env if any(w in k for w in ("SECRET", "TOKEN", "PASSWORD", "KEY"))]


def test_tunnel_key_can_only_forward_to_the_api():
    setup = (DEPLOY / "setup.sh").read_text()
    assert 'restrict,port-forwarding,permitopen="127.0.0.1:%s",command="/bin/false"' in setup
    assert "API_PORT=8765" in setup
    assert "--shell /usr/sbin/nologin" in setup


@pytest.mark.parametrize("path", [SERVICE.name, *SCRIPTS, "settings.env"])
def test_nothing_touches_whoop_pipeline(path):
    lines = (DEPLOY / path).read_text().lower().splitlines()
    assert not [line for line in lines if "whoop" in line and not line.lstrip().startswith("#")]


@pytest.mark.parametrize("script", SCRIPTS)
def test_scripts_parse_and_are_executable_in_git(script):
    subprocess.run(["bash", "-n", str(DEPLOY / script)], check=True)
    if shutil.which("git"):
        mode = subprocess.run(
            ["git", "ls-files", "-s", f"deploy/raspberry-pi/{script}"],
            cwd=DEPLOY.parents[1],
            capture_output=True,
            text=True,
        ).stdout.split(" ")[0]
        assert mode in {"100755", ""}, script  # "" before the file is first committed


def test_build_waits_for_missing_exports(tmp_path, monkeypatch):
    monkeypatch.setenv("INSIGHTS_PARQUET_ROOT", str(tmp_path))
    with pytest.raises(SystemExit, match="waiting for exports: amex/"):
        cli.main(["build"])
