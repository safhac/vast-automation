from __future__ import annotations

import subprocess
from dataclasses import dataclass
from pathlib import Path

_BASE_OPTS = [
    "-o", "StrictHostKeyChecking=no",
    "-o", "ConnectTimeout=10",
]


@dataclass(frozen=True)
class SSHTarget:
    host: str
    port: int
    key_path: str
    user: str = "root"

    @property
    def userhost(self) -> str:
        return f"{self.user}@{self.host}"


def run_ssh(
    target: SSHTarget,
    command: str,
    capture: bool = False,
) -> tuple[int, str] | int:
    result = subprocess.run(
        ["ssh", "-p", str(target.port), "-i", target.key_path, *_BASE_OPTS, target.userhost, command],
        capture_output=capture,
        text=True,
    )
    return (result.returncode, result.stdout.strip()) if capture else result.returncode


def run_scp(
    target: SSHTarget,
    local_path: str | Path,
    remote_path: str,
) -> tuple[int, str]:
    result = subprocess.run(
        ["scp", "-P", str(target.port), "-i", target.key_path, *_BASE_OPTS,
         str(local_path), f"{target.userhost}:{remote_path}"],
        capture_output=True,
        text=True,
    )
    return result.returncode, result.stderr.strip()
