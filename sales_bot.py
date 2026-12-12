import os
import re
import json
import time
import base64
import asyncio
import sqlite3
import logging
from datetime import datetime, timezone, timedelta
from typing import Optional
from contextlib import asynccontextmanager

import httpx
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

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
FOUR_IN_ONE_POS_PIN = os.getenv("FOUR_IN_ONE_POS_PIN", "8888").strip()
FOUR_IN_ONE_ACCT_PIN = os.getenv("FOUR_IN_ONE_ACCT_PIN", "5678").strip()

PUBLIC_URL = (os.getenv("PUBLIC_URL") or os.getenv("RENDER_EXTERNAL_URL") or "").strip().rstrip("/")
WEBHOOK_SECRET = os.getenv("WEBHOOK_SECRET", "apsara_sales_hook_2026").strip()
DB_PATH = os.getenv("SALES_BOT_DB", "sales_bot_leads.db").strip()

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
- If the user wants to book a meeting or talk to the founder, tell them they can tap the "📅 Book Meeting" button or simply share their name, topic, preferred time, Phnom Penh location, and phone number.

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
     * Multi-Branch Mart POS (Manager PIN: {FOUR_IN_ONE_POS_PIN}): {FOUR_IN_ONE_POS_URL}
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
            full_name TEXT,
            topic TEXT,
            business_type TEXT,
            preferred_time TEXT,
            location TEXT,
            phone TEXT,
            notes TEXT
        )
    """)
    conn.commit()
    conn.close()


def save_lead(chat_id: int, username: str, data: dict) -> int:
    now_kh = datetime.now(KH_TZ).strftime("%d/%m/%Y %I:%M %p")
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    cur.execute("""
        INSERT INTO leads (created_kh, chat_id, tg_username, full_name, topic, business_type, preferred_time, location, phone, notes)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (
        now_kh,
        str(chat_id),
        username or "",
        data.get("full_name", ""),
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
USER_LANG: dict[int, str] = {}     # 'km' or 'en'
USER_HISTORY: dict[int, list] = {} # rolling last 10 turns for Gemini
BOOKING_STATE: dict[int, dict] = {} # active multi-step meeting booking


def detect_lang(chat_id: int, text: str = "") -> str:
    if text and re.search(r"[\u1780-\u17FF]", text):
        USER_LANG[chat_id] = "km"
        return "km"
    if chat_id in USER_LANG:
        return USER_LANG[chat_id]
    USER_LANG[chat_id] = "km"  # Default Khmer+English friendly in Cambodia
    return "km"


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
            f"• <b>2. Multi-Branch Mart POS:</b> Manager PIN <code>{FOUR_IN_ONE_POS_PIN}</code>\n"
            f"• <b>3. HQ Accounting, Reports &amp; A4 Forms:</b> Accountant PIN <code>{FOUR_IN_ONE_ACCT_PIN}</code>\n\n"
            "👉 Prefer zero links? Tap below and I will demonstrate live on my laptop anywhere in Phnom Penh."
        )
        kb = {"inline_keyboard": [
            [{"text": "🛍️ 1. Open E-Shop Demo (No PIN)", "url": FOUR_IN_ONE_ESHOP_URL}],
            [{"text": f"🛒 2. Open Multi-Branch POS (PIN: {FOUR_IN_ONE_POS_PIN})", "url": FOUR_IN_ONE_POS_URL}],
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
        f"• <b>២. POS សាខាម៉ាត (Multi-Branch)៖</b> លេខកូដ Manager PIN <code>{FOUR_IN_ONE_POS_PIN}</code>\n"
        f"• <b>៣. គណនេយ្យ HQ, របាយការណ៍ &amp; ទម្រង់ A4៖</b> លេខកូដ Accountant PIN <code>{FOUR_IN_ONE_ACCT_PIN}</code>\n\n"
        "👉 ប្រសិនបើបងមិនចង់ចុចលីង បងអាចណាត់ជួបដើម្បីមើលផ្ទាល់លើ Laptop នៅភ្នំពេញបានភ្លាមៗ!"
    )
    kb = {"inline_keyboard": [
        [{"text": "🛍️ ១. បើកមើល E-Shop (មិនបាច់វាយកូដ)", "url": FOUR_IN_ONE_ESHOP_URL}],
        [{"text": f"🛒 ២. បើកមើល POS សាខាម៉ាត (PIN: {FOUR_IN_ONE_POS_PIN})", "url": FOUR_IN_ONE_POS_URL}],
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
# STEP-BY-STEP FACE-TO-FACE MEETING BOOKING FLOW
# =============================================================================
TOPIC_MAP = {
    "book_topic_pos": "POS Offline & Mini Accounting",
    "book_topic_trial": "POS Offline — Free 30-Day Trial",
    "book_topic_4in1": "4-in-1 AI Business System",
    "book_topic_ai": "Standalone 24/7 AI Chat Assistant",
    "book_topic_partner": "Product Partner (Retail & Wholesale)",
}


async def start_booking(chat_id: int, lang: str, preset_topic: str = ""):
    BOOKING_STATE[chat_id] = {"step": "name" if preset_topic else "topic", "topic": preset_topic}
    if not preset_topic:
        kb = {"inline_keyboard": [
            [{"text": "💻 POS Offline (Full / POS+Inv)", "callback_data": "bk_t_pos"}],
            [{"text": "🎁 POS Offline — Free 30-Day Trial", "callback_data": "bk_t_trial"}],
            [{"text": "🚀 Complete 4-in-1 System", "callback_data": "bk_t_4in1"}],
            [{"text": "🤖 Standalone 24/7 AI Chat Assistant", "callback_data": "bk_t_ai"}],
            [{"text": "🤝 Product Partner (Retail / Wholesale)", "callback_data": "bk_t_partner"}],
            [{"text": "❌ Cancel / បោះបង់", "callback_data": "bk_cancel"}],
        ]}
        msg = (
            "📅 <b>Book a Face-to-Face Meeting (Phnom Penh)</b>\n"
            "Our founder is based in <b>Toul Kork</b> and flexible anywhere in Phnom Penh.\n\n"
            "<b>Step 1/6:</b> Which topic would you like to discuss?"
            if lang == "en" else
            "📅 <b>ណាត់ជួបពិភាក្សាផ្ទាល់នៅភ្នំពេញ</b>\n"
            "ស្ថាបនិកយើងនៅតំបន់ <b>ទួលគោក</b> និងអាចជួបបានគ្រប់ទីតាំងក្នុងភ្នំពេញ។\n\n"
            "<b>ជំហាន ១/៦៖</b> តើបងចាប់អារម្មណ៍ប្រធានបទណាមួយ?"
        )
        await send_msg(chat_id, msg, reply_markup=kb)
    else:
        await prompt_booking_step(chat_id, lang)


async def prompt_booking_step(chat_id: int, lang: str):
    st = BOOKING_STATE.get(chat_id)
    if not st:
        return
    step = st["step"]
    cancel_kb = {"inline_keyboard": [[{"text": "❌ Cancel / បោះបង់", "callback_data": "bk_cancel"}]]}

    if step == "name":
        msg = (
            f"✅ Topic: <b>{st['topic']}</b>\n\n"
            "<b>Step 2/6:</b> Please type your <b>Full Name &amp; Shop/Brand Name</b> (e.g., Sokha — Sokha Mini Mart):"
            if lang == "en" else
            f"✅ ប្រធានបទ៖ <b>{st['topic']}</b>\n\n"
            "<b>ជំហាន ២/៦៖</b> សូមវាយ <b>ឈ្មោះរបស់បង និងឈ្មោះហាង/ក្រុមហ៊ុន</b> (ឧ. សុខា — ម៉ាតសុខា)៖"
        )
        await send_msg(chat_id, msg, reply_markup=cancel_kb)
    elif step == "business_type":
        msg = (
            "<b>Step 3/6:</b> What <b>type of business or products</b> do you sell? (e.g., Minimart, Supplements, Cosmetics, Wholesale Food):"
            if lang == "en" else
            "<b>ជំហាន ៣/៦៖</b> តើបងលក់ <b>ផលិតផល ឬប្រភេទអាជីវកម្ម</b> អ្វីដែរ? (ឧ. ម៉ាត, អាហារបំប៉ន, គ្រឿងសម្អាង, លក់ដុំ)៖"
        )
        await send_msg(chat_id, msg, reply_markup=cancel_kb)
    elif step == "preferred_time":
        msg = (
            "<b>Step 4/6:</b> What <b>Date &amp; Time</b> works best for you? (e.g., Tomorrow 2:00 PM or Saturday morning):"
            if lang == "en" else
            "<b>ជំហាន ៤/៦៖</b> តើបងងាយស្រួលជួប <b>ថ្ងៃ និងម៉ោងណា</b>? (ឧ. ស្អែកម៉ោង ២ រសៀល ឬថ្ងៃសៅរ៍ពេលព្រឹក)៖"
        )
        await send_msg(chat_id, msg, reply_markup=cancel_kb)
    elif step == "location":
        kb = {"inline_keyboard": [
            [{"text": "📍 Toul Kork / TK Avenue Café", "callback_data": "bk_loc_tk"}],
            [{"text": "🏪 At My Shop / Office (Type Address)", "callback_data": "bk_loc_shop"}],
            [{"text": "❌ Cancel / បោះបង់", "callback_data": "bk_cancel"}],
        ]}
        msg = (
            "<b>Step 5/6:</b> Where in <b>Phnom Penh</b> would you like to meet? Tap a quick choice or type your shop/café location:"
            if lang == "en" else
            "<b>ជំហាន ៥/៦៖</b> តើបងចង់ជួបនៅ <b>ទីតាំងណា</b> ក្នុងភ្នំពេញ? (ជ្រើសខាងក្រោម ឬវាយអាសយដ្ឋានហាង/ហាងកាហ្វេ)៖"
        )
        await send_msg(chat_id, msg, reply_markup=kb)
    elif step == "phone":
        msg = (
            "<b>Step 6/6:</b> Finally, please share your <b>Phone Number / Telegram</b> so our founder can confirm:"
            if lang == "en" else
            "<b>ជំហាន ៦/៦៖</b> ចុងក្រោយ សូមផ្តល់ <b>លេខទូរស័ព្ទ ឬ Telegram</b> ដើម្បីឱ្យខាងយើងទាក់ទងបញ្ជាក់ជូនបង៖"
        )
        await send_msg(chat_id, msg, reply_markup=cancel_kb)


async def finish_booking(chat_id: int, username: str, lang: str):
    st = BOOKING_STATE.pop(chat_id, None)
    if not st:
        return
    lead_id = save_lead(chat_id, username, st)

    if lang == "en":
        confirm_txt = (
            f"🎉 <b>Meeting Request Confirmed (#{lead_id})!</b>\n\n"
            f"• <b>Name / Shop:</b> {st.get('full_name')}\n"
            f"• <b>Topic:</b> {st.get('topic')}\n"
            f"• <b>Business / Products:</b> {st.get('business_type')}\n"
            f"• <b>Date &amp; Time:</b> {st.get('preferred_time')}\n"
            f"• <b>Location:</b> {st.get('location')}\n"
            f"• <b>Phone:</b> {st.get('phone')}\n\n"
            "🙏 Thank you! Our founder will message or call you shortly to confirm our meeting."
        )
    else:
        confirm_txt = (
            f"🎉 <b>ទទួលបានការណាត់ជួបរបស់បងហើយ (#{lead_id})!</b>\n\n"
            f"• <b>ឈ្មោះ / ហាង៖</b> {st.get('full_name')}\n"
            f"• <b>ប្រធានបទ៖</b> {st.get('topic')}\n"
            f"• <b>ប្រភេទទំនិញ/អាជីវកម្ម៖</b> {st.get('business_type')}\n"
            f"• <b>ថ្ងៃ និងម៉ោង៖</b> {st.get('preferred_time')}\n"
            f"• <b>ទីតាំង៖</b> {st.get('location')}\n"
            f"• <b>លេខទូរស័ព្ទ៖</b> {st.get('phone')}\n\n"
            "🙏 សូមអរគុណបង! ស្ថាបនិករបស់យើងនឹងទាក់ទងបញ្ជាក់ជូនបងឆាប់ៗនេះ។"
        )
    await send_msg(chat_id, confirm_txt, reply_markup=main_reply_keyboard(lang))

    # Instant Alert to Founder's Personal Telegram
    if ADMIN_CHAT_ID:
        u_tag = f"@{username}" if username else f"Chat ID: {chat_id}"
        alert_txt = (
            f"🔔 <b>NEW F2F MEETING / LEAD (#{lead_id})</b>\n"
            f"━━━━━━━━━━━━━━━━━━\n"
            f"👤 <b>Name/Shop:</b> {st.get('full_name')}\n"
            f"📌 <b>Topic:</b> {st.get('topic')}\n"
            f"🏪 <b>Business:</b> {st.get('business_type')}\n"
            f"🕒 <b>Time:</b> {st.get('preferred_time')}\n"
            f"📍 <b>Location:</b> {st.get('location')}\n"
            f"📞 <b>Phone:</b> {st.get('phone')}\n"
            f"💬 <b>Telegram:</b> {u_tag}"
        )
        await send_msg(ADMIN_CHAT_ID, alert_txt)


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
# UPDATE ROUTER (HANDLES MESSAGES, VOICE NOTES, AND BUTTON CALLBACKS)
# =============================================================================
async def handle_update(update: dict):
    # 1. Inline button callbacks
    if "callback_query" in update:
        cb = update["callback_query"]
        cb_id = cb["id"]
        chat_id = cb["message"]["chat"]["id"]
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
            await start_booking(chat_id, lang)
        elif data in TOPIC_MAP:
            await start_booking(chat_id, lang, preset_topic=TOPIC_MAP[data])
        elif data.startswith("bk_t_"):
            t_key = "book_topic_" + data.replace("bk_t_", "")
            if chat_id in BOOKING_STATE:
                BOOKING_STATE[chat_id]["topic"] = TOPIC_MAP.get(t_key, data)
                BOOKING_STATE[chat_id]["step"] = "name"
                await prompt_booking_step(chat_id, lang)
        elif data == "bk_loc_tk":
            if chat_id in BOOKING_STATE:
                BOOKING_STATE[chat_id]["location"] = "Toul Kork / TK Avenue Café"
                BOOKING_STATE[chat_id]["step"] = "phone"
                await prompt_booking_step(chat_id, lang)
        elif data == "bk_loc_shop":
            msg = (
                "📍 Please type your shop/office name & area in Phnom Penh:"
                if lang == "en" else
                "📍 សូមវាយអាសយដ្ឋាន ឬឈ្មោះហាង/ការិយាល័យរបស់បងនៅភ្នំពេញ៖"
            )
            await send_msg(chat_id, msg)
        elif data == "bk_cancel":
            BOOKING_STATE.pop(chat_id, None)
            msg = "Booking cancelled. Tap any button below anytime!" if lang == "en" else "បានបោះបង់ការណាត់ជួប។ បងអាចចុចប៊ូតុងខាងក្រោមបានគ្រប់ពេល!"
            await send_msg(chat_id, msg, reply_markup=main_reply_keyboard(lang))
        return

    # 2. Normal messages & voice notes
    msg = update.get("message")
    if not msg:
        return
    chat_id = msg["chat"]["id"]
    username = msg.get("from", {}).get("username", "")
    text = (msg.get("text") or "").strip()
    lang = detect_lang(chat_id, text)

    # Admin helper commands
    if text == "/myid":
        await send_msg(
            chat_id,
            f"🆔 Your Telegram Chat ID is: <code>{chat_id}</code>\nCopy this number into Render's <code>ADMIN_CHAT_ID</code> variable to receive instant meeting alerts.",
        )
        return

    if text == "/leads":
        if ADMIN_CHAT_ID and str(chat_id) != str(ADMIN_CHAT_ID):
            await send_msg(chat_id, "🔒 Admin only command.")
            return
        rows = get_recent_leads(12)
        if not rows:
            await send_msg(chat_id, "📭 No booked meetings yet.")
            return
        lines = ["📋 <b>Recent Booked Meetings &amp; Leads:</b>\n"]
        for r in rows:
            lines.append(
                f"<b>#{r['id']}</b> ({r['created_kh']})\n"
                f"• {r['full_name']} — <i>{r['topic']}</i>\n"
                f"• {r['business_type']} | {r['preferred_time']} | {r['location']}\n"
                f"• 📞 {r['phone']} {('@' + r['tg_username']) if r['tg_username'] else ''}\n"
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
        await start_booking(chat_id, lang)
        return
    if text in ("🎁 Promo 15-20%", "🎁 ប្រូម៉ូសិន 15-20%"):
        t_out, kb = text_promo_card(lang)
        await send_msg(chat_id, t_out, reply_markup=kb)
        return

    # Active multi-step meeting booking handler
    if chat_id in BOOKING_STATE and text:
        st = BOOKING_STATE[chat_id]
        step = st["step"]
        if step == "name":
            st["full_name"] = text
            st["step"] = "business_type"
            await prompt_booking_step(chat_id, lang)
        elif step == "business_type":
            st["business_type"] = text
            st["step"] = "preferred_time"
            await prompt_booking_step(chat_id, lang)
        elif step == "preferred_time":
            st["preferred_time"] = text
            st["step"] = "location"
            await prompt_booking_step(chat_id, lang)
        elif step == "location":
            st["location"] = text
            st["step"] = "phone"
            await prompt_booking_step(chat_id, lang)
        elif step == "phone":
            st["phone"] = text
            await finish_booking(chat_id, username, lang)
        else:
            await prompt_booking_step(chat_id, lang)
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
# FASTAPI APP (WEBHOOK ON RENDER + /api/health FOR CRON-JOB.ORG)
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
        "pos_demo_url": DEMO_URL,
        "four_in_one_demo_url": FOUR_IN_ONE_DEMO_URL,
    }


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
