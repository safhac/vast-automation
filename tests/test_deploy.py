"""Phase 5: deploy.py tests — mocks SSH/SCP calls."""
import os
import tempfile
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch, call

import pytest

from vast_automation.config import DeployConfig
from vast_automation.deploy import run_deploy
from vast_automation.ssh import SSHTarget


TARGET = SSHTarget(host="1.2.3.4", port=22, key_path="~/.ssh/vast")


@pytest.fixture
def tmp_files(tmp_path):
    f1 = tmp_path / "docker-compose.yml"
    f1.write_text("version: '3'")
    d1 = tmp_path / "frontend"
    d1.mkdir()
    (d1 / "index.html").write_text("<html/>")
    return tmp_path, f1, d1


@pytest.fixture
def deploy_config(tmp_files):
    tmp_path, f1, d1 = tmp_files
    return DeployConfig(
        files             = ((f1, "docker-compose.yml"),),
        dirs              = ((d1, "frontend"),),
        env               = {"MY_TOKEN": "secret"},
        pre_start_check   = "docker info > /dev/null 2>&1",
        pre_start_timeout = 30,
        pull_command      = "docker compose pull 2>&1",
        up_command        = "docker compose up -d 2>&1",
        public_ip_command = "curl -4 -sf https://ifconfig.me",
        log_command       = "docker compose logs --tail 30 2>&1",
        webapp_url        = "",
    )


def _ssh_mock(returncode=0, output="1.2.3.4"):
    """Returns a sync mock that returns (returncode, output)."""
    m = MagicMock(return_value=(returncode, output))
    return m


def _scp_mock(returncode=0):
    m = MagicMock(return_value=(returncode, ""))
    return m


@pytest.mark.asyncio
async def test_run_deploy_success(deploy_config):
    progress_calls = []

    async def progress(text):
        progress_calls.append(text)

    with patch("vast_automation.deploy._ssh.run_ssh", _ssh_mock(0, "1.2.3.4")), \
         patch("vast_automation.deploy._ssh.run_scp", _scp_mock(0)):
        url = await run_deploy(
            target=TARGET, home_dir="/root",
            config=deploy_config,
            progress=progress,
        )

    assert url is not None
    assert "1.2.3.4" in url or "8000" in url


@pytest.mark.asyncio
async def test_run_deploy_uses_webapp_url_if_set(tmp_files, tmp_path):
    tmp_path, f1, d1 = tmp_files
    config = DeployConfig(
        files             = ((f1, "docker-compose.yml"),),
        dirs              = (),
        env               = {},
        pre_start_check   = "docker info > /dev/null 2>&1",
        pre_start_timeout = 30,
        pull_command      = "docker compose pull 2>&1",
        up_command        = "docker compose up -d 2>&1",
        public_ip_command = "curl -4 -sf https://ifconfig.me",
        log_command       = "docker compose logs --tail 30 2>&1",
        webapp_url        = "https://custom.example.com",
    )

    with patch("vast_automation.deploy._ssh.run_ssh", _ssh_mock(0, "1.2.3.4")), \
         patch("vast_automation.deploy._ssh.run_scp", _scp_mock(0)):
        url = await run_deploy(
            target=TARGET, home_dir="/root",
            config=config,
            progress=AsyncMock(),
        )

    assert url == "https://custom.example.com"


@pytest.mark.asyncio
async def test_run_deploy_scp_failure_returns_none(deploy_config):
    with patch("vast_automation.deploy._ssh.run_ssh", _ssh_mock(0, "1.2.3.4")), \
         patch("vast_automation.deploy._ssh.run_scp", _scp_mock(1)):
        url = await run_deploy(
            target=TARGET, home_dir="/root",
            config=deploy_config,
            progress=AsyncMock(),
        )

    assert url is None


@pytest.mark.asyncio
async def test_run_deploy_docker_timeout_returns_none(tmp_files, tmp_path):
    tmp_path, f1, _ = tmp_files
    config = DeployConfig(
        files             = ((f1, "docker-compose.yml"),),
        dirs              = (),
        env               = {},
        pre_start_check   = "docker info > /dev/null 2>&1",
        pre_start_timeout = 0,  # immediate timeout
        pull_command      = "docker compose pull 2>&1",
        up_command        = "docker compose up -d 2>&1",
        public_ip_command = "curl -4 -sf https://ifconfig.me",
        log_command       = "docker compose logs --tail 30 2>&1",
        webapp_url        = "",
    )

    # SSH always returns rc=1 (docker not ready)
    with patch("vast_automation.deploy._ssh.run_ssh", _ssh_mock(1, "")), \
         patch("vast_automation.deploy._ssh.run_scp", _scp_mock(0)):
        url = await run_deploy(
            target=TARGET, home_dir="/root",
            config=config,
            progress=AsyncMock(),
        )

    assert url is None


@pytest.mark.asyncio
async def test_run_deploy_pull_failure_returns_none(tmp_files, tmp_path):
    tmp_path, f1, _ = tmp_files
    config = DeployConfig(
        files             = ((f1, "docker-compose.yml"),),
        dirs              = (),
        env               = {},
        pre_start_check   = "docker info > /dev/null 2>&1",
        pre_start_timeout = 30,
        pull_command      = "docker compose pull 2>&1",
        up_command        = "docker compose up -d 2>&1",
        public_ip_command = "curl -4 -sf https://ifconfig.me",
        log_command       = "docker compose logs --tail 30 2>&1",
        webapp_url        = "",
    )

    def ssh_side_effect(target, cmd, capture=False):
        if "docker info" in cmd:
            return (0, "")         # docker ready
        if "pull" in cmd:
            return (1, "pull err") # pull fails
        return (0, "1.2.3.4")

    with patch("vast_automation.deploy._ssh.run_ssh", side_effect=ssh_side_effect), \
         patch("vast_automation.deploy._ssh.run_scp", _scp_mock(0)):
        url = await run_deploy(
            target=TARGET, home_dir="/root",
            config=config,
            progress=AsyncMock(),
        )

    assert url is None


@pytest.mark.asyncio
async def test_run_deploy_writes_env_file(deploy_config, tmp_path):
    """Verify .env is uploaded (SCP called with a temp file)."""
    scp_calls = []

    def scp_side(target, local_path, remote_path):
        scp_calls.append((str(local_path), remote_path))
        return (0, "")

    with patch("vast_automation.deploy._ssh.run_ssh", _ssh_mock(0, "1.2.3.4")), \
         patch("vast_automation.deploy._ssh.run_scp", side_effect=scp_side):
        await run_deploy(
            target=TARGET, home_dir="/root",
            config=deploy_config,
            progress=AsyncMock(),
        )

    remote_paths = [r for _, r in scp_calls]
    assert any(".env" in r for r in remote_paths)
