from __future__ import annotations

import asyncio
from typing import Callable

from telegram import Update
from telegram.ext import ContextTypes

from vast_automation.config import DeployConfig, OfferFilter, InstanceSpec, RuntimeConfig
from vast_automation.deploy import run_deploy
from vast_automation.model import (
    AbortRequested,
    BootFailed,
    BootReady,
    BootStatus,
    InstanceDestroyed,
    InstanceLaunched,
    MachineBlacklisted,
    SSHReady,
    ServerReady,
)
from vast_automation.ssh import SSHTarget
from vast_automation.store import Store
from vast_automation.vast import VastClient, boot_instance


async def _edit(msg, text: str, **kwargs) -> None:
    try:
        await msg.edit_text(text, **kwargs)
    except Exception as e:
        if "not modified" not in str(e).lower():
            raise


def make_lifecycle_handlers(
    store: Store,
    client: VastClient,
    offer_filter: OfferFilter,
    spec: InstanceSpec,
    deploy_config: DeployConfig,
    runtime: RuntimeConfig,
) -> dict[str, Callable]:

    async def cmd_server_up(update: Update, ctx: ContextTypes.DEFAULT_TYPE) -> None:
        if store.state.is_live:
            await update.message.reply_text("Server already running. Use /kill first.")
            return

        msg = await update.message.reply_text(
            f"Searching for {offer_filter.gpu_name} (preferred regions, disk≥{offer_filter.min_disk_gb} GB)…"
        )

        host = port = None

        for attempt in range(1, runtime.max_rent_attempts + 1):

            offers = await asyncio.to_thread(
                client.search_offers, store.state.blacklist, offer_filter
            )
            if not offers:
                await _edit(msg, f"No {offer_filter.gpu_name} offers found matching criteria.")
                return

            offer = offers[0]
            await _edit(
                msg,
                f"Attempt {attempt}/{runtime.max_rent_attempts}: "
                f"{offer.get('geolocation')} "
                f"@ ${offer.get('dph_total', 0):.3f}/hr  "
                f"disk={offer.get('disk_space', '?')} GB …",
            )

            boot_ok = False
            async for event in boot_instance(offer, spec, client, runtime.boot_timeout_s):

                if store.state.abort_requested:
                    await _edit(msg, "Aborted.")
                    return

                match event:
                    case InstanceLaunched() as ev:
                        store.dispatch(ev)
                        await _edit(
                            msg,
                            f"Attempt {attempt}: Launched #{ev.instance_id}. Waiting for boot…",
                        )

                    case BootStatus(text=t):
                        await _edit(
                            msg,
                            f"Attempt {attempt}: Booting…\n`{t}`",
                            parse_mode="Markdown",
                        )

                    case BootFailed(iid=iid, reason=reason, blacklist=bl):
                        label = "blacklisting & retrying" if bl else "retrying"
                        await _edit(msg, f"Attempt {attempt}: {reason} — {label}…")
                        if iid:
                            await asyncio.to_thread(client.destroy_instance, iid)
                        if bl:
                            store.dispatch(MachineBlacklisted(machine_id=offer["machine_id"]))
                        store.dispatch(InstanceDestroyed())

                    case BootReady(host=h, port=p):
                        host, port = h, p
                        boot_ok = True

            if not boot_ok:
                continue

            # ── SSH warmup + home_dir detection ───────────────────────────────
            await _edit(msg, "Warming up SSH connection…")
            from vast_automation import ssh as _ssh
            target = SSHTarget(host=host, port=port, key_path=runtime.ssh_key_path)
            home_dir: str | None = None
            for _ in range(runtime.ssh_warmup_attempts):
                rc, out = await asyncio.to_thread(
                    _ssh.run_ssh, target, "echo $HOME", True
                )
                if rc == 0 and out:
                    home_dir = out
                    break
                await asyncio.sleep(runtime.ssh_warmup_sleep_s)
            else:
                await _edit(msg, "SSH not ready after retries.")
                return

            store.dispatch(SSHReady(target=target, home_dir=home_dir))

            # ── Deploy ────────────────────────────────────────────────────────
            async def progress(text: str) -> None:
                await _edit(msg, text)

            url = await run_deploy(
                target=target,
                home_dir=home_dir,
                config=deploy_config,
                progress=progress,
            )
            if url is None:
                return

            store.dispatch(ServerReady(url=url))
            await _edit(
                msg,
                f"Server ready!\n\nURL: {url}\nSSH: `{store.state.ssh_cmd()}`",
                parse_mode="Markdown",
            )
            return

        await _edit(msg, "All attempts failed. Check state.json blacklist and try again.")

    async def cmd_stop(update: Update, ctx: ContextTypes.DEFAULT_TYPE) -> None:
        state = store.state
        if not state.is_live:
            await update.message.reply_text("No active server.")
            return
        await update.message.reply_text("Stopping instance…")
        await asyncio.to_thread(client.stop_instance, state.instance_id)
        store.dispatch(InstanceDestroyed())
        await update.message.reply_text("Stopped.")

    async def cmd_kill(update: Update, ctx: ContextTypes.DEFAULT_TYPE) -> None:
        state = store.state
        if not state.is_live:
            await update.message.reply_text("No active server.")
            return
        store.dispatch(AbortRequested())
        await update.message.reply_text(f"Destroying #{state.instance_id}…")
        await asyncio.to_thread(client.destroy_instance, state.instance_id)
        store.dispatch(InstanceDestroyed())
        await update.message.reply_text("Done.")

    return {
        "server_up": cmd_server_up,
        "stop":      cmd_stop,
        "kill":      cmd_kill,
    }
