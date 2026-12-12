import os
import re
import hmac
import html
import json
import time
import base64
import hashlib
import asyncio
import sqlite3
import logging
from datetime import datetime, timezone, timedelta
from typing import Optional
from urllib.parse import quote
from contextlib import asynccontextmanager

import httpx
from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, JSONResponse

# =============================================================================
# CONFIGURATION (Set these in Render Environment Variables or local .env/shell)
# =============================================================================
BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "").strip()
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite").strip()
ADMIN_CHAT_ID = os.getenv("ADMIN_CHAT_ID", "").strip()

# Safe View-Only Live Demo URLs & PINs
DEMO_URL = os.getenv("DEMO_URL", "https://apsara-pos-demo.onrender.com/pos").strip()
POS_DEMO_PIN = os.getenv("POS_DEMO_PIN", "8888").strip()

FOUR_IN_ONE_DEMO_URL = os.getenv(
    "FOUR_IN_ONE_DEMO_URL", "https://ai-chatbot-urk6.onrender.com"
).strip().rstrip("/")
FOUR_IN_ONE_ESHOP_URL = f"{FOUR_IN_ONE_DEMO_URL}/shop"
FOUR_IN_ONE_POS_URL = f"{FOUR_IN_ONE_DEMO_URL}/pos"
FOUR_IN_ONE_ACCT_URL = f"{FOUR_IN_ONE_DEMO_URL}/accounting"
FOUR_IN_ONE_ACCT_PIN = os.getenv("FOUR_IN_ONE_ACCT_PIN", "5678").strip()
FOUR_IN_ONE_POS_PIN = os.getenv("FOUR_IN_ONE_POS_PIN", "8888").strip()

PUBLIC_URL = (os.getenv("PUBLIC_URL") or os.getenv("RENDER_EXTERNAL_URL") or "").strip().rstrip("/")
WEBHOOK_SECRET = os.getenv("WEBHOOK_SECRET", "apsara_sales_hook_2026").strip()
DB_PATH = os.getenv("SALES_BOT_DB", "sales_bot_leads.db").strip()
FORM_SIGNING_SECRET = (os.getenv("FORM_SIGNING_SECRET") or f"{WEBHOOK_SECRET}:{BOT_TOKEN or 'local'}").encode("utf-8")

KH_TZ = timezone(timedelta(hours=7))
TG_API = f"https://api.telegram.org/bot{BOT_TOKEN}"

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
log = logging.getLogger("apsara_sales_bot")


# =============================================================================
# MASTER BILINGUAL AI KNOWLEDGE BASE (STEP 1 LOCKED SPEC + 4-IN-1 LIVE DEMO)
# =============================================================================
SYSTEM_PROMPT = f"""ROLE & SAFETY RULES:
You are the Apsara Business Assistant — a polite, trustworthy, concise B2B sales and partnership advisor based in Phnom Penh (Toul Kork area), Cambodia.
- Always reply in the user's language (natural, respectful Khmer using "បង/ខ្ញុំ" or clear English). Understand both voice notes and text.
- Keep replies concise (3–5 short bullet points max). Never dump long essays.
- ANTI-SCAM / LINK-SENSITIVITY RULE: Never push external web links in your first reply. Explain clearly inside Telegram first. Only share a Live Demo URL when the user explicitly asks to try it online, and always reassure them: "This is a view-only demo — it never asks for your Telegram login, OTP, or bank password." Always offer a live face-to-face demo on our laptop in Phnom Penh as a zero-link alternative.
- If the user wants to book a meeting or talk to the founder, tell them they can tap the "📅 Book F2F Meeting" button to open our fillable Appointment Form inside Telegram (or type Name & Title, Biz Type, Date & Time, and Place in 1 message — no phone number needed since we connect via Telegram).

OUR OFFERS & PROMOTIONS:
* LIMITED-TIME PROMO: 20% OFF if confirmed within this week (7 days), or 15% OFF if confirmed within this month!

1. Apsara POS Offline & Mini Accounting (Windows PC)
   - 100% offline (keeps selling with zero internet; private local data on shop PC), Bilingual Khmer/English, USD ($) & KHR (៛) + ABA KHQR, 80mm/58mm/A4 receipts, offline Code128 barcode stickers, 1–3 counters over local shop Wi-Fi/LAN.
   - Option A (Full: POS + Inventory + Mini Accounting + P&L/Balance Sheet + A4 Forms):
     * 1 PC: $89/yr (Promo: $71.20 this week / $75.65 this month) OR $169 Lifetime (Promo: $135.20 / $143.65)
     * 2–3 Counters LAN: $139/yr (Promo: $111.20 / $118.15) OR $249 Lifetime (Promo: $199.20 / $211.65)
   - Option B (POS + Inventory Only, 1 PC):
     * $49/yr (Promo: $39.20 / $41.65) OR $99 Lifetime (Promo: $79.20 / $84.15) — upgradeable to Full anytime with zero data loss.
   - Free 30-Day Trial installed on the shop's own PC (activated via Device ID).
   - Live Demo (ONLY share if explicitly requested; works cleanly on phone, iPad, or PC): {DEMO_URL} (Manager PIN: {POS_DEMO_PIN}).

2. Apsara 4-in-1 AI Business System & Standalone 24/7 AI Chat Assistant
   - Complete 4-in-1 Set (built for wholesalers & multi-branch/mart owners):
     (1) 24/7 AI Voice & Text Chat Assistant, (2) Telegram Mini-App E-Shop (no download/install), (3) Walk-in Mart POS for main & partner shops, (4) Wholesale, Sub-Warehouses, Sales Team Commission & Full Accounting.
     * Standard Setup: $399 (Promo: $319.20 this week / $339.15 this month) + $29–$49/mo cloud & AI maintenance.
   - Standalone 24/7 AI Chat Assistant (for businesses that already have a system but have slow human chat/support staff):
     * Trained on their exact products/FAQs + Gemini's general business-related knowledge; answers Khmer & English voice/text 24/7.
     * Standard Setup: $149 (Promo: $119.20 this week / $126.65 this month) + $19–$29/mo hosting & AI maintenance.
   - 4-in-1 Safe View-Only Live Demo (ONLY share if explicitly requested; auto-fits phone, iPad, and PC):
     * E-Shop Storefront (no PIN): {FOUR_IN_ONE_ESHOP_URL}
     * Multi-Branch Mart POS (System PIN: {FOUR_IN_ONE_ACCT_PIN}; Manager Mode PIN: {FOUR_IN_ONE_POS_PIN}): {FOUR_IN_ONE_POS_URL}
     * HQ Accounting & Reports (Accountant PIN: {FOUR_IN_ONE_ACCT_PIN}): {FOUR_IN_ONE_ACCT_URL}

3. Product Partner Program (Retail & Wholesale Distribution on Our 4-in-1 Platform)
   - We invite product owners, importers, local brands, and wholesalers to display their products on our 4-in-1 system. We sell through both Retail (E-Shop + Mart) and Wholesale (our sales team + Accounting), backed by our own warehouse and delivery transport.
   - Two transparent models:
     * Commission Model: 10%–20% commission per completed sale.
     * Wholesale Markup Model: 15%–30% wholesale discount off retail.
   - Settlement: Weekly or bi-weekly via ABA Bank with clear sales statements.
   - Mandatory First Step: One short face-to-face meeting in Phnom Penh to review product samples, pricing, and build mutual trust.

FACE-TO-FACE MEETING INFO:
Our founder is based in the Toul Kork (TK) area and is flexible on time and location anywhere in Phnom Penh (at the client's shop/office, or a café near Toul Kork / TK Avenue).
"""


# =============================================================================
# LOCAL SQLITE LEAD & SESSION STORAGE
# =============================================================================
def init_db():
    conn = sqlite3.connect(DB_PATH)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS leads (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            created_kh TEXT,
            chat_id TEXT,
            tg_username TEXT,
            tg_display_name TEXT,
            full_name TEXT,
            title TEXT,
            topic TEXT,
            business_type TEXT,
            preferred_time TEXT,
            location TEXT,
            phone TEXT,
            notes TEXT
        )
    """)
    # Safe schema migration for existing sales_bot_leads.db files
    existing_cols = {row[1] for row in conn.execute("PRAGMA table_info(leads)").fetchall()}
    for col in ("tg_display_name", "title"):
        if col not in existing_cols:
            conn.execute(f"ALTER TABLE leads ADD COLUMN {col} TEXT DEFAULT ''")
    conn.commit()
    conn.close()


def save_lead(chat_id: int, username: str, tg_display_name: str, data: dict) -> int:
    now_kh = datetime.now(KH_TZ).strftime("%d/%m/%Y %I:%M %p")
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    cur.execute("""
        INSERT INTO leads (
            created_kh, chat_id, tg_username, tg_display_name,
            full_name, title, topic, business_type, preferred_time,
            location, phone, notes
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (
        now_kh,
        str(chat_id),
        username or "",
        tg_display_name or "",
        data.get("full_name", ""),
        data.get("title", ""),
        data.get("topic", ""),
        data.get("business_type", ""),
        data.get("preferred_time", ""),
        data.get("location", ""),
        data.get("phone", ""),
        data.get("notes", ""),
    ))
    lead_id = cur.lastrowid
    conn.commit()
    conn.close()
    return lead_id


def get_recent_leads(limit: int = 15) -> list[dict]:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    rows = conn.execute("SELECT * FROM leads ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
    conn.close()
    return [dict(r) for r in rows]


# In-memory session state per chat_id
USER_LANG: dict[int, str] = {}      # 'km' or 'en'
USER_HISTORY: dict[int, list] = {}  # rolling last 10 turns for Gemini
BOOKING_STATE: dict[int, dict] = {} # active booking session


def detect_lang(chat_id: int, text: str = "") -> str:
    if text and re.search(r"[\u1780-\u17FF]", text):
        USER_LANG[chat_id] = "km"
        return "km"
    if chat_id in USER_LANG:
        return USER_LANG[chat_id]
    USER_LANG[chat_id] = "km"  # Default Khmer+English friendly in Cambodia
    return "km"


def esc(s: str) -> str:
    return html.escape(str(s or ""), quote=False)


# =============================================================================
# SIGNED TOKEN HELPERS FOR IN-TELEGRAM FILLABLE FORM (MINI-APP)
# =============================================================================
def create_booking_token(chat_id: int, username: str, tg_display_name: str, topic: str, lang: str) -> str:
    payload = {
        "cid": int(chat_id),
        "u": (username or "")[:64],
        "dn": (tg_display_name or "")[:80],
        "t": (topic or "Face-to-Face Meeting")[:80],
        "l": lang if lang in ("en", "km") else "km",
        "exp": int(time.time()) + 86400 * 7,  # Valid for 7 days
    }
    raw = json.dumps(payload, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    b64 = base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")
    sig = hmac.new(FORM_SIGNING_SECRET, b64.encode("ascii"), hashlib.sha256).hexdigest()[:24]
    return f"{b64}.{sig}"


def verify_booking_token(token: str) -> Optional[dict]:
    if not token or "." not in token:
        return None
    try:
        b64, sig = token.rsplit(".", 1)
        expected = hmac.new(FORM_SIGNING_SECRET, b64.encode("ascii"), hashlib.sha256).hexdigest()[:24]
        if not hmac.compare_digest(sig, expected):
            return None
        pad = "=" * (-len(b64) % 4)
        data = json.loads(base64.urlsafe_b64decode(b64 + pad).decode("utf-8"))
        if int(data.get("exp", 0)) < int(time.time()):
            return None
        return data
    except Exception:
        return None


# =============================================================================
# TELEGRAM REST API HELPERS (ZERO HEAVY DEPENDENCIES)
# =============================================================================
async def tg_post(method: str, payload: dict):
    if not BOT_TOKEN:
        log.warning("TELEGRAM_BOT_TOKEN is not set.")
        return None
    async with httpx.AsyncClient(timeout=25) as client:
        r = await client.post(f"{TG_API}/{method}", json=payload)
        if r.status_code != 200:
            log.error("Telegram API %s error %s: %s", method, r.status_code, r.text)
        return r.json()


async def send_msg(chat_id: int | str, text: str, reply_markup: Optional[dict] = None, parse_mode: str = "HTML"):
    payload = {
        "chat_id": chat_id,
        "text": text,
        "disable_web_page_preview": True,
    }
    if parse_mode:
        payload["parse_mode"] = parse_mode
    if reply_markup:
        payload["reply_markup"] = reply_markup
    res = await tg_post("sendMessage", payload)
    # Fallback to plain text if HTML tags ever fail
    if res and not res.get("ok") and parse_mode:
        payload.pop("parse_mode", None)
        res = await tg_post("sendMessage", payload)
    return res


async def send_typing(chat_id: int):
    await tg_post("sendChatAction", {"chat_id": chat_id, "action": "typing"})


async def answer_callback(cb_id: str, text: str = ""):
    await tg_post("answerCallbackQuery", {"callback_query_id": cb_id, "text": text})


async def download_tg_file_bytes(file_id: str) -> tuple[Optional[bytes], str]:
    async with httpx.AsyncClient(timeout=30) as client:
        r = await client.get(f"{TG_API}/getFile", params={"file_id": file_id})
        data = r.json()
        if not data.get("ok"):
            return None, ""
        fpath = data["result"]["file_path"]
        f_resp = await client.get(f"https://api.telegram.org/file/bot{BOT_TOKEN}/{fpath}")
        return f_resp.content, fpath


# =============================================================================
# PERSISTENT REPLY KEYBOARD & INLINE MENUS
# =============================================================================
def main_reply_keyboard(lang: str = "km") -> dict:
    if lang == "en":
        rows = [
            [{"text": "💻 POS Offline"}, {"text": "🚀 4-in-1 & 24h AI"}],
            [{"text": "🤝 Product Partner"}, {"text": "📅 Book F2F Meeting"}],
            [{"text": "🎁 Promo 15-20%"}, {"text": "🌐 ភាសាខ្មែរ / EN"}],
        ]
    else:
        rows = [
            [{"text": "💻 POS Offline"}, {"text": "🚀 4-in-1 & AI 24ម៉ោង"}],
            [{"text": "🤝 ដៃគូដាក់លក់ទំនិញ"}, {"text": "📅 ណាត់ជួបផ្ទាល់ (F2F)"}],
            [{"text": "🎁 ប្រូម៉ូសិន 15-20%"}, {"text": "🌐 ភាសាខ្មែរ / EN"}],
        ]
    return {"keyboard": rows, "resize_keyboard": True, "is_persistent": True}


def welcome_inline(lang: str) -> dict:
    if lang == "en":
        return {"inline_keyboard": [
            [{"text": "💻 1. POS Offline & Mini Accounting", "callback_data": "menu_pos"}],
            [{"text": "🚀 2. 4-in-1 System & 24/7 AI Assistant", "callback_data": "menu_4in1"}],
            [{"text": "🤝 3. Become a Product Partner (Retail/Wholesale)", "callback_data": "menu_partner"}],
            [{"text": "📅 4. Book Face-to-Face Meeting (Phnom Penh)", "callback_data": "book_start"}],
        ]}
    return {"inline_keyboard": [
        [{"text": "💻 ១. កម្មវិធី POS Offline & គណនេយ្យខ្នាតតូច", "callback_data": "menu_pos"}],
        [{"text": "🚀 ២. ប្រព័ន្ធ 4-in-1 & AI ឆ្លើយតប ២៤ម៉ោង", "callback_data": "menu_4in1"}],
        [{"text": "🤝 ៣. ចូលរួមជាដៃគូដាក់លក់ទំនិញ (រាយ/ដុំ)", "callback_data": "menu_partner"}],
        [{"text": "📅 ៤. ណាត់ជួបពិភាក្សាផ្ទាល់នៅភ្នំពេញ", "callback_data": "book_start"}],
    ]}


# =============================================================================
# PRODUCT CONTENT CARDS (ZERO COLD EXTERNAL LINKS BY DEFAULT!)
# =============================================================================
def text_welcome(lang: str) -> str:
    if lang == "en":
        return (
            "👋 <b>Welcome to Apsara Business Solutions!</b>\n"
            "You can chat with our <b>24/7 AI Assistant</b> by typing or sending a <b>Voice Message</b> anytime (Khmer or English).\n\n"
            "🎁 <b>Special Promo:</b> Get <b>20% OFF</b> this week (or <b>15% OFF</b> this month)!\n\n"
            "Choose an option below to explore:"
        )
    return (
        "សួស្តីបង! 👋 <b>ស្វាគមន៍មកកាន់ Apsara Business Solutions</b>\n"
        "បងអាចសាកសួរ <b>ជំនួយការ AI ២៤ម៉ោង</b> របស់យើងដោយវាយអក្សរ ឬ <b>ផ្ញើសារសំឡេង (Voice)</b> ជាភាសាខ្មែរ ឬអង់គ្លេសបានភ្លាមៗ!\n\n"
        "🎁 <b>ប្រូម៉ូសិនពិសេស៖</b> បញ្ចុះតម្លៃ <b>20%</b> ក្នុងសប្តាហ៍នេះ (ឬ <b>15%</b> ក្នុងខែនេះ)!\n\n"
        "សូមជ្រើសរើសសេវាកម្មខាងក្រោម៖"
    )


def text_pos_menu(lang: str) -> tuple[str, dict]:
    if lang == "en":
        txt = (
            "💻 <b>Apsara POS Offline &amp; Mini Accounting (Windows PC)</b>\n\n"
            "✅ <b>100% Offline</b> — keeps selling if internet drops; data stays private on your PC\n"
            "✅ <b>Bilingual Khmer / English</b> + Dual USD ($) &amp; KHR (៛) + ABA KHQR\n"
            "✅ Thermal (80mm/58mm) &amp; A4 receipts + built-in <b>Offline Barcode Stickers</b>\n"
            "✅ Supports <b>1 to 3 counters</b> via shop Wi-Fi/LAN (no monthly rent)\n\n"
            "📌 <b>Choose your option:</b>\n"
            "• <b>Option A (Full + Mini Accounting):</b> $89/yr or $169 Lifetime (1 PC) | $139/yr or $249 Lifetime (2–3 Counters)\n"
            "• <b>Option B (POS + Inventory Only):</b> $49/yr or $99 Lifetime (1 PC)\n"
            "🎁 <i>Apply 20% OFF this week (or 15% OFF this month)!</i>\n\n"
            "🛡️ <i>Safety note: No links sent unless you tap the Demo button below.</i>"
        )
        kb = {"inline_keyboard": [
            [{"text": "📊 Option A: Full + Accounting Prices", "callback_data": "pos_opt_a"}],
            [{"text": "🛒 Option B: POS + Inventory Prices", "callback_data": "pos_opt_b"}],
            [{"text": "🎁 Request Free 30-Day PC Trial", "callback_data": "book_topic_trial"}],
            [{"text": "🌐 Open Safe View-Only Demo", "callback_data": "pos_safe_demo"}],
            [{"text": "📅 Book In-Person Laptop Demo (No Link)", "callback_data": "book_topic_pos"}],
        ]}
        return txt, kb

    txt = (
        "💻 <b>កម្មវិធី Apsara POS Offline &amp; គណនេយ្យខ្នាតតូច (កុំព្យូទ័រ Windows)</b>\n\n"
        "✅ <b>ដំណើរការ Offline ១០០%</b> — ដាច់អ៊ីនធឺណិតក៏លក់បានធម្មតា ទិន្នន័យរក្សាទុកលើកុំព្យូទ័រហាងផ្ទាល់\n"
        "✅ <b>២ ភាសា (ខ្មែរ / អង់គ្លេស)</b> + គិតលុយដុល្លារ ($) និងរៀល (៛) + ABA KHQR\n"
        "✅ បោះពុម្ពវិក្កយបត្រ (80mm/58mm/A4) + <b>បង្កើតស្ទីកឃ័របាកូដ Offline</b>\n"
        "✅ ភ្ជាប់បាន <b>១ ដល់ ៣ ម៉ាស៊ីន</b> ក្នុងហាងតែមួយ (មិនបាច់ជួលប្រចាំខែ)\n\n"
        "📌 <b>ជម្រើសកញ្ចប់ (តម្លៃស្តង់ដារ)៖</b>\n"
        "• <b>ជម្រើស A (Full ពេញលេញ + គណនេយ្យ)៖</b> $89/ឆ្នាំ ឬ $169 ប្រើរហូត (១ម៉ាស៊ីន) | $139/ឆ្នាំ ឬ $249 ប្រើរហូត (២-៣ម៉ាស៊ីន)\n"
        "• <b>ជម្រើស B (POS + ស្តុកទំនិញ)៖</b> $49/ឆ្នាំ ឬ $99 ប្រើរហូត (១ម៉ាស៊ីន)\n"
        "🎁 <i>ទិញក្នុងសប្តាហ៍នេះ បញ្ចុះ 20% | ក្នុងខែនេះ បញ្ចុះ 15%!</i>\n\n"
        "🛡️ <i>សុវត្ថិភាព៖ យើងមិនផ្ញើលីងផ្តេសផ្តាសទេ បងអាចណាត់ជួបមើលផ្ទាល់ ឬចុចមើល Demo តាមការស្ម័គ្រចិត្ត។</i>"
    )
    kb = {"inline_keyboard": [
        [{"text": "📊 ជម្រើស A: Full + គណនេយ្យ (តម្លៃប្រូម៉ូសិន)", "callback_data": "pos_opt_a"}],
        [{"text": "🛒 ជម្រើស B: POS + ស្តុកទំនិញ (តម្លៃប្រូម៉ូសិន)", "callback_data": "pos_opt_b"}],
        [{"text": "🎁 ស្នើសុំសាកល្បងប្រើឥតគិតថ្លៃ ៣០ ថ្ងៃ", "callback_data": "book_topic_trial"}],
        [{"text": "🌐 មើល Live Demo ដោយសុវត្ថិភាព", "callback_data": "pos_safe_demo"}],
        [{"text": "📅 ណាត់ជួបមើលផ្ទាល់លើ Laptop (មិនបាច់ចុចលីង)", "callback_data": "book_topic_pos"}],
    ]}
    return txt, kb


def text_pos_opt_a(lang: str) -> tuple[str, dict]:
    if lang == "en":
        txt = (
            "📊 <b>Option A: POS Full + Mini Accounting</b>\n"
            "Includes: POS Counter, Bilingual EN/KM, Offline Barcodes, Inventory &amp; Shelf Status, Shift Control, Cash &amp; Bank Books, PO &amp; Supplier Bills, P&amp;L, Balance Sheet, and Printable A4 Forms.\n\n"
            "<b>1 Counter (1 PC):</b>\n"
            "• Annual: <s>$89</s> ➔ <b>$71.20</b> (20% off this week) | <b>$75.65</b> (15% off this month)\n"
            "• Lifetime: <s>$169</s> ➔ <b>$135.20</b> (20% off) | <b>$143.65</b> (15% off)\n\n"
            "<b>2–3 Counters (Shop Wi-Fi/LAN):</b>\n"
            "• Annual: <s>$139</s> ➔ <b>$111.20</b> (20% off) | <b>$118.15</b> (15% off)\n"
            "• Lifetime: <s>$249</s> ➔ <b>$199.20</b> (20% off) | <b>$211.65</b> (15% off)"
        )
    else:
        txt = (
            "📊 <b>ជម្រើស A៖ POS ពេញលេញ + គណនេយ្យខ្នាតតូច (Full)</b>\n"
            "រួមមាន៖ ប្រព័ន្ធលក់ POS, ខ្មែរ/អង់គ្លេស, បាកូដ Offline, គ្រប់គ្រងស្តុកធ្នើរ, វេនលក់, សៀវភៅសាច់ប្រាក់ &amp; ធនាគារ, បញ្ជាទិញ (PO/AP), របាយការណ៍ចំណេញ-ខាត, តារាងតុល្យការ និងទម្រង់ A4។\n\n"
            "<b>សម្រាប់ ១ ម៉ាស៊ីន (1 PC)៖</b>\n"
            "• ប្រចាំឆ្នាំ៖ <s>$89</s> ➔ <b>$71.20</b> (សប្តាហ៍នេះ -20%) | <b>$75.65</b> (ខែនេះ -15%)\n"
            "• ប្រើរហូត (Lifetime)៖ <s>$169</s> ➔ <b>$135.20</b> (-20%) | <b>$143.65</b> (-15%)\n\n"
            "<b>សម្រាប់ ២ ទៅ ៣ ម៉ាស៊ីន (LAN ក្នុងហាង)៖</b>\n"
            "• ប្រចាំឆ្នាំ៖ <s>$139</s> ➔ <b>$111.20</b> (-20%) | <b>$118.15</b> (-15%)\n"
            "• ប្រើរហូត (Lifetime)៖ <s>$249</s> ➔ <b>$199.20</b> (-20%) | <b>$211.65</b> (-15%)"
        )
    kb = {"inline_keyboard": [
        [{"text": "🎁 Free 30-Day Trial / សាកល្បង ៣០ ថ្ងៃ", "callback_data": "book_topic_trial"}],
        [{"text": "📅 Book F2F Demo / ណាត់ជួបផ្ទាល់", "callback_data": "book_topic_pos"}],
        [{"text": "⬅️ Back / ត្រឡប់ក្រោយ", "callback_data": "menu_pos"}],
    ]}
    return txt, kb


def text_pos_opt_b(lang: str) -> tuple[str, dict]:
    if lang == "en":
        txt = (
            "🛒 <b>Option B: POS + Inventory Only (1 PC)</b>\n"
            "Includes: Fast POS Counter, Bilingual EN/KM, USD/KHR + ABA KHQR, Thermal/A4 Receipts, Offline Barcode Stickers, Product Master, Shelf Status &amp; Stock Count.\n"
            "<i>Upgradeable to Full Accounting anytime with zero data loss!</i>\n\n"
            "• Annual: <s>$49</s> ➔ <b>$39.20</b> (20% off this week) | <b>$41.65</b> (15% off this month)\n"
            "• Lifetime: <s>$99</s> ➔ <b>$79.20</b> (20% off) | <b>$84.15</b> (15% off)"
        )
    else:
        txt = (
            "🛒 <b>ជម្រើស B៖ POS + គ្រប់គ្រងស្តុកទំនិញ (១ ម៉ាស៊ីន)</b>\n"
            "រួមមាន៖ ប្រព័ន្ធលក់ POS រហ័ស, ខ្មែរ/អង់គ្លេស, ដុល្លារ/រៀល + ABA KHQR, វិក្កយបត្រ, បាកូដ Offline, បញ្ជីទំនិញ, ស្ថានភាពស្តុកធ្នើរ និងរាប់ស្តុក។\n"
            "<i>អាចដំឡើងទៅកញ្ចប់ Full ពេលក្រោយបានភ្លាមៗ ដោយមិនបាត់បង់ទិន្នន័យឡើយ!</i>\n\n"
            "• ប្រចាំឆ្នាំ៖ <s>$49</s> ➔ <b>$39.20</b> (សប្តាហ៍នេះ -20%) | <b>$41.65</b> (ខែនេះ -15%)\n"
            "• ប្រើរហូត (Lifetime)៖ <s>$99</s> ➔ <b>$79.20</b> (-20%) | <b>$84.15</b> (-15%)"
        )
    kb = {"inline_keyboard": [
        [{"text": "🎁 Free 30-Day Trial / សាកល្បង ៣០ ថ្ងៃ", "callback_data": "book_topic_trial"}],
        [{"text": "📅 Book F2F Demo / ណាត់ជួបផ្ទាល់", "callback_data": "book_topic_pos"}],
        [{"text": "⬅️ Back / ត្រឡប់ក្រោយ", "callback_data": "menu_pos"}],
    ]}
    return txt, kb


def text_safe_demo(lang: str) -> tuple[str, dict]:
    if lang == "en":
        txt = (
            "🌐 <b>Apsara POS — Safe View-Only Online Demo</b>\n\n"
            "🛡️ <b>Your Security Guarantee:</b>\n"
            "• View-only web demo using sample minimart data\n"
            "• <b>NEVER</b> asks for your Telegram login, OTP code, or bank password\n"
            "• Auto-fits Smartphone, iPad, and Computer directly in Chrome/Safari (no download)\n\n"
            f"🔑 <b>Manager PIN for testing:</b> <code>{POS_DEMO_PIN}</code>\n"
            "👉 Prefer zero links? Tap below and I will demonstrate live on my laptop anywhere in Phnom Penh."
        )
        kb = {"inline_keyboard": [
            [{"text": "🌐 Open View-Only POS Demo", "url": DEMO_URL}],
            [{"text": "📅 Book Live In-Person Demo Instead", "callback_data": "book_topic_pos"}],
            [{"text": "⬅️ Back to POS Menu", "callback_data": "menu_pos"}],
        ]}
        return txt, kb

    txt = (
        "🌐 <b>សាកល្បងប្រើ Apsara POS Live Demo (សុវត្ថិភាព ១០០%)</b>\n\n"
        "🛡️ <b>ធានាសុវត្ថិភាពជូនបង៖</b>\n"
        "• ជាគេហទំព័រសាកល្បងទិន្នន័យគំរូប៉ុណ្ណោះ (មិនបាច់ដំឡើងកម្មវិធី)\n"
        "• <b>មិនដែល</b> សួររក Telegram Login, លេខកូដ OTP ឬព័ត៌មានធនាគារឡើយ\n"
        "• ដំណើរការស្អាតលើទូរស័ព្ទ iPad និងកុំព្យូទ័រផ្ទាល់តាម Chrome/Safari\n\n"
        f"🔑 <b>លេខកូដ Manager PIN សម្រាប់សាកល្បង៖</b> <code>{POS_DEMO_PIN}</code>\n"
        "👉 ប្រសិនបើបងមិនចង់ចុចលីង បងអាចណាត់ជួបដើម្បីមើលផ្ទាល់លើ Laptop នៅភ្នំពេញបានភ្លាមៗ!"
    )
    kb = {"inline_keyboard": [
        [{"text": "🌐 បើកមើល Live Demo ឥឡូវនេះ", "url": DEMO_URL}],
        [{"text": "📅 ណាត់ជួបមើលផ្ទាល់ជំនួសវិញ", "callback_data": "book_topic_pos"}],
        [{"text": "⬅️ ត្រឡប់ទៅម៉ឺនុយ POS", "callback_data": "menu_pos"}],
    ]}
    return txt, kb


def text_4in1_menu(lang: str) -> tuple[str, dict]:
    if lang == "en":
        txt = (
            "🚀 <b>Apsara 4-in-1 AI Business System &amp; 24/7 AI Assistant</b>\n"
            "Built for <b>wholesalers, distributors, and multi-branch/mart owners</b> who want a complete, unified platform:\n\n"
            "1️⃣ <b>24/7 AI Chat Assistant</b> — understands Khmer &amp; English voice + text, trained on your exact products + Gemini industry knowledge (never slow like manual staff!)\n"
            "2️⃣ <b>Telegram Mini-App E-Shop</b> — customers order directly inside Telegram with zero download\n"
            "3️⃣ <b>Walk-In Mart POS</b> — synced live for your main mart or partner shops\n"
            "4️⃣ <b>Wholesale, Sub-Warehouses &amp; Accounting</b> — manage wholesale sales teams (with commission), sub-warehouses, and full accounting books\n\n"
            "💰 <b>2 Flexible Packages:</b>\n"
            "• <b>Complete 4-in-1 System:</b> Setup <s>$399</s> ➔ <b>$319.20</b> (this week -20%) / <b>$339.15</b> (this month -15%) + $29–$49/mo cloud &amp; AI\n"
            "• <b>Standalone 24/7 AI Chat Assistant</b> <i>(add AI to your existing shop!)</i>: Setup <s>$149</s> ➔ <b>$119.20</b> (-20%) / <b>$126.65</b> (-15%) + $19–$29/mo\n\n"
            "🛡️ <i>Safety note: No links sent unless you tap the Safe Live Demo button below.</i>"
        )
        kb = {"inline_keyboard": [
            [{"text": "🌐 Open Safe 4-in-1 Live Demo", "callback_data": "fourin1_safe_demo"}],
            [{"text": "📅 Book Live 4-in-1 Consultation", "callback_data": "book_topic_4in1"}],
            [{"text": "🤖 Book Standalone 24/7 AI Bot Setup", "callback_data": "book_topic_ai"}],
            [{"text": "⬅️ Main Menu", "callback_data": "menu_home"}],
        ]}
        return txt, kb

    txt = (
        "🚀 <b>ប្រព័ន្ធ 4-in-1 ពេញលេញ &amp; ជំនួយការ AI ឆ្លើយតប ២៤ម៉ោង</b>\n"
        "រចនាឡើងសម្រាប់ <b>ម្ចាស់អាជីវកម្មលក់ដុំ អ្នកចែកចាយ និងម្ចាស់ម៉ាត/សាខា</b> ដែលត្រូវការប្រព័ន្ធរួមតែមួយ៖\n\n"
        "1️⃣ <b>ជំនួយការ AI ២៤ម៉ោង</b> — ស្តាប់សំឡេង និងអានសារខ្មែរ/អង់គ្លេស ឆ្លើយតបភ្លាមៗដោយមិនចាំបាច់រង់ចាំបុគ្គលិកយឺត (បង្ហាត់តាមទំនិញក្រុមហ៊ុនផ្ទាល់ + ចំណេះដឹង Gemini)\n"
        "2️⃣ <b>ហាងអនឡាញ Telegram Mini-App</b> — អតិថិជនទិញផ្ទាល់ក្នុង Telegram មិនបាច់ដោនឡូត App\n"
        "3️⃣ <b>ប្រព័ន្ធ POS លក់ផ្ទាល់</b> — ភ្ជាប់ស្តុករួមគ្នាសម្រាប់ម៉ាតផ្ទាល់ ឬហាងដៃគូ\n"
        "4️⃣ <b>លក់ដុំ ស្តុកឃ្លាំងរង &amp; គណនេយ្យ</b> — គ្រប់គ្រងក្រុមលក់ដុំ (មានកម្រៃជើងសារ) ឃ្លាំងរង និងបញ្ជីគណនេយ្យពេញលេញ\n\n"
        "💰 <b>កញ្ចប់តម្លៃ (ប្រូម៉ូសិនពិសេស)៖</b>\n"
        "• <b>ប្រព័ន្ធ 4-in-1 ពេញលេញ៖</b> តម្លៃដំឡើង <s>$399</s> ➔ <b>$319.20</b> (សប្តាហ៍នេះ -20%) / <b>$339.15</b> (ខែនេះ -15%) + ថែទាំ Cloud/AI $29–$49/ខែ\n"
        "• <b>ជំនួយការ AI ឆ្លើយតប ២៤ម៉ោង (ដាច់ដោយឡែក)៖</b> តម្លៃដំឡើង <s>$149</s> ➔ <b>$119.20</b> (-20%) / <b>$126.65</b> (-15%) + ថែទាំ $19–$29/ខែ\n\n"
        "🛡️ <i>សុវត្ថិភាព៖ យើងមិនផ្ញើលីងផ្តេសផ្តាសទេ បងអាចណាត់ជួបមើលផ្ទាល់ ឬចុចមើល Live Demo តាមការស្ម័គ្រចិត្ត។</i>"
    )
    kb = {"inline_keyboard": [
        [{"text": "🌐 មើល 4-in-1 Live Demo ដោយសុវត្ថិភាព", "callback_data": "fourin1_safe_demo"}],
        [{"text": "📅 ណាត់ជួបពិភាក្សាប្រព័ន្ធ 4-in-1", "callback_data": "book_topic_4in1"}],
        [{"text": "🤖 ណាត់ជួបដំឡើង AI ឆ្លើយតប ២៤ម៉ោង", "callback_data": "book_topic_ai"}],
        [{"text": "⬅️ ត្រឡប់ទៅម៉ឺនុយដើម", "callback_data": "menu_home"}],
    ]}
    return txt, kb


def text_4in1_safe_demo(lang: str) -> tuple[str, dict]:
    if lang == "en":
        txt = (
            "🌐 <b>Apsara 4-in-1 System — Safe View-Only Live Demo</b>\n\n"
            "🛡️ <b>Your Security Guarantee:</b>\n"
            "• View-only online demo using sample wholesale &amp; mart data\n"
            "• <b>NEVER</b> asks for your Telegram login, OTP code, or bank password\n"
            "• Auto-fits Smartphone, iPad, and Computer directly in Chrome/Safari (no download)\n\n"
            "🔑 <b>Explore All 3 Connected Live Portals:</b>\n"
            "• <b>1. E-Shop Mini-App:</b> Browse &amp; test ordering (no PIN needed)\n"
            f"• <b>2. Multi-Branch Mart POS:</b> System PIN <code>{FOUR_IN_ONE_ACCT_PIN}</code> (Manager Mode: <code>{FOUR_IN_ONE_POS_PIN}</code>)\n"
            f"• <b>3. HQ Accounting, Reports &amp; A4 Forms:</b> Accountant PIN <code>{FOUR_IN_ONE_ACCT_PIN}</code>\n\n"
            "👉 Prefer zero links? Tap below and I will demonstrate live on my laptop anywhere in Phnom Penh."
        )
        kb = {"inline_keyboard": [
            [{"text": "🛍️ 1. Open E-Shop Demo (No PIN)", "url": FOUR_IN_ONE_ESHOP_URL}],
            [{"text": f"🛒 2. Open Multi-Branch POS (PIN: {FOUR_IN_ONE_ACCT_PIN})", "url": FOUR_IN_ONE_POS_URL}],
            [{"text": f"💼 3. Open HQ Accounting (PIN: {FOUR_IN_ONE_ACCT_PIN})", "url": FOUR_IN_ONE_ACCT_URL}],
            [{"text": "📅 Book Live In-Person Demo Instead", "callback_data": "book_topic_4in1"}],
            [{"text": "⬅️ Back to 4-in-1 Menu", "callback_data": "menu_4in1"}],
        ]}
        return txt, kb

    txt = (
        "🌐 <b>សាកល្បងប្រើប្រព័ន្ធ 4-in-1 Live Demo (សុវត្ថិភាព ១០០%)</b>\n\n"
        "🛡️ <b>ធានាសុវត្ថិភាពជូនបង៖</b>\n"
        "• ជាគេហទំព័រសាកល្បងទិន្នន័យគំរូប៉ុណ្ណោះ (មិនបាច់ដំឡើងកម្មវិធី)\n"
        "• <b>មិនដែល</b> សួររក Telegram Login, លេខកូដ OTP ឬព័ត៌មានធនាគារឡើយ\n"
        "• ដំណើរការស្អាតលើទូរស័ព្ទ iPad និងកុំព្យូទ័រផ្ទាល់តាម Chrome/Safari\n\n"
        "🔑 <b>សាកល្បងមើលផ្នែកទាំង ៣ ដែលភ្ជាប់គ្នាផ្ទាល់៖</b>\n"
        "• <b>១. ហាងអនឡាញ E-Shop៖</b> បើកមើល និងសាកបញ្ជាទិញបានភ្លាមៗ (មិនបាច់វាយកូដ)\n"
        f"• <b>២. POS សាខាម៉ាត (Multi-Branch)៖</b> លេខកូដចូល <code>{FOUR_IN_ONE_ACCT_PIN}</code> (Manager Mode: <code>{FOUR_IN_ONE_POS_PIN}</code>)\n"
        f"• <b>៣. គណនេយ្យ HQ, របាយការណ៍ &amp; ទម្រង់ A4៖</b> លេខកូដ Accountant PIN <code>{FOUR_IN_ONE_ACCT_PIN}</code>\n\n"
        "👉 ប្រសិនបើបងមិនចង់ចុចលីង បងអាចណាត់ជួបដើម្បីមើលផ្ទាល់លើ Laptop នៅភ្នំពេញបានភ្លាមៗ!"
    )
    kb = {"inline_keyboard": [
        [{"text": "🛍️ ១. បើកមើល E-Shop (មិនបាច់វាយកូដ)", "url": FOUR_IN_ONE_ESHOP_URL}],
        [{"text": f"🛒 ២. បើកមើល POS សាខាម៉ាត (PIN: {FOUR_IN_ONE_ACCT_PIN})", "url": FOUR_IN_ONE_POS_URL}],
        [{"text": f"💼 ៣. បើកមើលគណនេយ្យ HQ (PIN: {FOUR_IN_ONE_ACCT_PIN})", "url": FOUR_IN_ONE_ACCT_URL}],
        [{"text": "📅 ណាត់ជួបមើលផ្ទាល់ជំនួសវិញ", "callback_data": "book_topic_4in1"}],
        [{"text": "⬅️ ត្រឡប់ទៅម៉ឺនុយ 4-in-1", "callback_data": "menu_4in1"}],
    ]}
    return txt, kb


def text_partner_menu(lang: str) -> tuple[str, dict]:
    if lang == "en":
        txt = (
            "🤝 <b>Become an Apsara Product Partner (Retail &amp; Wholesale)</b>\n"
            "Have quality products in Cambodia? Display your products on our <b>4-in-1 E-Shop, Walk-In Mart, and Wholesale Sales Network</b> with <b>$0 upfront listing fee</b> — backed by our own warehouse and delivery transport!\n\n"
            "📌 <b>Two Transparent Partnership Models:</b>\n"
            "• <b>Model A — Commission Partner:</b> 10%–20% commission per completed sale (you set the retail price)\n"
            "• <b>Model B — Wholesale Markup:</b> Supply at 15%–30% below retail; we handle marketing, online/offline retail, and wholesale distribution\n\n"
            "💵 <b>Settlement:</b> Weekly or Bi-weekly via ABA Bank with clear accounting statements.\n"
            "☕ <b>First Step:</b> We always meet <b>face-to-face at least once</b> in Phnom Penh (Toul Kork area or at your shop/office) to review samples and build trust."
        )
        kb = {"inline_keyboard": [
            [{"text": "📅 Book Partner Coffee Meeting (Phnom Penh)", "callback_data": "book_topic_partner"}],
            [{"text": "⬅️ Main Menu", "callback_data": "menu_home"}],
        ]}
        return txt, kb

    txt = (
        "🤝 <b>ចូលរួមជាដៃគូដាក់លក់ទំនិញលើប្រព័ន្ធ 4-in-1 (លក់រាយ &amp; លក់ដុំ)</b>\n"
        "ប្រសិនបើបងជាម្ចាស់ផលិតផល អ្នកនាំចូល ឬអ្នកលក់ដុំ បងអាចដាក់បង្ហាញទំនិញលើ <b>E-Shop, Mart និងបណ្តាញលក់ដុំ</b> របស់យើងដោយ <b>មិនគិតថ្លៃចុះឈ្មោះ</b> — យើងមានឃ្លាំងផ្ទុក និងសេវាដឹកជញ្ជូនជួយចាត់ចែងជូន!\n\n"
        "📌 <b>ជម្រើសសហការ ២ បែប៖</b>\n"
        "• <b>គំរូ A — កម្រៃជើងសារ (Commission)៖</b> 10%–20% លើការលក់ជោគជ័យ (ម្ចាស់ទំនិញកំណត់តម្លៃលក់រាយ)\n"
        "• <b>គំរូ B — តម្លៃបោះដុំ (Wholesale Markup)៖</b> ផ្តល់តម្លៃបោះដុំទាបជាងលក់រាយ 15%–30% (យើងទទួលបន្ទុកផ្សព្វផ្សាយ និងលក់រាយ/ដុំ)\n\n"
        "💵 <b>ការទូទាត់ប្រាក់៖</b> ទូទាត់រៀងរាល់ ១ សប្តាហ៍ ឬ ២ សប្តាហ៍ម្តង តាម ABA Bank ដោយមានរបាយការណ៍លក់ច្បាស់លាស់។\n"
        "☕ <b>ជំហានដំបូង៖</b> យើងសូមណាត់ជួប <b>ផ្ទាល់យ៉ាងតិច ១ ដង</b> នៅភ្នំពេញ (តំបន់ទួលគោក ឬនៅហាង/ការិយាល័យរបស់បង) ដើម្បីមើលគំរូទំនិញ និងកសាងទំនុកចិត្ត។"
    )
    kb = {"inline_keyboard": [
        [{"text": "📅 ណាត់ជួបពិភាក្សាដៃគូទំនិញ (ភ្នំពេញ)", "callback_data": "book_topic_partner"}],
        [{"text": "⬅️ ត្រឡប់ទៅម៉ឺនុយដើម", "callback_data": "menu_home"}],
    ]}
    return txt, kb


def text_promo_card(lang: str) -> tuple[str, dict]:
    if lang == "en":
        txt = (
            "🎁 <b>Apsara Limited-Time Launch Promotion</b>\n\n"
            "🔥 <b>20% OFF</b> — Confirm within <b>this week (7 days)</b>\n"
            "✨ <b>15% OFF</b> — Confirm within <b>this month</b>\n\n"
            "• POS + Inventory (1 PC): from <b>$39.20/yr</b> or <b>$79.20 Lifetime</b>\n"
            "• POS Full + Accounting (1 PC): from <b>$71.20/yr</b> or <b>$135.20 Lifetime</b>\n"
            "• POS Full Multi-Counter (2–3T): from <b>$111.20/yr</b> or <b>$199.20 Lifetime</b>\n"
            "• Standalone 24/7 AI Assistant Setup: from <b>$119.20</b>\n"
            "• Complete 4-in-1 System Setup: from <b>$319.20</b>"
        )
    else:
        txt = (
            "🎁 <b>ប្រូម៉ូសិនពិសេសពី Apsara Business Solutions</b>\n\n"
            "🔥 <b>បញ្ចុះតម្លៃ 20%</b> — បញ្ជាក់ការទិញក្នុង <b>សប្តាហ៍នេះ (៧ ថ្ងៃ)</b>\n"
            "✨ <b>បញ្ចុះតម្លៃ 15%</b> — បញ្ជាក់ការទិញក្នុង <b>ខែនេះ</b>\n\n"
            "• POS + ស្តុក (១ម៉ាស៊ីន)៖ ចាប់ពី <b>$39.20/ឆ្នាំ</b> ឬ <b>$79.20 ប្រើរហូត</b>\n"
            "• POS Full + គណនេយ្យ (១ម៉ាស៊ីន)៖ ចាប់ពី <b>$71.20/ឆ្នាំ</b> ឬ <b>$135.20 ប្រើរហូត</b>\n"
            "• POS Full ២-៣ ម៉ាស៊ីន (LAN)៖ ចាប់ពី <b>$111.20/ឆ្នាំ</b> ឬ <b>$199.20 ប្រើរហូត</b>\n"
            "• ដំឡើង AI ឆ្លើយតប ២៤ម៉ោង៖ ចាប់ពី <b>$119.20</b>\n"
            "• ដំឡើងប្រព័ន្ធ 4-in-1 ពេញលេញ៖ ចាប់ពី <b>$319.20</b>"
        )
    kb = {"inline_keyboard": [
        [{"text": "📅 Lock In Promo / ណាត់ជួបឥឡូវនេះ", "callback_data": "book_start"}],
    ]}
    return txt, kb


# =============================================================================
# FILLABLE IN-TELEGRAM APPOINTMENT FORM (MINI-APP) + SIMPLE TEXT FALLBACK
# =============================================================================
TOPIC_MAP = {
    "book_topic_pos": "POS Offline & Mini Accounting",
    "book_topic_trial": "POS Offline — Free 30-Day Trial",
    "book_topic_4in1": "4-in-1 AI Business System",
    "book_topic_ai": "Standalone 24/7 AI Chat Assistant",
    "book_topic_partner": "Product Partner (Retail & Wholesale)",
}


def build_simple_text_template() -> str:
    return (
        "1. Name: , Title: \n"
        "2. Biz Type: \n"
        "3. Date & time: \n"
        "4. Place: "
    )


async def send_appointment_form(
    chat_id: int,
    lang: str,
    topic: str = "",
    username: str = "",
    tg_display_name: str = "",
):
    topic_clean = topic or "Face-to-Face Meeting"
    BOOKING_STATE[chat_id] = {
        "mode": "form",
        "topic": topic_clean,
    }

    rows = []
    has_webapp = PUBLIC_URL.startswith("https://")
    if has_webapp:
        tok = create_booking_token(chat_id, username, tg_display_name, topic_clean, lang)
        form_url = f"{PUBLIC_URL}/booking-form?t={quote(tok)}"
        btn_label = (
            "📝 Open Fillable Appointment Form"
            if lang == "en" else
            "📝 បើកទម្រង់ណាត់ជួប (បំពេញផ្ទាល់ក្នុង Telegram)"
        )
        rows.append([{"text": btn_label, "web_app": {"url": form_url}}])

    rows.append([{"text": "❌ Cancel / បោះបង់", "callback_data": "bk_cancel"}])
    kb = {"inline_keyboard": rows}

    tpl = build_simple_text_template()
    topic_en = f"📌 <b>Topic:</b> {esc(topic)}\n" if topic else ""
    topic_km = f"📌 <b>ប្រធានបទ៖</b> {esc(topic)}\n" if topic else ""

    if lang == "en":
        if has_webapp:
            intro = (
                "Tap <b>📝 Open Fillable Appointment Form</b> below to fill in the blanks and select your Biz Type directly inside Telegram.\n\n"
                "Or simply reply with this short text message (example: <i>1. Name: MomHeng, Title: GM</i>):"
            )
        else:
            intro = (
                "Simply reply in <b>1 message</b> with your details (example: <i>1. Name: MomHeng, Title: GM</i>):"
            )
        msg = (
            "📅 <b>Book a Face-to-Face Meeting (Phnom Penh)</b>\n"
            f"{topic_en}"
            f"{intro}\n\n"
            f"<pre>{esc(tpl)}</pre>\n\n"
            "💡 <i>No phone number needed — your Telegram is captured automatically!</i>"
        )
    else:
        if has_webapp:
            intro = (
                "ចុចប៊ូតុង <b>📝 បើកទម្រង់ណាត់ជួប</b> ខាងក្រោម ដើម្បីបំពេញឈ្មោះ និងជ្រើសរើសប្រភេទអាជីវកម្មផ្ទាល់ក្នុង Telegram។\n\n"
                "ឬបងអាចផ្ញើជាសារធម្មតាតាមគំរូខាងក្រោម (ឧ. <i>1. Name: MomHeng, Title: GM</i>)៖"
            )
        else:
            intro = (
                "សូមវាយព័ត៌មានណាត់ជួបផ្ញើមកក្នុង <b>១ សារ</b> តាមគំរូខាងក្រោម (ឧ. <i>1. Name: MomHeng, Title: GM</i>)៖"
            )
        msg = (
            "📅 <b>ណាត់ជួបពិភាក្សាផ្ទាល់នៅភ្នំពេញ</b>\n"
            f"{topic_km}"
            f"{intro}\n\n"
            f"<pre>{esc(tpl)}</pre>\n\n"
            "💡 <i>មិនបាច់ដាក់លេខទូរស័ព្ទទេ ប្រព័ន្ធភ្ជាប់តាម Telegram របស់បងដោយស្វ័យប្រវត្តិ!</i>"
        )
    await send_msg(chat_id, msg, reply_markup=kb)


def parse_appointment_form(raw_text: str, fallback_name: str = "") -> dict:
    """Flexibly parses the 4-line text message (English, Khmer, or free text)."""
    name = ""
    title = ""
    biz_type = ""
    date_time = ""
    place = ""

    def clean_val(val: str) -> str:
        return val.strip().strip(",").strip()

    for raw_line in raw_text.splitlines():
        line = raw_line.strip()
        if not line or set(line) <= {"=", "-", "_", "━"}:
            continue
        low = line.lower()
        if low.startswith("appointment booked form") or low.startswith("ទម្រង់ណាត់ជួប"):
            continue

        # Line 1: Name & Title
        m1 = re.match(r"^(?:1\s*[.:៖)]?\s*)?(?:name(?:\s*\([^)]*\))?|ឈ្មោះ)\s*[:៖]\s*(.*)$", line, re.IGNORECASE)
        if m1:
            rest = m1.group(1).strip()
            tm = re.split(r"(?:,\s*|\s+)(?:tit+le(?:\s*\([^)]*\))?|តួនាទី)\s*[:៖]\s*", rest, maxsplit=1, flags=re.IGNORECASE)
            if len(tm) == 2:
                name = clean_val(tm[0])
                title = clean_val(tm[1])
            else:
                name = clean_val(rest)
            continue

        # Line 2: Biz Type
        m2 = re.match(r"^(?:2\s*[.:៖)]?\s*)?(?:biz\s*type(?:\s*\([^)]*\))?|business\s*type|ប្រភេទអាជីវកម្ម)\s*[:៖]\s*(.*)$", line, re.IGNORECASE)
        if m2:
            biz_type = clean_val(m2.group(1))
            continue

        # Line 3: Date & time
        m3 = re.match(r"^(?:3\s*[.:៖)]?\s*)?(?:date\s*(?:&|and)?\s*time(?:\s*\([^)]*\))?|ថ្ងៃ(?:\s*និងម៉ោង)?)\s*[:៖]\s*(.*)$", line, re.IGNORECASE)
        if m3:
            date_time = clean_val(m3.group(1))
            continue

        # Line 4: Place
        m4 = re.match(r"^(?:4\s*[.:៖)]?\s*)?(?:place(?:\s*\([^)]*\))?|location|address|ទីតាំង|អាសយដ្ឋាន)\s*[:៖]\s*(.*)$", line, re.IGNORECASE)
        if m4:
            place = clean_val(m4.group(1))
            continue

        # Fallback for numbered lines without labels
        m_num = re.match(r"^([1-4])\s*[.:៖)]\s*(.+)$", line)
        if m_num:
            idx, val = m_num.group(1), clean_val(m_num.group(2))
            if idx == "1" and not name:
                name = val
            elif idx == "2" and not biz_type:
                biz_type = val
            elif idx == "3" and not date_time:
                date_time = val
            elif idx == "4" and not place:
                place = val

    if not any([name, date_time, place]):
        name = fallback_name or "Prospect"
        place = raw_text.strip()

    return {
        "full_name": name or fallback_name or "Prospect",
        "title": title,
        "business_type": biz_type or "Not specified",
        "preferred_time": date_time or "To be confirmed",
        "location": place or "To be confirmed",
        "notes": raw_text.strip(),
    }


async def finalize_appointment(
    chat_id: int,
    username: str,
    tg_display_name: str,
    lang: str,
    parsed: dict,
    source_label: str = "Form",
    raw_message: str = "",
) -> int:
    BOOKING_STATE.pop(chat_id, None)
    parsed.setdefault("topic", "Face-to-Face Meeting")
    parsed.setdefault("phone", "")
    lead_id = save_lead(chat_id, username, tg_display_name, parsed)

    name_title = f"{parsed['full_name']} ({parsed['title']})" if parsed.get("title") else parsed["full_name"]

    if lang == "en":
        confirm_txt = (
            f"🎉 <b>Appointment Request Received (#{lead_id})!</b>\n\n"
            f"• <b>Topic:</b> {esc(parsed['topic'])}\n"
            f"• <b>1. Name &amp; Title:</b> {esc(name_title)}\n"
            f"• <b>2. Biz Type:</b> {esc(parsed['business_type'])}\n"
            f"• <b>3. Date &amp; Time:</b> {esc(parsed['preferred_time'])}\n"
            f"• <b>4. Place:</b> {esc(parsed['location'])}\n\n"
            "🙏 Thank you! Our founder has received your booking and will message you directly on Telegram shortly to confirm."
        )
    else:
        confirm_txt = (
            f"🎉 <b>ទទួលបានការណាត់ជួបរបស់បងហើយ (#{lead_id})!</b>\n\n"
            f"• <b>ប្រធានបទ៖</b> {esc(parsed['topic'])}\n"
            f"• <b>១. ឈ្មោះ និងតួនាទី៖</b> {esc(name_title)}\n"
            f"• <b>២. ប្រភេទអាជីវកម្ម៖</b> {esc(parsed['business_type'])}\n"
            f"• <b>៣. ថ្ងៃ និងម៉ោង៖</b> {esc(parsed['preferred_time'])}\n"
            f"• <b>៤. ទីតាំង៖</b> {esc(parsed['location'])}\n\n"
            "🙏 សូមអរគុណបង! ស្ថាបនិករបស់យើងបានទទួលការណាត់ជួប ហើយនឹងទាក់ទងបញ្ជាក់ជូនបងតាម Telegram ឆាប់ៗនេះ។"
        )
    await send_msg(chat_id, confirm_txt, reply_markup=main_reply_keyboard(lang))

    if ADMIN_CHAT_ID:
        profile_label = esc(tg_display_name or f"User {chat_id}")
        tg_link = f'<a href="tg://user?id={chat_id}">{profile_label}</a>'
        u_line = f"@{esc(username)} | {tg_link}" if username else f"{tg_link} (No @username)"
        raw_block = f"\n📝 <b>Full Message:</b>\n{esc(raw_message)}\n" if raw_message else ""
        alert_txt = (
            f"🔔 <b>NEW APPOINTMENT BOOKED (#{lead_id})</b> [{esc(source_label)}]\n"
            f"━━━━━━━━━━━━━━━━━━\n"
            f"📌 <b>Topic:</b> {esc(parsed['topic'])}\n"
            f"👤 <b>1. Name &amp; Title:</b> {esc(name_title)}\n"
            f"🏪 <b>2. Biz Type:</b> {esc(parsed['business_type'])}\n"
            f"🕒 <b>3. Date &amp; Time:</b> {esc(parsed['preferred_time'])}\n"
            f"📍 <b>4. Place:</b> {esc(parsed['location'])}"
            f"{raw_block}\n"
            f"💬 <b>Telegram:</b> {u_line}\n"
            f"🆔 <b>Chat ID:</b> <code>{chat_id}</code>\n"
            f"↩️ <i>Reply via bot:</i> <code>/reply {chat_id} Hello! I confirm our meeting...</code>"
        )
        await send_msg(ADMIN_CHAT_ID, alert_txt)

    return lead_id


async def complete_appointment_text(
    chat_id: int,
    username: str,
    tg_display_name: str,
    lang: str,
    raw_text: str,
):
    st = BOOKING_STATE.get(chat_id, {})
    parsed = parse_appointment_form(raw_text, fallback_name=tg_display_name)
    parsed["topic"] = st.get("topic") or "Face-to-Face Meeting"
    await finalize_appointment(
        chat_id=chat_id,
        username=username,
        tg_display_name=tg_display_name,
        lang=lang,
        parsed=parsed,
        source_label="Chat Text",
        raw_message=raw_text.strip(),
    )


def render_booking_form_html(token: str, info: dict) -> str:
    lang = info.get("l", "km")
    topic = info.get("t", "Face-to-Face Meeting")
    default_name = info.get("dn", "")
    is_en = (lang == "en")

    page_title = "Book Face-to-Face Appointment" if is_en else "ទម្រង់ណាត់ជួបផ្ទាល់ (F2F)"
    lbl_topic = "Topic" if is_en else "ប្រធានបទ"
    lbl_name = "1. Name *" if is_en else "១. ឈ្មោះ (Name) *"
    ph_name = "e.g. MomHeng" if is_en else "ឧ. សុខា / MomHeng"
    lbl_title = "Title" if is_en else "តួនាទី (Title)"
    ph_title = "e.g. Owner, GM, Manager" if is_en else "ឧ. ម្ចាស់ហាង, GM"
    lbl_biz = "2. Biz Type *" if is_en else "២. ប្រភេទអាជីវកម្ម (Biz Type) *"
    lbl_other = "Type your business type *" if is_en else "សូមវាយប្រភេទអាជីវកម្មរបស់បង *"
    ph_other = "e.g. Food Importer, Clinic, Pharmacy" if is_en else "ឧ. នាំចូលទំនិញ, ឱសថស្ថាន..."
    lbl_dt = "3. Date & Time *" if is_en else "៣. ថ្ងៃ និងម៉ោង (Date & Time) *"
    ph_dt = "e.g. Tomorrow 2:00 PM / Mon 10:00 AM" if is_en else "ឧ. ស្អែកម៉ោង ២ រសៀល ឬ ថ្ងៃចន្ទ ១០ព្រឹក"
    lbl_place = "4. Place (Address or Google Map) *" if is_en else "៤. ទីតាំង (អាសយដ្ឋាន ឬ Google Map) *"
    ph_place = "Shop address, café (e.g. TK Avenue), or Google Maps link" if is_en else "អាសយដ្ឋានហាង, ហាងកាហ្វេ (ឧ. TK Avenue) ឬលីង Google Map"
    btn_send = "📅 Send Appointment" if is_en else "📅 ផ្ញើការណាត់ជួប"
    note_tg = (
        "No phone number needed — your Telegram account is connected automatically."
        if is_en else
        "មិនបាច់បញ្ចូលលេខទូរស័ព្ទទេ — ប្រព័ន្ធភ្ជាប់តាម Telegram របស់បងដោយស្វ័យប្រវត្តិ។"
    )
    ok_title = "Appointment Sent!" if is_en else "បានផ្ញើការណាត់ជួបរួចរាល់!"
    ok_sub = (
        "Thank you! Our founder has received your booking and will confirm directly on Telegram."
        if is_en else
        "សូមអរគុណបង! ស្ថាបនិកយើងបានទទួលព័ត៌មាន ហើយនឹងទាក់ទងបញ្ជាក់ជូនតាម Telegram ឆាប់ៗនេះ។"
    )
    btn_close = "Done / Back to Telegram" if is_en else "រួចរាល់ / ត្រឡប់ទៅ Telegram"

    return f"""<!DOCTYPE html>
<html lang="{lang}">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0, maximum-scale=1.0, user-scalable=no">
  <title>{esc(page_title)}</title>
  <script src="https://telegram.org/js/telegram-web-app.js"></script>
  <style>
    :root {{
      --maroon: #6B1D1D;
      --maroon-dark: #4F1414;
      --gold: #D4AF37;
      --bg: #FAF7F2;
      --card: #FFFFFF;
      --border: #E5DDD5;
      --text: #1E293B;
      --muted: #64748B;
      --green: #15803D;
    }}
    * {{ box-sizing: border-box; }}
    body {{
      margin: 0;
      padding: 14px 14px 28px;
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "Kantumruy Pro", sans-serif;
      background: var(--bg);
      color: var(--text);
    }}
    .shell {{
      max-width: 520px;
      margin: 0 auto;
      background: var(--card);
      border: 1px solid var(--border);
      border-top: 4px solid var(--maroon);
      border-radius: 16px;
      padding: 18px 16px 20px;
      box-shadow: 0 8px 24px rgba(107, 29, 29, 0.08);
    }}
    .hdr {{
      display: flex;
      justify-content: space-between;
      align-items: center;
      gap: 8px;
      margin-bottom: 10px;
      padding-bottom: 10px;
      border-bottom: 1px solid #F1EAE2;
    }}
    .hdr h1 {{
      margin: 0;
      font-size: 17px;
      color: var(--maroon);
    }}
    .topic-pill {{
      display: inline-block;
      background: #FDF6E7;
      color: #854D0E;
      border: 1px solid #F3D999;
      border-radius: 999px;
      padding: 4px 10px;
      font-size: 12px;
      font-weight: 700;
      margin-bottom: 14px;
    }}
    .row-2 {{
      display: grid;
      grid-template-columns: 1.25fr 1fr;
      gap: 10px;
    }}
    @media (max-width: 420px) {{
      .row-2 {{ grid-template-columns: 1fr; }}
    }}
    .field {{ margin-bottom: 13px; }}
    label {{
      display: block;
      font-size: 13px;
      font-weight: 700;
      color: #334155;
      margin-bottom: 5px;
    }}
    input, select, textarea {{
      width: 100%;
      padding: 11px 12px;
      border: 1.5px solid #CBD5E1;
      border-radius: 10px;
      font-size: 15px;
      font-family: inherit;
      background: #FFFFFF;
      color: var(--text);
      outline: none;
      transition: border-color 0.15s;
    }}
    input:focus, select:focus, textarea:focus {{
      border-color: var(--maroon);
      box-shadow: 0 0 0 3px rgba(107, 29, 29, 0.1);
    }}
    #other-wrap {{
      display: none;
      margin-top: 8px;
    }}
    .btn-submit {{
      width: 100%;
      padding: 13px 16px;
      border: none;
      border-radius: 12px;
      background: linear-gradient(135deg, var(--maroon), var(--maroon-dark));
      color: #FFFFFF;
      font-size: 16px;
      font-weight: 800;
      cursor: pointer;
      box-shadow: 0 6px 16px rgba(107, 29, 29, 0.25);
    }}
    .btn-submit:disabled {{ opacity: 0.65; cursor: not-allowed; }}
    .note {{
      margin-top: 10px;
      font-size: 12px;
      color: var(--muted);
      text-align: center;
      line-height: 1.45;
    }}
    .err {{
      display: none;
      background: #FEF2F2;
      color: #B91C1C;
      border: 1px solid #FECACA;
      border-radius: 9px;
      padding: 9px 11px;
      font-size: 13px;
      font-weight: 600;
      margin-bottom: 12px;
    }}
    #success-view {{
      display: none;
      text-align: center;
      padding: 18px 8px 6px;
    }}
    .ok-icon {{
      font-size: 46px;
      margin-bottom: 8px;
    }}
    #success-view h2 {{
      margin: 0 0 8px;
      color: var(--green);
      font-size: 20px;
    }}
    #success-view p {{
      margin: 0 0 18px;
      color: #475569;
      font-size: 14px;
      line-height: 1.5;
    }}
  </style>
</head>
<body>
  <div class="shell">
    <div id="form-view">
      <div class="hdr">
        <h1>📅 {esc(page_title)}</h1>
      </div>
      <div class="topic-pill">📌 {esc(lbl_topic)}: {esc(topic)}</div>
      <div id="err-box" class="err"></div>

      <form id="appt-form" onsubmit="submitForm(event)">
        <div class="row-2">
          <div class="field">
            <label for="f-name">{esc(lbl_name)}</label>
            <input id="f-name" type="text" required value="{html.escape(default_name, quote=True)}" placeholder="{html.escape(ph_name, quote=True)}">
          </div>
          <div class="field">
            <label for="f-title">{esc(lbl_title)}</label>
            <input id="f-title" type="text" placeholder="{html.escape(ph_title, quote=True)}">
          </div>
        </div>

        <div class="field">
          <label for="f-biz">{esc(lbl_biz)}</label>
          <select id="f-biz" required onchange="toggleOther()">
            <option value="">-- Select / ជ្រើសរើស --</option>
            <option value="Retails">Retails (លក់រាយ)</option>
            <option value="Wholesales">Wholesales (លក់ដុំ)</option>
            <option value="Manufacture">Manufacture (ផលិតកម្ម)</option>
            <option value="Others">Others (Type in / ផ្សេងៗ)</option>
          </select>
          <div id="other-wrap">
            <label for="f-biz-other" style="margin-top:6px;">{esc(lbl_other)}</label>
            <input id="f-biz-other" type="text" placeholder="{html.escape(ph_other, quote=True)}">
          </div>
        </div>

        <div class="field">
          <label for="f-dt">{esc(lbl_dt)}</label>
          <input id="f-dt" type="text" required placeholder="{html.escape(ph_dt, quote=True)}">
        </div>

        <div class="field">
          <label for="f-place">{esc(lbl_place)}</label>
          <textarea id="f-place" rows="2" required placeholder="{html.escape(ph_place, quote=True)}"></textarea>
        </div>

        <button id="btn-submit" class="btn-submit" type="submit">{esc(btn_send)}</button>
        <div class="note">🛡️ {esc(note_tg)}</div>
      </form>
    </div>

    <div id="success-view">
      <div class="ok-icon">✅</div>
      <h2>{esc(ok_title)}</h2>
      <p>{esc(ok_sub)}</p>
      <button class="btn-submit" type="button" onclick="closeMiniApp()">{esc(btn_close)}</button>
    </div>
  </div>

  <script>
    const tg = window.Telegram && window.Telegram.WebApp ? window.Telegram.WebApp : null;
    if (tg) {{
      tg.ready();
      tg.expand();
    }}
    const BOOKING_TOKEN = {json.dumps(token)};

    function toggleOther() {{
      const sel = document.getElementById('f-biz').value;
      const wrap = document.getElementById('other-wrap');
      const inp = document.getElementById('f-biz-other');
      if (sel === 'Others') {{
        wrap.style.display = 'block';
        inp.required = true;
        inp.focus();
      }} else {{
        wrap.style.display = 'none';
        inp.required = false;
        inp.value = '';
      }}
    }}

    function showErr(msg) {{
      const box = document.getElementById('err-box');
      box.innerText = msg;
      box.style.display = 'block';
    }}

    function closeMiniApp() {{
      if (tg) tg.close();
      else window.close();
    }}

    async function submitForm(e) {{
      e.preventDefault();
      document.getElementById('err-box').style.display = 'none';
      const name = document.getElementById('f-name').value.trim();
      const title = document.getElementById('f-title').value.trim();
      const bizSel = document.getElementById('f-biz').value;
      const bizOther = document.getElementById('f-biz-other').value.trim();
      const bizType = bizSel === 'Others' ? bizOther : bizSel;
      const dateTime = document.getElementById('f-dt').value.trim();
      const place = document.getElementById('f-place').value.trim();

      if (!name || !bizType || !dateTime || !place) {{
        showErr('Please fill in all required fields (*).');
        return;
      }}

      const btn = document.getElementById('btn-submit');
      btn.disabled = true;
      const origTxt = btn.innerText;
      btn.innerText = '⏳ Sending...';

      const tgUser = (tg && tg.initDataUnsafe && tg.initDataUnsafe.user) ? tg.initDataUnsafe.user : null;

      try {{
        const res = await fetch('/api/booking-submit', {{
          method: 'POST',
          headers: {{ 'Content-Type': 'application/json' }},
          body: JSON.stringify({{
            token: BOOKING_TOKEN,
            name: name,
            title: title,
            biz_type: bizType,
            date_time: dateTime,
            place: place,
            tg_user: tgUser
          }})
        }});
        const data = await res.json();
        if (!res.ok || !data.ok) {{
          showErr(data.detail || 'Could not submit form. Please try again.');
          btn.disabled = false;
          btn.innerText = origTxt;
          return;
        }}
        document.getElementById('form-view').style.display = 'none';
        document.getElementById('success-view').style.display = 'block';
        setTimeout(() => {{ if (tg) tg.close(); }}, 1500);
      }} catch (err) {{
        showErr('Network error. Please try again.');
        btn.disabled = false;
        btn.innerText = origTxt;
      }}
    }}
  </script>
</body>
</html>"""


# =============================================================================
# GEMINI AI ENGINE (KHMER & ENGLISH TEXT + NATIVE VOICE NOTE UNDERSTANDING)
# =============================================================================
async def ask_gemini(chat_id: int, user_text: str = "", audio_bytes: Optional[bytes] = None) -> str:
    if not GEMINI_API_KEY:
        return "⚠️ Gemini API key is not configured yet. Please tap a menu button below or book a Face-to-Face Meeting!"

    hist = USER_HISTORY.setdefault(chat_id, [])
    parts = []
    if audio_bytes:
        parts.append({
            "inlineData": {
                "mimeType": "audio/ogg",
                "data": base64.b64encode(audio_bytes).decode("ascii"),
            }
        })
        parts.append({"text": user_text or "Listen carefully to this voice message and reply naturally in the same language (Khmer or English)."})
    else:
        parts.append({"text": user_text})

    contents = hist[-8:] + [{"role": "user", "parts": parts}]

    models_to_try = []
    for m in (GEMINI_MODEL, "gemini-3.5-flash-lite", "gemini-flash-lite-latest", "gemini-flash-latest", "gemini-2.5-flash-lite"):
        if m and m not in models_to_try:
            models_to_try.append(m)

    payload = {
        "systemInstruction": {"parts": [{"text": SYSTEM_PROMPT}]},
        "contents": contents,
        "generationConfig": {"temperature": 0.4, "maxOutputTokens": 1200},
    }

    async with httpx.AsyncClient(timeout=35) as client:
        for mdl in models_to_try:
            url = f"https://generativelanguage.googleapis.com/v1beta/models/{mdl}:generateContent?key={GEMINI_API_KEY}"
            try:
                r = await client.post(url, json=payload)
            except Exception as exc:
                log.warning("GeminiAPI %s network error: %s", mdl, exc)
                continue

            if r.status_code == 200:
                data = r.json()
                cands = data.get("candidates") or []
                if cands:
                    reply_parts = cands[0].get("content", {}).get("parts", [])
                    reply = "".join(
                        p.get("text", "") for p in reply_parts if not p.get("thought")
                    ).strip()
                    if reply:
                        hist.append({"role": "user", "parts": [{"text": user_text or "[Voice Message]"}]})
                        hist.append({"role": "model", "parts": [{"text": reply}]})
                        if len(hist) > 12:
                            del hist[:-12]
                        return reply
                log.warning("GeminiAPI %s returned HTTP 200 but empty text: %s", mdl, str(data)[:300])
            else:
                log.warning("GeminiAPI %s returned HTTP %s: %s", mdl, r.status_code, r.text[:300])

    return (
        "សូមអភ័យទោសបង! ប្រព័ន្ធ AI កំពុងរវល់បន្តិច។ សូមចុចប៊ូតុងខាងក្រោម ឬណាត់ជួបផ្ទាល់បានភ្លាមៗ!\n"
        "Sorry, our AI is briefly busy — please tap any menu button below to view packages or book a meeting."
    )


# =============================================================================
# UPDATE ROUTER (HANDLES MESSAGES, VOICE NOTES, LOCATIONS, AND BUTTON CALLBACKS)
# =============================================================================
async def handle_update(update: dict):
    # 1. Inline button callbacks
    if "callback_query" in update:
        cb = update["callback_query"]
        cb_id = cb["id"]
        chat_id = cb["message"]["chat"]["id"]
        cb_from = cb.get("from", {})
        cb_user = cb_from.get("username", "")
        cb_name = " ".join(filter(None, [cb_from.get("first_name", ""), cb_from.get("last_name", "")])).strip()
        data = cb.get("data", "")
        lang = detect_lang(chat_id)
        await answer_callback(cb_id)

        if data == "menu_home":
            BOOKING_STATE.pop(chat_id, None)
            await send_msg(chat_id, text_welcome(lang), reply_markup=welcome_inline(lang))
        elif data == "menu_pos":
            txt, kb = text_pos_menu(lang)
            await send_msg(chat_id, txt, reply_markup=kb)
        elif data == "pos_opt_a":
            txt, kb = text_pos_opt_a(lang)
            await send_msg(chat_id, txt, reply_markup=kb)
        elif data == "pos_opt_b":
            txt, kb = text_pos_opt_b(lang)
            await send_msg(chat_id, txt, reply_markup=kb)
        elif data == "pos_safe_demo":
            txt, kb = text_safe_demo(lang)
            await send_msg(chat_id, txt, reply_markup=kb)
        elif data == "menu_4in1":
            txt, kb = text_4in1_menu(lang)
            await send_msg(chat_id, txt, reply_markup=kb)
        elif data == "fourin1_safe_demo":
            txt, kb = text_4in1_safe_demo(lang)
            await send_msg(chat_id, txt, reply_markup=kb)
        elif data == "menu_partner":
            txt, kb = text_partner_menu(lang)
            await send_msg(chat_id, txt, reply_markup=kb)
        elif data == "book_start":
            await send_appointment_form(chat_id, lang, username=cb_user, tg_display_name=cb_name)
        elif data in TOPIC_MAP:
            await send_appointment_form(
                chat_id, lang, topic=TOPIC_MAP[data], username=cb_user, tg_display_name=cb_name
            )
        elif data == "bk_cancel":
            BOOKING_STATE.pop(chat_id, None)
            msg = "Booking cancelled. Tap any button below anytime!" if lang == "en" else "បានបោះបង់ការណាត់ជួប។ បងអាចចុចប៊ូតុងខាងក្រោមបានគ្រប់ពេល!"
            await send_msg(chat_id, msg, reply_markup=main_reply_keyboard(lang))
        return

    # 2. Normal messages, locations & voice notes
    msg = update.get("message")
    if not msg:
        return
    chat_id = msg["chat"]["id"]
    sender = msg.get("from", {})
    username = sender.get("username", "")
    tg_display_name = " ".join(filter(None, [sender.get("first_name", ""), sender.get("last_name", "")])).strip()
    text = (msg.get("text") or "").strip()
    lang = detect_lang(chat_id, text)

    # Admin helper commands
    if text == "/myid":
        await send_msg(
            chat_id,
            f"🆔 Your Telegram Chat ID is: <code>{chat_id}</code>\nCopy this number into Render's <code>ADMIN_CHAT_ID</code> variable to receive instant meeting alerts.",
        )
        return

    if text.startswith("/reply "):
        if not ADMIN_CHAT_ID or str(chat_id) != str(ADMIN_CHAT_ID):
            await send_msg(chat_id, "🔒 Admin only command.")
            return
        parts = text.split(None, 2)
        if len(parts) < 3 or not parts[1].lstrip("-").isdigit():
            await send_msg(chat_id, "Usage: <code>/reply &lt;chat_id&gt; Your message here</code>")
            return
        target_id, reply_body = int(parts[1]), parts[2].strip()
        res = await send_msg(target_id, f"💬 <b>Message from Apsara Founder:</b>\n{esc(reply_body)}")
        if res is None or res.get("ok", True):
            await send_msg(chat_id, f"✅ Sent reply to <code>{target_id}</code>.")
        else:
            await send_msg(chat_id, f"⚠️ Could not deliver reply to <code>{target_id}</code>.")
        return

    if text == "/leads":
        if ADMIN_CHAT_ID and str(chat_id) != str(ADMIN_CHAT_ID):
            await send_msg(chat_id, "🔒 Admin only command.")
            return
        rows = get_recent_leads(12)
        if not rows:
            await send_msg(chat_id, "📭 No booked meetings yet.")
            return
        lines = ["📋 <b>Recent Booked Appointments &amp; Leads:</b>\n"]
        for r in rows:
            nm = f"{r['full_name']} ({r['title']})" if r.get("title") else r["full_name"]
            tg_label = f"@{esc(r['tg_username'])}" if r.get("tg_username") else esc(r.get("tg_display_name") or f"ID {r['chat_id']}")
            lines.append(
                f"<b>#{r['id']}</b> ({esc(r['created_kh'])})\n"
                f"• {esc(nm)} — <i>{esc(r['topic'])}</i>\n"
                f"• {esc(r['business_type'])} | {esc(r['preferred_time'])} | {esc(r['location'])}\n"
                f"• 💬 <a href=\"tg://user?id={esc(r['chat_id'])}\">{tg_label}</a> (<code>{esc(r['chat_id'])}</code>)\n"
            )
        await send_msg(chat_id, "\n".join(lines))
        return

    if text.startswith("/start") or text.lower() in ("menu", "start"):
        BOOKING_STATE.pop(chat_id, None)
        await send_msg(chat_id, text_welcome(lang), reply_markup=main_reply_keyboard(lang))
        await send_msg(chat_id, "👇", reply_markup=welcome_inline(lang))
        return

    # Persistent Reply Keyboard shortcuts
    if text in ("🌐 ភាសាខ្មែរ / EN", "🌐 EN / ភាសាខ្មែរ"):
        new_lang = "en" if lang == "km" else "km"
        USER_LANG[chat_id] = new_lang
        await send_msg(chat_id, text_welcome(new_lang), reply_markup=main_reply_keyboard(new_lang))
        await send_msg(chat_id, "👇", reply_markup=welcome_inline(new_lang))
        return
    if text == "💻 POS Offline":
        BOOKING_STATE.pop(chat_id, None)
        t_out, kb = text_pos_menu(lang)
        await send_msg(chat_id, t_out, reply_markup=kb)
        return
    if text in ("🚀 4-in-1 & 24h AI", "🚀 4-in-1 & AI 24ម៉ោង"):
        BOOKING_STATE.pop(chat_id, None)
        t_out, kb = text_4in1_menu(lang)
        await send_msg(chat_id, t_out, reply_markup=kb)
        return
    if text in ("🤝 Product Partner", "🤝 ដៃគូដាក់លក់ទំនិញ"):
        BOOKING_STATE.pop(chat_id, None)
        t_out, kb = text_partner_menu(lang)
        await send_msg(chat_id, t_out, reply_markup=kb)
        return
    if text in ("📅 Book F2F Meeting", "📅 ណាត់ជួបផ្ទាល់ (F2F)"):
        await send_appointment_form(chat_id, lang, username=username, tg_display_name=tg_display_name)
        return
    if text in ("🎁 Promo 15-20%", "🎁 ប្រូម៉ូសិន 15-20%"):
        BOOKING_STATE.pop(chat_id, None)
        t_out, kb = text_promo_card(lang)
        await send_msg(chat_id, t_out, reply_markup=kb)
        return

    # Handle shared Telegram Location pin while booking (or anytime)
    loc = msg.get("location")
    if loc:
        lat, lon = loc.get("latitude"), loc.get("longitude")
        gmap_url = f"https://maps.google.com/?q={lat},{lon}"
        if chat_id in BOOKING_STATE:
            await complete_appointment_text(
                chat_id,
                username,
                tg_display_name,
                lang,
                f"1. Name: {tg_display_name or 'Prospect'}\n4. Place: {gmap_url}",
            )
            return
        if ADMIN_CHAT_ID:
            u_lbl = f"@{esc(username)}" if username else esc(tg_display_name or str(chat_id))
            await send_msg(ADMIN_CHAT_ID, f"📍 <b>Location Pin from {u_lbl}</b> (<code>{chat_id}</code>):\n{gmap_url}")
        ack = (
            "📍 Location pin received and forwarded to our founder!"
            if lang == "en" else
            "📍 ទទួលបានទីតាំង (Location Pin) របស់បង និងបានផ្ញើជូនស្ថាបនិករួចរាល់ហើយ!"
        )
        await send_msg(chat_id, ack)
        return

    # Simple 1-message text booking fallback (active state OR unsolicited numbered booking text)
    looks_like_form = bool(
        text and (
            "appointment booked form" in text.lower()
            or (re.search(r"(?m)^1\s*[.:៖)]", text) and re.search(r"(?m)^3\s*[.:៖)]", text))
        )
    )
    if (chat_id in BOOKING_STATE and text) or looks_like_form:
        await complete_appointment_text(chat_id, username, tg_display_name, lang, text)
        return

    # Voice note -> Gemini AI (native OGG audio understanding)
    voice = msg.get("voice") or msg.get("audio")
    if voice:
        await send_typing(chat_id)
        audio_bytes, _ = await download_tg_file_bytes(voice["file_id"])
        if not audio_bytes:
            await send_msg(chat_id, "⚠️ Could not read voice note. Please try again or type your question.")
            return
        reply = await ask_gemini(chat_id, audio_bytes=audio_bytes)
        cta = {"inline_keyboard": [[{"text": "📅 Book F2F Meeting / ណាត់ជួបផ្ទាល់", "callback_data": "book_start"}]]}
        await send_msg(chat_id, reply, reply_markup=cta, parse_mode="")
        return

    # Free-text question -> Gemini AI
    if text:
        await send_typing(chat_id)
        reply = await ask_gemini(chat_id, user_text=text)
        cta = {"inline_keyboard": [[{"text": "📅 Book F2F Meeting / ណាត់ជួបផ្ទាល់", "callback_data": "book_start"}]]}
        await send_msg(chat_id, reply, reply_markup=cta, parse_mode="")


# =============================================================================
# FASTAPI APP (WEBHOOK + IN-TELEGRAM FILLABLE FORM + /api/health FOR CRON-JOB)
# =============================================================================
async def register_webhook():
    if BOT_TOKEN and PUBLIC_URL:
        hook_url = f"{PUBLIC_URL}/webhook/{WEBHOOK_SECRET}"
        res = await tg_post("setWebhook", {"url": hook_url, "drop_pending_updates": False})
        log.info("Registered Telegram webhook %s -> %s", hook_url, res)


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    await register_webhook()
    yield


app = FastAPI(title="Apsara B2B Sales & Partner Telegram Bot", lifespan=lifespan)


@app.get("/")
@app.get("/api/health")
async def health():
    return {
        "status": "ok",
        "bot_configured": bool(BOT_TOKEN),
        "gemini_configured": bool(GEMINI_API_KEY),
        "admin_configured": bool(ADMIN_CHAT_ID),
        "webhook_mode": bool(PUBLIC_URL),
        "booking_form_enabled": PUBLIC_URL.startswith("https://"),
        "pos_demo_url": DEMO_URL,
        "four_in_one_demo_url": FOUR_IN_ONE_DEMO_URL,
    }


@app.get("/booking-form", response_class=HTMLResponse)
async def booking_form_page(t: str = ""):
    info = verify_booking_token(t)
    if not info:
        return HTMLResponse(
            "<html><body style='font-family:sans-serif;padding:28px;text-align:center;'>"
            "<h3>⚠️ Form link expired</h3>"
            "<p>Please return to Telegram and tap <b>📅 Book F2F Meeting</b> to open a fresh form.</p>"
            "</body></html>",
            status_code=400,
        )
    return HTMLResponse(render_booking_form_html(t, info))


@app.post("/api/booking-submit")
async def booking_form_submit(request: Request):
    body = await request.json()
    info = verify_booking_token(str(body.get("token") or ""))
    if not info:
        return JSONResponse({"ok": False, "detail": "Form session expired. Please reopen from Telegram."}, status_code=400)

    name = str(body.get("name") or "").strip()
    title = str(body.get("title") or "").strip()
    biz_type = str(body.get("biz_type") or "").strip()
    date_time = str(body.get("date_time") or "").strip()
    place = str(body.get("place") or "").strip()

    if not name or not biz_type or not date_time or not place:
        return JSONResponse({"ok": False, "detail": "Please fill in Name, Biz Type, Date & Time, and Place."}, status_code=400)

    chat_id = int(info["cid"])
    username = info.get("u", "")
    tg_display_name = info.get("dn", "")
    tg_user = body.get("tg_user") or {}
    if isinstance(tg_user, dict):
        if tg_user.get("username"):
            username = str(tg_user["username"]).strip()
        dn_parts = [str(tg_user.get("first_name") or "").strip(), str(tg_user.get("last_name") or "").strip()]
        dn_live = " ".join(p for p in dn_parts if p)
        if dn_live:
            tg_display_name = dn_live

    parsed = {
        "full_name": name,
        "title": title,
        "topic": info.get("t", "Face-to-Face Meeting"),
        "business_type": biz_type,
        "preferred_time": date_time,
        "location": place,
        "phone": "",
        "notes": f"Name: {name}, Title: {title} | Biz: {biz_type} | Time: {date_time} | Place: {place}",
    }
    lead_id = await finalize_appointment(
        chat_id=chat_id,
        username=username,
        tg_display_name=tg_display_name,
        lang=info.get("l", "km"),
        parsed=parsed,
        source_label="Fillable Form",
    )
    return {"ok": True, "lead_id": lead_id}


@app.post("/webhook/{secret}")
async def telegram_webhook(secret: str, request: Request):
    if secret != WEBHOOK_SECRET:
        return JSONResponse({"ok": False}, status_code=403)
    update = await request.json()
    try:
        await handle_update(update)
    except Exception as exc:
        log.exception("Error handling Telegram update: %s", exc)
    return {"ok": True}


# =============================================================================
# LOCAL WINDOWS TEST MODE (AUTOMATIC LONG-POLLING WHEN RUN DIRECTLY)
# =============================================================================
async def run_local_polling():
    init_db()
    if not BOT_TOKEN:
        print("❌ Set TELEGRAM_BOT_TOKEN before running locally.")
        return
    await tg_post("deleteWebhook", {"drop_pending_updates": False})
    print("=" * 56)
    print("  APSARA B2B SALES BOT — LOCAL POLLING MODE READY!")
    print("  Open Telegram and send /start or a voice note to test.")
    print("=" * 56)
    offset = 0
    async with httpx.AsyncClient(timeout=35) as client:
        while True:
            try:
                r = await client.get(
                    f"{TG_API}/getUpdates",
                    params={"timeout": 25, "offset": offset},
                )
                data = r.json()
                for upd in data.get("result", []):
                    offset = upd["update_id"] + 1
                    try:
                        await handle_update(upd)
                    except Exception as exc:
                        log.exception("Polling update error: %s", exc)
            except Exception as exc:
                log.warning("Polling network error: %s", exc)
                await asyncio.sleep(3)


if __name__ == "__main__":
    asyncio.run(run_local_polling())
