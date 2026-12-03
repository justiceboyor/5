"""Entry point for the Task Fun Payment Announcement Bot."""

from __future__ import annotations

import logging
import os
import shutil
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import telebot

from bot.banner import ensure_default_logo
from bot.config import BASE_DIR, load_config
from bot.database import Database
from bot.handlers import PaymentBotController


def setup_logging() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        handlers=[logging.StreamHandler(sys.stdout)],
    )


class _HealthHandler(BaseHTTPRequestHandler):
    """Minimal HTTP handler so Render Web Services pass port health checks."""

    def do_GET(self) -> None:  # noqa: N802
        body = b"Task Fun Payment Announcement Bot is running."
        self.send_response(200)
        self.send_header("Content-Type", "text/plain; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format: str, *args: object) -> None:  # noqa: A002
        return


def start_health_server(port: int) -> ThreadingHTTPServer:
    """Start a background HTTP health server bound to 0.0.0.0:$PORT."""
    server = ThreadingHTTPServer(("0.0.0.0", port), _HealthHandler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server


def seed_bundled_logo(target_logo_path: Path) -> Path:
    """Copy bundled assets/logo.png to target path if missing (e.g. on Render Persistent Disk)."""
    bundled_logo = BASE_DIR / "assets" / "logo.png"
    if not target_logo_path.exists() and bundled_logo.exists() and bundled_logo.resolve() != target_logo_path.resolve():
        target_logo_path.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(bundled_logo, target_logo_path)
        return target_logo_path
    return ensure_default_logo(target_logo_path)


def main() -> None:
    setup_logging()
    logger = logging.getLogger("taskfun_payment_bot")

    config = load_config(require_token=True)
    seed_bundled_logo(config.logo_path)

    db = Database(config.database_path)
    db.seed_default_settings(
        overrides={
            "payment_group_id": config.default_payment_group_id,
            "join_url": config.default_join_url,
            "txn_explorer_url": config.default_txn_explorer_url,
            "logo_path": str(config.logo_path),
        }
    )

    health_server: ThreadingHTTPServer | None = None
    raw_port = os.getenv("PORT", "").strip()
    if raw_port:
        try:
            port = int(raw_port)
            health_server = start_health_server(port)
            logger.info("Health check HTTP server listening on 0.0.0.0:%d", port)
        except ValueError:
            logger.warning("Ignoring invalid PORT environment variable: %r", raw_port)

    bot = telebot.TeleBot(config.bot_token, parse_mode="HTML")
    PaymentBotController(bot=bot, db=db, config=config)

    logger.info("Task Fun Payment Announcement Bot is starting...")
    try:
        bot.infinity_polling(timeout=30, long_polling_timeout=25)
    except KeyboardInterrupt:
        logger.info("Bot stopped by user.")
    finally:
        if health_server is not None:
            health_server.shutdown()
            health_server.server_close()
        db.close()


if __name__ == "__main__":
    main()
