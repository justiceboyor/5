"""Validation, masking, formatting, URL building, and security utilities."""

from __future__ import annotations

import html
import math
import re
from html.parser import HTMLParser
from urllib.parse import quote, urlparse


_USERNAME_RE = re.compile(r"^@?([A-Za-z0-9_]{3,32})$")
_TXN_ID_RE = re.compile(r"^[A-Za-z0-9_\-.:/]{3,160}$")
_GROUP_USERNAME_RE = re.compile(r"^@[A-Za-z][A-Za-z0-9_]{3,31}$")


DEFAULT_ANNOUNCEMENT_TEMPLATE = (
    "✅ <b>Task Fun — Payment Completed</b>\n\n"
    "👤 <b>Recipient:</b> {username}\n"
    "💰 <b>Amount:</b> {amount}\n"
    "🔗 <b>Transaction ID:</b> {txn_link}\n\n"
    "🎉 Your withdrawal has been processed and verified successfully. "
    "Thank you for using Task Fun!"
)


def escape_html(text: str) -> str:
    """Escape text for safe Telegram HTML parse_mode rendering."""
    return html.escape(str(text), quote=True)


def extract_txn_token(raw_txn_or_url: str) -> str:
    """Extract the transaction identifier token if a full explorer URL was provided."""
    cleaned = raw_txn_or_url.strip()
    if cleaned.lower().startswith(("http://", "https://")):
        parsed = urlparse(cleaned)
        # Check fragment (e.g. tronscan.org/#/transaction/<hash>) then path
        candidate = parsed.fragment.strip("/") or parsed.path.strip("/")
        if "/" in candidate:
            token = candidate.rsplit("/", 1)[-1]
        else:
            token = candidate
        return token or cleaned
    return cleaned


def mask_transaction_id(txn_id: str) -> str:
    """Mask a transaction ID so the complete ID is never exposed publicly.

    If a full URL is provided, extracts the transaction ID token first before masking.
    - Length >= 9: first 4 + '...' + last 4 (e.g. TXN1234567890ABCDEF -> TXN1...CDEF)
    - Length 5..8: first 2 + '...' + last 2
    - Length 3..4: first 1 + '...' + last 1
    - Length <= 2: '****'
    """
    cleaned = extract_txn_token(txn_id)
    length = len(cleaned)
    if length <= 2:
        return "****"
    if length <= 4:
        return f"{cleaned[0]}...{cleaned[-1]}"
    if length <= 8:
        return f"{cleaned[:2]}...{cleaned[-2:]}"
    return f"{cleaned[:4]}...{cleaned[-4:]}"


def validate_username(raw: str) -> tuple[bool, str, str]:
    """Validate and normalize a Telegram username to '@username'."""
    cleaned = raw.strip()
    match = _USERNAME_RE.match(cleaned)
    if not match:
        return (
            False,
            "",
            "Invalid username. Enter a valid Telegram username (3-32 letters, numbers, or underscores, e.g. @alex_trader).",
        )
    return True, f"@{match.group(1)}", ""


def validate_amount(raw: str) -> tuple[bool, float, str]:
    """Validate a positive withdrawal amount."""
    cleaned = raw.strip().replace(",", "")
    for prefix in ("$", "€", "£", "৳", "₹"):
        if cleaned.startswith(prefix):
            cleaned = cleaned[len(prefix):].strip()
    if not cleaned:
        return False, 0.0, "Amount cannot be empty. Enter a positive number (e.g. 150.00)."
    try:
        value = float(cleaned)
    except ValueError:
        return False, 0.0, "Invalid amount. Enter a valid numeric value (e.g. 150 or 150.50)."
    if not math.isfinite(value) or value <= 0:
        return False, 0.0, "Amount must be greater than zero."
    if value > 1_000_000_000:
        return False, 0.0, "Amount exceeds the maximum allowed limit."
    return True, round(value, 2), ""


def format_currency(amount: float, currency_format: str = "${amount}") -> str:
    """Format a numeric amount using the configured currency format string."""
    formatted_num = f"{amount:,.2f}"
    fmt = (currency_format or "${amount}").strip()
    if "{amount}" in fmt:
        return fmt.replace("{amount}", formatted_num)
    return f"{fmt}{formatted_num}"


def validate_transaction_id(raw: str) -> tuple[bool, str, str]:
    """Validate a transaction ID or full verification URL."""
    cleaned = raw.strip()
    if not cleaned:
        return False, "", "Transaction ID cannot be empty."
    if cleaned.lower().startswith(("http://", "https://")):
        ok, valid_url, err = validate_url(cleaned)
        if not ok:
            return False, "", err
        return True, valid_url, ""
    if not _TXN_ID_RE.match(cleaned):
        return (
            False,
            "",
            "Invalid Transaction ID. Use 3-160 characters (letters, digits, -, _, ., :, / without spaces) or paste a full verification URL.",
        )
    return True, cleaned, ""


def validate_description(raw: str) -> tuple[bool, str, str]:
    """Validate a payment announcement description or fixed template."""
    cleaned = raw.strip()
    if not cleaned:
        return False, "", "Description cannot be empty."
    if len(cleaned) > 900:
        return (
            False,
            "",
            f"Description is too long ({len(cleaned)} chars). Keep it under 900 characters for Telegram captions.",
        )
    return True, cleaned, ""


def validate_group_id(raw: str) -> tuple[bool, str, str]:
    """Validate a Telegram group/channel ID or @username."""
    cleaned = raw.strip()
    if not cleaned:
        return False, "", "Group ID cannot be empty."
    if _GROUP_USERNAME_RE.match(cleaned):
        return True, cleaned, ""
    try:
        numeric = int(cleaned)
    except ValueError:
        return (
            False,
            "",
            "Invalid Group ID. Provide a numeric Telegram chat ID (e.g. -1001234567890) or @groupusername.",
        )
    if numeric == 0:
        return False, "", "Group ID cannot be 0."
    return True, str(numeric), ""


def validate_url(raw: str) -> tuple[bool, str, str]:
    """Validate an HTTP/HTTPS URL."""
    cleaned = raw.strip()
    parsed = urlparse(cleaned)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        return False, "", "Invalid URL. Enter a full URL starting with https:// or http://."
    return True, cleaned, ""


def build_transaction_url(full_transaction_id: str, explorer_base_url: str) -> str:
    """Build the clickable verification URL from a transaction ID and Explorer Base URL."""
    cleaned_txn = full_transaction_id.strip()
    if cleaned_txn.lower().startswith(("http://", "https://")):
        return cleaned_txn

    base = (explorer_base_url or "").strip()
    if not base or base.lower() in ("off", "none", "disable", "disabled"):
        return ""

    parsed = urlparse(base)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        return ""

    encoded_txn = quote(cleaned_txn, safe="")
    if "{txn_id}" in base:
        return base.replace("{txn_id}", encoded_txn)
    if base.endswith(("/", "=", "?", "&")):
        return f"{base}{encoded_txn}"
    return f"{base}/{encoded_txn}"


_ALLOWED_TELEGRAM_TAGS = frozenset(
    {"b", "strong", "i", "em", "u", "ins", "s", "strike", "del", "code", "pre", "a"}
)


class _TelegramHTMLValidator(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=False)
        self.stack: list[str] = []
        self.error: str = ""

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if self.error:
            return
        lower = tag.lower()
        if lower not in _ALLOWED_TELEGRAM_TAGS:
            self.error = f"Unsupported HTML tag <{tag}>."
            return
        self.stack.append(lower)

    def handle_endtag(self, tag: str) -> None:
        if self.error:
            return
        lower = tag.lower()
        if not self.stack or self.stack[-1] != lower:
            self.error = f"Mismatched closing tag </{tag}>."
            return
        self.stack.pop()


def validate_announcement_template(raw: str) -> tuple[bool, str, str]:
    """Validate an admin-configured fixed description template."""
    cleaned = raw.strip()
    if not cleaned:
        return False, "", "Fixed description template cannot be empty."
    if len(cleaned) > 900:
        return False, "", f"Template is too long ({len(cleaned)} chars). Max is 900 characters."
    if "<" in cleaned or ">" in cleaned:
        parser = _TelegramHTMLValidator()
        parser.feed(cleaned)
        parser.close()
        if parser.error:
            return False, "", f"Invalid HTML in template: {parser.error}"
        if parser.stack:
            return False, "", f"Unclosed HTML tag <{parser.stack[-1]}>."
    return True, cleaned, ""


def render_announcement_description(
    *,
    template: str,
    username: str,
    amount_display: str,
    masked_transaction_id: str,
    txn_url: str = "",
) -> str:
    """Render the fixed payment announcement HTML caption safely.

    Supports placeholders:
    - {username}: recipient @username
    - {amount}: formatted amount
    - {txn_id}: masked transaction ID
    - {txn_link}: clickable masked TXN link (<a href="...">TXN1...CDEF — Verify Transaction ↗</a>)
    - {txn_url}: raw clickable verification link if configured
    """
    raw_tpl = (template or "").strip() or DEFAULT_ANNOUNCEMENT_TEMPLATE
    if "<" not in raw_tpl and ">" not in raw_tpl:
        raw_tpl = escape_html(raw_tpl)

    safe_user = escape_html(username)
    safe_amount = escape_html(amount_display)
    safe_masked = escape_html(masked_transaction_id)
    safe_url = escape_html(txn_url) if txn_url else ""

    if safe_url:
        txn_link_html = f'<a href="{safe_url}">{safe_masked} (Verify Transaction ↗)</a>'
        txn_url_html = f'<a href="{safe_url}">{safe_url}</a>'
    else:
        txn_link_html = f"<code>{safe_masked}</code>"
        txn_url_html = f"<code>{safe_masked}</code>"

    rendered = raw_tpl
    rendered = rendered.replace("{username}", safe_user)
    rendered = rendered.replace("{amount}", safe_amount)
    rendered = rendered.replace("{txn_id}", f"<code>{safe_masked}</code>")
    rendered = rendered.replace("{txn_link}", txn_link_html)
    rendered = rendered.replace("{txn_url}", txn_url_html)
    return rendered
