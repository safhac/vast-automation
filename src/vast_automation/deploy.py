from __future__ import annotations

import asyncio
import os
import tempfile
import time
from pathlib import Path
from typing import Awaitable, Callable

from vast_automation import ssh as _ssh
from vast_automation.config import DeployConfig
from vast_automation.ssh import SSHTarget


async def run_deploy(
    target: SSHTarget,
    home_dir: str,
    config: DeployConfig,
    progress: Callable[[str], Awaitable[None]],
) -> str | None:
    """
    Upload files, write .env, wait for Docker, pull images, start containers.

    Returns the resolved webapp URL on success, or None on failure.
    The `progress` callback is called with a status string at each step —
    wire it to Telegram edit_text, print(), or a test stub.
    """

    def ssh(cmd: str) -> tuple[int, str]:
        return _ssh.run_ssh(target, cmd, capture=True)

    async def async_ssh(cmd: str) -> tuple[int, str]:
        return await asyncio.to_thread(ssh, cmd)

    async def scp(local: Path, remote: str) -> bool:
        rc, err = await asyncio.to_thread(_ssh.run_scp, target, local, remote)
        if rc != 0:
            await progress(f"SCP failed for {local.name}:\n{err}")
            return False
        return True

    # ── Upload individual files ────────────────────────────────────────────────
    for local, remote_name in config.files:
        await progress(f"Uploading {local.name}…")
        if not await scp(local, f"{home_dir}/{remote_name}"):
            return None

    # ── Upload directory top-level files ──────────────────────────────────────
    for local_dir, remote_dir in config.dirs:
        await progress(f"Uploading {local_dir.name}/…")
        await async_ssh(f"mkdir -p {home_dir}/{remote_dir}")
        for f in local_dir.iterdir():
            if f.is_file():
                if not await scp(f, f"{home_dir}/{remote_dir}/{f.name}"):
                    return None

    # ── Write .env via tempfile SCP ───────────────────────────────────────────
    if config.env:
        with tempfile.NamedTemporaryFile(mode="w", suffix=".env", delete=False) as tmp:
            for k, v in config.env.items():
                tmp.write(f"{k}={v}\n")
            tmp_path = tmp.name
        try:
            if not await scp(Path(tmp_path), f"{home_dir}/.env"):
                return None
        finally:
            os.unlink(tmp_path)

    # ── Wait for pre-start condition (e.g. Docker daemon) ─────────────────────
    await progress("Waiting for Docker daemon…")
    deadline = time.time() + config.pre_start_timeout
    while time.time() < deadline:
        rc, _ = await async_ssh(config.pre_start_check)
        if rc == 0:
            break
        await asyncio.sleep(10)
    else:
        await progress("Docker daemon not ready.")
        return None

    # ── docker compose pull ────────────────────────────────────────────────────
    await progress("Pulling images…")
    rc, out = await async_ssh(f"cd {home_dir} && {config.pull_command}")
    if rc != 0:
        await progress(f"pull failed:\n{out[-2000:]}")
        return None

    # ── docker compose up -d ──────────────────────────────────────────────────
    await progress("Starting containers…")
    rc, out = await async_ssh(f"cd {home_dir} && {config.up_command}")
    if rc != 0:
        await progress(f"up failed:\n{out[-2000:]}")
        return None

    # ── Resolve public URL ─────────────────────────────────────────────────────
    _, public_ip = await async_ssh(config.public_ip_command)
    url = config.webapp_url or (f"http://{public_ip}:8000" if public_ip else f"http://{target.host}:8000")
    return url
