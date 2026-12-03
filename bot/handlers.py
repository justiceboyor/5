"""Telegram bot handlers for Task Fun Payment Announcement Bot."""

from __future__ import annotations

import io
import logging
import uuid
from pathlib import Path
from typing import Any

from PIL import Image
from telebot import TeleBot
from telebot.apihelper import ApiTelegramException
from telebot.types import CallbackQuery, Message

from bot.banner import BANNER_THEMES, BannerData, ensure_default_logo, generate_payment_banner
from bot.config import Config
from bot.database import Database
from bot.keyboards import (
    back_to_dashboard_keyboard,
    banner_settings_keyboard,
    bot_settings_keyboard,
    cancel_keyboard,
    group_join_keyboard,
    history_keyboard,
    main_menu_keyboard,
    preview_keyboard,
)
from bot.utils import (
    DEFAULT_ANNOUNCEMENT_TEMPLATE,
    build_transaction_url,
    escape_html,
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

logger = logging.getLogger(__name__)

HISTORY_PAGE_SIZE = 5


class PaymentBotController:
    """Encapsulates bot handlers, auth checks, state machine, and publishing."""

    def __init__(self, bot: TeleBot, db: Database, config: Config) -> None:
        self.bot = bot
        self.db = db
        self.config = config
        self.register_handlers()

    def is_admin(self, user_id: int | None) -> bool:
        return user_id is not None and user_id in self.config.admin_ids

    def _deny_message(self, message: Message) -> None:
        self.bot.send_message(
            message.chat.id,
            "⛔ <b>Access Denied</b>\nYou are not authorized to use this bot.",
            parse_mode="HTML",
        )

    def _deny_callback(self, call: CallbackQuery) -> None:
        self.bot.answer_callback_query(
            call.id,
            "⛔ Access denied. Unauthorized user.",
            show_alert=True,
        )

    def _dashboard_text(self) -> str:
        settings = self.db.get_all_settings()
        group_id = settings.get("payment_group_id") or "Not configured"
        join_url = settings.get("join_url") or "Not configured"
        return (
            "🏦 <b>Task Fun Payment Announcement Bot</b>\n\n"
            f"📢 <b>Payment Group:</b> <code>{escape_html(group_id)}</code>\n"
            f"🔗 <b>Join URL:</b> {escape_html(join_url)}\n\n"
            "Select an option below:"
        )

    def _bot_settings_text(self) -> str:
        settings = self.db.get_all_settings()
        explorer = settings.get("txn_explorer_url") or "Disabled"
        return (
            "⚙️ <b>Bot Settings</b>\n\n"
            f"📢 <b>Payment Group ID:</b> <code>{escape_html(settings.get('payment_group_id') or 'Not set')}</code>\n"
            f"🔗 <b>Join Task Fun URL:</b> {escape_html(settings.get('join_url') or 'Not set')}\n"
            f"🔍 <b>Explorer Base URL:</b> <code>{escape_html(explorer)}</code>\n"
            f"💱 <b>Currency Format:</b> <code>{escape_html(settings.get('currency_format', '${amount}'))}</code>\n\n"
            "📝 <b>Fixed Description Template:</b>\n"
            f"<code>{escape_html(settings.get('announcement_template', DEFAULT_ANNOUNCEMENT_TEMPLATE)[:350])}</code>\n\n"
            "Choose a setting to update:"
        )

    def _banner_settings_text(self) -> str:
        settings = self.db.get_all_settings()
        theme_key = settings.get("banner_theme", "coral_red")
        theme_name = BANNER_THEMES.get(theme_key, {}).get("name", theme_key)
        return (
            "🖼️ <b>Banner Settings</b>\n\n"
            f"🎨 <b>Theme:</b> {escape_html(theme_name)}\n"
            f"📝 <b>Subtitle:</b> {escape_html(settings.get('banner_subtitle', ''))}\n"
            f"📝 <b>Footer:</b> {escape_html(settings.get('banner_footer', ''))}\n"
            f"🖼️ <b>Logo Path:</b> <code>{escape_html(str(self.config.logo_path.name))}</code>\n\n"
            "Customize your payment banner below:"
        )

    def _send_dashboard(self, chat_id: int) -> None:
        self.bot.send_message(
            chat_id,
            self._dashboard_text(),
            parse_mode="HTML",
            reply_markup=main_menu_keyboard(),
        )

    def _edit_or_send(
        self,
        chat_id: int,
        message_id: int | None,
        text: str,
        reply_markup: Any,
    ) -> None:
        if message_id is not None:
            try:
                self.bot.edit_message_text(
                    text,
                    chat_id=chat_id,
                    message_id=message_id,
                    parse_mode="HTML",
                    reply_markup=reply_markup,
                    disable_web_page_preview=True,
                )
                return
            except ApiTelegramException:
                pass
        self.bot.send_message(
            chat_id,
            text,
            parse_mode="HTML",
            reply_markup=reply_markup,
            disable_web_page_preview=True,
        )

    # ------------------------------------------------------------------
    # Public Handler Methods & Registration
    # ------------------------------------------------------------------
    def handle_start(self, message: Message) -> None:
        if not self.is_admin(message.from_user.id if message.from_user else None):
            self._deny_message(message)
            return
        self.db.clear_admin_state(message.from_user.id)
        self._send_dashboard(message.chat.id)

    def handle_cancel_cmd(self, message: Message) -> None:
        if not self.is_admin(message.from_user.id if message.from_user else None):
            self._deny_message(message)
            return
        cleared = self.db.clear_admin_state(message.from_user.id)
        text = (
            "❌ Current process cancelled."
            if cleared
            else "ℹ️ No active process to cancel."
        )
        self.bot.send_message(
            message.chat.id,
            text,
            reply_markup=main_menu_keyboard(),
        )

    def handle_callback(self, call: CallbackQuery) -> None:
        user_id = call.from_user.id if call.from_user else None
        if not self.is_admin(user_id):
            self._deny_callback(call)
            return
        assert user_id is not None
        self._dispatch_callback(call, user_id)

    def handle_media(self, message: Message) -> None:
        user_id = message.from_user.id if message.from_user else None
        if not self.is_admin(user_id):
            self._deny_message(message)
            return
        assert user_id is not None
        state = self.db.get_admin_state(user_id)
        if state and state[0] == "setting:logo":
            self._handle_logo_upload(message, user_id)
        else:
            self.bot.send_message(
                message.chat.id,
                "ℹ️ Use /start to open the admin dashboard.",
            )

    def handle_text(self, message: Message) -> None:
        user_id = message.from_user.id if message.from_user else None
        if not self.is_admin(user_id):
            self._deny_message(message)
            return
        assert user_id is not None
        state = self.db.get_admin_state(user_id)
        if not state:
            self.bot.send_message(
                message.chat.id,
                "ℹ️ Use /start to open the admin dashboard.",
                reply_markup=main_menu_keyboard(),
            )
            return
        step, data = state
        self._handle_state_text(message, user_id, step, data)

    def register_handlers(self) -> None:
        self.bot.message_handler(commands=["start", "menu"])(self.handle_start)
        self.bot.message_handler(commands=["cancel"])(self.handle_cancel_cmd)
        self.bot.callback_query_handler(func=lambda call: True)(self.handle_callback)
        self.bot.message_handler(content_types=["photo", "document"])(self.handle_media)
        self.bot.message_handler(content_types=["text"])(self.handle_text)

    # ------------------------------------------------------------------
    # Callback Dispatch
    # ------------------------------------------------------------------
    def _dispatch_callback(self, call: CallbackQuery, admin_id: int) -> None:
        data = call.data or ""
        chat_id = call.message.chat.id if call.message else admin_id
        message_id = call.message.message_id if call.message else None

        if data == "action:main_menu":
            self.bot.answer_callback_query(call.id)
            self.db.clear_admin_state(admin_id)
            self._edit_or_send(chat_id, message_id, self._dashboard_text(), main_menu_keyboard())
            return

        if data == "action:cancel_process":
            cleared = self.db.clear_admin_state(admin_id)
            self.bot.answer_callback_query(
                call.id,
                "Process cancelled." if cleared else "No active process.",
            )
            self._edit_or_send(
                chat_id,
                message_id,
                "❌ <b>Process Cancelled</b>\n\n" + self._dashboard_text(),
                main_menu_keyboard(),
            )
            return

        if data == "action:create_payment":
            self.bot.answer_callback_query(call.id)
            self.db.set_admin_state(admin_id, "payment:username", {})
            self.bot.send_message(
                chat_id,
                "➕ <b>Create Payment Announcement (Step 1/3)</b>\n\n"
                "Enter the recipient's Telegram <b>username</b> (e.g. <code>@alex_trader</code>):",
                parse_mode="HTML",
                reply_markup=cancel_keyboard(),
            )
            return

        if data.startswith("action:history:"):
            self.bot.answer_callback_query(call.id)
            try:
                offset = max(0, int(data.split(":")[-1]))
            except ValueError:
                offset = 0
            self._show_history(chat_id, message_id, offset)
            return

        if data == "action:stats":
            self.bot.answer_callback_query(call.id)
            self._show_statistics(chat_id, message_id)
            return

        if data == "action:bot_settings":
            self.bot.answer_callback_query(call.id)
            self.db.clear_admin_state(admin_id)
            self._edit_or_send(chat_id, message_id, self._bot_settings_text(), bot_settings_keyboard())
            return

        if data == "action:banner_settings":
            self.bot.answer_callback_query(call.id)
            self.db.clear_admin_state(admin_id)
            theme = self.db.get_setting("banner_theme", "coral_red")
            self._edit_or_send(
                chat_id,
                message_id,
                self._banner_settings_text(),
                banner_settings_keyboard(theme),
            )
            return

        if data.startswith("theme:"):
            theme_key = data.split(":", 1)[1]
            if theme_key not in BANNER_THEMES:
                self.bot.answer_callback_query(call.id, "Unknown theme.", show_alert=True)
                return
            self.db.set_setting("banner_theme", theme_key)
            self.bot.answer_callback_query(call.id, f"Theme set to {BANNER_THEMES[theme_key]['name']}")
            self._edit_or_send(
                chat_id,
                message_id,
                self._banner_settings_text(),
                banner_settings_keyboard(theme_key),
            )
            return

        if data == "action:reset_logo":
            if self.config.logo_path.exists():
                self.config.logo_path.unlink()
            ensure_default_logo(self.config.logo_path)
            self.bot.answer_callback_query(call.id, "✅ Default Task Fun logo restored.")
            return

        if data == "action:reset_template":
            self.db.set_setting("announcement_template", DEFAULT_ANNOUNCEMENT_TEMPLATE)
            self.bot.answer_callback_query(call.id, "✅ Default fixed description restored.")
            self._edit_or_send(chat_id, message_id, self._bot_settings_text(), bot_settings_keyboard())
            return

        if data == "action:sample_banner":
            self.bot.answer_callback_query(call.id, "Generating sample banner...")
            self._send_sample_banner(chat_id)
            return

        if data.startswith("setting:"):
            self._prompt_setting_update(call, admin_id, chat_id, data)
            return

        if data.startswith("confirm_publish:"):
            try:
                payment_id = int(data.split(":", 1)[1])
            except ValueError:
                self.bot.answer_callback_query(call.id, "Invalid payment reference.", show_alert=True)
                return
            self._handle_confirm_publish(call, chat_id, message_id, payment_id)
            return

        if data.startswith("cancel_publish:"):
            try:
                payment_id = int(data.split(":", 1)[1])
            except ValueError:
                self.bot.answer_callback_query(call.id, "Invalid payment reference.", show_alert=True)
                return
            cancelled = self.db.mark_payment_cancelled(payment_id)
            if cancelled:
                self.bot.answer_callback_query(call.id, "Payment announcement cancelled.")
                if message_id is not None:
                    try:
                        self.bot.edit_message_caption(
                            "❌ <b>Payment Announcement Cancelled</b>",
                            chat_id=chat_id,
                            message_id=message_id,
                            parse_mode="HTML",
                            reply_markup=back_to_dashboard_keyboard(),
                        )
                        return
                    except ApiTelegramException:
                        pass
                self.bot.send_message(
                    chat_id,
                    "❌ Payment announcement cancelled.",
                    reply_markup=main_menu_keyboard(),
                )
            else:
                self.bot.answer_callback_query(
                    call.id,
                    "ℹ️ This announcement was already published or cancelled.",
                    show_alert=True,
                )
            return

        self.bot.answer_callback_query(call.id, "Unknown action.")

    # ------------------------------------------------------------------
    # Guided Conversation Steps
    # ------------------------------------------------------------------
    def _handle_state_text(
        self, message: Message, admin_id: int, step: str, data: dict[str, Any]
    ) -> None:
        text = message.text or ""
        chat_id = message.chat.id

        if step == "payment:username":
            ok, normalized, err = validate_username(text)
            if not ok:
                self.bot.send_message(chat_id, f"⚠️ {escape_html(err)}", parse_mode="HTML", reply_markup=cancel_keyboard())
                return
            data["username"] = normalized
            self.db.set_admin_state(admin_id, "payment:amount", data)
            self.bot.send_message(
                chat_id,
                f"✅ Recipient: <b>{escape_html(normalized)}</b>\n\n"
                "➕ <b>Step 2/3:</b> Enter the <b>Withdrawal Amount</b> (e.g. <code>150.00</code>):",
                parse_mode="HTML",
                reply_markup=cancel_keyboard(),
            )
            return

        if step == "payment:amount":
            ok, amount_val, err = validate_amount(text)
            if not ok:
                self.bot.send_message(chat_id, f"⚠️ {escape_html(err)}", parse_mode="HTML", reply_markup=cancel_keyboard())
                return
            currency_fmt = self.db.get_setting("currency_format", "${amount}")
            amount_display = format_currency(amount_val, currency_fmt)
            data["amount"] = amount_val
            data["amount_display"] = amount_display
            self.db.set_admin_state(admin_id, "payment:transaction_id", data)
            self.bot.send_message(
                chat_id,
                f"✅ Amount: <b>{escape_html(amount_display)}</b>\n\n"
                "➕ <b>Step 3/3:</b> Enter the full <b>Transaction ID</b> or verification URL\n"
                "<i>(Masked on the banner, with a clickable verification link in the fixed post description.)</i>:",
                parse_mode="HTML",
                reply_markup=cancel_keyboard(),
            )
            return

        if step == "payment:transaction_id":
            ok, txn_id, err = validate_transaction_id(text)
            if not ok:
                self.bot.send_message(chat_id, f"⚠️ {escape_html(err)}", parse_mode="HTML", reply_markup=cancel_keyboard())
                return
            settings = self.db.get_all_settings()
            masked = mask_transaction_id(txn_id)
            txn_url = build_transaction_url(txn_id, settings.get("txn_explorer_url", ""))
            description = render_announcement_description(
                template=settings.get("announcement_template", DEFAULT_ANNOUNCEMENT_TEMPLATE),
                username=data["username"],
                amount_display=data["amount_display"],
                masked_transaction_id=masked,
                txn_url=txn_url,
            )
            data["full_transaction_id"] = txn_id
            data["masked_transaction_id"] = masked
            data["txn_url"] = txn_url
            data["description"] = description
            self.db.clear_admin_state(admin_id)
            self._finalize_preview(chat_id, admin_id, data)
            return

        # Settings text inputs
        if step == "setting:payment_group_id":
            ok, group_id, err = validate_group_id(text)
            if not ok:
                self.bot.send_message(chat_id, f"⚠️ {escape_html(err)}", parse_mode="HTML", reply_markup=cancel_keyboard())
                return
            self.db.set_setting("payment_group_id", group_id)
            self.db.clear_admin_state(admin_id)
            self.bot.send_message(
                chat_id,
                f"✅ Payment Group ID updated to <code>{escape_html(group_id)}</code>.",
                parse_mode="HTML",
                reply_markup=bot_settings_keyboard(),
            )
            return

        if step == "setting:join_url":
            ok, url, err = validate_url(text)
            if not ok:
                self.bot.send_message(chat_id, f"⚠️ {escape_html(err)}", parse_mode="HTML", reply_markup=cancel_keyboard())
                return
            self.db.set_setting("join_url", url)
            self.db.clear_admin_state(admin_id)
            self.bot.send_message(
                chat_id,
                f"✅ Join Task Fun URL updated to {escape_html(url)}.",
                parse_mode="HTML",
                reply_markup=bot_settings_keyboard(),
                disable_web_page_preview=True,
            )
            return

        if step == "setting:txn_explorer_url":
            cleaned = text.strip()
            if cleaned.lower() in ("off", "none", "disable", "disabled"):
                self.db.set_setting("txn_explorer_url", "")
                self.db.clear_admin_state(admin_id)
                self.bot.send_message(
                    chat_id,
                    "✅ Explorer Base URL disabled. Masked TXN ID will be shown without a link unless a full URL is pasted.",
                    parse_mode="HTML",
                    reply_markup=bot_settings_keyboard(),
                )
                return
            ok, valid_base, err = validate_url(cleaned)
            if not ok:
                self.bot.send_message(chat_id, f"⚠️ {escape_html(err)}", parse_mode="HTML", reply_markup=cancel_keyboard())
                return
            self.db.set_setting("txn_explorer_url", valid_base)
            self.db.clear_admin_state(admin_id)
            self.bot.send_message(
                chat_id,
                f"✅ Explorer Base URL updated to <code>{escape_html(valid_base)}</code>.",
                parse_mode="HTML",
                reply_markup=bot_settings_keyboard(),
                disable_web_page_preview=True,
            )
            return

        if step == "setting:announcement_template":
            ok, tpl, err = validate_announcement_template(text)
            if not ok:
                self.bot.send_message(chat_id, f"⚠️ {escape_html(err)}", parse_mode="HTML", reply_markup=cancel_keyboard())
                return
            self.db.set_setting("announcement_template", tpl)
            self.db.clear_admin_state(admin_id)
            self.bot.send_message(
                chat_id,
                "✅ Fixed announcement description template updated!",
                parse_mode="HTML",
                reply_markup=bot_settings_keyboard(),
            )
            return

        if step == "setting:currency_format":
            cleaned = text.strip()
            if not cleaned or len(cleaned) > 24:
                self.bot.send_message(
                    chat_id,
                    "⚠️ Currency format must be 1-24 characters (e.g. <code>${amount}</code> or <code>{amount} USDT</code>).",
                    parse_mode="HTML",
                    reply_markup=cancel_keyboard(),
                )
                return
            if "{amount}" not in cleaned:
                cleaned = f"{cleaned}{{amount}}"
            self.db.set_setting("currency_format", cleaned)
            self.db.clear_admin_state(admin_id)
            sample = format_currency(150.0, cleaned)
            self.bot.send_message(
                chat_id,
                f"✅ Currency format updated to <code>{escape_html(cleaned)}</code> (Preview: <b>{escape_html(sample)}</b>).",
                parse_mode="HTML",
                reply_markup=bot_settings_keyboard(),
            )
            return

        if step == "setting:banner_subtitle":
            cleaned = text.strip()
            if not cleaned or len(cleaned) > 60:
                self.bot.send_message(
                    chat_id,
                    "⚠️ Subtitle must be 1-60 characters.",
                    reply_markup=cancel_keyboard(),
                )
                return
            self.db.set_setting("banner_subtitle", cleaned)
            self.db.clear_admin_state(admin_id)
            theme = self.db.get_setting("banner_theme", "coral_red")
            self.bot.send_message(
                chat_id,
                f"✅ Banner subtitle updated to <b>{escape_html(cleaned)}</b>.",
                parse_mode="HTML",
                reply_markup=banner_settings_keyboard(theme),
            )
            return

        if step == "setting:banner_footer":
            cleaned = text.strip()
            if not cleaned or len(cleaned) > 70:
                self.bot.send_message(
                    chat_id,
                    "⚠️ Footer text must be 1-70 characters.",
                    reply_markup=cancel_keyboard(),
                )
                return
            self.db.set_setting("banner_footer", cleaned)
            self.db.clear_admin_state(admin_id)
            theme = self.db.get_setting("banner_theme", "coral_red")
            self.bot.send_message(
                chat_id,
                f"✅ Banner footer updated to <b>{escape_html(cleaned)}</b>.",
                parse_mode="HTML",
                reply_markup=banner_settings_keyboard(theme),
            )
            return

        if step == "setting:logo":
            self.bot.send_message(
                chat_id,
                "⚠️ Please send an <b>image file</b> (photo or PNG/JPG document), or tap Cancel.",
                parse_mode="HTML",
                reply_markup=cancel_keyboard(),
            )

    # ------------------------------------------------------------------
    # Banner Preview & Publishing
    # ------------------------------------------------------------------
    def _finalize_preview(self, chat_id: int, admin_id: int, data: dict[str, Any]) -> None:
        settings = self.db.get_all_settings()
        banner_filename = f"banner_{admin_id}_{uuid.uuid4().hex[:12]}.png"
        banner_path = self.config.output_dir / banner_filename

        try:
            banner_data = BannerData(
                username=data["username"],
                amount_display=data["amount_display"],
                masked_transaction_id=data["masked_transaction_id"],
                subtitle=settings.get("banner_subtitle", "Official Payment Confirmation"),
                footer_text=settings.get("banner_footer", "Verified & Processed by Task Fun"),
                theme=settings.get("banner_theme", "coral_red"),
            )
            generate_payment_banner(banner_data, banner_path, self.config.logo_path)
        except Exception as exc:
            logger.exception("Banner generation failed")
            self.bot.send_message(
                chat_id,
                f"❌ <b>Image Generation Error</b>\nCould not generate banner: <code>{escape_html(str(exc))}</code>",
                parse_mode="HTML",
                reply_markup=main_menu_keyboard(),
            )
            return

        try:
            payment_id = self.db.create_payment(
                username=data["username"],
                amount=float(data["amount"]),
                amount_display=data["amount_display"],
                full_transaction_id=data["full_transaction_id"],
                masked_transaction_id=data["masked_transaction_id"],
                txn_url=data.get("txn_url", ""),
                description=data["description"],
                admin_id=admin_id,
                banner_path=str(banner_path),
                status="pending",
            )
        except Exception as exc:
            logger.exception("Database error while saving payment draft")
            self.bot.send_message(
                chat_id,
                f"❌ <b>Database Error</b>\nCould not save payment record: <code>{escape_html(str(exc))}</code>",
                parse_mode="HTML",
                reply_markup=main_menu_keyboard(),
            )
            return

        txn_url = data.get("txn_url", "")
        verify_line = (
            f'🌐 <b>Verification Link:</b> <a href="{escape_html(txn_url)}">{escape_html(txn_url)}</a>\n\n'
            if txn_url
            else "ℹ️ <b>Verification Link:</b> Not configured (masked ID only)\n\n"
        )
        preview_caption = (
            "🔍 <b>Payment Announcement Preview</b>\n\n"
            f"{data['description']}\n\n"
            f"{verify_line}"
            "Press <b>Confirm & Publish</b> to post to the payment group."
        )
        if len(preview_caption) > 1000:
            preview_caption = data["description"][:1000]

        try:
            with open(banner_path, "rb") as photo_file:
                self.bot.send_photo(
                    chat_id,
                    photo=photo_file,
                    caption=preview_caption,
                    parse_mode="HTML",
                    reply_markup=preview_keyboard(payment_id),
                )
        except ApiTelegramException as exc:
            logger.exception("Failed to send preview to admin")
            self.bot.send_message(
                chat_id,
                f"❌ <b>Telegram Error</b>\nFailed to send preview: <code>{escape_html(str(exc))}</code>",
                parse_mode="HTML",
                reply_markup=main_menu_keyboard(),
            )

    def _handle_confirm_publish(
        self,
        call: CallbackQuery,
        chat_id: int,
        message_id: int | None,
        payment_id: int,
    ) -> None:
        payment = self.db.get_payment(payment_id)
        if payment is None:
            self.bot.answer_callback_query(call.id, "❌ Payment record not found.", show_alert=True)
            return

        if payment["status"] == "published":
            self.bot.answer_callback_query(
                call.id,
                "⚠️ Already published! Duplicate publishing prevented.",
                show_alert=True,
            )
            return

        if not self.db.claim_payment_for_publishing(payment_id):
            self.bot.answer_callback_query(
                call.id,
                "⚠️ This payment is already being published or was cancelled.",
                show_alert=True,
            )
            return

        settings = self.db.get_all_settings()
        group_id = settings.get("payment_group_id", "").strip()
        join_url = settings.get("join_url", "").strip() or "http://t.me/tasksfun_bot/start"

        if not group_id:
            err_msg = "Payment Group ID is not configured. Set it in Bot Settings first."
            self.db.mark_payment_failed(payment_id, err_msg)
            self.bot.answer_callback_query(call.id, "⚠️ Payment Group ID not set.", show_alert=True)
            self.bot.send_message(
                chat_id,
                f"❌ <b>Publishing Failed</b>\n{escape_html(err_msg)}",
                parse_mode="HTML",
                reply_markup=bot_settings_keyboard(),
            )
            return

        banner_path = Path(payment["banner_path"]) if payment.get("banner_path") else (
            self.config.output_dir / f"banner_{payment_id}.png"
        )
        if not banner_path.exists():
            try:
                banner_data = BannerData(
                    username=payment["username"],
                    amount_display=payment["amount_display"],
                    masked_transaction_id=payment["masked_transaction_id"],
                    subtitle=settings.get("banner_subtitle", "Official Payment Confirmation"),
                    footer_text=settings.get("banner_footer", "Verified & Processed by Task Fun"),
                    theme=settings.get("banner_theme", "coral_red"),
                )
                generate_payment_banner(banner_data, banner_path, self.config.logo_path)
            except Exception as exc:
                err_msg = f"Failed to regenerate missing banner: {exc}"
                self.db.mark_payment_failed(payment_id, err_msg)
                self.bot.answer_callback_query(call.id, "❌ Banner generation failed.", show_alert=True)
                self.bot.send_message(
                    chat_id,
                    f"❌ <b>Publishing Failed</b>\n<code>{escape_html(err_msg)}</code>",
                    parse_mode="HTML",
                    reply_markup=main_menu_keyboard(),
                )
                return

        self.bot.answer_callback_query(call.id, "Publishing to payment group...")

        try:
            with open(banner_path, "rb") as photo_file:
                sent = self.bot.send_photo(
                    group_id,
                    photo=photo_file,
                    caption=payment["description"],
                    parse_mode="HTML",
                    reply_markup=group_join_keyboard(join_url),
                )
        except ApiTelegramException as exc:
            err_text = str(exc)
            logger.error("Failed to publish payment %s to group %s: %s", payment_id, group_id, err_text)
            self.db.mark_payment_failed(payment_id, err_text)
            hint = ""
            lowered = err_text.lower()
            if "chat not found" in lowered:
                hint = "\n💡 Check that the Payment Group ID is correct and the bot is a member of the group."
            elif "not enough rights" in lowered or "forbidden" in lowered or "kicked" in lowered:
                hint = "\n💡 Make sure the bot is an admin in the payment group with permission to send photos."
            self.bot.send_message(
                chat_id,
                f"❌ <b>Publishing Failed</b>\nTelegram API error: <code>{escape_html(err_text)}</code>{hint}",
                parse_mode="HTML",
                reply_markup=preview_keyboard(payment_id),
            )
            return
        except Exception as exc:
            logger.exception("Unexpected error publishing payment %s", payment_id)
            self.db.mark_payment_failed(payment_id, str(exc))
            self.bot.send_message(
                chat_id,
                f"❌ <b>Unexpected Error</b>\n<code>{escape_html(str(exc))}</code>",
                parse_mode="HTML",
                reply_markup=main_menu_keyboard(),
            )
            return

        self.db.mark_payment_published(payment_id, sent.message_id, group_id)

        success_caption = (
            "✅ <b>Published Successfully!</b>\n\n"
            f"👤 <b>Recipient:</b> {escape_html(payment['username'])}\n"
            f"💰 <b>Amount:</b> {escape_html(payment['amount_display'])}\n"
            f"🔒 <b>Masked TXN ID:</b> <code>{escape_html(payment['masked_transaction_id'])}</code>\n"
            f"📢 <b>Group:</b> <code>{escape_html(group_id)}</code>\n"
            f"🆔 <b>Message ID:</b> <code>{sent.message_id}</code>"
        )
        if message_id is not None:
            try:
                self.bot.edit_message_caption(
                    success_caption,
                    chat_id=chat_id,
                    message_id=message_id,
                    parse_mode="HTML",
                    reply_markup=back_to_dashboard_keyboard(),
                )
                return
            except ApiTelegramException:
                pass
        self.bot.send_message(
            chat_id,
            success_caption,
            parse_mode="HTML",
            reply_markup=main_menu_keyboard(),
        )

    # ------------------------------------------------------------------
    # Settings, History, Statistics, Sample Banner
    # ------------------------------------------------------------------
    def _prompt_setting_update(
        self, call: CallbackQuery, admin_id: int, chat_id: int, setting_key: str
    ) -> None:
        self.bot.answer_callback_query(call.id)
        prompts = {
            "setting:payment_group_id": (
                "📢 <b>Update Payment Group ID</b>\n\n"
                "Send the Telegram Group/Channel ID (e.g. <code>-1001234567890</code>) or <code>@groupusername</code>:"
            ),
            "setting:join_url": (
                "🔗 <b>Update Join Task Fun URL</b>\n\n"
                "Send the full URL (e.g. <code>http://t.me/tasksfun_bot/start</code>):"
            ),
            "setting:txn_explorer_url": (
                "🔍 <b>Update Transaction Explorer Base URL</b>\n\n"
                "Send the base URL used to verify real transactions (the TXN ID is appended automatically), e.g.:\n"
                "• <code>https://bscscan.com/tx/</code>\n"
                "• <code>https://tronscan.org/#/transaction/</code>\n"
                "• <code>https://etherscan.io/tx/</code>\n"
                "• Or send <code>off</code> to disable auto-links."
            ),
            "setting:announcement_template": (
                "📝 <b>Update Fixed Description Template</b>\n\n"
                "Send the fixed announcement caption using placeholders:\n"
                "• <code>{username}</code> — Recipient @username\n"
                "• <code>{amount}</code> — Formatted amount\n"
                "• <code>{txn_link}</code> — Clickable masked TXN verification link\n"
                "• <code>{txn_id}</code> — Masked TXN ID text\n"
                "• <code>{txn_url}</code> — Raw clickable verification URL\n\n"
                "<i>Basic Telegram HTML tags (&lt;b&gt;, &lt;i&gt;, &lt;code&gt;) are supported.</i>"
            ),
            "setting:currency_format": (
                "💱 <b>Update Currency Display Format</b>\n\n"
                "Send a format template using <code>{amount}</code>, e.g.:\n"
                "• <code>${amount}</code> → $150.00\n"
                "• <code>{amount} USDT</code> → 150.00 USDT\n"
                "• <code>৳{amount}</code> → ৳150.00"
            ),
            "setting:banner_subtitle": (
                "📝 <b>Update Banner Subtitle</b>\n\n"
                "Send the new subtitle text (max 60 characters):"
            ),
            "setting:banner_footer": (
                "📝 <b>Update Banner Footer</b>\n\n"
                "Send the new footer text (max 70 characters):"
            ),
            "setting:logo": (
                "🖼️ <b>Upload Custom Task Fun Logo</b>\n\n"
                "Send a PNG or JPG image (as a photo or file). Square images look best."
            ),
        }
        prompt = prompts.get(setting_key)
        if not prompt:
            return
        self.db.set_admin_state(admin_id, setting_key, {})
        self.bot.send_message(chat_id, prompt, parse_mode="HTML", reply_markup=cancel_keyboard())

    def _handle_logo_upload(self, message: Message, admin_id: int) -> None:
        chat_id = message.chat.id
        file_id: str | None = None
        if message.photo:
            file_id = message.photo[-1].file_id
        elif message.document:
            mime = (message.document.mime_type or "").lower()
            if not mime.startswith("image/"):
                self.bot.send_message(
                    chat_id,
                    "⚠️ Please send a valid image file (PNG/JPG/WEBP).",
                    reply_markup=cancel_keyboard(),
                )
                return
            file_id = message.document.file_id

        if not file_id:
            self.bot.send_message(
                chat_id,
                "⚠️ Could not read image file. Please try again.",
                reply_markup=cancel_keyboard(),
            )
            return

        try:
            file_info = self.bot.get_file(file_id)
            raw_bytes = self.bot.download_file(file_info.file_path)
            with Image.open(io.BytesIO(raw_bytes)) as img:
                img.verify()
            with Image.open(io.BytesIO(raw_bytes)) as img_save:
                img_save.convert("RGBA").save(self.config.logo_path, format="PNG")
        except Exception as exc:
            logger.exception("Logo upload failed")
            self.bot.send_message(
                chat_id,
                f"❌ <b>Invalid Image</b>\nCould not process uploaded logo: <code>{escape_html(str(exc))}</code>",
                parse_mode="HTML",
                reply_markup=cancel_keyboard(),
            )
            return

        self.db.clear_admin_state(admin_id)
        theme = self.db.get_setting("banner_theme", "emerald")
        self.bot.send_message(
            chat_id,
            "✅ <b>Task Fun logo updated!</b>",
            parse_mode="HTML",
            reply_markup=banner_settings_keyboard(theme),
        )

    def _send_sample_banner(self, chat_id: int) -> None:
        settings = self.db.get_all_settings()
        sample_path = self.config.output_dir / "sample_banner.png"
        currency_fmt = settings.get("currency_format", "${amount}")
        try:
            sample_txn = "TXN1234567890ABCDEF"
            sample_masked = mask_transaction_id(sample_txn)
            sample_amount = format_currency(250.0, currency_fmt)
            sample_url = build_transaction_url(sample_txn, settings.get("txn_explorer_url", ""))
            data = BannerData(
                username="@sample_user",
                amount_display=sample_amount,
                masked_transaction_id=sample_masked,
                subtitle=settings.get("banner_subtitle", "Official Payment Confirmation"),
                footer_text=settings.get("banner_footer", "Verified & Processed by Task Fun"),
                theme=settings.get("banner_theme", "coral_red"),
            )
            generate_payment_banner(data, sample_path, self.config.logo_path)
            sample_desc = render_announcement_description(
                template=settings.get("announcement_template", DEFAULT_ANNOUNCEMENT_TEMPLATE),
                username="@sample_user",
                amount_display=sample_amount,
                masked_transaction_id=sample_masked,
                txn_url=sample_url,
            )
            with open(sample_path, "rb") as f:
                self.bot.send_photo(
                    chat_id,
                    photo=f,
                    caption=f"👁️ <b>Sample Banner &amp; Description Preview</b>\n\n{sample_desc}"[:1000],
                    parse_mode="HTML",
                    reply_markup=banner_settings_keyboard(settings.get("banner_theme", "emerald")),
                )
        except Exception as exc:
            logger.exception("Sample banner generation failed")
            self.bot.send_message(
                chat_id,
                f"❌ Failed to generate sample banner: <code>{escape_html(str(exc))}</code>",
                parse_mode="HTML",
            )

    def _show_history(self, chat_id: int, message_id: int | None, offset: int) -> None:
        rows = self.db.list_recent_payments(limit=HISTORY_PAGE_SIZE + 1, offset=offset)
        has_next = len(rows) > HISTORY_PAGE_SIZE
        page_rows = rows[:HISTORY_PAGE_SIZE]

        if not page_rows:
            text = "📋 <b>Payment History</b>\n\nNo payment announcements recorded yet."
        else:
            status_icons = {
                "published": "✅",
                "pending": "⏳",
                "publishing": "🔄",
                "failed": "❌",
                "cancelled": "🚫",
            }
            lines = ["📋 <b>Recent Payment Announcements</b>\n"]
            for r in page_rows:
                icon = status_icons.get(r["status"], "•")
                lines.append(
                    f"{icon} <b>#{r['id']}</b> | {escape_html(r['username'])} | "
                    f"<b>{escape_html(r['amount_display'])}</b>\n"
                    f"   TXN: <code>{escape_html(r['masked_transaction_id'])}</code> | "
                    f"Status: <b>{escape_html(r['status'].upper())}</b>\n"
                    f"   🕒 {escape_html(r['created_at'])}"
                )
            text = "\n\n".join(lines)

        self._edit_or_send(
            chat_id,
            message_id,
            text,
            history_keyboard(offset, HISTORY_PAGE_SIZE, has_next),
        )

    def _show_statistics(self, chat_id: int, message_id: int | None) -> None:
        stats = self.db.get_statistics()
        currency_fmt = self.db.get_setting("currency_format", "${amount}")
        total_paid = format_currency(stats["total_published_amount"], currency_fmt)
        text = (
            "📊 <b>Payment Statistics</b>\n\n"
            f"📦 <b>Total Records:</b> {stats['total_count']}\n"
            f"✅ <b>Published:</b> {stats['published_count']}\n"
            f"⏳ <b>Pending:</b> {stats['pending_count']}\n"
            f"❌ <b>Failed:</b> {stats['failed_count']}\n"
            f"🚫 <b>Cancelled:</b> {stats['cancelled_count']}\n"
            f"💰 <b>Total Published Payout:</b> <b>{escape_html(total_paid)}</b>"
        )
        self._edit_or_send(chat_id, message_id, text, back_to_dashboard_keyboard())
