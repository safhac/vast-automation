"""Phase 1: pure model tests — no mocking, no I/O."""
import pytest
from vast_automation.model import (
    BotState,
    BootFailed,
    BootReady,
    BootStatus,
    InstanceLaunched,
    MachineBlacklisted,
    Msg,
    SSHReady,
    ServerReady,
)
from vast_automation.ssh import SSHTarget


TARGET = SSHTarget(host="1.2.3.4", port=22022, key_path="~/.ssh/vast")


def test_botstate_defaults():
    s = BotState()
    assert s.instance_id is None
    assert s.is_live is False
    assert s.ssh_ready is False
    assert s.ssh_cmd() is None
    assert s.blacklist == frozenset()
    assert s.abort_requested is False


def test_botstate_is_live():
    s = BotState(instance_id=42, machine_id=7)
    assert s.is_live is True


def test_botstate_ssh_ready():
    s = BotState(ssh_target=TARGET)
    assert s.ssh_ready is True


def test_botstate_ssh_cmd():
    s = BotState(ssh_target=TARGET)
    assert s.ssh_cmd() == "ssh -i ~/.ssh/vast -p 22022 root@1.2.3.4"


def test_botstate_ssh_cmd_none_when_not_ready():
    s = BotState()
    assert s.ssh_cmd() is None


def test_botstate_frozen():
    s = BotState()
    with pytest.raises(Exception):
        s.instance_id = 1  # type: ignore


def test_botstate_to_dict_round_trip():
    s = BotState(
        instance_id=10, machine_id=20,
        ssh_target=SSHTarget(host="a.b.c", port=12345, key_path="~/.ssh/vast"),
        home_dir="/root", server_url="http://x.com",
        blacklist=frozenset({1, 2, 3}),
    )
    d = s.to_dict()
    s2 = BotState.from_dict(d)
    assert s2.instance_id        == 10
    assert s2.machine_id         == 20
    assert s2.ssh_target.host    == "a.b.c"
    assert s2.ssh_target.port    == 12345
    assert s2.home_dir           == "/root"
    assert s2.server_url         == "http://x.com"
    assert s2.blacklist          == frozenset({1, 2, 3})


def test_botstate_from_dict_empty():
    s = BotState.from_dict({})
    assert s == BotState()


def test_botstate_from_dict_missing_key_path():
    """Legacy state.json without ssh_key_path loads as ssh_target=None."""
    d = {"ssh_host": "1.2.3.4", "ssh_port": 22}
    s = BotState.from_dict(d)
    assert s.ssh_target is None


def test_msg_subclasses_registered():
    registry = type(Msg)._registry
    for name in ["InstanceLaunched", "SSHReady", "ServerReady", "InstanceDestroyed",
                 "MachineBlacklisted", "AbortRequested"]:
        assert name in registry


def test_boot_events_frozen():
    e = BootStatus(text="hello")
    with pytest.raises(Exception):
        e.text = "world"  # type: ignore


def test_boot_failed_defaults():
    e = BootFailed(iid=0, reason="no offer")
    assert e.blacklist is False


def test_instance_launched_fields():
    msg = InstanceLaunched(instance_id=99, machine_id=7)
    assert msg.instance_id == 99
    assert msg.machine_id  == 7


def test_ssh_ready_fields():
    msg = SSHReady(target=TARGET, home_dir="/root")
    assert msg.target   == TARGET
    assert msg.home_dir == "/root"


def test_server_ready_field():
    msg = ServerReady(url="https://example.com")
    assert msg.url == "https://example.com"


def test_machine_blacklisted_field():
    msg = MachineBlacklisted(machine_id=55)
    assert msg.machine_id == 55


def test_boot_ready_fields():
    e = BootReady(host="1.2.3.4", port=22)
    assert e.host == "1.2.3.4"
    assert e.port == 22
