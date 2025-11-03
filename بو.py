IG Watcher (Safe) — Telegram bot that watches Instagram usernames and alerts users immediately.
NOTHING in this bot automates logging into Instagram or changing usernames.
It only monitors publicly-accessible pages and sends instant Telegram alerts with a button to open the profile.
"""

import asyncio
import aiohttp
import sqlite3
from typing import List, Set, Dict
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    ApplicationBuilder,
    CommandHandler,
    ContextTypes,
    CallbackContext,
)
import time
import logging

# ----- Configuration -----
TOKEN = "8300386471:AAHHEeHVN_3PRs6js1FnpniImwzULUSYQEM"
USER_AGENT = "Mozilla/5.0 (compatible; IGWatcherSafe/1.0)"
CHECK_INTERVAL = 60  # فاصل عام بين الدورات (بالثواني). سنستخدم انتظار ذكي لكل username.
REQUEST_DELAY = 1    # تأخير صغير بين طلبات لتقليل الضغط
DB_PATH = "watches.db"
# --------------------------

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# ---------- Database helper ----------
def init_db():
    conn = sqlite3.connect(DB_PATH, timeout=10)
    c = conn.cursor()
    c.execute("""
    CREATE TABLE IF NOT EXISTS watches (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        username TEXT NOT NULL,
        chat_id INTEGER NOT NULL,
        added_at INTEGER NOT NULL
    )
    """)
    conn.commit()
    conn.close()

def add_watch_db(username: str, chat_id: int):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("INSERT INTO watches (username, chat_id, added_at) VALUES (?, ?, ?)",
              (username, chat_id, int(time.time())))
    conn.commit()
    conn.close()

def remove_watch_db(username: str, chat_id: int) -> bool:
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("DELETE FROM watches WHERE username = ? AND chat_id = ?", (username, chat_id))
    changed = c.rowcount
    conn.commit()
    conn.close()
    return changed > 0

def list_watches_db(chat_id: int) -> List[str]:
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("SELECT DISTINCT username FROM watches WHERE chat_id = ?", (chat_id,))
    rows = c.fetchall()
    conn.close()
    return [r[0] for r in rows]

def get_all_watched_usernames() -> Dict[str, Set[int]]:
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("SELECT username, chat_id FROM watches")
    rows = c.fetchall()
    conn.close()
    d: Dict[str, Set[int]] = {}
    for username, cid in rows:
        d.setdefault(username, set()).add(cid)
    return d

# ---------- Instagram check ----------
async def check_username_exists(session: aiohttp.ClientSession, username: str) -> bool:
    """Send HEAD request to instagram.com/username/; return True if exists (HTTP 200), False if 404."""
    url = f"https://www.instagram.com/{username}/"
    try:
        # Using HEAD is lighter; fall back to GET if service rejects HEAD
        async with session.head(url, allow_redirects=True, timeout=15) as resp:
            if resp.status == 200:
                return True
            if resp.status == 404:
                return False
            # For other statuses, treat as unknown -> return True (to avoid false alerts)
            return True
    except aiohttp.ClientResponseError:
        return True
    except Exception as e:
        logger.debug("Network/timeout error checking %s: %s", username, e)
        return True

# ---------- Telegram handlers ----------
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "أهلاً! أرسل /watch username لمراقبة اسم إنستا.\n"
        "مثال: /watch cool_name\n\n"
        "ملاحظة: البوت لا يقوم بتغيير اليوزر تلقائياً — سيوفرك انذار فوري مع زر لفتح الصفحة."
    )

async def watch_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not context.args:
        await update.message.reply_text("استعمل: /watch username")
        return
    username = context.args[0].lstrip('@').lower()
    add_watch_db(username, update.effective_chat.id)
    await update.message.reply_text(f"✅ تم إضافة @{username} للمراقبة. سأخبرك إذا صار غير موجود.")

async def unwatch_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not context.args:
        await update.message.reply_text("استعمل: /unwatch username")
        return
    username = context.args[0].lstrip('@').lower()
    removed = remove_watch_db(username, update.effective_chat.id)
    if removed:
        await update.message.reply_text(f"🛑 توقفت عن مراقبة @{username}.")
    else:
        await update.message.reply_text(f"ما كنت تراقب @{username}.")

async def list_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    lst = list_watches_db(update.effective_chat.id)
    if not lst:
        await update.message.reply_text("ما عندك أسماء تحت المراقبة.")
    else:
        await update.message.reply_text("أسماء تحت المراقبة:\n" + "\n".join(f"@{u}" for u in lst))

# ---------- Background worker ----------
async def background_worker(app):
    logger.info("Background worker started.")
    async with aiohttp.ClientSession(headers={"User-Agent": USER_AGENT}) as session:
        while True:
            watches = get_all_watched_usernames()  # username -> set(chat_ids)
            if not watches:
                await asyncio.sleep(5)
                continue

            for username, chat_ids in list(watches.items()):
                exists = await check_username_exists(session, username)
                logger.debug("Checked %s -> exists=%s", username, exists)
                if not exists:
                    # Send alert to each chat that watches it (with inline button to open profile)
                    profile_url = f"https://www.instagram.com/{username}/"
                    keyboard = InlineKeyboardMarkup(
                        [[
                            InlineKeyboardButton(text="افتح الصفحة على إنستا", url=profile_url),
                            InlineKeyboardButton(text="انسخ اليوزر", callback_data=f"copy:{username}")
                        ]]
                    )
                    text = (
                        f"🔔 *تنبيه*: الاسم @{username} يبدو *غير موجود الآن* — قد يكون متاحاً.\n\n"
                        "⚠️ تذكير: البوت لا يقوم بالحجز أو التغيير تلقائياً. افتح الرابط بسرعة وغير اليوزر بنفسك إذا تريده."
                    )
                    for cid in chat_ids:
                        try:
                            await app.bot.send_message(chat_id=cid, text=text, parse_mode="Markdown", reply_markup=keyboard)
                        except Exception as e:
                            logger.warning("Failed to send alert to %s: %s", cid, e)
                    # بعد التنبيه، نحذف جميع المشاهدين لهذا الاسم من DB — حتى لا نرسل تكراراً:
                    conn = sqlite3.connect(DB_PATH)
                    c = conn.cursor()
                    c.execute("DELETE FROM watches WHERE username = ?", (username,))
                    conn.commit()
                    conn.close()
                await asyncio.sleep(REQUEST_DELAY)
            # انتظر قبل الجولة التالية
            await asyncio.sleep(CHECK_INTERVAL)

# Optional: handle button callback for "copy" (we won't actually clipboard-copy on server,
# but we can reply with the username in a way the user can tap/copy).
from telegram.ext import CallbackQueryHandler

async def callback_query_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()  # acknowledge
    data = query.data or ""
    if data.startswith("copy:"):
        username = data.split(":", 1)[1]
        await query.message.reply_text(f"انسخ هذا اليوزر: @{username}")

# ---------- Main ----------
def main():
    init_db()
    app = ApplicationBuilder().token(TOKEN).build()

    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("watch", watch_cmd))
    app.add_handler(CommandHandler("unwatch", unwatch_cmd))
    app.add_handler(CommandHandler("list", list_cmd))
    app.add_handler(CallbackQueryHandler(callback_query_handler))

    async def start_bg(_):
        # start the background worker without blocking
        asyncio.create_task(background_worker(app))

    app.post_init = start_bg

    print("✅ IG Watcher (safe) running...")
    app.run_polling()

if __name__ == "__main__":
    main()