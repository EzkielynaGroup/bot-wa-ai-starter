"""WhatsApp AI chatbot on the WhatsApp Cloud API (Meta's API for businesses).

Only the Cloud API is used: libraries that drive WhatsApp Web break WhatsApp's terms and can get the number banned.
Run:  pip install -r requirements.txt  &&  python whatsapp_bot.py
Then expose the port over HTTPS (VPS + domain, or a tunnel for testing) and set https://<host>/webhook
as the callback URL in the Meta app dashboard (WhatsApp > Configuration), subscribed to the "messages" field.
"""
from __future__ import annotations

import logging
import os
from concurrent.futures import ThreadPoolExecutor

import requests
from dotenv import load_dotenv
from flask import Flask, abort, request

load_dotenv()
from bot_core import AIChat, Seen, incoming_messages, is_admin_request, valid_signature  # noqa: E402

GRAPH = f"https://graph.facebook.com/{os.getenv('GRAPH_API_VERSION', 'v23.0')}"
WA_TOKEN = os.getenv("WA_TOKEN", "")
PHONE_ID = os.getenv("WA_PHONE_NUMBER_ID", "")
VERIFY_TOKEN = os.getenv("WA_VERIFY_TOKEN", "")
APP_SECRET = os.getenv("WA_APP_SECRET", "")

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("whatsapp-bot")
app = Flask(__name__)
seen = Seen()
pool = ThreadPoolExecutor(max_workers=int(os.getenv("WORKERS", "8")))  # answers run here; Meta wants a fast 200
_ai: AIChat | None = None


def get_ai() -> AIChat:
    global _ai
    if _ai is None:
        _ai = AIChat()
    return _ai


def auth() -> dict:
    return {"Authorization": f"Bearer {WA_TOKEN}"}


def send_text(to: str, text: str) -> None:
    r = requests.post(f"{GRAPH}/{PHONE_ID}/messages", headers=auth(), timeout=30,
                      json={"messaging_product": "whatsapp", "to": to, "type": "text", "text": {"body": text[:4000]}})
    if r.status_code >= 400:
        log.warning("send failed %s: %s", r.status_code, r.text[:300])


def download_media(media_id: str) -> tuple[bytes, str]:
    meta = requests.get(f"{GRAPH}/{media_id}", headers=auth(), timeout=30).json()
    data = requests.get(meta["url"], headers=auth(), timeout=60).content
    return data, meta.get("mime_type", "application/octet-stream")


def handle(msg: dict) -> None:
    sender, kind = msg["from"], msg.get("type")
    bot = get_ai()
    chat_id = f"wa:{sender}"
    try:
        if kind == "text":
            text = msg["text"]["body"].strip()
            if text.lower() in ("reset", "/reset"):
                bot.reset(chat_id)
                send_text(sender, "Percakapan baru dimulai.")
            elif is_admin_request(text):
                send_text(sender, bot.s.admin_contact or "Admin akan segera membalas.")
            else:
                send_text(sender, bot.chat(chat_id, text))
        elif kind == "image":
            data, mime = download_media(msg["image"]["id"])
            send_text(sender, bot.chat(chat_id, msg["image"].get("caption", ""), data, mime))
        elif kind == "audio" and bot.s.stt_model:  # voice notes arrive as audio/ogg
            data, _mime = download_media(msg["audio"]["id"])
            text = bot.transcribe(data, "voice.ogg")
            send_text(sender, bot.chat(chat_id, text) if text else "Maaf, suaranya kurang jelas. Coba ketik pesannya ya.")
        else:
            send_text(sender, "Maaf, saat ini saya hanya bisa membaca pesan teks dan foto.")
    except Exception:
        log.exception("handle failed")
        send_text(sender, "Ada gangguan sebentar, coba lagi ya.")


@app.get("/webhook")
def verify():
    if VERIFY_TOKEN and request.args.get("hub.mode") == "subscribe" and request.args.get("hub.verify_token") == VERIFY_TOKEN:
        return request.args.get("hub.challenge", "")
    abort(403)


@app.post("/webhook")
def webhook():
    if not valid_signature(APP_SECRET, request.get_data(), request.headers.get("X-Hub-Signature-256", "")):
        abort(403)
    for msg in incoming_messages(request.get_json(silent=True) or {}):
        if seen.first_time(msg.get("id", "")):
            pool.submit(handle, msg)
    return "ok"


@app.get("/")
def health():
    return "ok"


if __name__ == "__main__":
    missing = [k for k in ("WA_TOKEN", "WA_PHONE_NUMBER_ID", "WA_VERIFY_TOKEN", "AI_API_KEY") if not os.getenv(k)]
    if missing:
        raise SystemExit("Belum diisi di .env: " + ", ".join(missing))
    if not APP_SECRET:
        log.warning("WA_APP_SECRET kosong: tanda tangan webhook tidak dicek. Isi untuk produksi.")
    app.run(host="0.0.0.0", port=int(os.getenv("PORT", "8000")))
