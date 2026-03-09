from __future__ import annotations

import asyncio
from typing import Callable

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update, WebAppInfo
from telegram.ext import ContextTypes

from vast_automation import ssh as _ssh
from vast_automation.config import DeployConfig, OfferFilter
from vast_automation.store import Store
from vast_automation.vast import VastClient


def make_info_handlers(
    store: Store,
    client: VastClient,
    offer_filter: OfferFilter,
    deploy_config: DeployConfig,
) -> dict[str, Callable]:

    async def cmd_start(update: Update, ctx: ContextTypes.DEFAULT_TYPE) -> None:
        if not store.state.is_live:
            await update.message.reply_text("Server not running. Use /server_up first.")
            return
        url = store.state.server_url or deploy_config.webapp_url
        keyboard = [[InlineKeyboardButton("Open App", web_app=WebAppInfo(url=url))]]
        await update.message.reply_text(
            "Open the app:", reply_markup=InlineKeyboardMarkup(keyboard)
        )

    async def cmd_status(update: Update, ctx: ContextTypes.DEFAULT_TYPE) -> None:
        state = store.state
        if not state.is_live:
            await update.message.reply_text("No active server.")
            return
        await update.message.reply_text(
            f"Instance: #{state.instance_id}\n"
            f"URL:      {state.server_url or '(not ready yet)'}\n"
            f"SSH:      {state.ssh_cmd() or '(connecting…)'}"
        )

    async def cmd_logs(update: Update, ctx: ContextTypes.DEFAULT_TYPE) -> None:
        state = store.state
        if not state.ssh_ready:
            await update.message.reply_text("No active server.")
            return
        home = state.home_dir or "/root"
        _, out = await asyncio.to_thread(
            _ssh.run_ssh,
            state.ssh_target,
            f"cd {home} && {deploy_config.log_command}",
            True,
        )
        await update.message.reply_text(f"```\n{out[-3000:]}\n```", parse_mode="Markdown")

    async def cmd_debug(update: Update, ctx: ContextTypes.DEFAULT_TYPE) -> None:
        msg = await update.message.reply_text("Running diagnostics…")

        user = await asyncio.to_thread(client.get_user)
        if not isinstance(user, dict) or "credit" not in user:
            await msg.edit_text(
                f"VastAI API key problem.\n```{repr(user)[:500]}```",
                parse_mode="Markdown",
            )
            return

        credit = user["credit"]
        await msg.edit_text(f"API key OK. Credit: ${credit:.2f}\n\nSearching offers…")

        offers = await asyncio.to_thread(
            client.search_offers, store.state.blacklist, offer_filter
        )
        if not offers:
            await msg.edit_text(f"Credit: ${credit:.2f}\n\nNo {offer_filter.gpu_name} offers found.")
            return

        o = offers[0]
        await msg.edit_text(
            f"Credit: ${credit:.2f}\n"
            f"Found {len(offers)} offer(s). Cheapest:\n"
            f"  ID:       {o.get('id')}  machine: {o.get('machine_id')}\n"
            f"  Location: {o.get('geolocation')}\n"
            f"  Price:    ${o.get('dph_total', 0):.3f}/hr\n"
            f"  Disk:     {o.get('disk_space', '?')} GB\n"
            f"  Rentable: {o.get('rentable')}",
        )

    return {
        "start":  cmd_start,
        "status": cmd_status,
        "logs":   cmd_logs,
        "debug":  cmd_debug,
    }
