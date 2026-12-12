# bot-wa-ai-starter

[![Powered by Ezkielyna API](https://ezkielyna.store/badge/powered-by-ezkielyna.svg)](https://ezkielyna.store/)

Starter open-source untuk **chatbot AI di Telegram dan WhatsApp** dalam Bahasa Indonesia. Cocok untuk CS toko online, info layanan, atau asisten pribadi. Kodenya kecil (±400 baris Python) supaya mudah dibaca dan diubah.

> English summary at the [bottom](#english).

**Fitur**
- Bot **Telegram** (long polling, tidak perlu server publik) dan bot **WhatsApp** lewat **WhatsApp Cloud API** dari Meta.
- **Ingatan pendek** per chat (default 6 tanya-jawab terakhir) dan perintah `reset`.
- **Info toko di satu file** ([`system_prompt.txt`](system_prompt.txt)): jam buka, produk, harga, aturan.
- **Batas biaya**: `MAX_TOKENS` per jawaban dan `DAILY_LIMIT_PER_USER` per pengguna per hari.
- Membaca **foto** (kalau modelnya bisa membaca gambar) dan, opsional, **voice note** (model speech-to-text).
- Kata kunci `admin` membalas dengan kontak admin manusia.
- Memakai **API apa pun yang kompatibel dengan OpenAI**. Default-nya [Ezkielyna API](https://ezkielyna.store) (`https://api.ezkielyna.store/v1`, model `deepseek-v4.1-flash`), tapi `AI_BASE_URL` dan `AI_MODEL` bisa diganti ke penyedia lain.

Tidak memakai library pihak ketiga yang mengendalikan WhatsApp Web (Baileys, whatsapp-web.js, dll.): cara itu melanggar ketentuan WhatsApp dan nomornya bisa diblokir.

## 1. Siapkan
Butuh Python 3.10+.

```bash
git clone https://github.com/EzkielynaGroup/bot-wa-ai-starter.git
cd bot-wa-ai-starter
python3 -m venv .venv && source .venv/bin/activate    # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env                                   # lalu isi .env
```

Isi `AI_API_KEY`. Dengan Ezkielyna API: beli API Credit di [ezkielyna.store/api-credit](https://ezkielyna.store/api-credit) (mulai $0.5, bayar QRIS/DANA/GoPay/USDT), tukarkan kodenya di menu **Wallet** di [api.ezkielyna.store](https://api.ezkielyna.store), lalu buat key di **API Keys**. Grup **Standard** sudah cukup untuk `deepseek-v4.1-flash`.

Lalu edit [`system_prompt.txt`](system_prompt.txt) dengan data tokomu.

## 2a. Bot Telegram
1. Chat **@BotFather** → `/newbot` → salin token ke `TELEGRAM_BOT_TOKEN`.
2. `python telegram_bot.py`
3. Buka bot kamu, kirim `/start`.

Bot jalan selama komputer/VPS menyala. Hanya untuk dirimu sendiri? Isi `ALLOWED_USER_IDS` dengan id Telegram kamu.

## 2b. Bot WhatsApp (Cloud API)
1. Buat app di [developers.facebook.com](https://developers.facebook.com) → tambahkan produk **WhatsApp**.
2. Isi `.env`: **access token** → `WA_TOKEN`, **Phone number ID** → `WA_PHONE_NUMBER_ID`, **App secret** (Settings → Basic) → `WA_APP_SECRET`, dan kata rahasia bebas → `WA_VERIFY_TOKEN`.
3. Jalankan `python whatsapp_bot.py` di server yang bisa diakses lewat HTTPS (VPS + domain, atau tunnel untuk uji coba).
4. Meta dashboard → WhatsApp → **Configuration → Webhook**: Callback URL `https://domain-kamu/webhook`, Verify token = `WA_VERIFY_TOKEN`, subscribe field **messages**.
5. Kirim pesan ke nomor bisnismu.

Catatan:
- Bot hanya membalas pesan masuk, jadi tetap di dalam jendela layanan pelanggan 24 jam WhatsApp. Pesan pertama dari bisnis ke pelanggan harus memakai template yang disetujui Meta (tidak dibuat oleh starter ini).
- Untuk produksi, pakai token permanen (System User) dan isi `WA_APP_SECRET` supaya webhook palsu ditolak.
- Versi Graph API diatur di `GRAPH_API_VERSION`. Cek versi yang masih berlaku di [changelog Graph API](https://developers.facebook.com/docs/graph-api/changelog).
- Dokumentasi: [WhatsApp Cloud API](https://developers.facebook.com/docs/whatsapp/cloud-api), [webhook](https://developers.facebook.com/docs/whatsapp/cloud-api/guides/set-up-webhooks).

## Setelan (`.env`)
| Setelan | Default | Keterangan |
|---|---|---|
| `AI_BASE_URL` | `https://api.ezkielyna.store/v1` | Base URL API yang kompatibel dengan OpenAI |
| `AI_MODEL` | `deepseek-v4.1-flash` | Model lain: [ezkielyna.store/models](https://ezkielyna.store/models) |
| `MAX_TOKENS` | `400` | Batas panjang (dan biaya) tiap jawaban |
| `HISTORY_TURNS` | `6` | Tanya-jawab yang diingat per chat |
| `DAILY_LIMIT_PER_USER` | `50` | Batas pesan per pengguna per hari (0 = tanpa batas) |
| `READ_IMAGES` | `1` | `0` kalau modelmu tidak bisa membaca gambar |
| `STT_MODEL` | kosong | Isi nama model speech-to-text untuk membaca voice note |
| `SYSTEM_PROMPT_FILE` | `system_prompt.txt` | Info toko dan aturan bot |
| `ADMIN_CONTACT` | kosong | Balasan untuk kata kunci `admin` |

Ingatan dan batas harian disimpan di memori proses: hilang saat bot di-restart. Untuk lebih dari satu server, pindahkan ke Redis atau database.

## Biaya
Ada dua tagihan terpisah:

1. **Biaya AI** (per token, dari saldo API). Contoh perkiraan dengan `deepseek-v4.1-flash` di Ezkielyna API (harga 11 Nov 2026: $0,04 per 1 juta token input, $0,16 output, kurs Rp16.000), memakai ukuran pesan rata-rata ±1.300 token input:

   | Pesan per hari | Jawaban panjang (±650 token) | Jawaban dibatasi (±150 token) |
   |---|---|---|
   | 100 | ±Rp6.700/bulan | ±Rp2.800/bulan |
   | 500 | ±Rp33.000/bulan | ±Rp14.000/bulan |
   | 1.000 | ±Rp67.000/bulan | ±Rp28.000/bulan |

   Ini perkiraan, bukan janji: biaya naik kalau `system_prompt.txt` panjang, `HISTORY_TURNS` besar, ada foto/voice note, atau kamu memilih model yang lebih mahal. Harga bisa berubah; angka live per model ada di [ezkielyna.store/harga-api-ai](https://ezkielyna.store/harga-api-ai) dan hitungan lengkap di [ezkielyna.store/biaya/bot-whatsapp-telegram](https://ezkielyna.store/biaya/bot-whatsapp-telegram). Setiap request tercatat di menu **Log** api.ezkielyna.store beserta token dan biayanya.
2. **Biaya platform**. Telegram tidak menagih bot. WhatsApp Cloud API ditagih oleh Meta sesuai [harga WhatsApp Business Platform](https://developers.facebook.com/docs/whatsapp/pricing), terpisah dari biaya AI.

Ditambah biaya server (VPS) kalau bot dijalankan di luar komputermu.

## Tes tanpa jaringan
```bash
python -m unittest discover -s tests -v
```
Tes memakai klien AI palsu: tidak butuh key, internet, atau paket tambahan.

## Struktur
| File | Isi |
|---|---|
| `bot_core.py` | setelan, ingatan, batas harian, panggilan AI, helper webhook WhatsApp |
| `telegram_bot.py` | bot Telegram (python-telegram-bot) |
| `whatsapp_bot.py` | webhook WhatsApp Cloud API (Flask) |
| `system_prompt.txt` | info toko dan aturan bot |
| `tests/` | unit test offline |

Panduan lengkap (Bahasa Indonesia): [ezkielyna.store/panduan/bot-whatsapp-ai](https://ezkielyna.store/panduan/bot-whatsapp-ai). Contoh kode lain: [EzkielynaGroup/ezkielyna-api-examples](https://github.com/EzkielynaGroup/ezkielyna-api-examples).

---

## English
A small open-source starter for an Indonesian-language AI chatbot on **Telegram** (long polling) and **WhatsApp** (Meta's WhatsApp Cloud API, no third-party WhatsApp Web automation libraries). It uses the OpenAI Python SDK with `AI_BASE_URL` from `.env`, so it works with any OpenAI-compatible API; the default is Ezkielyna API (`https://api.ezkielyna.store/v1`, model `deepseek-v4.1-flash`).

Features: short per-chat memory, shop info in `system_prompt.txt`, `MAX_TOKENS` and a per-user daily limit to cap cost, optional photo and voice-note input, webhook signature check and duplicate-delivery handling.

```bash
pip install -r requirements.txt && cp .env.example .env   # fill in AI_API_KEY and the bot tokens
python telegram_bot.py      # or: python whatsapp_bot.py
python -m unittest discover -s tests -v                   # offline tests, no key needed
```

AI cost is billed per token by your API provider; WhatsApp Cloud API conversation fees are billed separately by Meta. Telegram bots are free.

## License
MIT. Ezkielyna is an independent API gateway and is not affiliated with Meta, Telegram or the model vendors.
