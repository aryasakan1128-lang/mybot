import sqlite3
import time
import os
import threading
from http.server import HTTPServer, BaseHTTPRequestHandler
from telegram import Update, ReplyKeyboardMarkup, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import Application, CommandHandler, MessageHandler, CallbackQueryHandler, filters, ContextTypes

# ===== تنظیمات =====
BOT_TOKEN = os.getenv("BOT_TOKEN", "9079397753:AAGfs-XGKcTuaFQTmRT4HJBXFtVhadS4Xgk")
ADMIN_ID = 8944729397
CHANNEL_ID = "@aryasakanbbbv"
REF_COINS = 2
WELCOME_COINS = 1

# ===== دیتابیس =====
db = sqlite3.connect("data.db", check_same_thread=False)
c = db.cursor()
c.execute("""CREATE TABLE IF NOT EXISTS users (
    user_id INTEGER PRIMARY KEY,
    username TEXT,
    first_name TEXT,
    coins INTEGER DEFAULT 0,
    referrer_id INTEGER DEFAULT 0,
    joined_at INTEGER,
    banned INTEGER DEFAULT 0,
    self_until INTEGER DEFAULT 0
)""")
c.execute("""CREATE TABLE IF NOT EXISTS settings (
    key TEXT PRIMARY KEY,
    value TEXT
)""")
c.execute("INSERT OR IGNORE INTO settings VALUES ('channel', ?)", (CHANNEL_ID,))
c.execute("INSERT OR IGNORE INTO settings VALUES ('ref_coins', ?)", (str(REF_COINS),))
db.commit()

def get_setting(key):
    c.execute("SELECT value FROM settings WHERE key=?", (key,))
    r = c.fetchone()
    return r[0] if r else None

def get_user(uid):
    c.execute("SELECT * FROM users WHERE user_id=?", (uid,))
    r = c.fetchone()
    if not r:
        return None
    return {"user_id": r[0], "username": r[1], "first_name": r[2],
            "coins": r[3], "referrer_id": r[4], "joined_at": r[5],
            "banned": r[6], "self_until": r[7]}

def add_coins(uid, amount):
    c.execute("UPDATE users SET coins = coins + ? WHERE user_id=?", (amount, uid))
    db.commit()

def is_member(uid):
    import requests
    try:
        r = requests.get(f"https://api.telegram.org/bot{BOT_TOKEN}/getChatMember",
                         params={"chat_id": get_setting("channel"), "user_id": uid}, timeout=10).json()
        return r.get("result", {}).get("status") in ["member", "administrator", "creator"]
    except Exception:
        return False

async def check_member(update: Update, context: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    if not is_member(uid):
        channel = get_setting("channel")
        kb = InlineKeyboardMarkup([
            [InlineKeyboardButton("📢 عضویت در کانال", url=f"https://t.me/{channel.lstrip('@')}")],
            [InlineKeyboardButton("✅ عضو شدم", callback_data="check_member")]
        ])
        await update.message.reply_text(
            f"⚠️ برای استفاده از ربات، ابتدا در کانال عضو شوید:\n\n{channel}\n\nسپس روی «عضو شدم» بزنید.",
            reply_markup=kb
        )
        return False
    return True

def main_kb():
    return ReplyKeyboardMarkup([
        ["💰 موجودی سکه"],
        ["🔗 لینک رفرال من"],
        ["📊 آمار من"],
        ["🆓 سلف رایگان"]
    ], resize_keyboard=True)

def admin_kb():
    return ReplyKeyboardMarkup([
        ["📊 آمار کل"],
        ["👥 لیست کاربران"],
        ["🎁 دادن سکه"],
        ["🆓 دادن سلف"],
        ["📢 ارسال همگانی"],
        ["🚫 مسدود کردن"],
        ["⚙️ تنظیمات"],
        ["🔙 بازگشت"]
    ], resize_keyboard=True)

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    first_name = update.effective_user.first_name or "کاربر"
    username = update.effective_user.username or ""

    user = get_user(uid)
    if not user:
        referrer = 0
        if context.args:
            try:
                ref = int(context.args[0])
                if ref != uid:
                    referrer = ref
            except Exception:
                pass
        c.execute("INSERT INTO users (user_id, username, first_name, coins, referrer_id, joined_at) VALUES (?,?,?,?,?,?)",
                  (uid, username, first_name, WELCOME_COINS, referrer, int(time.time())))
        db.commit()
        if referrer:
            ref_user = get_user(referrer)
            if ref_user:
                coins = int(get_setting("ref_coins"))
                add_coins(referrer, coins)
                try:
                    await context.bot.send_message(
                        referrer,
                        f"🎉 یک کاربر جدید با لینک شما ثبت‌نام کرد!\n💰 {coins} سکه به موجودی شما اضافه شد."
                    )
                except Exception:
                    pass
        user = get_user(uid)

    if user["banned"]:
        await update.message.reply_text("🚫 شما مسدود شده‌اید.")
        return

    if not await check_member(update, context):
        return

    kb = admin_kb() if uid == ADMIN_ID else main_kb()
    await update.message.reply_text(
        f"👋 سلام {first_name} عزیز!\n\nبه ربات رفرال خوش آمدید.\n\n💰 موجودی شما: {user['coins']} سکه",
        reply_markup=kb
    )

async def text_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    text = update.message.text or ""
    user = get_user(uid)

    if not user:
        await start(update, context)
        return

    if user["banned"]:
        await update.message.reply_text("🚫 شما مسدود شده‌اید.")
        return

    if not await check_member(update, context):
        return

    if text == "💰 موجودی سکه":
        await update.message.reply_text(f"💰 موجودی سکه شما: <b>{user['coins']}</b>", parse_mode="HTML")

    elif text == "🔗 لینک رفرال من":
        bot_info = await context.bot.get_me()
        link = f"https://t.me/{bot_info.username}?start={uid}"
        await update.message.reply_text(
            f"🔗 لینک رفرال شما:\n\n<code>{link}</code>\n\nهر کسی با این لینک ثبت‌نام کنه، <b>{get_setting('ref_coins')} سکه</b> می‌گیرید! 🎁",
            parse_mode="HTML"
        )

    elif text == "📊 آمار من":
        c.execute("SELECT COUNT(*) FROM users WHERE referrer_id=?", (uid,))
        refs = c.fetchone()[0]
        await update.message.reply_text(
            f"📊 آمار شما:\n\n💰 سکه: <b>{user['coins']}</b>\n👥 زیرمجموعه: <b>{refs}</b>",
            parse_mode="HTML"
        )

    elif text == "🆓 سلف رایگان":
        if user["self_until"] > time.time():
            days = (user["self_until"] - time.time()) // 86400 + 1
            await update.message.reply_text(
                f"✅ سلف رایگان شما فعاله!\n\n⏳ مدت باقی‌مانده: <b>{int(days)} روز</b>",
                parse_mode="HTML"
            )
        else:
            await update.message.reply_text(
                "❌ سلف رایگان شما فعال نیست.\n\nبرای فعال‌سازی با ادمین تماس بگیرید."
            )

    elif uid == ADMIN_ID:
        if text == "📊 آمار کل":
            c.execute("SELECT COUNT(*) FROM users")
            total = c.fetchone()[0]
            c.execute("SELECT COALESCE(SUM(coins),0) FROM users")
            total_coins = c.fetchone()[0]
            c.execute("SELECT COUNT(*) FROM users WHERE banned=1")
            banned = c.fetchone()[0]
            c.execute("SELECT COUNT(*) FROM users WHERE referrer_id>0")
            refs = c.fetchone()[0]
            c.execute("SELECT COUNT(*) FROM users WHERE self_until>?", (int(time.time()),))
            active_self = c.fetchone()[0]
            await update.message.reply_text(
                f"📊 آمار کل ربات:\n\n👥 کاربران: <b>{total}</b>\n💰 مجموع سکه‌ها: <b>{total_coins}</b>\n🚫 مسدود: <b>{banned}</b>\n🔗 رفرال‌ها: <b>{refs}</b>\n🆓 سلف فعال: <b>{active_self}</b>",
                parse_mode="HTML"
            )

        elif text == "👥 لیست کاربران":
            c.execute("SELECT user_id, first_name, coins, self_until, banned FROM users ORDER BY coins DESC LIMIT 50")
            rows = c.fetchall()
            if not rows:
                await update.message.reply_text("هیچ کاربری وجود نداره.")
                return
            msg = "👥 لیست کاربران (۵۰ نفر برتر):\n\n"
            for i, r in enumerate(rows, 1):
                self_status = "✅" if r[3] > time.time() else "❌"
                ban_status = "🚫" if r[4] else ""
                msg += f"{i}. {r[1] or 'نامعلوم'} (<code>{r[0]}</code>) {ban_status}\n💰 {r[2]} سکه | سلف: {self_status}\n\n"
            await update.message.reply_text(msg, parse_mode="HTML")

        elif text == "🎁 دادن سکه":
            context.user_data["admin_step"] = "give_coins"
            await update.message.reply_text("📝 آیدی عددی و تعداد سکه رو بفرست:\n\nفرمت: <code>آیدی|تعداد</code>\nمثال: <code>123456789|10</code>", parse_mode="HTML")

        elif text == "🆓 دادن سلف":
            context.user_data["admin_step"] = "give_self"
            await update.message.reply_text("📝 آیدی عددی و تعداد روز رو بفرست:\n\nفرمت: <code>آیدی|روز</code>\nمثال: <code>123456789|7</code>", parse_mode="HTML")

        elif text == "📢 ارسال همگانی":
            context.user_data["admin_step"] = "broadcast"
            await update.message.reply_text("📝 متن پیام رو بفرست تا برای همه ارسال بشه:")

        elif text == "🚫 مسدود کردن":
            context.user_data["admin_step"] = "ban"
            await update.message.reply_text("📝 آیدی عددی کاربر رو بفرست تا مسدود بشه:")

        elif text == "⚙️ تنظیمات":
            await update.message.reply_text(
                f"⚙️ تنظیمات:\n\n📢 کانال: <code>{get_setting('channel')}</code>\n💰 سکه رفرال: <b>{get_setting('ref_coins')}</b>\n\nبرای تغییر:\n• <code>channel|@new_channel</code>\n• <code>ref|5</code>",
                parse_mode="HTML"
            )

        elif text == "🔙 بازگشت":
            context.user_data["admin_step"] = None
            await update.message.reply_text("🔙 به پنل اصلی برگشتید.", reply_markup=admin_kb())

        else:
            step = context.user_data.get("admin_step")
            if step == "give_coins" and "|" in text:
                parts = text.split("|")
                try:
                    target_id = int(parts[0].strip())
                    amount = int(parts[1].strip())
                    add_coins(target_id, amount)
                    await update.message.reply_text(f"✅ {amount} سکه به کاربر <code>{target_id}</code> اضافه شد.", parse_mode="HTML")
                    try:
                        await context.bot.send_message(target_id, f"🎁 ادمین {amount} سکه به شما اضافه کرد!")
                    except Exception:
                        pass
                except Exception:
                    await update.message.reply_text("❌ فرمت اشتباه.")
                context.user_data["admin_step"] = None

            elif step == "give_self" and "|" in text:
                parts = text.split("|")
                try:
                    target_id = int(parts[0].strip())
                    days = int(parts[1].strip())
                    until = int(time.time()) + days * 86400
                    c.execute("UPDATE users SET self_until=? WHERE user_id=?", (until, target_id))
                    db.commit()
                    await update.message.reply_text(f"✅ {days} روز سلف به کاربر <code>{target_id}</code> داده شد.", parse_mode="HTML")
                except Exception:
                    await update.message.reply_text("❌ فرمت اشتباه.")
                context.user_data["admin_step"] = None

            elif step == "broadcast":
                c.execute("SELECT user_id FROM users WHERE banned=0")
                sent = 0
                for row in c.fetchall():
                    try:
                        await context.bot.send_message(row[0], text, parse_mode="HTML")
                        sent += 1
                        time.sleep(0.05)
                    except Exception:
                        pass
                await update.message.reply_text(f"✅ پیام به {sent} کاربر ارسال شد.")
                context.user_data["admin_step"] = None

            elif step == "ban":
                try:
                    target_id = int(text.strip())
                    c.execute("UPDATE users SET banned=1 WHERE user_id=?", (target_id,))
                    db.commit()
                    await update.message.reply_text(f"🚫 کاربر <code>{target_id}</code> مسدود شد.", parse_mode="HTML")
                except Exception:
                    await update.message.reply_text("❌ آیدی اشتباه.")
                context.user_data["admin_step"] = None

    else:
        await update.message.reply_text("❓ دستور نامعتبر. /start رو بزن.")

async def callback_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    if query.data == "check_member":
        if is_member(query.from_user.id):
            kb = admin_kb() if query.from_user.id == ADMIN_ID else main_kb()
            await query.edit_message_text("✅ عضویت تایید شد! خوش آمدید.")
            await context.bot.send_message(query.from_user.id, "از منوی زیر استفاده کن:", reply_markup=kb)
        else:
            await query.edit_message_text("❌ هنوز عضو کانال نشدید!")

# ===== وب‌سرور برای Render =====
class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b"Bot is running!")

def run_server():
    port = int(os.environ.get("PORT", 8080))
    server = HTTPServer(('0.0.0.0', port), Handler)
    server.serve_forever()

def main():
    threading.Thread(target=run_server, daemon=True).start()
    app = Application.builder().token(BOT_TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, text_handler))
    app.add_handler(CallbackQueryHandler(callback_handler))
    app.run_polling()

if __name__ == "__main__":
    main()
