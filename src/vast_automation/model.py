from __future__ import annotations

from dataclasses import dataclass, field
from typing import ClassVar

from vast_automation.ssh import SSHTarget


# ── Msg metaclass: auto-registers every subclass by name ─────────────────────

class MsgMeta(type):
    _registry: ClassVar[dict[str, type]] = {}

    def __new__(mcs, name: str, bases: tuple, ns: dict) -> type:
        cls = super().__new__(mcs, name, bases, ns)
        if bases:  # skip Msg itself
            mcs._registry[name] = cls
        return cls


@dataclass(frozen=True)
class Msg(metaclass=MsgMeta):
    """Base for all state-transition messages."""


# ── State-change messages ─────────────────────────────────────────────────────

@dataclass(frozen=True)
class InstanceLaunched(Msg):
    instance_id: int
    machine_id: int


@dataclass(frozen=True)
class SSHReady(Msg):
    target: SSHTarget
    home_dir: str


@dataclass(frozen=True)
class ServerReady(Msg):
    url: str


@dataclass(frozen=True)
class InstanceDestroyed(Msg):
    pass


@dataclass(frozen=True)
class MachineBlacklisted(Msg):
    machine_id: int


@dataclass(frozen=True)
class AbortRequested(Msg):
    pass


# ── Boot-sequence events (yielded by vast.boot_instance generator) ────────────
# These are NOT state Msgs — they describe what happened during boot.
# Handlers pattern-match on them and decide which Msgs to dispatch.

@dataclass(frozen=True)
class BootEvent:
    """Base for boot-sequence events."""


@dataclass(frozen=True)
class BootStatus(BootEvent):
    text: str


@dataclass(frozen=True)
class BootFailed(BootEvent):
    iid: int
    reason: str
    blacklist: bool = False


@dataclass(frozen=True)
class BootReady(BootEvent):
    host: str
    port: int


# ── Immutable application state ───────────────────────────────────────────────

@dataclass(frozen=True)
class BotState:
    instance_id:     int | None        = None
    machine_id:      int | None        = None
    ssh_target:      SSHTarget | None  = None
    home_dir:        str | None        = None
    server_url:      str | None        = None
    blacklist:       frozenset[int]    = field(default_factory=frozenset)
    abort_requested: bool              = False

    # ── Computed properties — never stored ────────────────────────────────────

    @property
    def is_live(self) -> bool:
        return self.instance_id is not None

    @property
    def ssh_ready(self) -> bool:
        return self.ssh_target is not None

    def ssh_cmd(self) -> str | None:
        if not self.ssh_ready:
            return None
        t = self.ssh_target
        return f"ssh -i {t.key_path} -p {t.port} {t.userhost}"

    # ── Serialisation ─────────────────────────────────────────────────────────

    def to_dict(self) -> dict:
        t = self.ssh_target
        return {
            "instance_id": self.instance_id,
            "machine_id":  self.machine_id,
            "ssh_host":    t.host if t else None,
            "ssh_port":    t.port if t else None,
            "ssh_key_path": t.key_path if t else None,
            "ssh_user":    t.user if t else None,
            "home_dir":    self.home_dir,
            "server_url":  self.server_url,
            "blacklist":   sorted(self.blacklist),
        }

    @classmethod
    def from_dict(cls, d: dict) -> BotState:
        host     = d.get("ssh_host")
        port     = d.get("ssh_port")
        key_path = d.get("ssh_key_path")
        user     = d.get("ssh_user", "root")
        if host and port is not None and key_path:
            ssh_target = SSHTarget(host=host, port=port, key_path=key_path, user=user)
        else:
            ssh_target = None
        return cls(
            instance_id = d.get("instance_id"),
            machine_id  = d.get("machine_id"),
            ssh_target  = ssh_target,
            home_dir    = d.get("home_dir"),
            server_url  = d.get("server_url"),
            blacklist   = frozenset(d.get("blacklist", [])),
        )
