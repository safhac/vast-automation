from dataclasses import replace

from vast_automation.model import (
    BotState,
    Msg,
    AbortRequested,
    InstanceDestroyed,
    InstanceLaunched,
    MachineBlacklisted,
    SSHReady,
    ServerReady,
)


def update(state: BotState, msg: Msg) -> BotState:
    """Pure state transition — no I/O, no side effects."""
    match msg:
        case InstanceLaunched(instance_id=iid, machine_id=mid):
            return replace(state, instance_id=iid, machine_id=mid, abort_requested=False)

        case SSHReady(target=t, home_dir=d):
            return replace(state, ssh_target=t, home_dir=d)

        case ServerReady(url=u):
            return replace(state, server_url=u)

        case MachineBlacklisted(machine_id=mid):
            return replace(state, blacklist=state.blacklist | {mid})

        case InstanceDestroyed():
            # Preserve only the blacklist across the reset
            return BotState(blacklist=state.blacklist)

        case AbortRequested():
            return replace(state, abort_requested=True)

        case _:
            return state
