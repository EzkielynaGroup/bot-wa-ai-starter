"""Offline tests: fake AI client, no network, no key, no extra packages (only the standard library)."""
import hashlib
import hmac
import os
import sys
import tempfile
import unittest
from types import SimpleNamespace

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import bot_core  # noqa: E402


class FakeCompletions:
    def __init__(self):
        self.calls = []

    def create(self, **kw):
        self.calls.append(kw)
        msg = SimpleNamespace(content=f"jawaban {len(self.calls)}")
        return SimpleNamespace(choices=[SimpleNamespace(message=msg)])


class FakeClient:
    def __init__(self):
        self.chat = SimpleNamespace(completions=FakeCompletions())
        self.audio = SimpleNamespace(transcriptions=SimpleNamespace(create=lambda **kw: SimpleNamespace(text=" halo ")))


def make(**env):
    old = {k: os.environ.get(k) for k in env}
    os.environ.update({k: str(v) for k, v in env.items()})
    try:
        s = bot_core.Settings()
    finally:
        for k, v in old.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
    client = FakeClient()
    return bot_core.AIChat(s, client), client.chat.completions


class ChatTests(unittest.TestCase):
    def test_defaults_point_to_openai_compatible_api(self):
        s = bot_core.Settings()
        self.assertTrue(s.base_url.endswith("/v1"))
        self.assertEqual(s.model, os.getenv("AI_MODEL", "deepseek-v4.1-flash"))

    def test_missing_key_raises_without_network(self):
        s = bot_core.Settings()
        s.api_key = ""
        with self.assertRaises(RuntimeError):
            bot_core.AIChat(s)

    def test_memory_is_short_and_per_chat(self):
        ai, calls = make(HISTORY_TURNS=2, DAILY_LIMIT_PER_USER=0)
        for i in range(4):
            ai.chat("a", f"q{i}")
        ai.chat("b", "lain")
        last_a = calls.calls[3]["messages"]
        self.assertEqual(last_a[0]["role"], "system")
        self.assertEqual(len(last_a), 1 + 2 * 2 + 1)          # system + 2 pairs + new question
        self.assertEqual(last_a[1]["content"], "q1")           # q0 forgotten
        self.assertEqual(len(calls.calls[4]["messages"]), 2)   # chat b starts fresh

    def test_max_tokens_and_model_are_sent(self):
        ai, calls = make(MAX_TOKENS=123, AI_MODEL="model-x")
        ai.chat("a", "halo")
        self.assertEqual(calls.calls[0]["max_tokens"], 123)
        self.assertEqual(calls.calls[0]["model"], "model-x")

    def test_reset(self):
        ai, calls = make()
        ai.chat("a", "satu")
        ai.reset("a")
        ai.chat("a", "dua")
        self.assertEqual(len(calls.calls[1]["messages"]), 2)

    def test_daily_limit(self):
        ai, calls = make(DAILY_LIMIT_PER_USER=2)
        answers = [ai.chat("a", "x") for _ in range(3)]
        self.assertIn("Batas", answers[2])
        self.assertEqual(len(calls.calls), 2)

    def test_photo_is_sent_once_then_remembered_as_text(self):
        ai, calls = make(READ_IMAGES=1)
        ai.chat("a", "ini apa?", b"\x89PNG", "image/png")
        content = calls.calls[0]["messages"][-1]["content"]
        self.assertEqual(content[1]["type"], "image_url")
        self.assertTrue(content[1]["image_url"]["url"].startswith("data:image/png;base64,"))
        ai.chat("a", "lagi")
        self.assertEqual(calls.calls[1]["messages"][1]["content"], "ini apa?")

    def test_photo_refused_when_disabled(self):
        ai, calls = make(READ_IMAGES=0)
        self.assertIn("foto", ai.chat("a", "", b"x"))
        self.assertEqual(calls.calls, [])

    def test_voice_off_without_stt_model(self):
        ai, _ = make(STT_MODEL="")
        self.assertEqual(ai.transcribe(b"ogg"), "")
        ai2, _ = make(STT_MODEL="whisper-large-v3")
        self.assertEqual(ai2.transcribe(b"ogg"), "halo")

    def test_system_prompt_file_skips_comment_lines(self):
        with tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False, encoding="utf-8") as f:
            f.write("# catatan\nKamu CS Toko A.\n  # juga catatan\nJam buka 9-5.\n")
        try:
            self.assertEqual(bot_core.load_system_prompt(f.name), "Kamu CS Toko A.\nJam buka 9-5.")
        finally:
            os.unlink(f.name)
        self.assertIn("asisten", bot_core.load_system_prompt("/tidak/ada.txt"))

    def test_bundled_prompt_loads(self):
        text = bot_core.load_system_prompt(str(bot_core.HERE / "system_prompt.txt"))
        self.assertIn("Toko Contoh", text)
        self.assertNotIn("#", text.splitlines()[0])

    def test_admin_keyword(self):
        self.assertTrue(bot_core.is_admin_request(" Admin "))
        self.assertFalse(bot_core.is_admin_request("admin kapan buka?"))


class WhatsAppHelperTests(unittest.TestCase):
    def test_signature(self):
        body = b'{"entry":[]}'
        sig = "sha256=" + hmac.new(b"rahasia", body, hashlib.sha256).hexdigest()
        self.assertTrue(bot_core.valid_signature("rahasia", body, sig))
        self.assertFalse(bot_core.valid_signature("rahasia", body, "sha256=salah"))
        self.assertFalse(bot_core.valid_signature("rahasia", body, ""))
        self.assertTrue(bot_core.valid_signature("", body, ""))  # not configured

    def test_incoming_messages_ignores_status_updates(self):
        payload = {"entry": [{"changes": [
            {"value": {"messages": [{"id": "m1", "from": "62811", "type": "text", "text": {"body": "hai"}}]}},
            {"value": {"statuses": [{"id": "m0", "status": "delivered"}]}},
        ]}]}
        msgs = bot_core.incoming_messages(payload)
        self.assertEqual([m["id"] for m in msgs], ["m1"])
        self.assertEqual(bot_core.incoming_messages({}), [])

    def test_duplicate_delivery_answered_once(self):
        seen = bot_core.Seen(size=2)
        self.assertTrue(seen.first_time("a"))
        self.assertFalse(seen.first_time("a"))
        seen.first_time("b"); seen.first_time("c")   # "a" falls out of the window
        self.assertTrue(seen.first_time("a"))
        self.assertFalse(seen.first_time(""))


if __name__ == "__main__":
    unittest.main()
