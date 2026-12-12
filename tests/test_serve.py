"""`insights serve` binds only to 127.0.0.1 or a group-only Unix socket."""

import socket
import stat

import pytest

from insights import cli
from insights.cli import bind_socket


@pytest.fixture
def short_dir(tmp_path_factory):
    # macOS limits Unix socket paths to ~104 bytes; pytest's tmp paths can be longer.
    import tempfile
    from pathlib import Path

    with tempfile.TemporaryDirectory(dir="/tmp" if Path("/tmp").is_dir() else None) as d:
        yield Path(d)


def test_socket_is_group_only(short_dir):
    path = short_dir / "api.sock"
    sock = bind_socket(path)
    try:
        assert stat.S_ISSOCK(path.lstat().st_mode)
        assert stat.S_IMODE(path.stat().st_mode) == 0o660
    finally:
        sock.close()


def test_replaces_a_stale_socket(short_dir):
    path = short_dir / "api.sock"
    stale = socket.socket(socket.AF_UNIX)
    stale.bind(str(path))
    stale.close()
    sock = bind_socket(path)
    sock.close()


def test_refuses_to_replace_a_regular_file(short_dir):
    path = short_dir / "api.sock"
    path.write_text("not a socket")
    with pytest.raises(SystemExit, match="not a socket"):
        bind_socket(path)
    assert path.read_text() == "not a socket"


def test_tcp_is_loopback_only(monkeypatch):
    seen = {}
    monkeypatch.setattr("uvicorn.run", lambda app, **kw: seen.update(kw))
    monkeypatch.setattr("insights.api.app.create_app", lambda **kw: object())
    cli.main(["serve", "--port", "9000"])
    assert seen["host"] == "127.0.0.1" and seen["port"] == 9000


def test_no_host_option():
    with pytest.raises(SystemExit):
        cli.main(["serve", "--host", "0.0.0.0"])
