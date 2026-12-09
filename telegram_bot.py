# -*- coding: utf-8 -*-
"""
Telegram Bot for XNetflix NFToken Generator:
- 🎁 Free 3-Day Trial Key (strictly 1 claim per Telegram User ID)
- 🛒 Buy Access Keys via Binance Pay with instant automated delivery
- 💳 Local Payment Options (BaridiMob & Flexy via @mixdz)
- 💬 Direct Support Contact (@mixdz)
- 🌐 Bilingual Support (العربية & English) with seamless instant switching
- 🔍 Check & Monitor Key Status (expiration, remaining time, devices)
- 🌐 Direct links to web platform
"""

import os
import sys
import time
import json
import logging
import threading
import traceback
from datetime import datetime, timedelta
from concurrent.futures import ThreadPoolExecutor
import socket
import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry
import urllib3.util.connection as urllib3_cn

# Force IPv4 resolution to eliminate IPv6 routing unreachable delays on Linux
try:
    urllib3_cn.allowed_gai_family = lambda: socket.AF_INET
except Exception:
    pass

# Base directory & data files
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
TELEGRAM_CONFIG_FILE = os.path.join(BASE_DIR, "telegram_config.json")
TRIAL_CLAIMS_FILE = os.path.join(BASE_DIR, "trial_claims.json")
ACCESS_KEYS_FILE = os.path.join(BASE_DIR, "access_keys.json")
BINANCE_CONFIG_FILE = os.path.join(BASE_DIR, "binance_config.json")
ORDERS_FILE = os.path.join(BASE_DIR, "orders.json")
USER_LANGS_FILE = os.path.join(BASE_DIR, "user_languages.json")

# Logger setup
logger = logging.getLogger("telegram_bot")
if not logger.handlers:
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(logging.Formatter("[%(asctime)s] [TelegramBot] %(levelname)s: %(message)s"))
    logger.addHandler(handler)
    logger.setLevel(logging.INFO)

# User session / conversation state storage in memory (Thread-safe)
USER_STATES = {}
USER_STATES_LOCK = threading.Lock()
STATE_TIMEOUT = 1800  # 30 minutes

# Fast In-Memory File Cache (TTL 3 seconds)
_FILE_CACHE = {}
_CACHE_LOCK = threading.Lock()

# User language cache
_USER_LANGS_CACHE = {}
_USER_LANGS_LOCK = threading.Lock()


# -------------------------------------------------------------
# File Loaders & Helpers with In-Memory Caching
# -------------------------------------------------------------
def load_json(filepath, default_val=None, use_cache=False, cache_ttl=3):
    if default_val is None:
        default_val = {}
    if use_cache:
        now = time.time()
        with _CACHE_LOCK:
            if filepath in _FILE_CACHE:
                cached_time, cached_val = _FILE_CACHE[filepath]
                if now - cached_time < cache_ttl:
                    return cached_val

    val = default_val
    try:
        if os.path.exists(filepath):
            with open(filepath, "r", encoding="utf-8") as f:
                val = json.load(f)
    except Exception as e:
        logger.error(f"Error loading {filepath}: {e}")

    if use_cache:
        with _CACHE_LOCK:
            _FILE_CACHE[filepath] = (time.time(), val)

    return val


def save_json(filepath, data):
    tmp_path = filepath + ".tmp"
    try:
        with open(tmp_path, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2, ensure_ascii=False)
        os.replace(tmp_path, filepath)
        with _CACHE_LOCK:
            _FILE_CACHE[filepath] = (time.time(), data)
        return True
    except Exception as e:
        logger.error(f"Error saving {filepath}: {e}")
        return False


def get_telegram_config():
    return load_json(TELEGRAM_CONFIG_FILE, {
        "bot_token": "",
        "bot_enabled": True,
        "trial_days": 3,
        "trial_enabled": True,
        "admin_telegram_ids": [],
        "bot_username": "",
        "support_username": "mixdz"
    }, use_cache=True, cache_ttl=5)


def save_telegram_config(cfg):
    return save_json(TELEGRAM_CONFIG_FILE, cfg)


def get_support_username():
    cfg = get_telegram_config()
    uname = str(cfg.get("support_username", "mixdz")).strip().lstrip("@")
    return uname if uname else "mixdz"


def get_trial_claims():
    return load_json(TRIAL_CLAIMS_FILE, {"claims": {}}, use_cache=False)


def save_trial_claims(claims_data):
    return save_json(TRIAL_CLAIMS_FILE, claims_data)


# -------------------------------------------------------------
# User Language Management (Persistent & Cached)
# -------------------------------------------------------------
def get_user_lang(user_id):
    uid_str = str(user_id)
    with _USER_LANGS_LOCK:
        if uid_str in _USER_LANGS_CACHE:
            return _USER_LANGS_CACHE[uid_str]

    langs_data = load_json(USER_LANGS_FILE, {}, use_cache=True, cache_ttl=10)
    lang = langs_data.get(uid_str, "ar")
    if lang not in ("ar", "en"):
        lang = "ar"

    with _USER_LANGS_LOCK:
        _USER_LANGS_CACHE[uid_str] = lang
    return lang


def set_user_lang(user_id, lang):
    uid_str = str(user_id)
    lang = "en" if lang == "en" else "ar"
    with _USER_LANGS_LOCK:
        _USER_LANGS_CACHE[uid_str] = lang

    langs_data = load_json(USER_LANGS_FILE, {})
    langs_data[uid_str] = lang
    save_json(USER_LANGS_FILE, langs_data)
    return lang


# -------------------------------------------------------------
# High-Performance Telegram API Wrapper with Connection Pooling
# -------------------------------------------------------------
class TelegramBotClient:
    def __init__(self, token):
        self.token = token.strip() if token else ""
        self.base_url = f"https://api.telegram.org/bot{self.token}"
        self.session = requests.Session()
        # High-concurrency connection pool
        adapter = HTTPAdapter(
            pool_connections=50,
            pool_maxsize=100,
            max_retries=Retry(total=2, backoff_factor=0.2, status_forcelist=[500, 502, 503, 504])
        )
        self.session.mount("https://", adapter)
        self.session.mount("http://", adapter)

    def get_me(self):
        try:
            r = self.session.get(f"{self.base_url}/getMe", timeout=8)
            data = r.json()
            if data.get("ok"):
                return True, data.get("result")
            return False, data.get("description", "Failed to connect to Telegram")
        except Exception as e:
            return False, str(e)

    def get_updates(self, offset=None, timeout=20):
        try:
            params = {"timeout": timeout}
            if offset is not None:
                params["offset"] = offset
            r = self.session.get(f"{self.base_url}/getUpdates", params=params, timeout=timeout + 6)
            return r.json()
        except Exception as e:
            return {"ok": False, "error": str(e)}

    def send_chat_action(self, chat_id, action="typing"):
        try:
            self.session.post(f"{self.base_url}/sendChatAction", json={"chat_id": chat_id, "action": action}, timeout=3)
        except Exception:
            pass

    def send_message(self, chat_id, text, reply_markup=None, parse_mode="HTML", disable_web_page_preview=True):
        try:
            payload = {
                "chat_id": chat_id,
                "text": text,
                "parse_mode": parse_mode,
                "disable_web_page_preview": disable_web_page_preview
            }
            if reply_markup:
                payload["reply_markup"] = json.dumps(reply_markup)
            r = self.session.post(f"{self.base_url}/sendMessage", json=payload, timeout=8)
            return r.json()
        except Exception as e:
            logger.error(f"Error in send_message: {e}")
            return {"ok": False, "error": str(e)}

    def edit_message_text(self, chat_id, message_id, text, reply_markup=None, parse_mode="HTML"):
        try:
            payload = {
                "chat_id": chat_id,
                "message_id": message_id,
                "text": text,
                "parse_mode": parse_mode,
                "disable_web_page_preview": True
            }
            if reply_markup:
                payload["reply_markup"] = json.dumps(reply_markup)
            r = self.session.post(f"{self.base_url}/editMessageText", json=payload, timeout=8)
            return r.json()
        except Exception as e:
            logger.error(f"Error in edit_message_text: {e}")
            return {"ok": False, "error": str(e)}

    def answer_callback_query(self, callback_query_id, text=None, show_alert=False):
        try:
            payload = {"callback_query_id": callback_query_id}
            if text:
                payload["text"] = text
                payload["show_alert"] = show_alert
            r = self.session.post(f"{self.base_url}/answerCallbackQuery", json=payload, timeout=5)
            return r.json()
        except Exception as e:
            return {"ok": False, "error": str(e)}


# -------------------------------------------------------------
# Bilingual Keyboards & Text Formatters
# -------------------------------------------------------------
def get_main_keyboard(lang="ar"):
    if lang == "en":
        return {
            "keyboard": [
                [{"text": "🎁 Free 3-Day Trial"}],
                [{"text": "🛒 Subscription Passes"}, {"text": "💳 BaridiMob / Flexy"}],
                [{"text": "🔍 Check Key"}, {"text": "💬 Support"}],
                [{"text": "🌐 Platform Link"}, {"text": "ℹ️ Help & Guide"}, {"text": "🌐 العربية"}]
            ],
            "resize_keyboard": True,
            "is_persistent": True
        }
    # Arabic default
    return {
        "keyboard": [
            [{"text": "🎁 تجربة مجانية (3 أيام)"}],
            [{"text": "🛒 باقات الاشتراك"}, {"text": "💳 بريدي موب / فليكسي"}],
            [{"text": "🔍 فحص مفتاح"}, {"text": "💬 الدعم الفني"}],
            [{"text": "🌐 رابط الموقع"}, {"text": "ℹ️ شرح الاستخدام"}, {"text": "🌐 English"}]
        ],
        "resize_keyboard": True,
        "is_persistent": True
    }


def format_remaining(expires_at_str, lang="ar"):
    is_ar = (lang != "en")
    if not expires_at_str or str(expires_at_str).lower() in ("never", "none", ""):
        return "صلاحية دائمة" if is_ar else "Lifetime / Never expires"
    try:
        expires_dt = datetime.strptime(expires_at_str, "%Y-%m-%d %H:%M:%S")
        now = datetime.now()
        diff = int((expires_dt - now).total_seconds())
        if diff <= 0:
            return "منتهي الصلاحية ❌" if is_ar else "Expired ❌"

        days = diff // 86400
        rem_sec = diff % 86400
        hours = rem_sec // 3600
        mins = (rem_sec % 3600) // 60

        if is_ar:
            parts = []
            if days > 0:
                parts.append(f"{days} يوم")
            if hours > 0:
                parts.append(f"{hours} ساعة")
            if days == 0 and mins > 0:
                parts.append(f"{mins} دقيقة")
            return "متبقي " + " و ".join(parts)
        else:
            parts = []
            if days > 0:
                parts.append(f"{days}d")
            if hours > 0:
                parts.append(f"{hours}h")
            if days == 0 and mins > 0:
                parts.append(f"{mins}m")
            return "Remaining: " + " ".join(parts)
    except Exception:
        return expires_at_str


def format_package_button(p, currency="USDT", lang="ar"):
    name = (p.get("name_ar") if lang == "ar" else p.get("name_en")) or p.get("name_en") or p.get("name_ar") or "Pass"
    price = p.get("price", 0)
    days = p.get("duration_days", 1)
    badge = p.get("badge")

    if days >= 365:
        icon = "👑"
    elif days >= 90:
        icon = "💎"
    elif days >= 30:
        icon = "🔥"
    elif days >= 7:
        icon = "⭐"
    else:
        icon = "⚡"

    price_str = f"{price:.2f}".rstrip("0").rstrip(".") if isinstance(price, (int, float)) else str(price)
    badge_str = f" • {badge}" if badge else ""
    day_unit = "يوم" if lang == "ar" else "d"
    return f"{icon} {name} ({days}{day_unit}) — {price_str} {currency}{badge_str}"


# -------------------------------------------------------------
# Handlers (Fully Localized for Arabic & English)
# -------------------------------------------------------------
def handle_start(bot, chat_id, from_user, message_id=None, is_edit=False, lang=None):
    user_id = str(from_user.get("id"))
    if not lang:
        lang = get_user_lang(user_id)

    first_name = from_user.get("first_name", "Friend" if lang == "en" else "صديقي")
    support_user = get_support_username()

    if lang == "en":
        text = (
            f"✨ <b>Welcome, {first_name}, to the Neflix Platform Bot</b>\n"
            "━━━━━━━━━━━━━━━━━━━━\n"
            "⚡ <b>The fastest service to activate Netflix accounts and launch TVs without passwords.</b>\n\n"
            "🎁 <b>Free Trial:</b> Get a free 3-day access key instantly.\n"
            "🛒 <b>Passes Store:</b> Instant key delivery via Binance Pay (USDT).\n"
            "💳 <b>Local Payment:</b> BaridiMob & Flexy supported (Algerian DZD).\n"
            "🔍 <b>Key Lookup:</b> Check remaining time, validity, and active devices.\n"
            f"💬 <b>Support:</b> Direct help via @{support_user}.\n"
            "━━━━━━━━━━━━━━━━━━━━\n"
            "👇 <b>Select an option below to begin:</b>"
        )
        inline_kb = {
            "inline_keyboard": [
                [{"text": "🎁 Claim Free 3-Day Trial", "callback_data": "claim_trial"}],
                [{"text": "🛒 Subscription Passes", "callback_data": "browse_packages"}, {"text": "💳 BaridiMob / Flexy", "callback_data": "local_payment"}],
                [{"text": "🔍 Check Key", "callback_data": "check_key_prompt"}, {"text": "💬 Support", "callback_data": "support_contact"}],
                [{"text": "🌐 Platform Link", "callback_data": "open_site"}, {"text": "ℹ️ Help & Guide", "callback_data": "show_help"}],
                [{"text": "🌐 Switch to العربية", "callback_data": "set_lang_ar"}]
            ]
        }
    else:
        text = (
            f"✨ <b>مرحباً بك يا {first_name} في بوت منصة Neflix</b>\n"
            "━━━━━━━━━━━━━━━━━━━━\n"
            "⚡ <b>المنصة الأسرع لتفعيل حسابات نتفلكس وتشغيل الشاشات بدون كلمات سر.</b>\n\n"
            "🎁 <b>تجربة مجانية:</b> احصل على 3 أيام تجربة مجاناً.\n"
            "🛒 <b>متجر المفاتيح:</b> باقات اشتراك مع تسليم فوري عبر Binance Pay.\n"
            "💳 <b>الدفع بالدينار:</b> متوفر عبر بريدي موب وفليكسي (BaridiMob / Flexy).\n"
            "🔍 <b>فحص المفاتيح:</b> راقب مدة اشتراكك والأجهزة النشطة.\n"
            f"💬 <b>الدعم الفني:</b> تواصل مباشر عبر @{support_user}.\n"
            "━━━━━━━━━━━━━━━━━━━━\n"
            "👇 <b>اختر ما يناسبك للبدء:</b>"
        )
        inline_kb = {
            "inline_keyboard": [
                [{"text": "🎁 احصل على تجربة مجانية (3 أيام)", "callback_data": "claim_trial"}],
                [{"text": "🛒 باقات الاشتراك", "callback_data": "browse_packages"}, {"text": "💳 بريدي موب / فليكسي", "callback_data": "local_payment"}],
                [{"text": "🔍 فحص مفتاح", "callback_data": "check_key_prompt"}, {"text": "💬 الدعم الفني", "callback_data": "support_contact"}],
                [{"text": "🌐 رابط الموقع", "callback_data": "open_site"}, {"text": "ℹ️ شرح الاستخدام", "callback_data": "show_help"}],
                [{"text": "🌐 English Language", "callback_data": "set_lang_en"}]
            ]
        }

    reply_kb = get_main_keyboard(lang)
    if is_edit and message_id:
        bot.edit_message_text(chat_id, message_id, text, reply_markup=inline_kb)
    else:
        bot.send_message(chat_id, text, reply_markup=reply_kb)
        # Also provide inline quick actions for high interactivity
        bot.send_message(chat_id, "👇 " + ("Quick Navigation Menu:" if lang == "en" else "قائمة الوصول السريع:"), reply_markup=inline_kb)


def handle_support(bot, chat_id, message_id=None, is_edit=False, lang=None):
    if not lang:
        lang = get_user_lang(chat_id)
    support_user = get_support_username()
    support_url = f"https://t.me/{support_user}"

    if lang == "en":
        text = (
            "💬 <b>Customer Support & Technical Assistance</b>\n"
            "━━━━━━━━━━━━━━━━━━━━\n"
            "Need help with key activation, TV setup, or experiencing any issue? Our support is at your service.\n\n"
            f"👤 <b>Official Support:</b> @{support_user}\n"
            "⏰ <b>Availability:</b> Active throughout the day for fast replies.\n"
            "━━━━━━━━━━━━━━━━━━━━\n"
            "👇 <b>Tap the button below to message support directly on Telegram:</b>"
        )
        inline_kb = {
            "inline_keyboard": [
                [{"text": f"💬 Contact Support (@{support_user})", "url": support_url}],
                [{"text": "💳 BaridiMob / Flexy Payment", "callback_data": "local_payment"}],
                [{"text": "« Back to Main Menu", "callback_data": "back_to_main"}]
            ]
        }
    else:
        text = (
            "💬 <b>مركز الدعم الفني والمساعدة</b>\n"
            "━━━━━━━━━━━━━━━━━━━━\n"
            "نحن هنا لمساعدتك في أي استفسار، تفعيل اشتراك، تشغيل التلفاز، أو حل أي مشكلة تواجهك في الحسابات.\n\n"
            f"👤 <b>مسؤول الدعم المعتمد:</b> @{support_user}\n"
            "⏰ <b>التواجد:</b> متواجدون للرد السريع على مدار اليوم.\n"
            "━━━━━━━━━━━━━━━━━━━━\n"
            "👇 <b>اضغط على الزر أدناه لبدء محادثة فورية عبر التيليجرام:</b>"
        )
        inline_kb = {
            "inline_keyboard": [
                [{"text": f"💬 تواصل مع الدعم (@{support_user})", "url": support_url}],
                [{"text": "💳 الدفع عبر بريدي موب / فليكسي", "callback_data": "local_payment"}],
                [{"text": "« رجوع للرئيسية", "callback_data": "back_to_main"}]
            ]
        }

    if is_edit and message_id:
        bot.edit_message_text(chat_id, message_id, text, reply_markup=inline_kb)
    else:
        bot.send_message(chat_id, text, reply_markup=inline_kb)


def handle_local_payment(bot, chat_id, message_id=None, is_edit=False, lang=None):
    if not lang:
        lang = get_user_lang(chat_id)
    support_user = get_support_username()
    support_url = f"https://t.me/{support_user}"

    if lang == "en":
        text = (
            "💳 <b>Local Payment in Algerian Dinar (DZD 🇩🇿)</b>\n"
            "━━━━━━━━━━━━━━━━━━━━\n"
            "If you do not use Binance Pay and prefer paying locally in Algerian Dinar, we support:\n\n"
            "📱 <b>1. BaridiMob / CCP / RIP:</b>\n"
            "Direct and fast transfer via Algerian Post app (BaridiMob).\n\n"
            "📲 <b>2. Flexy Mobile Credit:</b>\n"
            "Available across all Algerian carriers (Djezzy • Mobilis • Ooredoo).\n"
            "━━━━━━━━━━━━━━━━━━━━\n"
            "📝 <b>How to purchase & get your key:</b>\n"
            f"1. Click the button below to message <b>@{support_user}</b>.\n"
            "2. State your desired pass (1 month, 3 months, 1 year, etc.) and payment method (BaridiMob or Flexy).\n"
            "3. The admin will share the account details or phone number.\n"
            "4. Send the transfer receipt or confirmation, and your key will be delivered instantly!\n"
            "━━━━━━━━━━━━━━━━━━━━\n"
            f"👤 <b>Authorized Transaction Admin:</b> @{support_user}"
        )
        inline_kb = {
            "inline_keyboard": [
                [{"text": f"📩 Contact Admin to Pay (@{support_user})", "url": support_url}],
                [{"text": "🛒 Binance Pay Passes (USDT)", "callback_data": "browse_packages"}],
                [{"text": "« Back to Main Menu", "callback_data": "back_to_main"}]
            ]
        }
    else:
        text = (
            "💳 <b>طرق الدفع المحلية بالدينار الجزائري (DZD 🇩🇿)</b>\n"
            "━━━━━━━━━━━━━━━━━━━━\n"
            "إذا لم تكن تملك حساب Binance وترغب بالدفع بالدينار، نوفر لك:\n\n"
            "📱 <b>1. بريدي موب (BaridiMob) / حساب CCP / RIP:</b>\n"
            "تحويل مباشر وسريع عبر تطبيق بريدي موب.\n\n"
            "📲 <b>2. رصيد فليكسي (Flexy):</b>\n"
            "متوفر لجميع الشبكات (جيزي Djezzy • موبيليس Mobilis • أوريدو Ooredoo).\n"
            "━━━━━━━━━━━━━━━━━━━━\n"
            "📝 <b>خطوات الشراء والاستلام:</b>\n"
            f"1. اضغط على الزر أدناه للتواصل مع المشرف عبر <b>@{support_user}</b>.\n"
            "2. حدد الباقة المطلوبة (شهر، 3 أشهر، سنة...) وطريقة الدفع (بريدي موب أو فليكسي).\n"
            "3. سيزودك المشرف بمعلومات التحويل (RIP / رقم الهاتف).\n"
            "4. بعد إرسال الوصل أو التعبئة، سيتم تسليمك مفتاح الاشتراك فوراً!\n"
            "━━━━━━━━━━━━━━━━━━━━\n"
            f"👤 <b>المشرف المعتمد لإتمام المعاملات:</b> @{support_user}"
        )
        inline_kb = {
            "inline_keyboard": [
                [{"text": f"📩 تواصل للشراء عبر بريدي موب / فليكسي (@{support_user})", "url": support_url}],
                [{"text": "🛒 باقات Binance Pay (USDT)", "callback_data": "browse_packages"}],
                [{"text": "« رجوع للرئيسية", "callback_data": "back_to_main"}]
            ]
        }

    if is_edit and message_id:
        bot.edit_message_text(chat_id, message_id, text, reply_markup=inline_kb)
    else:
        bot.send_message(chat_id, text, reply_markup=inline_kb)


def handle_language_picker(bot, chat_id, message_id=None, is_edit=False, lang=None):
    if not lang:
        lang = get_user_lang(chat_id)

    if lang == "en":
        text = (
            "🌐 <b>Select Bot Language:</b>\n"
            "Choose your preferred interface language below:"
        )
    else:
        text = (
            "🌐 <b>اختر لغة البوت:</b>\n"
            "يرجى تحديد لغة الواجهة المفضلة لديك أدناه:"
        )

    inline_kb = {
        "inline_keyboard": [
            [
                {"text": "🇩🇿 العربية (Arabic)", "callback_data": "set_lang_ar"},
                {"text": "🇬🇧 English", "callback_data": "set_lang_en"}
            ],
            [{"text": "« " + ("Cancel" if lang == "en" else "إلغاء"), "callback_data": "back_to_main"}]
        ]
    }

    if is_edit and message_id:
        bot.edit_message_text(chat_id, message_id, text, reply_markup=inline_kb)
    else:
        bot.send_message(chat_id, text, reply_markup=inline_kb)


def handle_set_language(bot, chat_id, from_user, new_lang, message_id=None, callback_id=None):
    user_id = str(from_user.get("id"))
    set_user_lang(user_id, new_lang)

    if new_lang == "en":
        alert_msg = "Language switched to English 🇬🇧"
        confirm_text = "✅ <b>Language set to English successfully!</b>\nYour menus and notifications are now updated."
    else:
        alert_msg = "تم تحويل اللغة إلى العربية 🇩🇿"
        confirm_text = "✅ <b>تم تغيير لغة البوت إلى العربية بنجاح!</b>\nتم تحديث القوائم والإشعارات الخاصة بك."

    if callback_id:
        bot.answer_callback_query(callback_id, alert_msg)

    # Refresh reply keyboard immediately
    bot.send_message(chat_id, confirm_text, reply_markup=get_main_keyboard(new_lang))
    # Then show start screen in the newly chosen language
    handle_start(bot, chat_id, from_user, lang=new_lang)


def handle_free_trial(bot, chat_id, from_user, is_callback=False, callback_id=None, lang=None):
    user_id = str(from_user.get("id"))
    if not lang:
        lang = get_user_lang(user_id)
    username = from_user.get("username", "") or from_user.get("first_name", "User")
    cfg = get_telegram_config()

    if not cfg.get("trial_enabled", True):
        msg = (
            "⚠️ <b>Sorry, free trial keys are currently paused by the administrator.</b>\nYou can browse our store passes in 🛒 Subscription Passes."
            if lang == "en" else
            "⚠️ <b>عذراً، المفاتيح التجريبية متوقفة حالياً من قبل الإدارة.</b>\nيمكنك اختيار باقة من قسم 🛒 باقات الاشتراك."
        )
        if is_callback and callback_id:
            bot.answer_callback_query(callback_id, "Trial disabled" if lang == "en" else "العرض التجريبي متوقف", show_alert=True)
        bot.send_message(chat_id, msg)
        return

    claims_data = get_trial_claims()
    claims = claims_data.setdefault("claims", {})

    # Check if this user already claimed their free trial
    if user_id in claims:
        prior = claims[user_id]
        key = prior.get("key", "NF-XXXX")
        exp = prior.get("expires_at", "")
        claimed_date = prior.get("claimed_at", "")
        rem_text = format_remaining(exp, lang)

        if lang == "en":
            text = (
                "⚠️ <b>You have already claimed your Free Trial key</b>\n"
                "━━━━━━━━━━━━━━━━━━━━\n"
                f"🔑 <b>Your Key:</b>\n<code>{key}</code>\n"
                "<i>(Tap code above to copy)</i>\n\n"
                f"📊 <b>Status:</b> {rem_text}\n"
                f"📅 <b>Claimed on:</b> {claimed_date}\n"
                f"⏳ <b>Expires on:</b> {exp}\n"
                "━━━━━━━━━━━━━━━━━━━━\n"
                "💡 <i>Only 1 free trial is permitted per user. You can upgrade anytime via store passes or local payment.</i>"
            )
            inline_kb = {
                "inline_keyboard": [
                    [{"text": "🔍 Check Key", "callback_data": f"check_key_{key}"}, {"text": "🛒 Store Passes", "callback_data": "browse_packages"}],
                    [{"text": "💳 BaridiMob / Flexy", "callback_data": "local_payment"}],
                    [{"text": "« Back to Main Menu", "callback_data": "back_to_main"}]
                ]
            }
            if is_callback and callback_id:
                bot.answer_callback_query(callback_id, "Trial already claimed", show_alert=False)
        else:
            text = (
                "⚠️ <b>لقد استلمت مفتاحك التجريبي مسبقاً</b>\n"
                "━━━━━━━━━━━━━━━━━━━━\n"
                f"🔑 <b>مفتاحك:</b>\n<code>{key}</code>\n"
                "<i>(انقر على الرمز أعلاه لنسخه مباشرة)</i>\n\n"
                f"📊 <b>الحالة:</b> {rem_text}\n"
                f"📅 <b>تاريخ الطلب:</b> {claimed_date}\n"
                f"⏳ <b>تاريخ الانتهاء:</b> {exp}\n"
                "━━━━━━━━━━━━━━━━━━━━\n"
                "💡 <i>يُسمح بتجربة مجانية واحدة لكل حساب. يمكنك التجديد في أي وقت عبر باقات المتجر أو الدفع المحلي.</i>"
            )
            inline_kb = {
                "inline_keyboard": [
                    [{"text": "🔍 فحص المفتاح", "callback_data": f"check_key_{key}"}, {"text": "🛒 باقات الاشتراك", "callback_data": "browse_packages"}],
                    [{"text": "💳 بريدي موب / فليكسي", "callback_data": "local_payment"}],
                    [{"text": "« رجوع للرئيسية", "callback_data": "back_to_main"}]
                ]
            }
            if is_callback and callback_id:
                bot.answer_callback_query(callback_id, "تم استلام التجربة مسبقاً", show_alert=False)

        bot.send_message(chat_id, text, reply_markup=inline_kb)
        return

    # Generate 3-Day Key
    trial_days = max(1, int(cfg.get("trial_days", 3)))
    now = datetime.now()
    expires_at = (now + timedelta(days=trial_days)).strftime("%Y-%m-%d %H:%M:%S")

    try:
        from app import generate_key_string, load_access_keys, save_access_keys
        k_str = generate_key_string()
        keys_data = load_access_keys()
        keys_dict = keys_data.setdefault("keys", {})
        while k_str in keys_dict:
            k_str = generate_key_string()

        key_record = {
            "key": k_str,
            "label": f"Free Trial @{username} (TG: {user_id})",
            "type": "trial",
            "pool_type": "trial",
            "status": "active",
            "created_at": now.strftime("%Y-%m-%d %H:%M:%S"),
            "expires_at": expires_at,
            "max_uses": None,
            "used_count": 0,
            "devices": [],
            "last_used_at": None,
            "last_ip": f"telegram_{user_id}"
        }
        keys_dict[k_str] = key_record
        save_access_keys(keys_data)
    except Exception as e:
        logger.error(f"Error generating trial key: {e}")
        err_msg = "❌ An internal error occurred while generating the trial key. Please try again later." if lang == "en" else "❌ حدث خطأ داخلي أثناء إنشاء المفتاح التجريبي. يرجى المحاولة لاحقاً."
        bot.send_message(chat_id, err_msg)
        return

    # Save to trial_claims.json
    claims[user_id] = {
        "user_id": int(user_id),
        "username": username,
        "first_name": from_user.get("first_name", ""),
        "claimed_at": now.strftime("%Y-%m-%d %H:%M:%S"),
        "key": k_str,
        "duration_days": trial_days,
        "expires_at": expires_at
    }
    save_trial_claims(claims_data)

    if is_callback and callback_id:
        bot.answer_callback_query(callback_id, "🎉 Congratulations! Your trial is active" if lang == "en" else "🎉 مبروك! تم تفعيل مفتاحك التجريبي")

    if lang == "en":
        text = (
            "🎉 <b>Congratulations! Your Free Trial is Activated</b>\n"
            "━━━━━━━━━━━━━━━━━━━━\n"
            f"🔑 <b>Access Key:</b>\n<code>{k_str}</code>\n"
            "<i>(Tap the code above to copy it with one click)</i>\n\n"
            f"⏱ <b>Duration:</b> {trial_days} full days ({trial_days * 24} hours)\n"
            f"📅 <b>Expires on:</b> {expires_at}\n"
            "━━━━━━━━━━━━━━━━━━━━\n"
            "📖 <b>How to use:</b>\n"
            "1. Copy the key above.\n"
            "2. Open the platform link and paste the key to log in and start streaming immediately!"
        )
        inline_kb = {
            "inline_keyboard": [
                [{"text": "🔍 Check Key Status", "callback_data": f"check_key_{k_str}"}],
                [{"text": "🌐 Platform Link", "callback_data": "open_site"}, {"text": "🛒 Store Passes", "callback_data": "browse_packages"}]
            ]
        }
    else:
        text = (
            "🎉 <b>مبروك! تم تفعيل مفتاحك التجريبي المجاني</b>\n"
            "━━━━━━━━━━━━━━━━━━━━\n"
            f"🔑 <b>مفتاح الدخول:</b>\n<code>{k_str}</code>\n"
            "<i>(اضغط على الرمز أعلاه لنسخه بنقرة واحدة)</i>\n\n"
            f"⏱ <b>المدة:</b> {trial_days} أيام كاملة ({trial_days * 24} ساعة)\n"
            f"📅 <b>ينتهي في:</b> {expires_at}\n"
            "━━━━━━━━━━━━━━━━━━━━\n"
            "📖 <b>طريقة الاستخدام:</b>\n"
            "1. انسخ المفتاح أعلاه.\n"
            "2. ادخل إلى الموقع وألصق المفتاح لتسجيل الدخول والبدء بالمشاهدة فوراً!"
        )
        inline_kb = {
            "inline_keyboard": [
                [{"text": "🔍 فحص صلاحية المفتاح", "callback_data": f"check_key_{k_str}"}],
                [{"text": "🌐 رابط الموقع", "callback_data": "open_site"}, {"text": "🛒 باقات المتجر", "callback_data": "browse_packages"}]
            ]
        }
    bot.send_message(chat_id, text, reply_markup=inline_kb)


def handle_browse_packages(bot, chat_id, message_id=None, is_edit=False, lang=None):
    if not lang:
        lang = get_user_lang(chat_id)

    binance_cfg = load_json(BINANCE_CONFIG_FILE, {})
    if not binance_cfg.get("enabled", True):
        msg = (
            "⚠️ <b>The subscription store is temporarily undergoing maintenance.</b>\nPlease check back soon."
            if lang == "en" else
            "⚠️ <b>متجر الاشتراكات مغلق حالياً للصيانة من قبل الإدارة.</b>\nيرجى العودة لاحقاً."
        )
        if is_edit and message_id:
            bot.edit_message_text(chat_id, message_id, msg)
        else:
            bot.send_message(chat_id, msg)
        return

    packages = [p for p in binance_cfg.get("packages", []) if p.get("active", True)]
    if not packages:
        msg = "⚠️ <b>No packages currently available.</b>" if lang == "en" else "⚠️ <b>لا توجد باقات متاحة حالياً للبيع.</b>"
        if is_edit and message_id:
            bot.edit_message_text(chat_id, message_id, msg)
        else:
            bot.send_message(chat_id, msg)
        return

    currency = binance_cfg.get("currency", "USDT")
    if lang == "en":
        text = (
            "🛒 <b>Available Subscription Passes</b>\n"
            "━━━━━━━━━━━━━━━━━━━━\n"
            "⚡ <b>Automated verification:</b> via <b>Binance Pay</b> in <b>USDT</b>\n"
            "⚡ <b>Instant delivery:</b> Keys issued automatically once confirmed.\n"
            "💳 <b>Algerian Dinar:</b> BaridiMob & Flexy are also supported!\n"
            "━━━━━━━━━━━━━━━━━━━━\n"
            "👇 <b>Select a pass below to purchase:</b>"
        )
    else:
        text = (
            "🛒 <b>باقات اشتراك Neflix المتوفرة</b>\n"
            "━━━━━━━━━━━━━━━━━━━━\n"
            "⚡ <b>دفع وتحقق آلي:</b> عبر <b>Binance Pay</b> بعملة <b>USDT</b>\n"
            "⚡ <b>تسليم فوري:</b> تصدر المفاتيح تلقائياً فور تأكيد العملية.\n"
            "💳 <b>الدفع بالدينار:</b> بريدي موب وفليكسي مدعومان أيضاً!\n"
            "━━━━━━━━━━━━━━━━━━━━\n"
            "👇 <b>اختر الباقة المناسبة للشراء:</b>"
        )

    buttons = []
    for p in packages:
        btn_text = format_package_button(p, currency, lang)
        buttons.append([{"text": btn_text, "callback_data": f"select_pkg_{p.get('id')}"}])

    # Add option for BaridiMob / Flexy payment
    local_btn_text = "💳 Pay via BaridiMob / Flexy (DZD)" if lang == "en" else "💳 الدفع عبر بريدي موب / فليكسي (بالدينار)"
    buttons.append([{"text": local_btn_text, "callback_data": "local_payment"}])
    buttons.append([{"text": "« " + ("Back to Main Menu" if lang == "en" else "رجوع للرئيسية"), "callback_data": "back_to_main"}])
    inline_kb = {"inline_keyboard": buttons}

    if is_edit and message_id:
        bot.edit_message_text(chat_id, message_id, text, reply_markup=inline_kb)
    else:
        bot.send_message(chat_id, text, reply_markup=inline_kb)


def handle_package_selected(bot, chat_id, message_id, pkg_id, lang=None):
    if not lang:
        lang = get_user_lang(chat_id)

    binance_cfg = load_json(BINANCE_CONFIG_FILE, {})
    packages = binance_cfg.get("packages", [])
    pkg = next((p for p in packages if p.get("id") == pkg_id), None)

    if not pkg:
        bot.answer_callback_query(message_id, "Package unavailable" if lang == "en" else "الباقة غير متوفرة", show_alert=True)
        return

    currency = binance_cfg.get("currency", "USDT")
    name = (pkg.get("name_ar") if lang == "ar" else pkg.get("name_en")) or pkg.get("name_en") or pkg.get("name_ar")
    price = float(pkg.get("price", 0))
    days = pkg.get("duration_days", 1)
    badge = pkg.get("badge", "")
    price_str = f"{price:.2f}".rstrip("0").rstrip(".")

    if lang == "en":
        text = (
            f"📦 <b>Pass: {name}</b>\n"
            "━━━━━━━━━━━━━━━━━━━━\n"
            f"⏱ <b>Validity Duration:</b> {days} full days\n"
            f"💵 <b>Price per Key:</b> <code>{price_str}</code> {currency}\n"
        )
        if badge:
            text += f"🏷 <b>Features:</b> {badge}\n"
        text += (
            "━━━━━━━━━━━━━━━━━━━━\n"
            "🔢 <b>How many keys would you like to purchase?</b>"
        )
        buttons = [
            [
                {"text": f"1 Key ({price * 1:.2f} {currency})", "callback_data": f"buyqty:{pkg_id}:1"},
                {"text": f"2 Keys ({price * 2:.2f} {currency})", "callback_data": f"buyqty:{pkg_id}:2"}
            ],
            [
                {"text": f"3 Keys ({price * 3:.2f} {currency})", "callback_data": f"buyqty:{pkg_id}:3"},
                {"text": f"5 Keys ({price * 5:.2f} {currency})", "callback_data": f"buyqty:{pkg_id}:5"}
            ],
            [{"text": "💳 Pay in DZD (BaridiMob / Flexy)", "callback_data": "local_payment"}],
            [{"text": "« Back to Passes", "callback_data": "browse_packages"}]
        ]
    else:
        text = (
            f"📦 <b>باقة: {name}</b>\n"
            "━━━━━━━━━━━━━━━━━━━━\n"
            f"⏱ <b>مدة الصلاحية:</b> {days} يوم كاملة\n"
            f"💵 <b>سعر المفتاح:</b> <code>{price_str}</code> {currency}\n"
        )
        if badge:
            text += f"🏷 <b>المميزات:</b> {badge}\n"
        text += (
            "━━━━━━━━━━━━━━━━━━━━\n"
            "🔢 <b>كم عدد المفاتيح التي ترغب بشرائها؟</b>"
        )
        buttons = [
            [
                {"text": f"1 مفتاح ({price * 1:.2f} {currency})", "callback_data": f"buyqty:{pkg_id}:1"},
                {"text": f"2 مفتاحين ({price * 2:.2f} {currency})", "callback_data": f"buyqty:{pkg_id}:2"}
            ],
            [
                {"text": f"3 مفاتيح ({price * 3:.2f} {currency})", "callback_data": f"buyqty:{pkg_id}:3"},
                {"text": f"5 مفاتيح ({price * 5:.2f} {currency})", "callback_data": f"buyqty:{pkg_id}:5"}
            ],
            [{"text": "💳 الدفع بالدينار (بريدي موب / فليكسي)", "callback_data": "local_payment"}],
            [{"text": "« رجوع للباقات", "callback_data": "browse_packages"}]
        ]

    inline_kb = {"inline_keyboard": buttons}
    bot.edit_message_text(chat_id, message_id, text, reply_markup=inline_kb)


def handle_quantity_selected(bot, chat_id, from_user, pkg_id, count, message_id=None, lang=None):
    user_id = str(from_user.get("id"))
    if not lang:
        lang = get_user_lang(user_id)

    binance_cfg = load_json(BINANCE_CONFIG_FILE, {})
    packages = binance_cfg.get("packages", [])
    pkg = next((p for p in packages if p.get("id") == pkg_id), None)

    if not pkg:
        bot.send_message(chat_id, "❌ Package not found." if lang == "en" else "❌ الباقة غير موجودة.")
        return

    currency = binance_cfg.get("currency", "USDT")
    unit_price = float(pkg.get("price", 0))
    total_amount = round(unit_price * count, 2)
    binance_id = binance_cfg.get("binance_id", "822715110")
    id_type = binance_cfg.get("binance_id_type", "Binance Pay ID / UID")
    name = (pkg.get("name_ar") if lang == "ar" else pkg.get("name_en")) or pkg.get("name_en") or pkg.get("name_ar")

    USER_STATES[user_id] = {
        "state": "waiting_tx_id",
        "timestamp": time.time(),
        "pkg_id": pkg_id,
        "count": count,
        "total_amount": total_amount,
        "currency": currency,
        "pkg_name": name,
        "days": pkg.get("duration_days", 1),
        "lang": lang
    }

    if lang == "en":
        text = (
            "🧾 <b>Payment Invoice — Binance Pay</b>\n"
            "━━━━━━━━━━━━━━━━━━━━\n"
            f"📦 <b>Pass:</b> {name}\n"
            f"🔢 <b>Quantity:</b> {count} key(s) ({pkg.get('duration_days')} days per key)\n"
            f"💰 <b>Total Due:</b> <code>{total_amount:.2f}</code> {currency}\n"
            "━━━━━━━━━━━━━━━━━━━━\n"
            f"📲 <b>Recipient ID ({id_type}):</b>\n"
            f"<code>{binance_id}</code>\n"
            "<i>(Tap the ID above to copy it with one click)</i>\n"
            "━━━━━━━━━━━━━━━━━━━━\n"
            "📝 <b>Steps to complete:</b>\n"
            "1. Open Binance App: Go to <b>Pay</b> then tap <b>Send</b>.\n"
            f"2. Paste recipient ID <code>{binance_id}</code> and transfer exactly <b>{total_amount:.2f} {currency}</b>.\n"
            "3. Once completed, copy your numeric <b>Order ID / Transaction ID</b>.\n\n"
            "👇 <b>Send the Order ID in a message here to receive your keys immediately ⚡</b>"
        )
        inline_kb = {
            "inline_keyboard": [
                [{"text": "💳 Pay via BaridiMob / Flexy", "callback_data": "local_payment"}],
                [{"text": "« Change Pass", "callback_data": "browse_packages"}, {"text": "❌ Cancel Order", "callback_data": "cancel_order"}]
            ]
        }
    else:
        text = (
            "🧾 <b>فاتورة الدفع — Binance Pay</b>\n"
            "━━━━━━━━━━━━━━━━━━━━\n"
            f"📦 <b>الباقة:</b> {name}\n"
            f"🔢 <b>العدد:</b> {count} مفتاح ({pkg.get('duration_days')} يوم لكل مفتاح)\n"
            f"💰 <b>المبلغ المطلوب:</b> <code>{total_amount:.2f}</code> {currency}\n"
            "━━━━━━━━━━━━━━━━━━━━\n"
            f"📲 <b>معرف الاستلام ({id_type}):</b>\n"
            f"<code>{binance_id}</code>\n"
            "<i>(اضغط على الرقم أعلاه لنسخه بنقرة واحدة)</i>\n"
            "━━━━━━━━━━━━━━━━━━━━\n"
            "📝 <b>خطوات الإتمام:</b>\n"
            "1. في تطبيق Binance: اضغط <b>Pay</b> ثم <b>Send</b>.\n"
            f"2. ألصق المعرف <code>{binance_id}</code> وحوّل <b>{total_amount:.2f} {currency}</b> بالضبط.\n"
            "3. بعد نجاح التحويل، انسخ <b>رقم الطلب (Order ID)</b> المكون من أرقام.\n\n"
            "👇 <b>أرسل رقم الطلب هنا في رسالة ليتم تسليمك المفاتيح فوراً ⚡</b>"
        )
        inline_kb = {
            "inline_keyboard": [
                [{"text": "💳 الدفع عبر بريدي موب / فليكسي", "callback_data": "local_payment"}],
                [{"text": "« تغيير الباقة", "callback_data": "browse_packages"}, {"text": "❌ إلغاء الطلب", "callback_data": "cancel_order"}]
            ]
        }

    if message_id:
        bot.edit_message_text(chat_id, message_id, text, reply_markup=inline_kb)
    else:
        bot.send_message(chat_id, text, reply_markup=inline_kb)


def process_payment_verification(bot, chat_id, from_user, tx_id_input, lang=None):
    user_id = str(from_user.get("id"))
    state_obj = USER_STATES.get(user_id)

    if not state_obj or state_obj.get("state") != "waiting_tx_id":
        return False

    if not lang:
        lang = state_obj.get("lang") or get_user_lang(user_id)

    clean_tx = tx_id_input.strip()
    pkg_id = state_obj.get("pkg_id")
    count = state_obj.get("count", 1)
    expected_amount = state_obj.get("total_amount", 0.0)
    currency = state_obj.get("currency", "USDT")

    # Send processing status
    proc_text = "⏳ <b>Verifying payment via Binance API...</b>\n<i>Please wait a few seconds.</i>" if lang == "en" else "⏳ <b>جاري التحقق عبر Binance API...</b>\n<i>يرجى الانتظار ثوانٍ معدودة.</i>"
    status_msg = bot.send_message(chat_id, proc_text)
    status_msg_id = status_msg.get("result", {}).get("message_id") if isinstance(status_msg, dict) else None

    try:
        from app import (
            verify_binance_payment,
            execute_key_purchase,
            load_binance_config
        )

        cfg = load_binance_config()
        packages = cfg.get("packages", [])
        pkg = next((p for p in packages if p.get("id") == pkg_id), None)
        if not pkg:
            bot.send_message(chat_id, "❌ Error: Pass is no longer available." if lang == "en" else "❌ خطأ: الباقة المطلوبة لم تعد متوفرة.")
            USER_STATES.pop(user_id, None)
            return True

        # Verify payment with Binance API
        is_valid, tx_data, err_msg = verify_binance_payment(clean_tx, expected_amount, currency)

        if not is_valid:
            if lang == "en":
                text = (
                    "❌ <b>Payment Verification Failed!</b>\n"
                    "━━━━━━━━━━━━━━━━━━━━\n"
                    f"⚠️ <b>Reason:</b> {err_msg or 'Transaction not found or mismatched amount.'}\n\n"
                    f"🔢 <b>Entered Order ID:</b> <code>{clean_tx}</code>\n"
                    f"💵 <b>Expected Amount:</b> {expected_amount:.2f} {currency}\n"
                    "━━━━━━━━━━━━━━━━━━━━\n"
                    "💡 <i>Please verify the numeric Order ID from your Binance Pay history and resend it here.</i>"
                )
                inline_kb = {
                    "inline_keyboard": [
                        [{"text": "💬 Contact Support", "callback_data": "support_contact"}],
                        [{"text": "« Change Pass", "callback_data": "browse_packages"}, {"text": "❌ Cancel Order", "callback_data": "cancel_order"}]
                    ]
                }
            else:
                text = (
                    "❌ <b>لم يتم التحقق من الدفع!</b>\n"
                    "━━━━━━━━━━━━━━━━━━━━\n"
                    f"⚠️ <b>السبب:</b> {err_msg or 'لم يتم العثور على المعاملة.'}\n\n"
                    f"🔢 <b>الرقم المدخل:</b> <code>{clean_tx}</code>\n"
                    f"💵 <b>المبلغ المطلوب:</b> {expected_amount:.2f} {currency}\n"
                    "━━━━━━━━━━━━━━━━━━━━\n"
                    "💡 <i>تأكد من نسخ الـ Order ID الصحيح واكتمال التحويل في Binance، ثم أعد إرساله هنا.</i>"
                )
                inline_kb = {
                    "inline_keyboard": [
                        [{"text": "💬 تواصل مع الدعم", "callback_data": "support_contact"}],
                        [{"text": "« تغيير الباقة", "callback_data": "browse_packages"}, {"text": "❌ إلغاء الطلب", "callback_data": "cancel_order"}]
                    ]
                }

            if status_msg_id:
                bot.edit_message_text(chat_id, status_msg_id, text, reply_markup=inline_kb)
            else:
                bot.send_message(chat_id, text, reply_markup=inline_kb)
            return True

        # Payment verified 100%!
        created_keys, order_record = execute_key_purchase(pkg, count, clean_tx, f"telegram_{user_id}")
        USER_STATES.pop(user_id, None)

        keys_text = "\n".join([f"<code>{k.get('key')}</code>" for k in created_keys])
        first_key = created_keys[0].get("key") if created_keys else ""

        if lang == "en":
            single_or_multi = "Your New Access Key:" if count == 1 else f"Your {count} New Access Keys:"
            success_text = (
                "🎉 <b>Payment Verified Successfully & Keys Delivered!</b>\n"
                "━━━━━━━━━━━━━━━━━━━━\n"
                f"📦 <b>Pass:</b> {order_record.get('package_name')}\n"
                f"💰 <b>Amount Paid:</b> {order_record.get('total_amount')} {currency}\n"
                f"🧾 <b>Order ID:</b> <code>{clean_tx}</code>\n"
                f"⏳ <b>Validity per Key:</b> {order_record.get('duration_days')} days\n"
                f"📅 <b>Expires on:</b> {order_record.get('expires_at')}\n"
                "━━━━━━━━━━━━━━━━━━━━\n\n"
                f"🔑 <b>{single_or_multi}</b>\n"
                f"{keys_text}\n"
                "<i>(Tap key above to copy directly)</i>\n\n"
                "📖 <b>How to use:</b>\n"
                "1. Copy the key above.\n"
                "2. Open the platform link and paste the key for instant browser login or TV activation!"
            )
            inline_kb = {
                "inline_keyboard": [
                    [{"text": "🔍 Check Key Status", "callback_data": f"check_key_{first_key}"}],
                    [{"text": "🛒 Buy Another Pass", "callback_data": "browse_packages"}, {"text": "« Main Menu", "callback_data": "back_to_main"}]
                ]
            }
        else:
            single_or_multi = "مفتاحك الجديد:" if count == 1 else f"مفاتيحك الـ ({count}) الجديدة:"
            success_text = (
                "🎉 <b>تم تأكيد الدفع بنجاح وتسليم المفاتيح!</b>\n"
                "━━━━━━━━━━━━━━━━━━━━\n"
                f"📦 <b>الباقة:</b> {order_record.get('package_name')}\n"
                f"💰 <b>المبلغ المدفوع:</b> {order_record.get('total_amount')} {currency}\n"
                f"🧾 <b>رقم العملية:</b> <code>{clean_tx}</code>\n"
                f"⏳ <b>صلاحية كل مفتاح:</b> {order_record.get('duration_days')} يوم\n"
                f"📅 <b>تاريخ الانتهاء:</b> {order_record.get('expires_at')}\n"
                "━━━━━━━━━━━━━━━━━━━━\n\n"
                f"🔑 <b>{single_or_multi}</b>\n"
                f"{keys_text}\n"
                "<i>(اضغط على الرمز لنسخه مباشرة)</i>\n\n"
                "📖 <b>كيف تستخدم مفتاحك؟</b>\n"
                "1. انسخ المفتاح أعلاه.\n"
                "2. ادخل إلى الموقع وألصقه للدخول التلقائي أو تفعيل التلفاز فوراً!"
            )
            inline_kb = {
                "inline_keyboard": [
                    [{"text": "🔍 فحص صلاحية المفتاح", "callback_data": f"check_key_{first_key}"}],
                    [{"text": "🛒 شراء باقة أخرى", "callback_data": "browse_packages"}, {"text": "« الرئيسية", "callback_data": "back_to_main"}]
                ]
            }

        if status_msg_id:
            bot.edit_message_text(chat_id, status_msg_id, success_text, reply_markup=inline_kb)
        else:
            bot.send_message(chat_id, success_text, reply_markup=inline_kb)

        return True

    except Exception as e:
        logger.error(f"Error in process_payment_verification: {e}\n{traceback.format_exc()}")
        bot.send_message(chat_id, f"❌ Unexpected error processing order: {str(e)}" if lang == "en" else f"❌ حدث خطأ غير متوقع أثناء معالجة الطلب: {str(e)}")
        return True


def handle_key_lookup(bot, chat_id, key_str_input, message_id=None, is_edit=False, lang=None):
    if not lang:
        lang = get_user_lang(chat_id)

    clean_key = key_str_input.strip()
    keys_data = load_json(ACCESS_KEYS_FILE, {})
    keys_dict = keys_data.get("keys", {})

    found_key = None
    for k, obj in keys_dict.items():
        if k.upper() == clean_key.upper():
            found_key = obj
            break

    if not found_key:
        if lang == "en":
            msg = (
                "❌ <b>Key Not Found</b>\n"
                "━━━━━━━━━━━━━━━━━━━━\n"
                f"Input: <code>{clean_key}</code>\n\n"
                "This key does not exist in our system records.\n"
                "Please verify you copied the full key (e.g., <code>NF-XXXX-XXXX-XXXX</code>)."
            )
            buttons = [
                [{"text": "🔍 Try Again", "callback_data": "check_key_prompt"}, {"text": "« Main Menu", "callback_data": "back_to_main"}]
            ]
        else:
            msg = (
                "❌ <b>المفتاح غير موجود</b>\n"
                "━━━━━━━━━━━━━━━━━━━━\n"
                f"الرمز المدخل: <code>{clean_key}</code>\n\n"
                "لم يتم العثور على هذا المفتاح في سجلات النظام.\n"
                "يرجى التأكد من نسخه بالكامل (مثال: <code>NF-XXXX-XXXX-XXXX</code>)."
            )
            buttons = [
                [{"text": "🔍 محاولة أخرى", "callback_data": "check_key_prompt"}, {"text": "« الرئيسية", "callback_data": "back_to_main"}]
            ]

        inline_kb = {"inline_keyboard": buttons}
        if is_edit and message_id:
            bot.edit_message_text(chat_id, message_id, msg, reply_markup=inline_kb)
        else:
            bot.send_message(chat_id, msg, reply_markup=inline_kb)
        return

    status = found_key.get("status", "active")
    exp_str = found_key.get("expires_at", "")
    created_at = found_key.get("created_at", "")
    label = found_key.get("label", "Neflix Key" if lang == "en" else "اشتراك Neflix")
    devices = found_key.get("devices", [])
    used_count = found_key.get("used_count", 0)

    is_expired = False
    if exp_str and str(exp_str).lower() not in ("never", "none", ""):
        try:
            exp_dt = datetime.strptime(exp_str, "%Y-%m-%d %H:%M:%S")
            if datetime.now() > exp_dt:
                is_expired = True
                status = "expired"
        except Exception:
            pass

    rem_text = format_remaining(exp_str, lang)
    is_trial_key = (found_key.get("type") == "trial" or found_key.get("pool_type") == "trial" or "trial" in label.lower() or "free" in label.lower())

    if lang == "en":
        status_icon = "🟢 Active" if status == "active" and not is_expired else ("🔴 Expired" if is_expired else "⚪ Disabled")
        type_badge = "🎁 Free Trial (3 Days)" if is_trial_key else "💎 Paid Pass (Store / Direct)"
        text = (
            "🔑 <b>Key Information Card</b>\n"
            "━━━━━━━━━━━━━━━━━━━━\n"
            f"📊 <b>Status:</b> {status_icon}\n"
            f"🔑 <b>Key:</b> <code>{found_key.get('key')}</code>\n"
            f"📦 <b>Subscription Type:</b> {type_badge}\n"
            f"🏷 <b>Label:</b> {label}\n"
            f"⏳ <b>Time Remaining:</b> <b>{rem_text}</b>\n"
            f"📅 <b>Created At:</b> {created_at}\n"
            f"🛑 <b>Expires At:</b> {exp_str or 'Lifetime'}\n"
            f"📱 <b>Active Devices:</b> {len(devices)} device(s) (Total logins: {used_count})\n"
            "━━━━━━━━━━━━━━━━━━━━"
        )
        if is_expired:
            text += "\n💡 <i>This key has expired. You can renew by picking a new pass below:</i>"
        buttons = [
            [{"text": "🔄 Refresh Status", "callback_data": f"check_key_{found_key.get('key')}"}],
            [{"text": "🛒 Buy New Pass", "callback_data": "browse_packages"}, {"text": "« Main Menu", "callback_data": "back_to_main"}]
        ]
    else:
        status_icon = "🟢 نشط وساري" if status == "active" and not is_expired else ("🔴 منتهي الصلاحية" if is_expired else "⚪ معطل")
        type_badge = "🎁 تجربة مجانية (3 أيام)" if is_trial_key else "💎 اشتراك مدفوع (Binance Store)"
        text = (
            "🔑 <b>بطاقة معلومات المفتاح</b>\n"
            "━━━━━━━━━━━━━━━━━━━━\n"
            f"📊 <b>الحالة:</b> {status_icon}\n"
            f"🔑 <b>المفتاح:</b> <code>{found_key.get('key')}</code>\n"
            f"📦 <b>نوع الاشتراك:</b> {type_badge}\n"
            f"🏷 <b>الوصف:</b> {label}\n"
            f"⏳ <b>الوقت المتبقي:</b> <b>{rem_text}</b>\n"
            f"📅 <b>تاريخ الإنشاء:</b> {created_at}\n"
            f"🛑 <b>تاريخ الانتهاء:</b> {exp_str or 'صلاحية دائمة'}\n"
            f"📱 <b>الأجهزة النشطة:</b> {len(devices)} جهاز (الاستخدامات: {used_count})\n"
            "━━━━━━━━━━━━━━━━━━━━"
        )
        if is_expired:
            text += "\n💡 <i>انتهت صلاحية هذا المفتاح. يمكنك تجديده عبر شراء باقة جديدة أدناه:</i>"
        buttons = [
            [{"text": "🔄 تحديث الفحص", "callback_data": f"check_key_{found_key.get('key')}"}],
            [{"text": "🛒 شراء مفتاح جديد", "callback_data": "browse_packages"}, {"text": "« الرئيسية", "callback_data": "back_to_main"}]
        ]

    inline_kb = {"inline_keyboard": buttons}
    if is_edit and message_id:
        bot.edit_message_text(chat_id, message_id, text, reply_markup=inline_kb)
    else:
        bot.send_message(chat_id, text, reply_markup=inline_kb)


def handle_help_info(bot, chat_id, message_id=None, is_edit=False, lang=None):
    if not lang:
        lang = get_user_lang(chat_id)

    binance_cfg = load_json(BINANCE_CONFIG_FILE, {})
    binance_id = binance_cfg.get("binance_id", "822715110")
    support_user = get_support_username()

    if lang == "en":
        text = (
            "ℹ️ <b>Quick Usage Guide & Help</b>\n"
            "━━━━━━━━━━━━━━━━━━━━\n"
            "• <b>Free Trial:</b> Gives you 3 full days of access once per user account.\n"
            "• <b>Web Login:</b> Copy your key and paste it on our platform login page for instant browser session.\n"
            "• <b>TV Activation:</b> Launch Netflix on Smart TV, open our platform, enter the TV code, and activate instantly without email or password.\n"
            "• <b>Binance Pay (USDT):</b> Send exact amount to ID: <code>" + binance_id + "</code>, then send Order ID here to get keys instantly ⚡\n"
            f"• <b>BaridiMob & Flexy (DZD):</b> Contact @{support_user} to pay in Algerian Dinar.\n"
            "━━━━━━━━━━━━━━━━━━━━\n"
            f"💬 <b>Support & Contact:</b> Reach out to @{support_user} anytime."
        )
        inline_kb = {
            "inline_keyboard": [
                [{"text": f"💬 Contact Support (@{support_user})", "url": f"https://t.me/{support_user}"}],
                [{"text": "💳 BaridiMob / Flexy", "callback_data": "local_payment"}, {"text": "🛒 Store Passes", "callback_data": "browse_packages"}],
                [{"text": "« Back to Main Menu", "callback_data": "back_to_main"}]
            ]
        }
    else:
        text = (
            "ℹ️ <b>دليل الاستخدام السريع</b>\n"
            "━━━━━━━━━━━━━━━━━━━━\n"
            "• <b>المفتاح التجريبي:</b> مفتاح مجاني يمنحك 3 أيام تجربة كاملة لمرة واحدة لكل مستخدم.\n"
            "• <b>تفعيل الحسابات:</b> انسخ المفتاح وألصقه في شاشة الدخول بالموقع للتشغيل الفوري.\n"
            "• <b>تفعيل التلفاز (TV):</b> يدعم الموقع تفعيل كود التلفاز بنقرة زر بدون إدخال إيميل وكلمة سر.\n"
            f"• <b>الشراء والدفع بـ USDT:</b> ادفع بأمان عبر <b>Binance Pay</b> إلى المعرف:\n<code>{binance_id}</code>\n"
            f"• <b>الدفع بالدينار (بريدي موب وفليكسي):</b> تواصل مع @{support_user} لإتمام المعاملة.\n"
            "━━━━━━━━━━━━━━━━━━━━\n"
            f"💬 <b>للدعم والمساعدة:</b> تواصل مع @{support_user} مباشرة."
        )
        inline_kb = {
            "inline_keyboard": [
                [{"text": f"💬 تواصل مع الدعم (@{support_user})", "url": f"https://t.me/{support_user}"}],
                [{"text": "💳 بريدي موب / فليكسي", "callback_data": "local_payment"}, {"text": "🛒 باقات الاشتراك", "callback_data": "browse_packages"}],
                [{"text": "« رجوع للرئيسية", "callback_data": "back_to_main"}]
            ]
        }

    if is_edit and message_id:
        bot.edit_message_text(chat_id, message_id, text, reply_markup=inline_kb)
    else:
        bot.send_message(chat_id, text, reply_markup=inline_kb)


# -------------------------------------------------------------
# Main Update Dispatcher
# -------------------------------------------------------------
def dispatch_update(bot, update):
    # Handle Callback Queries (Inline buttons)
    if "callback_query" in update:
        cq = update["callback_query"]
        cq_id = cq.get("id")
        from_user = cq.get("from", {})
        user_id = str(from_user.get("id"))
        lang = get_user_lang(user_id)
        data = cq.get("data", "")
        message = cq.get("message", {})
        chat_id = message.get("chat", {}).get("id")
        msg_id = message.get("message_id")

        if data == "set_lang_ar":
            handle_set_language(bot, chat_id, from_user, "ar", message_id=msg_id, callback_id=cq_id)
        elif data == "set_lang_en":
            handle_set_language(bot, chat_id, from_user, "en", message_id=msg_id, callback_id=cq_id)
        elif data == "choose_lang":
            bot.answer_callback_query(cq_id)
            handle_language_picker(bot, chat_id, message_id=msg_id, is_edit=True, lang=lang)
        elif data == "support_contact":
            bot.answer_callback_query(cq_id)
            handle_support(bot, chat_id, message_id=msg_id, is_edit=True, lang=lang)
        elif data == "local_payment":
            bot.answer_callback_query(cq_id)
            handle_local_payment(bot, chat_id, message_id=msg_id, is_edit=True, lang=lang)
        elif data == "claim_trial":
            handle_free_trial(bot, chat_id, from_user, is_callback=True, callback_id=cq_id, lang=lang)
        elif data == "browse_packages":
            bot.answer_callback_query(cq_id)
            handle_browse_packages(bot, chat_id, msg_id, is_edit=True, lang=lang)
        elif data.startswith("select_pkg_"):
            pkg_id = data[len("select_pkg_"):]
            bot.answer_callback_query(cq_id)
            handle_package_selected(bot, chat_id, msg_id, pkg_id, lang=lang)
        elif data.startswith("buyqty:"):
            try:
                _, pkg_id, count_str = data.split(":", 2)
                count = max(1, int(count_str))
                bot.answer_callback_query(cq_id)
                handle_quantity_selected(bot, chat_id, from_user, pkg_id, count, message_id=msg_id, lang=lang)
            except Exception as e:
                logger.error(f"Error parsing buyqty callback: {e}")
                bot.answer_callback_query(cq_id, "Error reading package", show_alert=True)
        elif data.startswith("buy_qty_"):
            try:
                raw = data[len("buy_qty_"):]
                pkg_id, count_str = raw.rsplit("_", 1)
                count = max(1, int(count_str))
                bot.answer_callback_query(cq_id)
                handle_quantity_selected(bot, chat_id, from_user, pkg_id, count, message_id=msg_id, lang=lang)
            except Exception as e:
                logger.error(f"Error parsing legacy buy_qty_ callback: {e}")
                bot.answer_callback_query(cq_id, "Error reading package", show_alert=True)
        elif data == "cancel_order":
            USER_STATES.pop(user_id, None)
            bot.answer_callback_query(cq_id, "Order cancelled" if lang == "en" else "تم إلغاء الطلب")
            cancel_kb = {"inline_keyboard": [[{"text": "« " + ("Back to Main Menu" if lang == "en" else "رجوع للرئيسية"), "callback_data": "back_to_main"}]]}
            cancel_text = "❌ <b>Order cancelled successfully.</b>\nYou can start a new order anytime." if lang == "en" else "❌ <b>تم إلغاء الطلب بنجاح.</b>\nيمكنك بدء طلب جديد في أي وقت."
            bot.edit_message_text(chat_id, msg_id, cancel_text, reply_markup=cancel_kb)
        elif data == "check_key_prompt":
            USER_STATES[user_id] = {"state": "waiting_key_check", "timestamp": time.time(), "lang": lang}
            bot.answer_callback_query(cq_id)
            prompt_kb = {"inline_keyboard": [[{"text": "« " + ("Cancel" if lang == "en" else "إلغاء"), "callback_data": "back_to_main"}]]}
            prompt_text = (
                "🔍 <b>Send your access key code now:</b>\n(e.g.: <code>NF-XXXX-XXXX-XXXX</code>)\n\nValidity, duration, and active devices will be checked immediately."
                if lang == "en" else
                "🔍 <b>أرسل رمز المفتاح الآن:</b>\n(مثال: <code>NF-XXXX-XXXX-XXXX</code>)\n\nسيتم فحص الصلاحية والوقت المتبقي فوراً."
            )
            bot.edit_message_text(chat_id, msg_id, prompt_text, reply_markup=prompt_kb)
        elif data.startswith("check_key_"):
            key_code = data.replace("check_key_", "")
            bot.answer_callback_query(cq_id, "Checking..." if lang == "en" else "جاري الفحص...")
            handle_key_lookup(bot, chat_id, key_code, msg_id, is_edit=True, lang=lang)
        elif data == "open_site":
            bot.answer_callback_query(cq_id)
            if lang == "en":
                site_text = (
                    "🌐 <b>Official Neflix Platform</b>\n"
                    "━━━━━━━━━━━━━━━━━━━━\n"
                    "Your portal for automatic Netflix login and one-click Smart TV code activation.\n\n"
                    "🔗 <b>Website Link:</b>\n"
                    "http://127.0.0.1:5000\n\n"
                    "💡 <i>Copy your key and paste it on the login page to start streaming.</i>"
                )
            else:
                site_text = (
                    "🌐 <b>منصة Neflix الرسمية</b>\n"
                    "━━━━━━━━━━━━━━━━━━━━\n"
                    "بوابتك لتسجيل الدخول التلقائي وتفعيل شاشات التلفاز بنقرة واحدة.\n\n"
                    "🔗 <b>رابط الموقع:</b>\n"
                    "http://127.0.0.1:5000\n\n"
                    "💡 <i>انسخ مفتاح اشتراكك وألصقه في شاشة الدخول بالموقع.</i>"
                )
            site_kb = {"inline_keyboard": [[{"text": "« " + ("Back to Main Menu" if lang == "en" else "رجوع للرئيسية"), "callback_data": "back_to_main"}]]}
            bot.edit_message_text(chat_id, msg_id, site_text, reply_markup=site_kb)
        elif data == "show_help":
            bot.answer_callback_query(cq_id)
            handle_help_info(bot, chat_id, message_id=msg_id, is_edit=True, lang=lang)
        elif data == "back_to_main":
            bot.answer_callback_query(cq_id)
            USER_STATES.pop(user_id, None)
            handle_start(bot, chat_id, from_user, message_id=msg_id, is_edit=True, lang=lang)
        return

    # Handle Standard Text Messages
    if "message" in update:
        msg = update["message"]
        chat_id = msg.get("chat", {}).get("id")
        from_user = msg.get("from", {})
        user_id = str(from_user.get("id"))
        lang = get_user_lang(user_id)
        text = (msg.get("text") or "").strip()

        if not text:
            return

        if chat_id:
            bot.send_chat_action(chat_id, "typing")

        # Commands
        if text.startswith("/start") or text.startswith("/menu"):
            USER_STATES.pop(user_id, None)
            handle_start(bot, chat_id, from_user, lang=lang)
            return
        elif text.startswith("/help"):
            handle_help_info(bot, chat_id, lang=lang)
            return
        elif text.startswith("/support") or text.startswith("/contact"):
            handle_support(bot, chat_id, lang=lang)
            return
        elif text.startswith("/dzd") or text.startswith("/baridimob") or text.startswith("/flexy") or text.startswith("/pay"):
            handle_local_payment(bot, chat_id, lang=lang)
            return
        elif text.startswith("/lang") or text.startswith("/language"):
            handle_language_picker(bot, chat_id, lang=lang)
            return

        # Language Switch Buttons from Reply Keyboard
        if text in ("🌐 English", "English", "Switch to English", "🇬🇧 English"):
            handle_set_language(bot, chat_id, from_user, "en")
            return
        elif text in ("🌐 العربية", "العربية", "تحويل إلى العربية", "🇩🇿 العربية"):
            handle_set_language(bot, chat_id, from_user, "ar")
            return
        elif text in ("🌐 اللغة / Language", "🌐 Language", "🌐 اللغة"):
            handle_language_picker(bot, chat_id, lang=lang)
            return

        # Reply Keyboard buttons (Support both AR & EN)
        # 1. Free Trial
        if text in (
            "🎁 تجربة مجانية (3 أيام)", "🎁 مفتاح تجريبي مجاني (3 أيام)", "🎁 تجربة مجانية",
            "🎁 Free 3-Day Trial", "Free 3-Day Trial", "🎁 Free Trial"
        ):
            USER_STATES.pop(user_id, None)
            handle_free_trial(bot, chat_id, from_user, lang=lang)
            return

        # 2. Store Packages
        elif text in (
            "🛒 باقات الاشتراك", "🛒 شراء مفتاح اشتراك", "🛒 شراء مفتاح", "باقات الاشتراك",
            "🛒 Subscription Passes", "Subscription Passes", "🛒 Store Passes", "🛒 Buy Key"
        ):
            USER_STATES.pop(user_id, None)
            handle_browse_packages(bot, chat_id, lang=lang)
            return

        # 3. BaridiMob / Flexy Local Payment
        elif text in (
            "💳 بريدي موب / فليكسي", "بريدي موب / فليكسي", "💳 الدفع بالدينار", "بريدي موب", "فليكسي",
            "💳 BaridiMob / Flexy", "BaridiMob / Flexy", "💳 Local Payment"
        ):
            handle_local_payment(bot, chat_id, lang=lang)
            return

        # 4. Check Key
        elif text in (
            "🔍 فحص مفتاح", "🔍 فحص ومراقبة مفتاح", "🔍 فحص المفتاح", "فحص مفتاح",
            "🔍 Check Key", "Check Key", "🔍 Check Status"
        ):
            USER_STATES[user_id] = {"state": "waiting_key_check", "timestamp": time.time(), "lang": lang}
            prompt = (
                "🔍 <b>Please send your access key code now:</b>\n(e.g.: <code>NF-XXXX-XXXX-XXXX</code>)"
                if lang == "en" else
                "🔍 <b>يرجى إرسال رمز المفتاح الآن:</b>\n(مثال: <code>NF-XXXX-XXXX-XXXX</code>)"
            )
            bot.send_message(chat_id, prompt)
            return

        # 5. Support Contact
        elif text in (
            "💬 الدعم الفني", "الدعم الفني", "💬 تواصل مع الدعم", "مساعدة والدعم",
            "💬 Support", "Support", "💬 Customer Support", "Contact Support"
        ):
            handle_support(bot, chat_id, lang=lang)
            return

        # 6. Platform Link
        elif text in (
            "🌐 رابط الموقع", "🌐 رابط الموقع والدخول", "🌐 الموقع", "رابط الموقع",
            "🌐 Platform Link", "Platform Link", "🌐 Website Link"
        ):
            if lang == "en":
                bot.send_message(
                    chat_id,
                    "🌐 <b>Official Neflix Platform:</b>\n"
                    "http://127.0.0.1:5000\n\n"
                    "💡 <i>Open the site and paste your key to start streaming right away.</i>"
                )
            else:
                bot.send_message(
                    chat_id,
                    "🌐 <b>رابط منصة Neflix:</b>\n"
                    "http://127.0.0.1:5000\n\n"
                    "💡 <i>ادخل للموقع وألصق مفتاح اشتراكك لبدء المشاهدة فوراً.</i>"
                )
            return

        # 7. Help & Guide
        elif text in (
            "ℹ️ شرح الاستخدام", "ℹ️ شرح الاستخدام والدعم", "ℹ️ تعليمات ومساعدة", "ℹ️ مساعدة", "شرح الاستخدام",
            "ℹ️ Help & Guide", "Help & Guide", "ℹ️ Guide"
        ):
            handle_help_info(bot, chat_id, lang=lang)
            return

        # Check Active User State
        state_obj = USER_STATES.get(user_id)
        if state_obj:
            current_state = state_obj.get("state")

            # 1. Waiting for Order ID / Transaction ID
            if current_state == "waiting_tx_id":
                processed = process_payment_verification(bot, chat_id, from_user, text, lang=lang)
                if processed:
                    return

            # 2. Waiting for Key check
            elif current_state == "waiting_key_check":
                USER_STATES.pop(user_id, None)
                handle_key_lookup(bot, chat_id, text, lang=lang)
                return

        # If user directly sent a key format like NF-XXXX-XXXX-XXXX
        if text.upper().startswith("NF-") and len(text) >= 14:
            handle_key_lookup(bot, chat_id, text, lang=lang)
            return

        # If user directly sent a numeric Binance Order ID (15+ digits) without being in state
        if text.isdigit() and len(text) >= 15:
            binance_cfg = load_json(BINANCE_CONFIG_FILE, {})
            packages = [p for p in binance_cfg.get("packages", []) if p.get("active", True)]
            currency = binance_cfg.get("currency", "USDT")
            buttons = []
            for p in packages:
                p_name = (p.get("name_ar") if lang == "ar" else p.get("name_en")) or p.get("name_en") or p.get("name_ar")
                p_price = p.get("price", 0)
                link_text = f"Link with {p_name} ({p_price} {currency})" if lang == "en" else f"ربط بـ {p_name} ({p_price} {currency})"
                buttons.append([{"text": link_text, "callback_data": f"buyqty:{p.get('id')}:1"}])
            buttons.append([{"text": "« " + ("Cancel" if lang == "en" else "إلغاء"), "callback_data": "back_to_main"}])

            if lang == "en":
                msg = (
                    f"💡 <b>Received Transaction ID:</b> <code>{text}</code>\n"
                    "━━━━━━━━━━━━━━━━━━━━\n"
                    "To complete verification and deliver your keys, please select the pass you paid for:"
                )
            else:
                msg = (
                    f"💡 <b>تم استلام رقم المعاملة:</b> <code>{text}</code>\n"
                    "━━━━━━━━━━━━━━━━━━━━\n"
                    "لإتمام التحقق وتسليم المفاتيح، يرجى اختيار الباقة التي قمت بتحويل قيمتها:"
                )
            bot.send_message(chat_id, msg, reply_markup={"inline_keyboard": buttons})
            return

        # Default fallback
        fallback_msg = (
            "❓ I didn't recognize that message.\nPlease choose an option from the menu below or send /start."
            if lang == "en" else
            "❓ لم أفهم هذه الرسالة.\nيمكنك الاختيار من الأزرار المتاحة أدناه أو إرسال /start للبدء من جديد."
        )
        bot.send_message(
            chat_id,
            fallback_msg,
            reply_markup=get_main_keyboard(lang)
        )


# -------------------------------------------------------------
# Background Polling Service
# -------------------------------------------------------------
class TelegramBotService:
    def __init__(self):
        self._thread = None
        self._stop_event = threading.Event()
        self.is_running = False
        self.bot_client = None
        self.last_update_id = None
        self.bot_info = None
        # Concurrent worker pool: handles up to 35 users simultaneously
        self.executor = ThreadPoolExecutor(max_workers=35, thread_name_prefix="TgWorker")

    def _safe_dispatch(self, u):
        try:
            dispatch_update(self.bot_client, u)
        except Exception as e:
            logger.error(f"Error handling update #{u.get('update_id')}: {e}\n{traceback.format_exc()}")

    def start(self):
        if self.is_running and self._thread and self._thread.is_alive():
            logger.info("Telegram Bot service is already running.")
            return True

        cfg = get_telegram_config()
        token = cfg.get("bot_token", "").strip()

        if not token:
            logger.warning("Telegram Bot token is not configured in telegram_config.json.")
            return False

        if not cfg.get("bot_enabled", True):
            logger.info("Telegram Bot is disabled in settings.")
            return False

        self.bot_client = TelegramBotClient(token)
        ok, res = self.bot_client.get_me()
        if not ok:
            logger.error(f"Failed to authenticate bot token with Telegram: {res}")
            return False

        self.bot_info = res
        bot_username = res.get("username", "")
        cfg["bot_username"] = bot_username
        save_telegram_config(cfg)
        logger.info(f"Bot authenticated successfully: @{bot_username} ({res.get('first_name')})")

        self._stop_event.clear()
        self.is_running = True
        self._thread = threading.Thread(target=self._run_polling, daemon=True, name="TelegramBotPolling")
        self._thread.start()
        logger.info("Telegram Bot polling service started with multi-threaded worker pool.")
        return True

    def stop(self):
        self.is_running = False
        self._stop_event.set()
        logger.info("Telegram Bot service stopping...")

    def _run_polling(self):
        logger.info("Entering Telegram Bot multi-threaded polling loop...")
        while not self._stop_event.is_set():
            try:
                cfg = get_telegram_config()
                if not cfg.get("bot_enabled", True):
                    time.sleep(5)
                    continue

                token = cfg.get("bot_token", "").strip()
                if not token:
                    time.sleep(5)
                    continue

                if self.bot_client.token != token:
                    self.bot_client = TelegramBotClient(token)

                updates_res = self.bot_client.get_updates(offset=self.last_update_id, timeout=20)
                if not updates_res.get("ok"):
                    err = updates_res.get("error", "")
                    if "timed out" not in err.lower():
                        logger.warning(f"Telegram polling warning: {err}")
                    time.sleep(1)
                    continue

                updates = updates_res.get("result", [])
                for u in updates:
                    u_id = u.get("update_id")
                    if self.last_update_id is None or u_id >= self.last_update_id:
                        self.last_update_id = u_id + 1

                    # Parallel execution: dispatch to ThreadPoolExecutor instantly
                    self.executor.submit(self._safe_dispatch, u)

            except Exception as loop_err:
                logger.error(f"Unhandled error in Telegram Bot loop: {loop_err}")
                time.sleep(1)

        logger.info("Telegram Bot loop exited.")


# Singleton service instance
bot_service = TelegramBotService()


def start_bot_service():
    """Start the bot in background thread if configured."""
    return bot_service.start()


def stop_bot_service():
    """Stop the bot service."""
    bot_service.stop()


def restart_bot_service():
    """Restart the bot service."""
    stop_bot_service()
    time.sleep(1)
    return bot_service.start()


if __name__ == "__main__":
    print("Starting Telegram Bot standalone...")
    started = bot_service.start()
    if not started:
        print("Bot could not start. Please make sure bot_token is configured in telegram_config.json")
    else:
        print(f"Bot started! Polling updates for @{bot_service.bot_info.get('username')}. Press Ctrl+C to stop.")
        try:
            while True:
                time.sleep(1)
        except KeyboardInterrupt:
            bot_service.stop()
            print("Stopped.")
