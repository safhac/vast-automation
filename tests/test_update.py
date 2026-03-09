"""Phase 1: pure update() tests — no mocking, no I/O."""
from vast_automation.model import (
    AbortRequested,
    BotState,
    InstanceDestroyed,
    InstanceLaunched,
    MachineBlacklisted,
    SSHReady,
    ServerReady,
)
from vast_automation.ssh import SSHTarget
from vast_automation.update import update

TARGET = SSHTarget(host="h", port=22, key_path="~/.ssh/vast")


def test_instance_launched():
    s = update(BotState(), InstanceLaunched(instance_id=42, machine_id=7))
    assert s.instance_id    == 42
    assert s.machine_id     == 7
    assert s.abort_requested is False


def test_instance_launched_clears_abort():
    s0 = BotState(abort_requested=True)
    s  = update(s0, InstanceLaunched(instance_id=1, machine_id=2))
    assert s.abort_requested is False


def test_ssh_ready():
    s = update(BotState(), SSHReady(target=TARGET, home_dir="/root"))
    assert s.ssh_target == TARGET
    assert s.home_dir   == "/root"


def test_server_ready():
    s = update(BotState(), ServerReady(url="https://x.com"))
    assert s.server_url == "https://x.com"


def test_machine_blacklisted_accumulates():
    s0 = BotState(blacklist=frozenset({1}))
    s1 = update(s0, MachineBlacklisted(machine_id=2))
    assert s1.blacklist == frozenset({1, 2})


def test_machine_blacklisted_idempotent():
    s0 = BotState(blacklist=frozenset({1}))
    s1 = update(s0, MachineBlacklisted(machine_id=1))
    assert s1.blacklist == frozenset({1})


def test_instance_destroyed_resets_state():
    s0 = BotState(
        instance_id=5, machine_id=6,
        ssh_target=TARGET, home_dir="/root",
        server_url="http://x.com",
        blacklist=frozenset({3}),
    )
    s1 = update(s0, InstanceDestroyed())
    assert s1.instance_id is None
    assert s1.ssh_target  is None
    assert s1.server_url  is None
    assert s1.blacklist   == frozenset({3})  # preserved


def test_abort_requested():
    s = update(BotState(), AbortRequested())
    assert s.abort_requested is True


def test_unknown_msg_is_noop():
    from dataclasses import dataclass
    from vast_automation.model import Msg

    @dataclass(frozen=True)
    class UnknownMsg(Msg):
        pass

    s0 = BotState(instance_id=1)
    s1 = update(s0, UnknownMsg())
    assert s1 is s0


def test_update_is_pure():
    """update() must not mutate the original state."""
    s0 = BotState(instance_id=1, blacklist=frozenset({1}))
    _  = update(s0, InstanceDestroyed())
    assert s0.instance_id == 1
    assert s0.blacklist   == frozenset({1})


def test_sequence():
    """Full lifecycle: launch → ssh → server ready → destroy."""
    t = SSHTarget(host="1.2.3.4", port=22022, key_path="~/.ssh/vast")
    s = BotState()
    s = update(s, InstanceLaunched(instance_id=10, machine_id=20))
    s = update(s, SSHReady(target=t, home_dir="/root"))
    s = update(s, ServerReady(url="http://1.2.3.4:8000"))
    assert s.is_live
    assert s.ssh_ready
    assert s.server_url == "http://1.2.3.4:8000"

    s = update(s, InstanceDestroyed())
    assert not s.is_live
    assert not s.ssh_ready
    assert s.server_url is None
