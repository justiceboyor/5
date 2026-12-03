# Task Fun Payment Announcement Bot

A standalone, production-ready Telegram bot built with Python, `pyTelegramBotAPI` (TeleBot), `Pillow`, and `SQLite`.  
It allows authorized admins to submit payment/withdrawal details through a guided Telegram dashboard, automatically masks transaction IDs, generates a high-resolution Task Fun payment confirmation banner, previews the post, and publishes it to a designated Telegram payment group with a custom description and an inline `🚀 Join Task Fun` button.

---

## Features

- **Strict Admin Authentication**: Restricted to Telegram user IDs listed in `ADMIN_IDS`. Unauthorized users cannot access commands or callbacks.
- **Admin Inline Dashboard (`/start`)**:
  - `➕ Create Payment Announcement` — Guided 3-step input (Username, Amount, Transaction ID/URL) with validation and cancel support.
  - `📋 Payment History` — Paginated SQLite history of recent announcements and publishing statuses.
  - `⚙️ Bot Settings` — Configure Payment Group ID, Join URL, Explorer Base URL, Fixed Description Template, and Currency Format live from Telegram.
  - `🖼️ Banner Settings` — Upload a custom Task Fun logo, switch color themes (`Task Fun Coral Red`, `Deep Ruby Crimson`, `Vibrant Coral Sunset`, `Electric Royal Blue`), customize subtitle/footer text, and preview a sample banner.
  - `📊 Statistics` — View total announcements, published/failed/cancelled counts, and total published payout volume.
  - `❌ Cancel Current Process` — Safely abort any in-progress flow.
- **Fixed Announcement Description & Clickable TXN Verification Link**: Automatically formats every group caption with the recipient `@username`, withdrawal amount, and a clickable masked transaction link (e.g. `<a href="https://bscscan.com/tx/...">TXN1...CDEF (Verify Transaction ↗)</a>`) built from your configurable Explorer Base URL or pasted transaction URL.
- **Coral-Crimson Payment Confirmed Banner**: Renders a crisp `1080×1080` coral-crimson banner with Task Fun branding, logo, Payment Successful headline + Done pill, off-white payment summary card, `@username`, withdrawal amount, masked transaction ID, smartphone verification mockup with 3D green checkmark, and UTC timestamp (no user avatars).
- **Preview & Duplicate-Publish Protection**: Sends a full preview with `✅ Confirm & Publish` and `❌ Cancel`. Uses atomic SQLite state transitions so pressing Confirm multiple times never publishes duplicate group posts.

---

## Project Structure

```text
├── bot/
│   ├── __init__.py
│   ├── banner.py       # Pillow banner & default logo generator
│   ├── config.py       # Environment configuration loader
│   ├── database.py     # Thread-safe SQLite persistence
│   ├── handlers.py     # TeleBot command, callback & conversation handlers
│   ├── keyboards.py    # Inline keyboard builders
│   └── utils.py        # Masking, validation, currency formatting & HTML escaping
├── tests/
│   ├── __init__.py
│   └── test_bot.py     # Automated unit & end-to-end workflow tests
├── assets/             # Default & custom Task Fun logo
├── data/               # SQLite database file
├── output/             # Generated payment banners
├── main.py             # Application entry point
├── requirements.txt
├── .env.example
└── README.md
```

---

## Prerequisites

1. **Python 3.11+** installed.
2. A **Telegram Bot Token** from [@BotFather](https://t.me/BotFather).
3. Your **Telegram User ID** (get it from [@userinfobot](https://t.me/userinfobot)).
4. A **Telegram Group/Channel** where the bot is added as an **Administrator** with permission to **Post Messages / Send Media**.
   - To get the group ID, add `@userinfobot` or forward a message from the group to `@JsonDumpBot` (group IDs typically start with `-100...`).

---

## Windows Installation & Execution

Open **PowerShell** in the project folder:

```powershell
# 1. Create and activate a virtual environment
python -m venv .venv
.\.venv\Scripts\Activate.ps1

# 2. Install dependencies
pip install -r requirements.txt

# 3. Create your .env file from the template
Copy-Item .env.example .env

# 4. Edit .env with your BOT_TOKEN, ADMIN_IDS, PAYMENT_GROUP_ID, and JOIN_URL
notepad .env

# 5. Run the bot
python main.py
```

### Running Tests on Windows

```powershell
.\.venv\Scripts\Activate.ps1
pytest -v
```

---

## Configuration (`.env`)

| Variable | Required | Description | Example |
|---|---|---|---|
| `BOT_TOKEN` | Yes | Token from `@BotFather` | `123456:ABC-DEF...` |
| `ADMIN_IDS` | Yes | Comma-separated Telegram user IDs | `123456789,987654321` |
| `PAYMENT_GROUP_ID` | No* | Target group/channel ID | `-1001234567890` |
| `JOIN_URL` | No* | URL for `🚀 Join Task Fun` button | `http://t.me/tasksfun_bot/start` |
| `TXN_EXPLORER_URL` | No* | Base URL appended with TXN ID for clickable verification links (`off` to disable) | `https://bscscan.com/tx/` |
| `DATABASE_PATH` | No | SQLite file path | `data/taskfun_payments.db` |
| `LOGO_PATH` | No | Custom logo path | `assets/logo.png` |
| `OUTPUT_DIR` | No | Generated banner directory | `output` |

*\*Can also be configured or updated at any time via **⚙️ Bot Settings** inside the Telegram admin dashboard.*

---

## Hosting & Deployment

### Option 1: Linux VPS (Ubuntu / Debian with `systemd`)

1. Upload the project to `/opt/taskfun-payment-bot` and create a virtual environment:
   ```bash
   cd /opt/taskfun-payment-bot
   python3 -m venv .venv
   source .venv/bin/activate
   pip install -r requirements.txt
   cp .env.example .env
   nano .env
   ```
2. Create `/etc/systemd/system/taskfun-payment-bot.service`:
   ```ini
   [Unit]
   Description=Task Fun Payment Announcement Bot
   After=network-online.target
   Wants=network-online.target

   [Service]
   Type=simple
   User=ubuntu
   WorkingDirectory=/opt/taskfun-payment-bot
   ExecStart=/opt/taskfun-payment-bot/.venv/bin/python main.py
   Restart=always
   RestartSec=5
   Environment=PYTHONUNBUFFERED=1

   [Install]
   WantedBy=multi-user.target
   ```
3. Enable and start the service:
   ```bash
   sudo systemctl daemon-reload
   sudo systemctl enable --now taskfun-payment-bot
   sudo systemctl status taskfun-payment-bot
   ```

### Option 2: Docker

Create a `Dockerfile` in the project root:

```dockerfile
FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
CMD ["python", "-u", "main.py"]
```

Run with persistent volumes for `data/`, `assets/`, and `output/`:

```bash
docker build -t taskfun-payment-bot .
docker run -d --name taskfun-payment-bot --restart unless-stopped \
  --env-file .env \
  -v $(pwd)/data:/app/data \
  -v $(pwd)/assets:/app/assets \
  -v $(pwd)/output:/app/output \
  taskfun-payment-bot
```

### Option 3: Windows Server (Background Execution)

Use **Task Scheduler** or **NSSM** (`nssm install TaskFunPaymentBot`) pointing to `C:\path\to\.venv\Scripts\python.exe` with argument `main.py` and working directory set to the project folder.
