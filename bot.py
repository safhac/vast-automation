"""Entry point: wire config → client → store → handlers → Telegram app."""
from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv
from telegram.ext import ApplicationBuilder, CommandHandler

from vast_automation.config import DeployConfig, InstanceSpec, OfferFilter, RuntimeConfig
from vast_automation.handlers.info import make_info_handlers
from vast_automation.handlers.lifecycle import make_lifecycle_handlers
from vast_automation.store import Store
from vast_automation.vast import VastClient


def main() -> None:
    load_dotenv()

    runtime = RuntimeConfig.from_env()

    offer_filter = OfferFilter(
        gpu_name       = os.environ.get("VAST_GPU_NAME", "RTX 4090"),
        prefer_regions = runtime.prefer_regions,
    )

    spec = InstanceSpec(
        template_hash = os.environ["VAST_TEMPLATE_HASH"],
        image         = os.environ["VAST_IMAGE"],
        label         = os.environ.get("VAST_LABEL", "vast-auto"),
    )

    # DeployConfig: customise for your project.
    # This minimal default deploys docker-compose.yml from the current directory.
    project_dir = Path(os.environ.get("PROJECT_DIR", "."))
    deploy = DeployConfig(
        files = (
            (project_dir / "docker-compose.yml", "docker-compose.yml"),
        ),
        dirs = (),
        env  = {k: v for k, v in {
            "CLOUDFLARE_TUNNEL_TOKEN": os.environ.get("CLOUDFLARE_TUNNEL_TOKEN", ""),
        }.items() if v},
        pre_start_check   = "docker info > /dev/null 2>&1",
        pre_start_timeout = runtime.docker_timeout_s,
        pull_command      = "docker compose pull 2>&1",
        up_command        = "docker compose up -d 2>&1",
        public_ip_command = "curl -4 -sf https://ifconfig.me",
        log_command       = "docker compose logs --tail 30 2>&1",
        webapp_url        = os.environ.get("WEBAPP_URL", ""),
    )

    store  = Store()
    client = VastClient(api_key=runtime.vast_api_key)

    handlers = {
        **make_lifecycle_handlers(store, client, offer_filter, spec, deploy, runtime),
        **make_info_handlers(store, client, offer_filter, deploy),
    }

    app = ApplicationBuilder().token(runtime.telegram_token).build()
    for cmd, fn in handlers.items():
        app.add_handler(CommandHandler(cmd, fn))

    app.run_polling()


if __name__ == "__main__":
    main()
