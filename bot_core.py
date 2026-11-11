"""Shared logic for the Telegram and WhatsApp bots: settings, AI chat with short memory, limits.

Works with any OpenAI-compatible API (default: Ezkielyna API). Everything is set in .env.
This module imports no bot framework, so it can be tested without network or keys.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import os
import threading
import time
from collections import OrderedDict, defaultdict, deque
from pathlib import Path

HERE = Path(__file__).resolve().parent


def env_int(name: str, default: int) -> int:
    try:
        return int(os.getenv(name, str(default)))
    except ValueError:
        return default


class Settings:
    def __init__(self) -> None:
        self.api_key = os.getenv("AI_API_KEY", "")
        self.base_url = os.getenv("AI_BASE_URL", "https://api.ezkielyna.store/v1")
        self.model = os.getenv("AI_MODEL", "deepseek-v4.1-flash")
        self.max_tokens = env_int("MAX_TOKENS", 400)            # upper limit per answer = upper limit of cost per answer
        self.history_turns = env_int("HISTORY_TURNS", 6)        # question+answer pairs remembered per chat
        self.daily_limit = env_int("DAILY_LIMIT_PER_USER", 50)  # 0 = no limit
        self.read_images = os.getenv("READ_IMAGES", "1") == "1"  # needs a model that reads images
        self.stt_model = os.getenv("STT_MODEL", "")             # e.g. whisper-large-v3; empty = voice notes off
        self.prompt_file = os.getenv("SYSTEM_PROMPT_FILE", str(HERE / "system_prompt.txt"))
        self.admin_contact = os.getenv("ADMIN_CONTACT", "")


def load_system_prompt(path: str) -> str:
    p = Path(path)
    if not p.is_file():
        return "Kamu asisten yang ramah dan ringkas. Jawab dalam bahasa yang dipakai pengguna."
    lines = [ln for ln in p.read_text(encoding="utf-8").splitlines() if not ln.lstrip().startswith("#")]
    return "\n".join(lines).strip()


class DailyLimit:
    """Counts messages per user per day (resets at local midnight)."""

    def __init__(self, limit: int) -> None:
        self.limit, self.day, self.count = limit, time.strftime("%Y-%m-%d"), defaultdict(int)
        self.lock = threading.Lock()

    def allow(self, user_id: str) -> bool:
        if self.limit <= 0:
            return True
        with self.lock:
            today = time.strftime("%Y-%m-%d")
            if today != self.day:
                self.day, self.count = today, defaultdict(int)
            if self.count[user_id] >= self.limit:
                return False
            self.count[user_id] += 1
            return True


class AIChat:
    def __init__(self, settings: Settings | None = None, client=None) -> None:
        self.s = settings or Settings()
        if client is None:
            if not self.s.api_key:
                raise RuntimeError("AI_API_KEY belum diisi (lihat .env.example)")
            from openai import OpenAI  # imported here so tests can run without the package
            client = OpenAI(api_key=self.s.api_key, base_url=self.s.base_url, timeout=90, max_retries=1)
        self.client = client
        self.system_prompt = load_system_prompt(self.s.prompt_file)
        self.history: dict[str, deque] = defaultdict(lambda: deque(maxlen=self.s.history_turns * 2))
        self.limit = DailyLimit(self.s.daily_limit)
        self.lock = threading.Lock()

    def reset(self, chat_id: str) -> None:
        with self.lock:
            self.history.pop(chat_id, None)

    def chat(self, chat_id: str, text: str, image: bytes | None = None, image_mime: str = "image/jpeg") -> str:
        """Answer `text` (optionally about a photo) and remember the turn for this chat."""
        if not self.limit.allow(chat_id):
            return "Batas pesan hari ini sudah tercapai. Coba lagi besok ya."
        text = (text or "").strip()
        if image is not None and not self.s.read_images:
            return "Maaf, bot ini belum bisa membaca foto. Silakan tulis pertanyaannya."
        content: str | list = text or "Halo"
        if image is not None:
            url = f"data:{image_mime};base64,{base64.b64encode(image).decode()}"
            content = [{"type": "text", "text": text or "Apa isi foto ini?"},
                       {"type": "image_url", "image_url": {"url": url}}]
        with self.lock:
            past = list(self.history[chat_id])
        messages = [{"role": "system", "content": self.system_prompt}, *past, {"role": "user", "content": content}]
        r = self.client.chat.completions.create(model=self.s.model, messages=messages, max_tokens=self.s.max_tokens)
        answer = (r.choices[0].message.content or "").strip() or "Maaf, belum ada jawaban. Coba kirim ulang ya."
        with self.lock:  # remember text only: photos are not sent again on later turns (cheaper)
            self.history[chat_id].append({"role": "user", "content": text or "[foto]"})
            self.history[chat_id].append({"role": "assistant", "content": answer})
        return answer

    def transcribe(self, audio: bytes, filename: str = "voice.ogg") -> str:
        """Voice note -> text. Returns '' when STT_MODEL is not set."""
        if not self.s.stt_model:
            return ""
        r = self.client.audio.transcriptions.create(model=self.s.stt_model, file=(filename, audio))
        return (getattr(r, "text", "") or "").strip()


def is_admin_request(text: str) -> bool:
    return (text or "").strip().lower() in ("admin", "/admin", "cs", "manusia")


# ---------- WhatsApp Cloud API helpers ----------
def valid_signature(app_secret: str, body: bytes, header: str) -> bool:
    """Checks Meta's X-Hub-Signature-256 header (HMAC-SHA256 of the raw body with the app secret)."""
    if not app_secret:
        return True  # not configured: accept (set WA_APP_SECRET in production)
    good = "sha256=" + hmac.new(app_secret.encode(), body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(header or "", good)


def incoming_messages(payload: dict) -> list[dict]:
    """Returns the user messages inside a WhatsApp webhook payload (status updates are ignored)."""
    out = []
    for entry in payload.get("entry", []) or []:
        for change in entry.get("changes", []) or []:
            out.extend(change.get("value", {}).get("messages", []) or [])
    return out


class Seen:
    """Remembers recent message ids: WhatsApp can deliver the same webhook more than once."""

    def __init__(self, size: int = 5000) -> None:
        self.ids: OrderedDict[str, None] = OrderedDict()
        self.size, self.lock = size, threading.Lock()

    def first_time(self, msg_id: str) -> bool:
        with self.lock:
            if not msg_id or msg_id in self.ids:
                return False
            self.ids[msg_id] = None
            while len(self.ids) > self.size:
                self.ids.popitem(last=False)
            return True
