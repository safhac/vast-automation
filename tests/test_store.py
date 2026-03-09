"""Phase 2: Store tests — uses tmp_path fixture only."""
import json
from pathlib import Path

import pytest

from vast_automation.model import (
    BotState,
    InstanceDestroyed,
    InstanceLaunched,
    MachineBlacklisted,
    SSHReady,
)
from vast_automation.ssh import SSHTarget
from vast_automation.store import Store

TARGET = SSHTarget(host="h", port=22, key_path="~/.ssh/vast")


def test_store_starts_empty(tmp_path):
    s = Store(tmp_path / "state.json")
    assert s.state == BotState()


def test_store_dispatch_updates_state(tmp_path):
    store = Store(tmp_path / "state.json")
    store.dispatch(InstanceLaunched(instance_id=1, machine_id=2))
    assert store.state.instance_id == 1
    assert store.state.machine_id  == 2


def test_store_persists_to_disk(tmp_path):
    path  = tmp_path / "state.json"
    store = Store(path)
    store.dispatch(InstanceLaunched(instance_id=5, machine_id=6))
    assert path.exists()
    d = json.loads(path.read_text())
    assert d["instance_id"] == 5


def test_store_loads_existing_state(tmp_path):
    path  = tmp_path / "state.json"
    state = BotState(instance_id=99, machine_id=88, blacklist=frozenset({3}))
    path.write_text(json.dumps(state.to_dict()))

    store = Store(path)
    assert store.state.instance_id == 99
    assert store.state.blacklist   == frozenset({3})


def test_store_accumulates_blacklist(tmp_path):
    store = Store(tmp_path / "state.json")
    store.dispatch(MachineBlacklisted(machine_id=10))
    store.dispatch(MachineBlacklisted(machine_id=20))
    assert store.state.blacklist == frozenset({10, 20})


def test_store_blacklist_survives_destroy(tmp_path):
    store = Store(tmp_path / "state.json")
    store.dispatch(InstanceLaunched(instance_id=1, machine_id=5))
    store.dispatch(MachineBlacklisted(machine_id=5))
    store.dispatch(InstanceDestroyed())
    assert store.state.instance_id is None
    assert store.state.blacklist   == frozenset({5})


def test_store_handles_corrupt_json(tmp_path):
    path = tmp_path / "state.json"
    path.write_text("not valid json{{{{")
    store = Store(path)  # should not raise
    assert store.state == BotState()


def test_store_migrates_legacy_blacklist(tmp_path):
    state_path = tmp_path / "state.json"
    bl_path    = tmp_path / "blacklist.json"
    state_path.write_text(json.dumps(BotState(blacklist=frozenset({1})).to_dict()))
    bl_path.write_text(json.dumps([2, 3]))

    store = Store(state_path)
    assert frozenset({1, 2, 3}) == store.state.blacklist
    assert not bl_path.exists()


def test_store_dispatch_returns_new_state(tmp_path):
    store = Store(tmp_path / "state.json")
    returned = store.dispatch(SSHReady(target=TARGET, home_dir="/root"))
    assert returned is store.state
    assert returned.ssh_target == TARGET


def test_store_no_singleton():
    """Two Store instances with different paths are independent."""
    import tempfile, os
    with tempfile.TemporaryDirectory() as d:
        p1 = Path(d) / "s1.json"
        p2 = Path(d) / "s2.json"
        s1 = Store(p1)
        s2 = Store(p2)
        s1.dispatch(InstanceLaunched(instance_id=1, machine_id=1))
        assert s2.state.instance_id is None
