from __future__ import annotations

import logging

from config import load_app_config
from post_client import run_post_client
from preview import run_post_client_gtk


def main() -> None:
    config = load_app_config()
    logging.basicConfig(
        level=getattr(logging, config.log_level, logging.INFO),
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    if config.post_client.ui_mode == "gtk":
        run_post_client_gtk(config)
        return
    run_post_client(config)


if __name__ == "__main__":
    main()
