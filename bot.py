import os
from dotenv import load_dotenv
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
load_dotenv(os.path.join(BASE_DIR, ".env"), override=(os.getenv("IS_TENANT") != "true"))
import re
"""
WINK AUTO CREATE & CHECKER SUBS - TELEGRAM BOT
Developer: t.me/Drosek
Framework: aiogram 3.x
Features:
- Pure API Wink account creation & subscription checking
- Persistent SQLite database (WAL mode)
- Multi-user support with Owner/Admin controls
- Styled inline keyboard buttons (primary, success, danger)
- Strict emoji-free design (clean typography)
- 2-column grid format for main and admin menus
"""
import os
import sys
import time
import asyncio
import logging
from datetime import datetime
from dotenv import load_dotenv

from aiogram import Bot, Dispatcher, F, types
from aiogram.filters import Command, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import BufferedInputFile, CallbackQuery, Message

# Local modules
import database

def get_effective_config(user_id: int):
    user_cfg = database.get_user_config(user_id) or {}
    use_proxy_env = os.getenv("USE_PROXY", "true").lower() == "true"
    env_proxy = (os.getenv("PROXY_URL") or "").strip() if use_proxy_env else ""
    env_capsolver = os.getenv("CAPSOLVER_API_KEY") or ""
    env_twocaptcha = os.getenv("TWOCAPTCHA_API_KEY") or ""

    user_proxy = (user_cfg.get("proxy") or "").strip()
    base_proxy = user_proxy if user_proxy else (env_proxy if env_proxy else None)
    if base_proxy and "ipnon.com" in base_proxy:
        effective_proxy = make_sticky_proxy(base_proxy, ttl_minutes=30)
    else:
        effective_proxy = base_proxy
    user_key = user_cfg.get("captcha_key")
    user_prov = (user_cfg.get("captcha_provider") or "capsolver").lower()

    if user_key:
        effective_prov = user_prov
        effective_key = user_key
    else:
        if env_twocaptcha:
            effective_prov = "2captcha"
            effective_key = env_twocaptcha
        elif env_capsolver:
            effective_prov = "capsolver"
            effective_key = env_capsolver
        else:
            effective_prov = "capsolver"
            effective_key = ""

    return {
        "proxy": effective_proxy,
        "captcha_provider": effective_prov,
        "captcha_key": effective_key,
        "default_password": user_cfg.get("default_password") or None
    }

import keyboards
import tenant_handler
from apisignup import create_single_account_direct
from checker import check_account_login_and_vip
from proxy_manager import make_sticky_proxy, init_proxies, test_single_proxy, normalize_proxy
from user_config_helper import mask_key, mask_proxy, normalize_proxy as norm_proxy, test_captcha_key, test_proxy_connection

BOT_NAME = "Wink"
HAS_CAPTCHA = True

# Setup base directory and environment
BASE_DIR = os.path.dirname(os.path.abspath(__file__))

BOT_TOKEN = os.getenv("BOT_TOKEN", "")
OWNER_ID = int(os.getenv("OWNER_ID", "0"))
PROXIES_FILE = os.path.join(BASE_DIR, "proxies.txt")

# Logging setup
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - [%(levelname)s] - %(name)s - %(message)s",
    handlers=[logging.StreamHandler(sys.stdout)]
)
logger = logging.getLogger("WinkBot")

# Bot and Dispatcher setup
bot = Bot(token=BOT_TOKEN) if BOT_TOKEN else None
storage = MemoryStorage()
dp = Dispatcher(storage=storage)


# Approval gate: user baru harus disetujui admin
import approval
approval.install(dp, database)

# Initialize database on startup
database.init_db()

# Active tasks registry for real-time cancellation: {user_id: {"cancel": False}}
active_tasks: dict[int, dict] = {}


# ─────────────────────────────────────────────────────────────────
# FSM STATES
# ─────────────────────────────────────────────────────────────────
class UserConfigState(StatesGroup):
    waiting_captcha_provider = State()
    waiting_captcha_key = State()
    waiting_proxy = State()
    waiting_default_password = State()


class CreateState(StatesGroup):
    waiting_custom_count = State()
    waiting_custom_password = State()


class CheckState(StatesGroup):
    waiting_single_account = State()
    waiting_multi_accounts = State()


class AdminState(StatesGroup):
    waiting_broadcast_message = State()
    waiting_new_default_pwd = State()



# ─────────────────────────────────────────────────────────────────
# HELPER FUNCTIONS
# ─────────────────────────────────────────────────────────────────
def get_clean_profile_text(user_id: int, first_name: str, username: str) -> str:
    user_info = database.register_or_update_user(user_id, username, first_name)
    stats = database.get_user_stats(user_id)
    role_str = "ADMINISTRATOR" if user_info["role"] == "admin" else "PENGGUNA AKTIF"

    return (
        "====================================\n"
        "WINK AUTO CREATE & CHECKER SUBS\n"
        "Sistem Otomasi Pendaftaran & Checker Akun Wink\n"
        "====================================\n"
        f"ID Pengguna    : {user_id}\n"
        f"Nama           : {first_name}\n"
        f"Peran Akun     : {role_str}\n"
        f"Total Terbuat  : {stats['total_created']} Akun\n"
        f"Total Dicek    : {stats['total_checked']} Akun (VIP: {stats['total_vip_found']})\n"
        "====================================\n"
        "Silakan pilih menu layanan di bawah ini:"
    )


# ─────────────────────────────────────────────────────────────────
# COMMAND HANDLERS
# ─────────────────────────────────────────────────────────────────
@dp.message(CommandStart())
@dp.message(Command("menu"))
async def handle_start_command(message: Message, state: FSMContext):
    await state.clear()
    user_id = message.from_user.id
    first_name = message.from_user.first_name or "Pengguna"
    username = message.from_user.username or ""

    is_admin = database.is_admin(user_id)
    text = get_clean_profile_text(user_id, first_name, username)
    markup = keyboards.main_menu_keyboard(is_admin_user=is_admin)

    await message.answer(text, reply_markup=markup)


# ─────────────────────────────────────────────────────────────────
# MAIN MENU CALLBACKS
# ─────────────────────────────────────────────────────────────────
@dp.callback_query(F.data == "btn_main_menu")
async def callback_main_menu(call: CallbackQuery, state: FSMContext):
    await state.clear()
    user_id = call.from_user.id
    first_name = call.from_user.first_name or "Pengguna"
    username = call.from_user.username or ""

    is_admin = database.is_admin(user_id)
    text = get_clean_profile_text(user_id, first_name, username)
    markup = keyboards.main_menu_keyboard(is_admin_user=is_admin)

    try:
        await call.message.edit_text(text, reply_markup=markup)
    except Exception:
        await call.message.answer(text, reply_markup=markup)
    await call.answer()


@dp.callback_query(F.data == "btn_my_status")
async def callback_my_status(call: CallbackQuery):
    user_id = call.from_user.id
    stats = database.get_user_stats(user_id)
    role_str = "ADMINISTRATOR" if stats["role"] == "admin" else "PENGGUNA"

    msg = (
        "====================================\n"
        "INFORMASI & STATISTIK AKUN ANDA\n"
        "====================================\n"
        f"ID Pengguna       : {user_id}\n"
        f"Nama              : {stats['first_name']}\n"
        f"Username          : @{stats['username'] if stats['username'] else 'Tidak ada'}\n"
        f"Status Akun       : {role_str}\n"
        f"Bergabung Sejak   : {stats['joined_at']}\n"
        "------------------------------------\n"
        f"Total Akun Dibuat : {stats['total_created']} Akun\n"
        f"Total Akun Dicek  : {stats['total_checked']} Akun\n"
        f"Total Akun VIP    : {stats['total_vip_found']} Akun\n"
        "===================================="
    )
    await call.message.edit_text(msg, reply_markup=keyboards.back_to_main_keyboard())
    await call.answer()


@dp.callback_query(F.data == "btn_guide")
async def callback_guide(call: CallbackQuery):
    guide_text = (
        "====================================\n"
        "PANDUAN PENGGUNAAN BOT MEITU\n"
        "====================================\n"
        "1. BUAT 1 AKUN (AUTO CREATE)\n"
        "- Sistem akan menghasilkan email sementara via EmailQu.\n"
        "- Meminta kode OTP secara otomatis.\n"
        "- Mendaftarkan akun ke Wink API secara resmi.\n"
        "- Mengatur password default permanen (Masuk@12345).\n"
        "- Akun langsung siap digunakan untuk login di aplikasi Wink.\n\n"
        "2. BUAT MULTI AKUN\n"
        "- Membuat beberapa akun secara berurutan.\n"
        "- Setelah selesai, daftar akun dapat diunduh langsung dalam format .txt.\n\n"
        "3. CEK 1 / MULTI AKUN (SUBS CHECKER)\n"
        "- Memvalidasi apakah akun berstatus LIVE atau DIE.\n"
        "- Memeriksa status VIP/Subscription beserta tanggal kedaluwarsa.\n"
        "- Format input: email:password atau email|password.\n\n"
        "4. KEAMANAN & DATABASE\n"
        "- Seluruh riwayat akun yang Anda buat tersimpan aman di database permanen.\n"
        "===================================="
    )
    await call.message.edit_text(guide_text, reply_markup=keyboards.back_to_main_keyboard())
    await call.answer()


@dp.callback_query(F.data == "btn_contact_admin")
async def callback_contact_admin(call: CallbackQuery):
    text = (
        "====================================\n"
        "PUSAT BANTUAN & KONTAK ADMIN\n"
        "====================================\n"
        "Jika Anda mengalami kendala teknis atau memerlukan bantuan, silakan hubungi:\n\n"
        f"ID Telegram Owner : {OWNER_ID}\n"
        "Developer         : @Drosek\n"
        "===================================="
    )
    await call.message.edit_text(text, reply_markup=keyboards.back_to_main_keyboard())
    await call.answer()


# ─────────────────────────────────────────────────────────────────
# HELPER: SAFE ASYNC MESSAGE EDITING
# ─────────────────────────────────────────────────────────────────
async def safe_edit_text(chat_id: int, message_id: int, text: str, reply_markup=None):
    try:
        await bot.edit_message_text(chat_id=chat_id, message_id=message_id, text=text, reply_markup=reply_markup)
    except Exception as e:
        err_msg = str(e)
        if "retry after" in err_msg.lower() or "flood" in err_msg.lower():
            m = re.search(r'(\d+)', err_msg)
            wait_sec = min(int(m.group(1)) if m else 3, 10)
            await asyncio.sleep(wait_sec)
            try:
                await bot.edit_message_text(chat_id=chat_id, message_id=message_id, text=text, reply_markup=reply_markup)
            except Exception:
                pass
        elif "is not modified" in err_msg.lower():
            pass
        else:
            pass


# ─────────────────────────────────────────────────────────────────
# ACCOUNT CREATION & CANCEL HANDLERS
# ─────────────────────────────────────────────────────────────────
@dp.callback_query(F.data.startswith("btn_stop_task_"))
async def callback_stop_task(call: CallbackQuery):
    parts = call.data.split("_")
    try:
        target_user_id = int(parts[-1])
    except ValueError:
        return await call.answer("Data tombol tidak valid.", show_alert=True)

    caller_id = call.from_user.id
    if caller_id != target_user_id and not database.is_admin(caller_id):
        return await call.answer("Anda tidak berhak membatalkan proses pengguna lain.", show_alert=True)

    if target_user_id in active_tasks:
        active_tasks[target_user_id]["cancel"] = True
        await call.answer("Perintah STOP diterima! Menghentikan proses...", show_alert=False)
    else:
        await call.answer("Proses sudah selesai atau tidak ada proses aktif.", show_alert=True)


@dp.callback_query(F.data == "btn_create_single")
async def callback_create_single_menu(call: CallbackQuery, state: FSMContext):
    await state.clear()
    user_id = call.from_user.id
    if user_id in active_tasks:
        return await call.answer("Anda masih memiliki proses pendaftaran yang sedang berjalan!", show_alert=True)

    default_pwd = database.get_default_password()
    text = (
        "====================================\n"
        "PILIHAN PASSWORD (1 AKUN)\n"
        "====================================\n"
        "Pilih jenis password untuk akun Wink:\n\n"
        f"- Default : {default_pwd}\n"
        "- Kustom  : Ketik password sendiri (min. 8 karakter)\n"
        "===================================="
    )
    await call.message.edit_text(text, reply_markup=keyboards.password_choice_keyboard("single", 1, default_pwd))
    await call.answer()


@dp.callback_query(F.data == "btn_create_multi")
async def callback_create_multi_menu(call: CallbackQuery, state: FSMContext):
    await state.clear()
    user_id = call.from_user.id
    if user_id in active_tasks:
        return await call.answer("Anda masih memiliki proses yang sedang berjalan!", show_alert=True)

    text = (
        "====================================\n"
        "PEMBUATAN BANYAK AKUN (BATCH CREATE)\n"
        "====================================\n"
        "Pilih jumlah akun yang ingin dibuat secara otomatis:\n"
        "(Setiap akun dibuat dengan jeda cooldown anti rate-limit)"
    )
    await call.message.edit_text(text, reply_markup=keyboards.multi_create_keyboard())
    await call.answer()


@dp.callback_query(F.data.startswith("create_batch_"))
async def callback_handle_batch_choice(call: CallbackQuery, state: FSMContext):
    data = call.data
    await call.answer()

    if data == "create_batch_custom":
        await state.set_state(CreateState.waiting_custom_count)
        text = (
            "====================================\n"
            "INPUT JUMLAH KUSTOM\n"
            "====================================\n"
            "Silakan ketikkan jumlah akun yang ingin dibuat (1 - 20):\n"
            "Contoh: 4"
        )
        await call.message.edit_text(text, reply_markup=keyboards.cancel_keyboard("btn_create_multi"))
        return

    count_str = data.replace("create_batch_", "")
    if count_str.isdigit():
        count = int(count_str)
        default_pwd = database.get_default_password()
        text = (
            "====================================\n"
            f"PILIHAN PASSWORD ({count} AKUN)\n"
            "====================================\n"
            f"Pilih jenis password untuk {count} akun:\n\n"
            f"- Default : {default_pwd}\n"
            "- Kustom  : Ketik password sendiri untuk batch ini\n"
            "===================================="
        )
        await call.message.edit_text(text, reply_markup=keyboards.password_choice_keyboard("multi", count, default_pwd))


@dp.message(CreateState.waiting_custom_count)
async def handle_custom_batch_count(message: Message, state: FSMContext):
    text = message.text.strip()
    if not text.isdigit() or int(text) < 1:
        await message.answer(
            "Format tidak valid. Masukkan angka antara 1 dan 20:",
            reply_markup=keyboards.cancel_keyboard("btn_create_multi")
        )
        return

    count = int(text)
    if count > 20:
        await message.answer("Batas maksimal batch adalah 20 akun per tugas demi kestabilan.")
        count = 20

    await state.clear()
    default_pwd = database.get_default_password()
    prompt_text = (
        "====================================\n"
        f"PILIHAN PASSWORD ({count} AKUN)\n"
        "====================================\n"
        f"Pilih jenis password untuk {count} akun:\n\n"
        f"- Default : {default_pwd}\n"
        "- Kustom  : Ketik password sendiri untuk batch ini\n"
        "===================================="
    )
    await message.answer(prompt_text, reply_markup=keyboards.password_choice_keyboard("multi", count, default_pwd))


@dp.callback_query(F.data.startswith("pwd_def_"))
async def callback_pwd_default(call: CallbackQuery, state: FSMContext):
    await state.clear()
    parts = call.data.split("_")
    mode = parts[2]
    count = int(parts[3])
    await call.answer()

    if mode == "single":
        await execute_single_creation(call.message, call.from_user.id, custom_password=None)
    else:
        await execute_batch_creation(call.message, call.from_user.id, count, custom_password=None)


@dp.callback_query(F.data.startswith("pwd_cust_"))
async def callback_pwd_custom_prompt(call: CallbackQuery, state: FSMContext):
    parts = call.data.split("_")
    mode = parts[2]
    count = int(parts[3])

    await state.set_state(CreateState.waiting_custom_password)
    await state.update_data(mode=mode, count=count)

    text = (
        "====================================\n"
        "INPUT PASSWORD KUSTOM\n"
        "====================================\n"
        "Silakan ketik password yang Anda inginkan:\n"
        "- Minimal 8 karakter (maksimal 30 karakter)\n"
        "- Tidak boleh mengandung spasi\n"
        "- Contoh: Rahasia#2026 atau WinkPro123\n"
        "===================================="
    )
    target_action = "btn_create_single" if mode == "single" else "btn_create_multi"
    await call.message.edit_text(text, reply_markup=keyboards.cancel_keyboard(target_action))
    await call.answer()


@dp.message(CreateState.waiting_custom_password)
async def handle_custom_password_input(message: Message, state: FSMContext):
    pwd = message.text.strip()
    data = await state.get_data()
    mode = data.get("mode", "single")
    count = data.get("count", 1)

    if len(pwd) < 8 or len(pwd) > 30 or " " in pwd:
        target_action = "btn_create_single" if mode == "single" else "btn_create_multi"
        await message.answer(
            "Password tidak valid! Minimal 8 karakter, maksimal 30 karakter, dan tanpa spasi.\nSilakan ketik ulang password:",
            reply_markup=keyboards.cancel_keyboard(target_action)
        )
        return

    await state.clear()
    if mode == "single":
        await execute_single_creation(message, message.from_user.id, custom_password=pwd)
    else:
        await execute_batch_creation(message, message.from_user.id, count, custom_password=pwd)


async def execute_single_creation(message_or_target, user_id: int, custom_password: str = None):
    chat_id = message_or_target.chat.id
    if user_id in active_tasks:
        return await message_or_target.answer("Anda masih memiliki proses yang sedang berjalan!")

    eff_cfg = get_effective_config(user_id)
    user_proxy = eff_cfg.get("proxy") or None
    user_cap_prov = eff_cfg.get("captcha_provider") or "capsolver"
    user_cap_key = eff_cfg.get("captcha_key") or None

    active_tasks[user_id] = {"cancel": False}

    status_msg = await message_or_target.answer(
        "[PROSES] Memulai pendaftaran 1 akun Wink...\nMohon tunggu proses selesai (estimasi 25-40 detik).",
        reply_markup=keyboards.stop_task_keyboard(user_id)
    )
    status_msg_id = status_msg.message_id
    loop = asyncio.get_running_loop()

    def update_progress(text):
        if not active_tasks.get(user_id, {}).get("cancel"):
            asyncio.run_coroutine_threadsafe(
                safe_edit_text(chat_id, status_msg_id, f"[PROSES] {text}", reply_markup=keyboards.stop_task_keyboard(user_id)),
                loop
            )

    try:
        result = await asyncio.to_thread(
            create_single_account_direct,
            update_progress,
            custom_password,
            lambda: active_tasks.get(user_id, {}).get("cancel", False),
            user_proxy,
            user_cap_prov,
            user_cap_key
        )
    finally:
        active_tasks.pop(user_id, None)

    if result.get("cancelled"):
        res_text = (
            "====================================\n"
            "PROSES PEMBUATAN DIBATALKAN\n"
            "====================================\n"
            "Pendaftaran akun Wink berhasil dihentikan oleh pengguna.\n"
            "===================================="
        )
        buttons = [
            [
                types.InlineKeyboardButton(text="Buat Akun Lagi", callback_data="btn_create_single", style="primary"),
                types.InlineKeyboardButton(text="Menu Utama", callback_data="btn_main_menu", style="danger")
            ]
        ]
        markup = types.InlineKeyboardMarkup(inline_keyboard=buttons)
        await safe_edit_text(chat_id, status_msg_id, res_text, reply_markup=markup)
        return

    if result.get("success"):
        email = result["email"]
        password = result["password"]
        uid = result.get("uid", "N/A")

        # Record to database specifically for this user_id
        database.add_created_account(user_id, email, password, uid, "SUCCESS")

        res_text = (
            "====================================\n"
            "PENDAFTARAN AKUN MEITU BERHASIL\n"
            "====================================\n"
            f"Email     : {email}\n"
            f"Password  : {password}\n"
            f"UID       : {uid}\n"
            f"Waktu     : {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n"
            "------------------------------------\n"
            "Akun di atas siap digunakan login ke aplikasi Wink.\n"
            "Data akun telah tersimpan di riwayat Anda.\n"
            "===================================="
        )
        buttons = [
            [
                types.InlineKeyboardButton(text="Buat 1 Lagi", callback_data="btn_create_single", style="primary"),
                types.InlineKeyboardButton(text="Menu Utama", callback_data="btn_main_menu", style="danger")
            ]
        ]
        markup = types.InlineKeyboardMarkup(inline_keyboard=buttons)
        await safe_edit_text(chat_id, status_msg_id, res_text, reply_markup=markup)
    else:
        err = result.get("error", "Terjadi kesalahan pada server Wink.")
        fail_text = (
            "====================================\n"
            "PENDAFTARAN AKUN MEITU GAGAL\n"
            "====================================\n"
            f"Alasan : {err}\n"
            "------------------------------------\n"
            "Silakan ulangi beberapa saat lagi atau periksa kuota captcha/proxy.\n"
            "===================================="
        )
        buttons = [
            [
                types.InlineKeyboardButton(text="Coba Lagi", callback_data="btn_create_single", style="primary"),
                types.InlineKeyboardButton(text="Menu Utama", callback_data="btn_main_menu", style="danger")
            ]
        ]
        markup = types.InlineKeyboardMarkup(inline_keyboard=buttons)
        await safe_edit_text(chat_id, status_msg_id, fail_text, reply_markup=markup)


async def execute_batch_creation(message_or_target, user_id: int, total_count: int, custom_password: str = None):
    chat_id = message_or_target.chat.id
    if user_id in active_tasks:
        return await message_or_target.answer("Anda masih memiliki proses yang sedang berjalan!")

    eff_cfg = get_effective_config(user_id)
    user_proxy = eff_cfg.get("proxy") or None
    user_cap_prov = eff_cfg.get("captcha_provider") or "capsolver"
    user_cap_key = eff_cfg.get("captcha_key") or None

    active_tasks[user_id] = {"cancel": False}

    status_msg = await message_or_target.answer(
        f"[PROSES BATCH] Memulai pembuatan {total_count} akun Wink...\nMohon tunggu tugas berjalan.",
        reply_markup=keyboards.stop_task_keyboard(user_id)
    )
    status_msg_id = status_msg.message_id

    created_list = []
    failed_count = 0
    was_cancelled = False
    loop = asyncio.get_running_loop()

    try:
        for i in range(1, total_count + 1):
            if active_tasks.get(user_id, {}).get("cancel"):
                was_cancelled = True
                break

            def make_progress_cb(step_num):
                return lambda t: asyncio.run_coroutine_threadsafe(
                    safe_edit_text(chat_id, status_msg_id, f"[PROSES {step_num}/{total_count}] {t}", reply_markup=keyboards.stop_task_keyboard(user_id)),
                    loop
                )

            res = await asyncio.to_thread(
                create_single_account_direct,
                make_progress_cb(i),
                custom_password,
                lambda: active_tasks.get(user_id, {}).get("cancel", False),
                user_proxy,
                user_cap_prov,
                user_cap_key
            )

            if res.get("cancelled"):
                was_cancelled = True
                break

            if res.get("success"):
                email = res["email"]
                pwd = res["password"]
                uid = res.get("uid", "N/A")
                database.add_created_account(user_id, email, pwd, uid, "SUCCESS")
                created_list.append(f"{email}:{pwd}")
                await safe_edit_text(chat_id, status_msg_id, f"[BERHASIL {i}/{total_count}] {email}:{pwd}", reply_markup=keyboards.stop_task_keyboard(user_id))
            else:
                failed_count += 1
                await safe_edit_text(chat_id, status_msg_id, f"[GAGAL {i}/{total_count}] {res.get('error', 'Error')}", reply_markup=keyboards.stop_task_keyboard(user_id))

            if i < total_count:
                for _ in range(12):
                    if active_tasks.get(user_id, {}).get("cancel"):
                        was_cancelled = True
                        break
                    await asyncio.sleep(0.5)
                if was_cancelled:
                    break
    finally:
        active_tasks.pop(user_id, None)

    success_cnt = len(created_list)
    status_header = "PROSES BATCH DIBATALKAN" if was_cancelled else "RINGKASAN BATCH AKUN WINK"
    status_note = "DIBATALKAN PENGGUNA" if was_cancelled else "SELESAI"
    summary_text = (
        "====================================\n"
        f"{status_header}\n"
        "====================================\n"
        f"Total Permintaan : {total_count}\n"
        f"Sukses Dibuat    : {success_cnt}\n"
        f"Gagal / Batal    : {failed_count if not was_cancelled else total_count - success_cnt}\n"
        f"Status Akhir     : {status_note}\n"
        f"Waktu Selesai    : {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n"
        "===================================="
    )

    if success_cnt > 0:
        file_content = "\n".join(created_list).encode("utf-8")
        timestamp_str = datetime.now().strftime("%Y%m%d_%H%M%S")
        doc_file = BufferedInputFile(file_content, filename=f"wink_batch_{user_id}_{timestamp_str}.txt")
        await message_or_target.answer_document(
            document=doc_file,
            caption=summary_text,
            reply_markup=keyboards.back_to_main_keyboard()
        )
    else:
        await safe_edit_text(chat_id, status_msg_id, summary_text, reply_markup=keyboards.back_to_main_keyboard())



# ─────────────────────────────────────────────────────────────────
# ACCOUNT CHECKER HANDLERS
# ─────────────────────────────────────────────────────────────────
@dp.callback_query(F.data == "btn_check_single")
async def callback_check_single(call: CallbackQuery, state: FSMContext):
    await state.set_state(CheckState.waiting_single_account)
    text = (
        "====================================\n"
        "PENGECEKAN 1 AKUN (SUBS CHECKER)\n"
        "====================================\n"
        "Kirimkan format email dan password akun Wink Anda:\n\n"
        "Format per baris:\n"
        "email:password\n"
        "atau\n"
        "email|password\n\n"
        "Silakan kirim teks sekarang:"
    )
    await call.message.edit_text(text, reply_markup=keyboards.cancel_keyboard("btn_main_menu"))
    await call.answer()


@dp.message(CheckState.waiting_single_account)
async def handle_single_check_input(message: Message, state: FSMContext):
    text = message.text.strip()
    user_id = message.from_user.id

    delimiter = ":" if ":" in text else ("|" if "|" in text else None)
    if not delimiter:
        await message.answer(
            "Format salah. Gunakan format email:password atau email|password.\nSilakan coba lagi:",
            reply_markup=keyboards.cancel_keyboard("btn_main_menu")
        )
        return

    parts = text.split(delimiter, 1)
    email = parts[0].strip()
    password = parts[1].strip()

    await state.clear()
    status_msg = await message.answer(f"[PROSES] Memeriksa status akun {email} ke Wink API...")

    info = await asyncio.to_thread(check_account_login_and_vip, email, password)

    # Record in database
    database.add_check_result(
        user_id=user_id,
        email=email,
        password=password,
        status=info["status"],
        vip_status=info["vip_status"],
        tier=info["tier"],
        details=info["details"]
    )

    res_text = (
        "====================================\n"
        "HASIL PENGECEKAN AKUN MEITU\n"
        "====================================\n"
        f"Email         : {email}\n"
        f"Password      : {password}\n"
        f"Status Akun   : {info['status']}\n"
        f"Status VIP    : {info['vip_status']}\n"
        f"Paket Langganan: {info['tier']}\n"
        f"Detail Status : {info['details']}\n"
        f"UID Akun      : {info['uid']}\n"
        f"Waktu Cek     : {info['checked_at']}\n"
        "===================================="
    )
    buttons = [
        [
            types.InlineKeyboardButton(text="Cek Akun Lain", callback_data="btn_check_single", style="primary"),
            types.InlineKeyboardButton(text="Menu Utama", callback_data="btn_main_menu", style="danger")
        ]
    ]
    markup = types.InlineKeyboardMarkup(inline_keyboard=buttons)
    await status_msg.edit_text(res_text, reply_markup=markup)


@dp.callback_query(F.data == "btn_check_multi")
async def callback_check_multi(call: CallbackQuery, state: FSMContext):
    await state.set_state(CheckState.waiting_multi_accounts)
    text = (
        "====================================\n"
        "PENGECEKAN BANYAK AKUN (BULK CHECKER)\n"
        "====================================\n"
        "Silakan kirimkan daftar akun yang ingin dicek.\n\n"
        "Bisa kirim teks langsung (1 baris per akun) atau unggah file .txt.\n"
        "Format:\n"
        "email:password\n"
        "atau\n"
        "email|password"
    )
    await call.message.edit_text(text, reply_markup=keyboards.cancel_keyboard("btn_main_menu"))
    await call.answer()


@dp.message(CheckState.waiting_multi_accounts)
async def handle_multi_check_input(message: Message, state: FSMContext):
    lines = []
    if message.document:
        if not message.document.file_name.endswith((".txt", ".csv")):
            await message.answer("Mohon unggah file format .txt.")
            return
        file = await bot.get_file(message.document.file_id)
        file_bytes = await bot.download_file(file.file_path)
        content = file_bytes.read().decode("utf-8", errors="ignore")
        lines = content.splitlines()
    elif message.text:
        lines = message.text.splitlines()

    accounts = []
    for line in lines:
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        if ":" in line:
            parts = line.split(":", 1)
            accounts.append((parts[0].strip(), parts[1].strip()))
        elif "|" in line:
            parts = line.split("|", 1)
            accounts.append((parts[0].strip(), parts[1].strip()))

    if not accounts:
        await message.answer("Tidak ditemukan akun valid. Pastikan format email:password.")
        return

    await state.clear()
    total = len(accounts)
    user_id = message.from_user.id
    status_msg = await message.answer(f"[PROSES BULK] Memulai pengecekan {total} akun...")

    stats = {"vip": 0, "free": 0, "die": 0, "error": 0}
    vip_records = []
    all_records = []

    for idx, (email, pwd) in enumerate(accounts, 1):
        if idx % 2 == 0 or idx == total:
            try:
                await status_msg.edit_text(f"[PROSES {idx}/{total}] Memeriksa: {email}...")
            except Exception:
                pass

        info = await asyncio.to_thread(check_account_login_and_vip, email, pwd)
        database.add_check_result(
            user_id=user_id,
            email=email,
            password=pwd,
            status=info["status"],
            vip_status=info["vip_status"],
            tier=info["tier"],
            details=info["details"]
        )

        record_line = f"{email}:{pwd} | UID: {info['uid']} | {info['status']} | {info['vip_status']} ({info['tier']}) | {info['details']}"
        all_records.append(record_line)

        if info["status"] == "LIVE":
            if info["vip_status"] == "VIP":
                stats["vip"] += 1
                vip_records.append(f"{email}:{pwd} | UID: {info['uid']} | {info['tier']} | {info['details']}")
            else:
                stats["free"] += 1
        elif info["status"] == "DIE":
            stats["die"] += 1
        else:
            stats["error"] += 1

        await asyncio.sleep(0.5)

    summary_text = (
        "====================================\n"
        "RINGKASAN PENGECEKAN AKUN MEITU\n"
        "====================================\n"
        f"Total Akun Dicek : {total}\n"
        f"VIP Aktif        : {stats['vip']}\n"
        f"Akun Normal/Free : {stats['free']}\n"
        f"Akun Mati/Salah  : {stats['die']}\n"
        f"Error Server     : {stats['error']}\n"
        f"Waktu Selesai    : {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n"
        "===================================="
    )

    # Create TXT report file
    report_content = f"{summary_text}\n\n=== DETAIL SEMUA AKUN ===\n" + "\n".join(all_records)
    timestamp_str = datetime.now().strftime("%Y%m%d_%H%M%S")
    doc_file = BufferedInputFile(report_content.encode("utf-8"), filename=f"check_results_{user_id}_{timestamp_str}.txt")

    await message.answer_document(
        document=doc_file,
        caption=summary_text,
        reply_markup=keyboards.back_to_main_keyboard()
    )


# ─────────────────────────────────────────────────────────────────
# HISTORY & EXPORT HANDLERS
# ─────────────────────────────────────────────────────────────────
@dp.callback_query(F.data == "btn_history")
async def callback_history(call: CallbackQuery):
    user_id = call.from_user.id
    accounts = database.get_user_created_accounts(user_id, limit=10)

    if not accounts:
        text = (
            "====================================\n"
            "RIWAYAT AKUN SAYA\n"
            "====================================\n"
            "Belum ada riwayat akun yang Anda buat.\n"
            "Silakan gunakan menu Buat Akun terlebih dahulu.\n"
            "===================================="
        )
        await call.message.edit_text(text, reply_markup=keyboards.back_to_main_keyboard())
        await call.answer()
        return

    text_lines = [
        "====================================",
        "RIWAYAT AKUN SAYA (10 TERAKHIR)",
        "===================================="
    ]
    for acc in accounts:
        text_lines.append(f"{acc['email']}:{acc['password']} | {acc['created_at']}")
    text_lines.append("====================================")
    text_lines.append("Tekan 'Unduh File TXT' untuk mengunduh seluruh data akun Anda.")

    await call.message.edit_text(
        "\n".join(text_lines),
        reply_markup=keyboards.history_keyboard(has_accounts=True)
    )
    await call.answer()


@dp.callback_query(F.data == "btn_download_history")
async def callback_download_history(call: CallbackQuery):
    user_id = call.from_user.id
    accounts = database.get_user_created_accounts(user_id, limit=5000)

    if not accounts:
        await call.answer("Tidak ada akun untuk diunduh.", show_alert=True)
        return

    lines = [f"{a['email']}:{a['password']}" for a in accounts]
    content = "\n".join(lines).encode("utf-8")
    doc_file = BufferedInputFile(content, filename=f"my_wink_accounts_{user_id}.txt")

    await call.message.answer_document(
        document=doc_file,
        caption=f"Daftar Akun Wink Anda ({len(accounts)} akun)",
        reply_markup=keyboards.back_to_main_keyboard()
    )
    await call.answer()


# ─────────────────────────────────────────────────────────────────
# ADMIN PANEL HANDLERS (OWNER ONLY)
# ─────────────────────────────────────────────────────────────────
@dp.callback_query(F.data == "btn_admin_panel")
async def callback_admin_panel(call: CallbackQuery):
    user_id = call.from_user.id
    if not database.is_admin(user_id):
        await call.answer("Akses ditolak: Menu ini hanya untuk Owner/Admin.", show_alert=True)
        return

    stats = database.get_global_stats()
    text = (
        "====================================\n"
        "PANEL KONTROL ADMINISTRATOR\n"
        "====================================\n"
        f"Total Pengguna Terdaftar : {stats['total_users']}\n"
        f"Total Akun Terbuat       : {stats['total_created_accounts']}\n"
        f"Total Pengecekan Akun    : {stats['total_checked']}\n"
        f"Total Temuan VIP         : {stats['total_vip']}\n"
        "====================================\n"
        "Pilih tindakan administrasi:"
    )
    await call.message.edit_text(text, reply_markup=keyboards.admin_panel_keyboard(is_master=tenant_handler.is_master_owner(user_id)))
    await call.answer()


@dp.callback_query(F.data == "btn_admin_stats")
async def callback_admin_stats(call: CallbackQuery):
    if not database.is_admin(call.from_user.id):
        return await call.answer("Akses ditolak.", show_alert=True)

    stats = database.get_global_stats()
    text = (
        "====================================\n"
        "STATISTIK SISTEM LENGKAP\n"
        "====================================\n"
        f"Pengguna Terdaftar       : {stats['total_users']} User\n"
        f"Total Akun Auto-Create   : {stats['total_created_accounts']} Akun\n"
        f"Total Akun Selesai Cek   : {stats['total_checked']} Akun\n"
        f"Akun Berstatus VIP Aktif : {stats['total_vip']} Akun\n"
        f"Akun Berstatus Normal    : {stats['total_free']} Akun\n"
        f"Akun Invalid / Mati      : {stats['total_die']} Akun\n"
        "===================================="
    )
    await call.message.edit_text(text, reply_markup=keyboards.back_to_admin_keyboard())
    await call.answer()


@dp.callback_query(F.data == "btn_admin_users")
async def callback_admin_users(call: CallbackQuery):
    if not database.is_admin(call.from_user.id):
        return await call.answer("Akses ditolak.", show_alert=True)

    users = database.get_all_users()
    lines = [
        "====================================",
        f"DAFTAR PENGGUNA ({len(users)} USER)",
        "===================================="
    ]
    for u in users[:25]:
        uname = f"@{u['username']}" if u['username'] else "NoUser"
        lines.append(f"ID: {u['user_id']} | {uname} | {u['first_name']} | Buat: {u['total_created']} | Cek: {u['total_checked']}")
    lines.append("====================================")

    await call.message.edit_text("\n".join(lines), reply_markup=keyboards.back_to_admin_keyboard())
    await call.answer()


@dp.callback_query(F.data == "btn_admin_download")
async def callback_admin_download(call: CallbackQuery):
    if not database.is_admin(call.from_user.id):
        return await call.answer("Akses ditolak.", show_alert=True)

    accounts = database.get_all_created_accounts()
    if not accounts:
        return await call.answer("Belum ada akun di database.", show_alert=True)

    lines = [f"{a['email']}:{a['password']} | UserID: {a['user_id']} | UID: {a['uid']} | {a['created_at']}" for a in accounts]
    content = "\n".join(lines).encode("utf-8")
    doc_file = BufferedInputFile(content, filename=f"all_wink_database_{int(time.time())}.txt")

    await call.message.answer_document(
        document=doc_file,
        caption=f"Database Lengkap Akun Wink ({len(accounts)} Akun)",
        reply_markup=keyboards.back_to_admin_keyboard()
    )
    await call.answer()


@dp.callback_query(F.data == "btn_admin_proxy")
async def callback_admin_proxy(call: CallbackQuery):
    if not database.is_admin(call.from_user.id):
        return await call.answer("Akses ditolak.", show_alert=True)

    status_msg = await call.message.answer("[PROSES] Menguji semua proxy di proxies.txt...")

    def check_proxies_sync():
        if not os.path.exists(PROXIES_FILE):
            return []
        with open(PROXIES_FILE, "r", encoding="utf-8-sig") as f:
            lines = [l.strip() for l in f if l.strip() and not l.strip().startswith("#")]
        results = []
        for l in lines:
            norm = normalize_proxy(l)
            res = test_single_proxy(norm, timeout=5)
            results.append((l, res))
        return results

    results = await asyncio.to_thread(check_proxies_sync)

    report_lines = [
        "====================================",
        f"STATUS PROXY ({len(results)} TERDAFTAR)",
        "===================================="
    ]
    alive_count = 0
    for raw, res in results:
        if res["alive"]:
            alive_count += 1
            report_lines.append(f"AKTIF | IP: {res['ip']} | {raw[:25]}...")
        else:
            report_lines.append(f"MATI  | {res['error']} | {raw[:25]}...")
    report_lines.append("====================================")
    report_lines.append(f"Total Aktif: {alive_count}/{len(results)}")

    await status_msg.edit_text("\n".join(report_lines), reply_markup=keyboards.back_to_admin_keyboard())
    await call.answer()


@dp.callback_query(F.data == "btn_admin_broadcast")
async def callback_admin_broadcast(call: CallbackQuery, state: FSMContext):
    if not database.is_admin(call.from_user.id):
        return await call.answer("Akses ditolak.", show_alert=True)

    await state.set_state(AdminState.waiting_broadcast_message)
    text = (
        "====================================\n"
        "BROADCAST PESAN KE SEMUA PENGGUNA\n"
        "====================================\n"
        "Ketikkan teks pesan yang ingin disiarkan ke seluruh pengguna terdaftar:"
    )
    await call.message.edit_text(text, reply_markup=keyboards.cancel_keyboard("btn_admin_panel"))
    await call.answer()


@dp.message(AdminState.waiting_broadcast_message)
async def handle_broadcast_input(message: Message, state: FSMContext):
    if not database.is_admin(message.from_user.id):
        return

    text_to_send = message.text.strip()
    await state.clear()

    users = database.get_all_users()
    status_msg = await message.answer(f"[PROSES] Mengirim broadcast ke {len(users)} pengguna...")

    success = 0
    failed = 0
    for u in users:
        try:
            await bot.send_message(u["user_id"], f"[PENGUMUMAN PENTING]\n\n{text_to_send}")
            success += 1
            await asyncio.sleep(0.05)
        except Exception:
            failed += 1

    await status_msg.edit_text(
        f"Broadcast selesai!\nSukses terkirim: {success}\nGagal (blokir bot): {failed}",
        reply_markup=keyboards.back_to_admin_keyboard()
    )


@dp.callback_query(F.data == "btn_admin_settings")
async def callback_admin_settings(call: CallbackQuery):
    if not database.is_admin(call.from_user.id):
        return await call.answer("Akses ditolak.", show_alert=True)

    capsolver = "Terpasang" if os.getenv("CAPSOLVER_API_KEY") else "Kosong"
    twocaptcha = "Terpasang" if os.getenv("TWOCAPTCHA_API_KEY") else "Kosong"
    emailqu = "Terpasang" if os.getenv("EMAILQU_API_KEY") else "Kosong"
    db_size = os.path.getsize(database.DB_PATH) if os.path.exists(database.DB_PATH) else 0

    default_pwd = database.get_default_password()

    text = (
        "====================================\n"
        "PENGATURAN & KONFIGURASI SISTEM\n"
        "====================================\n"
        f"Owner Telegram ID : {OWNER_ID}\n"
        f"Database File     : {database.DB_PATH} ({db_size} bytes)\n"
        f"Mode Database     : SQLite WAL Mode (Anti Rusak)\n"
        "------------------------------------\n"
        f"EmailQu API       : {emailqu}\n"
        f"CapSolver Key     : {capsolver}\n"
        f"2Captcha Key      : {twocaptcha}\n"
        f"Default Password  : {default_pwd}\n"
        "===================================="
    )
    await call.message.edit_text(text, reply_markup=keyboards.admin_settings_keyboard())
    await call.answer()


@dp.callback_query(F.data == "btn_admin_change_def_pwd")
async def callback_admin_change_def_pwd(call: CallbackQuery, state: FSMContext):
    if not database.is_admin(call.from_user.id):
        return await call.answer("Akses ditolak.", show_alert=True)

    await state.set_state(AdminState.waiting_new_default_pwd)
    text = (
        "====================================\n"
        "UBAH DEFAULT PASSWORD SISTEM\n"
        "====================================\n"
        f"Password saat ini : {database.get_default_password()}\n\n"
        "Silakan ketik default password baru (min. 8 karakter, tanpa spasi):\n"
        "Contoh: Masuk#Baru2026"
    )
    await call.message.edit_text(text, reply_markup=keyboards.cancel_keyboard("btn_admin_settings"))
    await call.answer()


@dp.message(AdminState.waiting_new_default_pwd)
async def handle_admin_new_default_pwd(message: Message, state: FSMContext):
    if not database.is_admin(message.from_user.id):
        return

    pwd = message.text.strip()
    if len(pwd) < 8 or len(pwd) > 30 or " " in pwd:
        await message.answer(
            "Password tidak valid! Minimal 8 karakter, maksimal 30 karakter, dan tanpa spasi.\nSilakan ketik ulang password baru:",
            reply_markup=keyboards.cancel_keyboard("btn_admin_settings")
        )
        return

    database.set_setting("default_password", pwd)
    await state.clear()
    await message.answer(
        f"Berhasil! Default password sistem telah diubah menjadi:\n`{pwd}`",
        parse_mode="Markdown",
        reply_markup=keyboards.back_to_admin_keyboard()
    )



# ─────────────────────────────────────────────────────────────────
# MAIN APPLICATION ENTRY POINT
# ─────────────────────────────────────────────────────────────────
# BYOC (BRING YOUR OWN CONFIG) HANDLERS
# -----------------------------------------------------------------
def render_byoc_menu(user_id: int, bot_name: str, has_captcha: bool = True):
    user_cfg = database.get_user_config(user_id)
    prov = user_cfg.get("captcha_provider", "capsolver").title()
    key_str = mask_key(user_cfg.get("captcha_key", ""))
    proxy_str = mask_proxy(user_cfg.get("proxy", ""))

    text = (
        "====================================\n"
        "PENGATURAN CONFIG PRIBADI (BYOC)\n"
        "====================================\n"
        f"Bot Target        : {bot_name}\n"
        f"ID Pengguna       : {user_id}\n"
    )
    if has_captcha:
        text += (
            f"Captcha Provider  : {prov}\n"
            f"Captcha API Key   : {key_str}\n"
        )
    text += (
        f"Proxy Pribadi     : {proxy_str}\n"
        "------------------------------------\n"
        "Setiap task pembuatan akun akan menggunakan\n"
        "API Key dan Proxy milik Anda sendiri.\n"
        "===================================="
    )
    markup = keyboards.config_menu_keyboard(has_captcha=has_captcha)
    return text, markup


@dp.message(Command("config"))
async def handle_byoc_config_cmd(message: Message, state: FSMContext):
    await state.clear()
    text, markup = render_byoc_menu(message.from_user.id, BOT_NAME, HAS_CAPTCHA)
    await message.answer(text, reply_markup=markup)


@dp.callback_query(F.data == "btn_config_menu")
async def callback_byoc_config_menu(call: CallbackQuery, state: FSMContext):
    await state.clear()
    text, markup = render_byoc_menu(call.from_user.id, BOT_NAME, HAS_CAPTCHA)
    try:
        await call.message.edit_text(text, reply_markup=markup)
    except Exception:
        await call.message.answer(text, reply_markup=markup)
    await call.answer()


@dp.callback_query(F.data == "cfg_set_captcha")
async def callback_byoc_set_captcha(call: CallbackQuery, state: FSMContext):
    await state.clear()
    text = (
        "====================================\n"
        "PILIH PROVIDER CAPTCHA SOLVER\n"
        "====================================\n"
        "Pilih jenis layanan captcha solver yang Anda gunakan:\n\n"
        "- CapSolver (Rekomendasi / Cepat)\n"
        "- 2Captcha\n"
        "===================================="
    )
    await call.message.edit_text(text, reply_markup=keyboards.captcha_provider_keyboard())
    await call.answer()


@dp.callback_query(F.data.in_(["cfg_prov_capsolver", "cfg_prov_2captcha"]))
async def callback_byoc_select_prov(call: CallbackQuery, state: FSMContext):
    prov = "capsolver" if call.data == "cfg_prov_capsolver" else "2captcha"
    prov_name = "CapSolver" if prov == "capsolver" else "2Captcha"
    await state.set_state(UserConfigState.waiting_captcha_key)
    await state.update_data(provider=prov)

    text = (
        "====================================\n"
        f"INPUT API KEY {prov_name.upper()}\n"
        "====================================\n"
        f"Silakan ketikkan / tempel API Key {prov_name} Anda:\n\n"
        "Contoh format:\n"
        "CAP-AE72A8E8DCF1EDE9257EED... (CapSolver)\n"
        "9058b189b7eaa16b491f91b7da... (2Captcha)\n"
        "===================================="
    )
    await call.message.edit_text(text, reply_markup=keyboards.cancel_config_keyboard())
    await call.answer()


@dp.message(UserConfigState.waiting_captcha_key)
async def handle_byoc_input_captcha_key(message: Message, state: FSMContext):
    raw_key = message.text.strip()
    data = await state.get_data()
    prov = data.get("provider", "capsolver")
    prov_name = "CapSolver" if prov == "capsolver" else "2Captcha"

    if len(raw_key) < 10:
        return await message.answer(
            "API Key terlalu pendek atau tidak valid!\nSilakan kirimkan API Key yang benar:",
            reply_markup=keyboards.cancel_config_keyboard()
        )

    await state.clear()
    database.set_user_captcha(message.from_user.id, prov, raw_key)
    await message.answer(f"API Key {prov_name} berhasil disimpan!")
    text, markup = render_byoc_menu(message.from_user.id, BOT_NAME, HAS_CAPTCHA)
    await message.answer(text, reply_markup=markup)


@dp.callback_query(F.data == "cfg_set_proxy")
async def callback_byoc_set_proxy(call: CallbackQuery, state: FSMContext):
    await state.set_state(UserConfigState.waiting_proxy)
    text = (
        "====================================\n"
        "INPUT PROXY PRIBADI\n"
        "====================================\n"
        "Kirimkan konfigurasi proxy yang ingin Anda gunakan.\n\n"
        "Format yang didukung:\n"
        "- ip:port:user:pass\n"
        "- http://user:pass@ip:port\n"
        "- socks5://user:pass@ip:port\n"
        "- ip:port (tanpa autentikasi)\n"
        "===================================="
    )
    await call.message.edit_text(text, reply_markup=keyboards.cancel_config_keyboard())
    await call.answer()


@dp.message(UserConfigState.waiting_proxy)
async def handle_byoc_input_proxy(message: Message, state: FSMContext):
    raw_proxy = message.text.strip()
    norm = norm_proxy(raw_proxy)
    if not norm or len(norm) < 7:
        return await message.answer(
            "Format proxy tidak valid!\nContoh: ip:port:user:pass atau http://user:pass@ip:port\nSilakan kirim ulang:",
            reply_markup=keyboards.cancel_config_keyboard()
        )

    await state.clear()
    database.set_user_proxy(message.from_user.id, norm)
    await message.answer("Proxy pribadi berhasil disimpan!")
    text, markup = render_byoc_menu(message.from_user.id, BOT_NAME, HAS_CAPTCHA)
    await message.answer(text, reply_markup=markup)


@dp.callback_query(F.data == "cfg_test_conn")
async def callback_byoc_test_conn(call: CallbackQuery):
    user_id = call.from_user.id
    user_cfg = database.get_user_config(user_id)

    await call.answer("Menguji koneksi config Anda...", show_alert=False)
    progress_msg = await call.message.answer("[TEST] Menghubungi server Captcha Solver & Proxy Anda...")

    report_lines = [
        "====================================",
        "HASIL UJI KONEKSI CONFIG PRIBADI",
        "===================================="
    ]

    if HAS_CAPTCHA:
        cap_key = user_cfg.get("captcha_key", "")
        cap_prov = user_cfg.get("captcha_provider", "capsolver")
        if cap_key:
            res_cap = await asyncio.to_thread(test_captcha_key, cap_prov, cap_key)
            if res_cap.get("success"):
                bal = res_cap.get("balance", 0.0)
                report_lines.append(f"[CAPTCHA] Status : AKTIF ({res_cap.get('provider')})")
                report_lines.append(f"[CAPTCHA] Saldo  : ${bal:.4f} USD")
            else:
                report_lines.append(f"[CAPTCHA] Status : GAGAL ({res_cap.get('error')})")
        else:
            report_lines.append("[CAPTCHA] Status : BELUM DIATUR")

    user_proxy = user_cfg.get("proxy", "")
    if user_proxy:
        res_proxy = await asyncio.to_thread(test_proxy_connection, user_proxy)
        if res_proxy.get("success"):
            report_lines.append(f"[PROXY]   Status : AKTIF")
            report_lines.append(f"[PROXY]   IP     : {res_proxy.get('ip')}")
            report_lines.append(f"[PROXY]   Ping   : {res_proxy.get('latency_ms')} ms")
        else:
            report_lines.append(f"[PROXY]   Status : GAGAL ({res_proxy.get('error')})")
    else:
        report_lines.append("[PROXY]   Status : BELUM DIATUR")

    report_lines.append("====================================")
    final_text = "\n".join(report_lines)

    buttons = [[types.InlineKeyboardButton(text="Kembali ke Config", callback_data="btn_config_menu", style="primary")]]
    await progress_msg.edit_text(final_text, reply_markup=types.InlineKeyboardMarkup(inline_keyboard=buttons))


@dp.callback_query(F.data == "cfg_reset")
async def callback_byoc_reset(call: CallbackQuery, state: FSMContext):
    await state.clear()
    database.reset_user_config(call.from_user.id)
    await call.answer("Config pribadi Anda telah direset ke default!", show_alert=True)
    text, markup = render_byoc_menu(call.from_user.id, BOT_NAME, HAS_CAPTCHA)
    await call.message.edit_text(text, reply_markup=markup)



# Register Tenant Management Handlers (/sewa and tenant FSM)
tenant_handler.register_tenant_handlers(dp, BOT_NAME, "wink")

async def main():
    if not bot:
        print("[!] BOT_TOKEN belum diisi di file .env! Silakan isi BOT_TOKEN lalu jalankan ulang.")
        return
    logger.info("Starting Wink Auto Create & Checker Telegram Bot...")
    # Delete webhook if any, then start polling
    try:
        await bot.delete_webhook(drop_pending_updates=True)
    except Exception as e:
        logger.warning(f"delete_webhook error: {e}")
    logger.info("Bot is now polling Telegram API...")
    while True:
        try:
            await dp.start_polling(bot)
        except Exception as e:
            logger.warning(f"Telegram polling error: {e}. Retrying in 5s...")
            await asyncio.sleep(5)




# ─────────────────────────────────────────────────────────────────
# PER-USER DEFAULT PASSWORD SETTING
# ─────────────────────────────────────────────────────────────────
@dp.callback_query(F.data == "cfg_set_default_password")
async def callback_set_user_default_password(call: CallbackQuery, state: FSMContext):
    await state.set_state(UserConfigState.waiting_default_password)
    current = database.get_user_default_password(call.from_user.id)
    text = (
        "====================================\n"
        "ATUR PASSWORD DEFAULT PRIBADI\n"
        "====================================\n"
        f"Password default Anda saat ini: {current}\n\n"
        "Ketik password default baru Anda:\n"
        "- Minimal 8 karakter, maksimal 30 karakter\n"
        "- Tanpa spasi\n"
        "- Contoh: MyPass@2026\n"
        "===================================="
    )
    await call.message.edit_text(text, reply_markup=keyboards.cancel_config_keyboard())
    await call.answer()


@dp.message(UserConfigState.waiting_default_password)
async def handle_user_default_password_input(message: Message, state: FSMContext):
    pwd = message.text.strip()
    if len(pwd) < 8 or len(pwd) > 30 or " " in pwd:
        await message.answer(
            "Password tidak valid! Minimal 8, maksimal 30 karakter, tanpa spasi.\nSilakan ketik ulang:",
            reply_markup=keyboards.cancel_config_keyboard()
        )
        return
    await state.clear()
    ok = database.set_user_default_password(message.from_user.id, pwd)
    if ok:
        await message.answer(
            "====================================\n"
            "PASSWORD DEFAULT BERHASIL DIATUR\n"
            "====================================\n"
            f"Password default Anda sekarang: {pwd}\n"
            "Password ini akan digunakan setiap kali Anda memilih opsi 'Default'.\n"
            "====================================",
            reply_markup=keyboards.back_to_main_keyboard()
        )
    else:
        await message.answer(
            "Gagal menyimpan password. Silakan coba lagi.",
            reply_markup=keyboards.back_to_main_keyboard()
        )


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except (KeyboardInterrupt, SystemExit):
        logger.info("Bot stopped.")


# -----------------------------------------------------------------