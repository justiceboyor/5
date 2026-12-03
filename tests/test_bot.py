"""Comprehensive unit and workflow tests for Task Fun Payment Announcement Bot."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from PIL import Image
from telebot.apihelper import ApiTelegramException

from bot.banner import BANNER_THEMES, BannerData, ensure_default_logo, generate_payment_banner
from bot.config import Config, parse_admin_ids
from bot.database import Database
from bot.handlers import PaymentBotController
from bot.utils import (
    DEFAULT_ANNOUNCEMENT_TEMPLATE,
    build_transaction_url,
    escape_html,
    extract_txn_token,
    format_currency,
    mask_transaction_id,
    render_announcement_description,
    validate_amount,
    validate_announcement_template,
    validate_description,
    validate_group_id,
    validate_transaction_id,
    validate_url,
    validate_username,
)


# ---------------------------------------------------------------------------
# Helpers for building fake TeleBot objects
# ---------------------------------------------------------------------------
def make_message(user_id: int, text: str = "", chat_id: int | None = None, msg_id: int = 100):
    return SimpleNamespace(
        from_user=SimpleNamespace(id=user_id, username="tester"),
        chat=SimpleNamespace(id=chat_id or user_id, type="private"),
        text=text,
        message_id=msg_id,
        content_type="text",
        photo=None,
        document=None,
    )


def make_callback(user_id: int, data: str, chat_id: int | None = None, msg_id: int = 200):
    msg = make_message(user_id=user_id, chat_id=chat_id or user_id, msg_id=msg_id)
    return SimpleNamespace(
        id=f"cb_{data}_{user_id}",
        from_user=SimpleNamespace(id=user_id, username="tester"),
        data=data,
        message=msg,
    )


@pytest.fixture()
def env(tmp_path: Path):
    """Create isolated config, database, and mocked TeleBot instance."""
    config = Config(
        bot_token="123456:TEST_TOKEN",
        admin_ids=frozenset({111111}),
        default_payment_group_id="-100999888777",
        default_join_url="https://t.me/TaskFunTest",
        default_txn_explorer_url="https://bscscan.com/tx/",
        database_path=tmp_path / "test.db",
        logo_path=tmp_path / "assets" / "logo.png",
        output_dir=tmp_path / "output",
    )
    db = Database(config.database_path)
    db.seed_default_settings(
        {
            "payment_group_id": config.default_payment_group_id,
            "join_url": config.default_join_url,
            "txn_explorer_url": config.default_txn_explorer_url,
            "logo_path": str(config.logo_path),
        }
    )

    mock_bot = MagicMock()
    mock_bot.send_photo.return_value = SimpleNamespace(message_id=98765)
    mock_bot.send_message.return_value = SimpleNamespace(message_id=101)

    controller = PaymentBotController(bot=mock_bot, db=db, config=config)
    yield controller, mock_bot, db, config
    db.close()


# ---------------------------------------------------------------------------
# 1. Unit tests: masking, validation, formatting, HTML escaping
# ---------------------------------------------------------------------------
def test_transaction_id_masking():
    assert mask_transaction_id("TXN1234567890ABCDEF") == "TXN1...CDEF"
    assert mask_transaction_id("123456789") == "1234...6789"
    # Short IDs must never expose the full ID
    assert mask_transaction_id("12345678") == "12...78"
    assert mask_transaction_id("1234") == "1...4"
    assert mask_transaction_id("123") == "1...3"
    assert mask_transaction_id("12") == "****"
    assert mask_transaction_id("A") == "****"

    # Full explorer URL pasted directly -> extracts hash token cleanly for masking
    url_txn = "https://tronscan.org/#/transaction/abcd1234efgh5678"
    assert extract_txn_token(url_txn) == "abcd1234efgh5678"
    assert mask_transaction_id(url_txn) == "abcd...5678"
    assert build_transaction_url("TXN1234567890ABCDEF", "https://bscscan.com/tx/") == "https://bscscan.com/tx/TXN1234567890ABCDEF"
    assert build_transaction_url("TXN1234567890ABCDEF", "https://bscscan.com/tx") == "https://bscscan.com/tx/TXN1234567890ABCDEF"
    assert build_transaction_url(url_txn, "https://bscscan.com/tx/") == url_txn
    assert build_transaction_url("TXN1234567890ABCDEF", "off") == ""


def test_validators_and_formatting():
    ok, val, _ = validate_username("alex_trader")
    assert ok and val == "@alex_trader"
    ok, val, _ = validate_username("@TaskFunUser")
    assert ok and val == "@TaskFunUser"
    assert not validate_username("bad user!")[0]
    assert not validate_username("ab")[0]

    ok, amt, _ = validate_amount("$1,250.50")
    assert ok and amt == 1250.50
    assert not validate_amount("-50")[0]
    assert not validate_amount("0")[0]
    assert not validate_amount("abc")[0]

    assert format_currency(1250.5, "${amount}") == "$1,250.50"
    assert format_currency(100, "{amount} USDT") == "100.00 USDT"

    assert validate_transaction_id("TXN-123_ABC")[0]
    assert validate_transaction_id("https://bscscan.com/tx/0x1234567890abcdef")[0]
    assert not validate_transaction_id("has space")[0]
    assert not validate_transaction_id("")[0]

    assert validate_announcement_template("<b>Paid</b> {username} {amount} {txn_link}")[0]
    assert not validate_announcement_template("<b>Unclosed {username}")[0]
    assert not validate_announcement_template("<script>bad</script>")[0]

    rendered = render_announcement_description(
        template=DEFAULT_ANNOUNCEMENT_TEMPLATE,
        username="@alex_trader",
        amount_display="$250.75",
        masked_transaction_id="TXN1...CDEF",
        txn_url="https://bscscan.com/tx/TXN1234567890ABCDEF",
    )
    assert "@alex_trader" in rendered
    assert "$250.75" in rendered
    assert '<a href="https://bscscan.com/tx/TXN1234567890ABCDEF">TXN1...CDEF (Verify Transaction ↗)</a>' in rendered

    assert validate_description("Fast payout completed!")[0]
    assert not validate_description("x" * 1001)[0]

    assert validate_group_id("-1001234567890")[0]
    assert validate_group_id("@taskfun_payments")[0]
    assert not validate_group_id("0")[0]

    assert validate_url("https://t.me/TaskFunOfficial")[0]
    assert not validate_url("ftp://example.com")[0]

    assert escape_html("<script>alert('x')</script>") == "&lt;script&gt;alert(&#x27;x&#x27;)&lt;/script&gt;"
    assert parse_admin_ids("123, 456 , ") == frozenset({123, 456})


# ---------------------------------------------------------------------------
# 2. Banner generation tests
# ---------------------------------------------------------------------------
def test_banner_generation_creates_valid_image(tmp_path: Path):
    logo_path = tmp_path / "logo.png"
    ensure_default_logo(logo_path)
    assert logo_path.exists()

    out_path = tmp_path / "banner.png"
    data = BannerData(
        username="@winner_user",
        amount_display="$250.00",
        masked_transaction_id="TXN1...CDEF",
        theme="coral_red",
    )
    result = generate_payment_banner(data, out_path, logo_path)
    assert result.exists()
    with Image.open(result) as img:
        assert img.size == (1080, 1080)
        assert img.format == "PNG"


def test_banner_themes_all_render(tmp_path: Path):
    for theme in BANNER_THEMES:
        out = tmp_path / f"banner_{theme}.png"
        data = BannerData(
            username="@user",
            amount_display="$10.00",
            masked_transaction_id="AB...YZ",
            theme=theme,
        )
        generate_payment_banner(data, out, tmp_path / "missing_logo.png")
        assert out.exists()


# ---------------------------------------------------------------------------
# 3. Security & Authorization tests
# ---------------------------------------------------------------------------
def test_unauthorized_user_blocked(env):
    controller, mock_bot, db, _ = env
    unauth_id = 999999

    controller.handle_start(make_message(unauth_id, "/start"))
    mock_bot.send_message.assert_called_once()
    args, _ = mock_bot.send_message.call_args
    assert "Access Denied" in args[1]

    controller.handle_callback(make_callback(unauth_id, "action:create_payment"))
    mock_bot.answer_callback_query.assert_called_once()
    _, kwargs = mock_bot.answer_callback_query.call_args
    assert kwargs["show_alert"] is True
    assert db.get_admin_state(unauth_id) is None


# ---------------------------------------------------------------------------
# 4. Complete End-to-End Workflow + Duplicate Publish Prevention
# ---------------------------------------------------------------------------
def test_full_payment_workflow_and_duplicate_protection(env):
    controller, mock_bot, db, _ = env
    admin_id = 111111

    # 1. Admin starts bot & opens dashboard
    controller.handle_start(make_message(admin_id, "/start"))
    assert "Task Fun Payment Announcement Bot" in mock_bot.send_message.call_args.args[1]

    # 2. Admin clicks Create Payment Announcement
    controller.handle_callback(make_callback(admin_id, "action:create_payment"))
    assert db.get_admin_state(admin_id)[0] == "payment:username"

    # 3. Enter invalid username first, then valid username
    controller.handle_text(make_message(admin_id, "bad username!"))
    assert "Invalid username" in mock_bot.send_message.call_args.args[1]
    controller.handle_text(make_message(admin_id, "john_doe"))
    assert db.get_admin_state(admin_id)[0] == "payment:amount"

    # 4. Enter invalid amount, then valid amount
    controller.handle_text(make_message(admin_id, "-10"))
    assert "greater than zero" in mock_bot.send_message.call_args.args[1]
    controller.handle_text(make_message(admin_id, "250.75"))
    assert db.get_admin_state(admin_id)[0] == "payment:transaction_id"

    # 5. Enter full Transaction ID -> automatically builds fixed description, verification link, banner & sends preview
    full_txn = "TXN1234567890ABCDEF"
    controller.handle_text(make_message(admin_id, full_txn))
    assert db.get_admin_state(admin_id) is None  # flow state cleared after 3rd step

    # Verify preview sent to admin
    assert mock_bot.send_photo.call_count == 1
    preview_call = mock_bot.send_photo.call_args
    assert preview_call.args[0] == admin_id
    preview_caption = preview_call.kwargs["caption"]
    assert "@john_doe" in preview_caption
    assert "$250.75" in preview_caption
    assert "TXN1...CDEF" in preview_caption
    assert f'href="https://bscscan.com/tx/{full_txn}"' in preview_caption

    # Verify DB record created as pending with full ID & URL stored
    payments = db.list_recent_payments()
    assert len(payments) == 1
    payment_id = payments[0]["id"]
    assert payments[0]["status"] == "pending"
    assert payments[0]["full_transaction_id"] == full_txn
    assert payments[0]["masked_transaction_id"] == "TXN1...CDEF"
    assert payments[0]["txn_url"] == f"https://bscscan.com/tx/{full_txn}"

    # 6. Admin confirms & publishes
    mock_bot.send_photo.reset_mock()
    controller.handle_callback(make_callback(admin_id, f"confirm_publish:{payment_id}"))

    # Verify published to payment group with fixed description, clickable TXN link, and Join button
    assert mock_bot.send_photo.call_count == 1
    pub_call = mock_bot.send_photo.call_args
    assert pub_call.args[0] == "-100999888777"
    pub_caption = pub_call.kwargs["caption"]
    assert "@john_doe" in pub_caption
    assert "$250.75" in pub_caption
    assert f'<a href="https://bscscan.com/tx/{full_txn}">TXN1...CDEF (Verify Transaction ↗)</a>' in pub_caption

    markup = pub_call.kwargs["reply_markup"]
    join_btn = markup.keyboard[0][0]
    assert join_btn.text == "🚀 Join Task Fun"
    assert join_btn.url == "https://t.me/TaskFunTest"

    # Verify DB updated
    updated = db.get_payment(payment_id)
    assert updated["status"] == "published"
    assert updated["telegram_message_id"] == 98765

    # 7. Duplicate click on Confirm & Publish must NOT publish again
    mock_bot.send_photo.reset_mock()
    controller.handle_callback(make_callback(admin_id, f"confirm_publish:{payment_id}"))
    mock_bot.send_photo.assert_not_called()
    assert "Already published" in mock_bot.answer_callback_query.call_args.args[1]


# ---------------------------------------------------------------------------
# 5. Cancellation, Settings, History, Stats, and Error Handling
# ---------------------------------------------------------------------------
def test_cancel_flow_and_settings(env):
    controller, mock_bot, db, _ = env
    admin_id = 111111

    controller.handle_callback(make_callback(admin_id, "action:create_payment"))
    assert db.get_admin_state(admin_id) is not None

    controller.handle_callback(make_callback(admin_id, "action:cancel_process"))
    assert db.get_admin_state(admin_id) is None

    # Update Join URL via settings flow
    controller.handle_callback(make_callback(admin_id, "setting:join_url"))
    controller.handle_text(make_message(admin_id, "https://t.me/NewTaskFun"))
    assert db.get_setting("join_url") == "https://t.me/NewTaskFun"

    # Update Explorer Base URL & Fixed Description Template
    controller.handle_callback(make_callback(admin_id, "setting:txn_explorer_url"))
    controller.handle_text(make_message(admin_id, "https://tronscan.org/#/transaction/"))
    assert db.get_setting("txn_explorer_url") == "https://tronscan.org/#/transaction/"

    controller.handle_callback(make_callback(admin_id, "setting:announcement_template"))
    controller.handle_text(make_message(admin_id, "<b>Paid</b> {username} {amount} {txn_link}"))
    assert db.get_setting("announcement_template") == "<b>Paid</b> {username} {amount} {txn_link}"

    controller.handle_callback(make_callback(admin_id, "action:reset_template"))
    assert db.get_setting("announcement_template") == DEFAULT_ANNOUNCEMENT_TEMPLATE


def test_telegram_api_error_handled_gracefully(env):
    controller, mock_bot, db, config = env
    admin_id = 111111

    payment_id = db.create_payment(
        username="@err_user",
        amount=50.0,
        amount_display="$50.00",
        full_transaction_id="TXN9999999999",
        masked_transaction_id="TXN9...9999",
        description="Test error",
        admin_id=admin_id,
        banner_path=str(config.output_dir / "err_banner.png"),
        status="pending",
    )

    # Even if banner_path is missing, controller regenerates it; simulate Telegram API failure
    mock_bot.send_photo.side_effect = ApiTelegramException(
        "sendPhoto",
        SimpleNamespace(status_code=403, text='{"error_code":403,"description":"Forbidden: bot was kicked from the group chat"}'),
        {"error_code": 403, "description": "Forbidden: bot was kicked from the group chat"},
    )

    controller.handle_callback(make_callback(admin_id, f"confirm_publish:{payment_id}"))
    failed = db.get_payment(payment_id)
    assert failed["status"] == "failed"
    assert "kicked" in failed["error_message"].lower()
    assert "Publishing Failed" in mock_bot.send_message.call_args.args[1]


def test_history_stats_banner_settings_and_preview_cancel(env, tmp_path: Path):
    import io
    import telebot

    controller, mock_bot, db, config = env
    admin_id = 111111

    # Preview cancellation
    pid = db.create_payment(
        username="@cancel_me",
        amount=40.0,
        amount_display="$40.00",
        full_transaction_id="TXNCANCEL12345",
        masked_transaction_id="TXNC...2345",
        description="Will cancel",
        admin_id=admin_id,
        banner_path=str(config.output_dir / "cancel.png"),
        status="pending",
    )
    controller.handle_callback(make_callback(admin_id, f"cancel_publish:{pid}"))
    assert db.get_payment(pid)["status"] == "cancelled"
    # Attempting to publish a cancelled payment is blocked
    controller.handle_callback(make_callback(admin_id, f"confirm_publish:{pid}"))
    mock_bot.send_photo.assert_not_called()

    # History & Statistics views
    controller.handle_callback(make_callback(admin_id, "action:history:0"))
    assert "Recent Payment Announcements" in mock_bot.edit_message_text.call_args.args[0]

    controller.handle_callback(make_callback(admin_id, "action:stats"))
    assert "Payment Statistics" in mock_bot.edit_message_text.call_args.args[0]

    # Theme change & Sample banner preview
    controller.handle_callback(make_callback(admin_id, "theme:ruby_dark"))
    assert db.get_setting("banner_theme") == "ruby_dark"

    controller.handle_callback(make_callback(admin_id, "action:sample_banner"))
    assert mock_bot.send_photo.call_count == 1

    # Custom logo upload
    buf = io.BytesIO()
    Image.new("RGBA", (64, 64), (255, 0, 0, 255)).save(buf, format="PNG")
    mock_bot.get_file.return_value = SimpleNamespace(file_path="photos/logo.png")
    mock_bot.download_file.return_value = buf.getvalue()

    controller.handle_callback(make_callback(admin_id, "setting:logo"))
    media_msg = make_message(admin_id, "")
    media_msg.content_type = "photo"
    media_msg.photo = [SimpleNamespace(file_id="file_123")]
    controller.handle_media(media_msg)
    assert config.logo_path.exists()
    assert db.get_admin_state(admin_id) is None

    # Verify real TeleBot decorator registration compiles cleanly
    real_bot = telebot.TeleBot("123456:TEST_TOKEN", threaded=False)
    real_ctrl = PaymentBotController(bot=real_bot, db=db, config=config)
    assert len(real_bot.message_handlers) >= 4
    assert len(real_bot.callback_query_handlers) >= 1
    assert real_ctrl.is_admin(admin_id)


def test_render_health_server_and_bundled_logo_seed(tmp_path: Path):
    import urllib.request
    from main import seed_bundled_logo, start_health_server

    server = start_health_server(0)
    try:
        port = server.server_address[1]
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/health", timeout=3) as resp:
            assert resp.status == 200
            assert b"running" in resp.read()
    finally:
        server.shutdown()
        server.server_close()

    target_logo = tmp_path / "disk" / "logo.png"
    seeded = seed_bundled_logo(target_logo)
    assert seeded.exists()
    assert seeded.stat().st_size > 0
