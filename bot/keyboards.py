"""Inline keyboard builders for the admin dashboard and group posts."""

from __future__ import annotations

from telebot.types import InlineKeyboardButton, InlineKeyboardMarkup

from bot.banner import BANNER_THEMES


def main_menu_keyboard() -> InlineKeyboardMarkup:
    """Build the main admin dashboard inline keyboard."""
    kb = InlineKeyboardMarkup(row_width=2)
    kb.add(
        InlineKeyboardButton("➕ Create Payment Announcement", callback_data="action:create_payment"),
    )
    kb.add(
        InlineKeyboardButton("📋 Payment History", callback_data="action:history:0"),
        InlineKeyboardButton("📊 Statistics", callback_data="action:stats"),
    )
    kb.add(
        InlineKeyboardButton("⚙️ Bot Settings", callback_data="action:bot_settings"),
        InlineKeyboardButton("🖼️ Banner Settings", callback_data="action:banner_settings"),
    )
    kb.add(
        InlineKeyboardButton("❌ Cancel Current Process", callback_data="action:cancel_process"),
    )
    return kb


def cancel_keyboard() -> InlineKeyboardMarkup:
    """Build a single-button cancel keyboard for active guided flows."""
    kb = InlineKeyboardMarkup()
    kb.add(InlineKeyboardButton("❌ Cancel", callback_data="action:cancel_process"))
    return kb


def preview_keyboard(payment_id: int) -> InlineKeyboardMarkup:
    """Build the Confirm & Publish / Cancel keyboard for payment previews."""
    kb = InlineKeyboardMarkup(row_width=2)
    kb.add(
        InlineKeyboardButton("✅ Confirm & Publish", callback_data=f"confirm_publish:{payment_id}"),
        InlineKeyboardButton("❌ Cancel", callback_data=f"cancel_publish:{payment_id}"),
    )
    return kb


def group_join_keyboard(join_url: str) -> InlineKeyboardMarkup:
    """Build the public inline URL button for the payment group post."""
    kb = InlineKeyboardMarkup()
    kb.add(InlineKeyboardButton("🚀 Join Task Fun", url=join_url))
    return kb


def bot_settings_keyboard() -> InlineKeyboardMarkup:
    """Build the Bot Settings inline keyboard."""
    kb = InlineKeyboardMarkup(row_width=1)
    kb.add(
        InlineKeyboardButton("📢 Set Payment Group ID", callback_data="setting:payment_group_id"),
        InlineKeyboardButton("🔗 Set Join Task Fun URL", callback_data="setting:join_url"),
        InlineKeyboardButton("🔍 Set Explorer Base URL", callback_data="setting:txn_explorer_url"),
        InlineKeyboardButton("📝 Edit Fixed Description", callback_data="setting:announcement_template"),
        InlineKeyboardButton("🔄 Reset Default Description", callback_data="action:reset_template"),
        InlineKeyboardButton("💱 Set Currency Format", callback_data="setting:currency_format"),
        InlineKeyboardButton("🔙 Back to Dashboard", callback_data="action:main_menu"),
    )
    return kb


def banner_settings_keyboard(current_theme: str) -> InlineKeyboardMarkup:
    """Build the Banner Settings inline keyboard with theme toggles."""
    kb = InlineKeyboardMarkup(row_width=2)
    kb.add(
        InlineKeyboardButton("🖼️ Upload Custom Logo", callback_data="setting:logo"),
        InlineKeyboardButton("🔄 Reset Default Logo", callback_data="action:reset_logo"),
    )
    theme_buttons = []
    for key, info in BANNER_THEMES.items():
        prefix = "✅ " if key == current_theme else ""
        theme_buttons.append(
            InlineKeyboardButton(f"{prefix}{info['name']}", callback_data=f"theme:{key}")
        )
    kb.add(*theme_buttons)
    kb.add(
        InlineKeyboardButton("📝 Edit Subtitle", callback_data="setting:banner_subtitle"),
        InlineKeyboardButton("📝 Edit Footer", callback_data="setting:banner_footer"),
    )
    kb.add(
        InlineKeyboardButton("👁️ Preview Sample Banner", callback_data="action:sample_banner"),
    )
    kb.add(
        InlineKeyboardButton("🔙 Back to Dashboard", callback_data="action:main_menu"),
    )
    return kb


def history_keyboard(offset: int, page_size: int, has_next: bool) -> InlineKeyboardMarkup:
    """Build pagination keyboard for Payment History."""
    kb = InlineKeyboardMarkup(row_width=2)
    nav_buttons = []
    if offset > 0:
        prev_offset = max(0, offset - page_size)
        nav_buttons.append(InlineKeyboardButton("⬅️ Previous", callback_data=f"action:history:{prev_offset}"))
    if has_next:
        nav_buttons.append(InlineKeyboardButton("Next ➡️", callback_data=f"action:history:{offset + page_size}"))
    if nav_buttons:
        kb.add(*nav_buttons)
    kb.add(InlineKeyboardButton("🔙 Back to Dashboard", callback_data="action:main_menu"))
    return kb


def back_to_dashboard_keyboard() -> InlineKeyboardMarkup:
    """Build a simple Back to Dashboard keyboard."""
    kb = InlineKeyboardMarkup()
    kb.add(InlineKeyboardButton("🔙 Back to Dashboard", callback_data="action:main_menu"))
    return kb
