# WINK_BOT

## 1. Syarat Sistem
- Python 3.10+

## 2. Cara Install
Jalankan perintah berikut di dalam folder bot ini:

```bash
# Buat virtual environment (disarankan)
python -m venv venv

# Aktifkan venv:
# Windows (CMD/PowerShell): venv\Scripts\activate
# Linux / VPS:            source venv/bin/activate

pip install -r requirements.txt
```

## 3. Isi File `.env`
Buka file `.env` lalu isi:
- `BOT_TOKEN`: Token dari `@BotFather`
- `OWNER_ID`: ID Telegram angka dari `@userinfobot`
- `PROXY_URL`: Format `http://username:password@host:port` (contoh: DataImpulse)
- `TWOCAPTCHA_API_KEY` / `CAPSOLVER_API_KEY`: Ambil di `2captcha.com` / `capsolver.com`
- `EMAILQU_API_KEY`: Ambil di `emailqu.com`

## 4. Jalankan Bot
```bash
python bot.py
```

*(Catatan: Jika di Windows muncul `python is not recognized`, gunakan `py bot.py` atau pastikan Python sudah ditambahkan ke PATH saat install).*
