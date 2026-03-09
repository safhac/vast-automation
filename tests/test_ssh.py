"""Phase 3: SSH tests — mocks subprocess.run."""
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from vast_automation.ssh import SSHTarget, run_scp, run_ssh


TARGET = SSHTarget(host="host", port=22, key_path="~/.ssh/vast")


@pytest.fixture
def mock_run():
    with patch("vast_automation.ssh.subprocess.run") as m:
        yield m


def _make_result(returncode=0, stdout="", stderr=""):
    r = MagicMock()
    r.returncode = returncode
    r.stdout     = stdout
    r.stderr     = stderr
    return r


# ── SSHTarget unit tests ───────────────────────────────────────────────────────

def test_sshs_target_defaults():
    t = SSHTarget(host="1.2.3.4", port=22, key_path="/key")
    assert t.user == "root"
    assert t.userhost == "root@1.2.3.4"


def test_ssh_target_custom_user():
    t = SSHTarget(host="h", port=22, key_path="/k", user="ubuntu")
    assert t.userhost == "ubuntu@h"


def test_ssh_target_frozen():
    t = SSHTarget(host="h", port=22, key_path="/k")
    with pytest.raises(Exception):
        t.host = "other"  # type: ignore


def test_ssh_target_fields():
    t = SSHTarget(host="myhost", port=12345, key_path="/custom/key")
    assert t.host == "myhost"
    assert t.port == 12345
    assert t.key_path == "/custom/key"


# ── run_ssh tests ──────────────────────────────────────────────────────────────

def test_run_ssh_success_no_capture(mock_run):
    mock_run.return_value = _make_result(returncode=0)
    rc = run_ssh(TARGET, "ls", capture=False)
    assert rc == 0
    cmd = mock_run.call_args[0][0]
    assert "ssh" in cmd
    assert "-i" in cmd
    assert "~/.ssh/vast" in cmd
    assert "root@host" in cmd


def test_run_ssh_capture_returns_tuple(mock_run):
    mock_run.return_value = _make_result(returncode=0, stdout="  /root  ")
    result = run_ssh(TARGET, "echo $HOME", capture=True)
    assert isinstance(result, tuple)
    rc, out = result
    assert rc  == 0
    assert out == "/root"


def test_run_ssh_failure(mock_run):
    mock_run.return_value = _make_result(returncode=1)
    rc = run_ssh(TARGET, "false", capture=False)
    assert rc == 1


def test_run_ssh_uses_port(mock_run):
    mock_run.return_value = _make_result(returncode=0)
    t = SSHTarget(host="host", port=12345, key_path="~/.ssh/vast")
    run_ssh(t, "ls", capture=False)
    cmd = mock_run.call_args[0][0]
    assert "12345" in cmd


def test_run_ssh_custom_key_path(mock_run):
    mock_run.return_value = _make_result(returncode=0)
    t = SSHTarget(host="host", port=22, key_path="/custom/key")
    run_ssh(t, "ls", capture=False)
    cmd = mock_run.call_args[0][0]
    assert "/custom/key" in cmd


def test_run_ssh_strict_host_checking_disabled(mock_run):
    mock_run.return_value = _make_result(returncode=0)
    run_ssh(TARGET, "ls", capture=False)
    cmd = mock_run.call_args[0][0]
    assert "StrictHostKeyChecking=no" in cmd


# ── run_scp tests ──────────────────────────────────────────────────────────────

def test_run_scp_success(mock_run):
    mock_run.return_value = _make_result(returncode=0, stderr="")
    rc, err = run_scp(TARGET, Path("/tmp/file.txt"), "/root/file.txt")
    assert rc  == 0
    assert err == ""
    cmd = mock_run.call_args[0][0]
    assert "scp" in cmd
    assert "-i" in cmd
    assert "~/.ssh/vast" in cmd


def test_run_scp_failure(mock_run):
    mock_run.return_value = _make_result(returncode=1, stderr="Permission denied")
    rc, err = run_scp(TARGET, Path("/tmp/f.txt"), "/root/f.txt")
    assert rc  == 1
    assert "Permission denied" in err


def test_run_scp_uses_port(mock_run):
    mock_run.return_value = _make_result(returncode=0)
    t = SSHTarget(host="host", port=54321, key_path="~/.ssh/vast")
    run_scp(t, Path("/f"), "/r")
    cmd = mock_run.call_args[0][0]
    assert "54321" in cmd
