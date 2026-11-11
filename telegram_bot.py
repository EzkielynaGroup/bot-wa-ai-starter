"""Telegram AI chatbot (long polling: no public server needed).

Run:  pip install -r requirements.txt  &&  python telegram_bot.py
Needs TELEGRAM_BOT_TOKEN (from @BotFather) and AI_API_KEY in .env.
"""
from __future__ import annotations

import asyncio
import logging
import os

from dotenv import load_dotenv

load_dotenv()

from telegram import Update  # noqa: E402
from telegram.ext import Application, CommandHandler, ContextTypes, MessageHandler, filters  # noqa: E402

from bot_core import AIChat, is_admin_request  # noqa: E402

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
logging.getLogger("httpx").setLevel(logging.WARNING)  # the default INFO log prints the bot token in URLs
log = logging.getLogger("telegram-bot")
ALLOWED = {x.strip() for x in os.getenv("ALLOWED_USER_IDS", "").split(",") if x.strip()}  # empty = everyone
ai: AIChat | None = None


def allowed(update: Update) -> bool:
    return not ALLOWED or str(update.effective_user.id) in ALLOWED


def chat_key(update: Update) -> str:
    return f"tg:{update.effective_chat.id}"


async def reply_ai(update: Update, text: str, image: bytes | None = None) -> None:
    await update.message.chat.send_action("typing")
    try:
        # the OpenAI client blocks; run it in a thread so other chats keep getting answers
        answer = await asyncio.to_thread(ai.chat, chat_key(update), text, image)
    except Exception:
        log.exception("AI call failed")
        answer = "Ada gangguan sebentar, coba lagi ya."
    await update.message.reply_text(answer[:4000])


async def start(update: Update, _ctx: ContextTypes.DEFAULT_TYPE) -> None:
    await update.message.reply_text("Halo! Silakan tulis pertanyaanmu.\n/reset untuk mulai percakapan baru\n/admin untuk menghubungi admin")


async def reset(update: Update, _ctx: ContextTypes.DEFAULT_TYPE) -> None:
    ai.reset(chat_key(update))
    await update.message.reply_text("Percakapan baru dimulai.")


async def admin(update: Update, _ctx: ContextTypes.DEFAULT_TYPE) -> None:
    await update.message.reply_text(ai.s.admin_contact or "Admin akan segera membalas.")


async def on_text(update: Update, ctx: ContextTypes.DEFAULT_TYPE) -> None:
    if not allowed(update):
        return
    if is_admin_request(update.message.text):
        await admin(update, ctx)
        return
    await reply_ai(update, update.message.text)


async def on_photo(update: Update, ctx: ContextTypes.DEFAULT_TYPE) -> None:
    if not allowed(update):
        return
    f = await ctx.bot.get_file(update.message.photo[-1].file_id)
    await reply_ai(update, update.message.caption or "", bytes(await f.download_as_bytearray()))


async def on_voice(update: Update, ctx: ContextTypes.DEFAULT_TYPE) -> None:
    if not allowed(update):
        return
    if not ai.s.stt_model:
        await update.message.reply_text("Maaf, voice note belum didukung. Silakan ketik pesannya.")
        return
    f = await ctx.bot.get_file((update.message.voice or update.message.audio).file_id)
    try:
        text = await asyncio.to_thread(ai.transcribe, bytes(await f.download_as_bytearray()), "voice.ogg")
    except Exception:
        log.exception("transcription failed")
        text = ""
    if not text:
        await update.message.reply_text("Maaf, suaranya kurang jelas. Coba ketik pesannya ya.")
        return
    await reply_ai(update, text)


def build_app(token: str) -> Application:
    app = Application.builder().token(token).concurrent_updates(True).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("reset", reset))
    app.add_handler(CommandHandler("admin", admin))
    app.add_handler(MessageHandler(filters.PHOTO, on_photo))
    app.add_handler(MessageHandler(filters.VOICE | filters.AUDIO, on_voice))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, on_text))
    return app


def main() -> None:
    global ai
    token = os.getenv("TELEGRAM_BOT_TOKEN")
    if not token:
        raise SystemExit("TELEGRAM_BOT_TOKEN belum diisi di .env")
    ai = AIChat()
    log.info("bot jalan dengan model %s di %s", ai.s.model, ai.s.base_url)
    build_app(token).run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == "__main__":
    main()
