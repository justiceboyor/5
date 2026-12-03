"""Entry point for the Task Fun Payment Announcement Bot."""

from __future__ import annotations

import logging
import sys

import telebot

from bot.banner import ensure_default_logo
from bot.config import load_config
from bot.database import Database
from bot.handlers import PaymentBotController


def setup_logging() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        handlers=[logging.StreamHandler(sys.stdout)],
    )


def main() -> None:
    setup_logging()
    logger = logging.getLogger("taskfun_payment_bot")

    config = load_config(require_token=True)
    ensure_default_logo(config.logo_path)

    db = Database(config.database_path)
    db.seed_default_settings(
        overrides={
            "payment_group_id": config.default_payment_group_id,
            "join_url": config.default_join_url,
            "txn_explorer_url": config.default_txn_explorer_url,
            "logo_path": str(config.logo_path),
        }
    )

    bot = telebot.TeleBot(config.bot_token, parse_mode="HTML")
    PaymentBotController(bot=bot, db=db, config=config)

    logger.info("Task Fun Payment Announcement Bot is starting...")
    try:
        bot.infinity_polling(timeout=30, long_polling_timeout=25)
    except KeyboardInterrupt:
        logger.info("Bot stopped by user.")
    finally:
        db.close()


if __name__ == "__main__":
    main()
