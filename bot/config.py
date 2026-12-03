"""Configuration management for Task Fun Payment Announcement Bot."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from dotenv import load_dotenv


BASE_DIR = Path(__file__).resolve().parent.parent


@dataclass(frozen=True)
class Config:
    """Application configuration loaded from environment variables."""

    bot_token: str
    admin_ids: frozenset[int]
    default_payment_group_id: str
    default_join_url: str
    default_txn_explorer_url: str
    database_path: Path
    logo_path: Path
    output_dir: Path


def parse_admin_ids(raw_value: str) -> frozenset[int]:
    """Parse a comma-separated string of Telegram user IDs into a frozenset of ints."""
    ids: set[int] = set()
    for part in raw_value.split(","):
        cleaned = part.strip()
        if not cleaned:
            continue
        try:
            ids.add(int(cleaned))
        except ValueError as exc:
            raise ValueError(f"Invalid admin ID in ADMIN_IDS: {cleaned!r}") from exc
    return frozenset(ids)


def load_config(env_path: str | Path | None = None, require_token: bool = True) -> Config:
    """Load configuration from .env and environment variables."""
    if env_path is not None:
        load_dotenv(dotenv_path=env_path, override=False)
    else:
        load_dotenv(dotenv_path=BASE_DIR / ".env", override=False)

    bot_token = os.getenv("BOT_TOKEN", "").strip()
    if require_token and not bot_token:
        raise ValueError("BOT_TOKEN environment variable is required.")

    raw_admins = os.getenv("ADMIN_IDS", "").strip()
    admin_ids = parse_admin_ids(raw_admins)
    if require_token and not admin_ids:
        raise ValueError("ADMIN_IDS environment variable must contain at least one Telegram user ID.")

    default_group = os.getenv("PAYMENT_GROUP_ID", "").strip()
    default_join_url = os.getenv("JOIN_URL", "http://t.me/tasksfun_bot/start").strip()
    default_txn_explorer_url = os.getenv(
        "TXN_EXPLORER_URL", "https://bscscan.com/tx/"
    ).strip()

    db_raw = os.getenv("DATABASE_PATH", "data/taskfun_payments.db").strip()
    logo_raw = os.getenv("LOGO_PATH", "assets/logo.png").strip()
    output_raw = os.getenv("OUTPUT_DIR", "output").strip()

    db_path = Path(db_raw) if Path(db_raw).is_absolute() else BASE_DIR / db_raw
    logo_path = Path(logo_raw) if Path(logo_raw).is_absolute() else BASE_DIR / logo_raw
    output_dir = Path(output_raw) if Path(output_raw).is_absolute() else BASE_DIR / output_raw

    db_path.parent.mkdir(parents=True, exist_ok=True)
    logo_path.parent.mkdir(parents=True, exist_ok=True)
    output_dir.mkdir(parents=True, exist_ok=True)

    return Config(
        bot_token=bot_token,
        admin_ids=admin_ids,
        default_payment_group_id=default_group,
        default_join_url=default_join_url,
        default_txn_explorer_url=default_txn_explorer_url,
        database_path=db_path,
        logo_path=logo_path,
        output_dir=output_dir,
    )
