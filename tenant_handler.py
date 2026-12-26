"""
Tenant Telegram Handler for aiogram 3.x
Integrates the complete /sewa and Tenant Management FSM into the bot.
"""
import os
from datetime import datetime
from aiogram import Dispatcher, F, types
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, Message, InlineKeyboardMarkup, InlineKeyboardButton

import tenant_manager

MASTER_OWNER_ID = 6160424551


class TenantFSM(StatesGroup):
    waiting_store_name = State()
    waiting_bot_token = State()
    waiting_owner_id = State()
    waiting_days = State()


def is_master_owner(user_id: int) -> bool:
    # Only master owner can access tenant manager
    # Also ensure this instance is NOT itself a tenant
    if os.getenv("IS_TENANT") == "true":
        return False
    owner_env = os.getenv("MASTER_OWNER_ID") or os.getenv("OWNER_ID")
    try:
        if owner_env and int(owner_env) == user_id:
            return True
    except Exception:
        pass
    return user_id == MASTER_OWNER_ID


def tenant_menu_keyboard() -> InlineKeyboardMarkup:
    buttons = [
        [
            InlineKeyboardButton(text="Tambah Bot Sewa", callback_data="tenant_btn_add", style="success"),
            InlineKeyboardButton(text="Daftar Bot Sewa", callback_data="tenant_btn_list", style="primary")
        ],
        [
            InlineKeyboardButton(text="Hapus Bot Sewa", callback_data="tenant_btn_delete", style="danger"),
            InlineKeyboardButton(text="Kembali", callback_data="btn_main_menu", style="primary")
        ]
    ]
    return InlineKeyboardMarkup(inline_keyboard=buttons)


def tenant_cancel_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="Batal", callback_data="tenant_btn_cancel", style="danger")]
    ])


def register_tenant_handlers(dp: Dispatcher, bot_name: str, bot_code: str):
    """
    Registers /sewa command and all tenant callback / FSM handlers onto the dispatcher.
    """

    @dp.message(Command("sewa"))
    async def cmd_sewa(message: Message, state: FSMContext):
        await state.clear()
        user_id = message.from_user.id
        if not is_master_owner(user_id):
            return await message.answer("Akses Ditolak. Menu ini khusus Owner Utama bot.")

        tenants = tenant_manager.list_tenants_info()
        active_count = sum(1 for t in tenants if t["status"] == "ONLINE")

        text = (
            "====================================\n"
            f"PANEL KELOLA BOT SEWA {bot_name.upper()}\n"
            "Sistem Manajemen Bot Penyewa & Reseller\n"
            "====================================\n"
            f"Total Terdaftar : {len(tenants)} Bot\n"
            f"Status Aktif    : {active_count} Bot Online\n"
            "====================================\n"
            "Silakan pilih aksi di bawah ini:"
        )
        await message.answer(text, reply_markup=tenant_menu_keyboard())

    @dp.callback_query(F.data == "tenant_btn_menu")
    async def cb_tenant_menu(call: CallbackQuery, state: FSMContext):
        await state.clear()
        if not is_master_owner(call.from_user.id):
            return await call.answer("Akses Ditolak.", show_alert=True)

        tenants = tenant_manager.list_tenants_info()
        active_count = sum(1 for t in tenants if t["status"] == "ONLINE")

        text = (
            "====================================\n"
            f"PANEL KELOLA BOT SEWA {bot_name.upper()}\n"
            "Sistem Manajemen Bot Penyewa & Reseller\n"
            "====================================\n"
            f"Total Terdaftar : {len(tenants)} Bot\n"
            f"Status Aktif    : {active_count} Bot Online\n"
            "====================================\n"
            "Silakan pilih aksi di bawah ini:"
        )
        try:
            await call.message.edit_text(text, reply_markup=tenant_menu_keyboard())
        except Exception:
            await call.message.answer(text, reply_markup=tenant_menu_keyboard())
        await call.answer()

    @dp.callback_query(F.data == "tenant_btn_cancel")
    async def cb_tenant_cancel(call: CallbackQuery, state: FSMContext):
        await state.clear()
        await call.answer("Proses pembuatan bot sewa dibatalkan.")
        return await cb_tenant_menu(call, state)

    @dp.callback_query(F.data == "tenant_btn_add")
    async def cb_tenant_add(call: CallbackQuery, state: FSMContext):
        if not is_master_owner(call.from_user.id):
            return await call.answer("Akses Ditolak.", show_alert=True)

        await state.set_state(TenantFSM.waiting_store_name)
        text = (
            "====================================\n"
            "TAMBAH BOT SEWA - LANGKAH 1/4\n"
            "====================================\n"
            "Masukkan Nama Toko / Brand Penyewa:\n\n"
            "Contoh: ALEX STORE atau VIP PREMI STORE"
        )
        await call.message.edit_text(text, reply_markup=tenant_cancel_keyboard())
        await call.answer()

    @dp.message(TenantFSM.waiting_store_name)
    async def msg_store_name(message: Message, state: FSMContext):
        store_name = message.text.strip()
        if not store_name:
            return await message.answer("Nama toko tidak boleh kosong. Silakan ketik kembali:")

        await state.update_data(store_name=store_name)
        await state.set_state(TenantFSM.waiting_bot_token)

        text = (
            "====================================\n"
            "TAMBAH BOT SEWA - LANGKAH 2/4\n"
            "====================================\n"
            f"Nama Toko: {store_name}\n\n"
            "Masukkan Bot Token Telegram dari @BotFather:\n\n"
            "Format: 123456789:ABCdefGhIJKlmNoPQ..."
        )
        await message.answer(text, reply_markup=tenant_cancel_keyboard())

    @dp.message(TenantFSM.waiting_bot_token)
    async def msg_bot_token(message: Message, state: FSMContext):
        token = message.text.strip()
        if not token or ":" not in token:
            return await message.answer("Format token tidak valid. Harus mengandung titik dua (:). Coba lagi:")

        loading = await message.answer("Memverifikasi token bot dengan Telegram API...")
        is_valid, bot_username, _ = tenant_manager.verify_bot_token(token)

        if not is_valid:
            return await loading.edit_text(
                f"Token Bot Tidak Valid!\n\nAlasan: {bot_username}\nSilakan periksa kembali token dari @BotFather lalu kirim ulang:",
                reply_markup=tenant_cancel_keyboard()
            )

        await state.update_data(bot_token=token, bot_username=bot_username)
        await state.set_state(TenantFSM.waiting_owner_id)

        text = (
            "====================================\n"
            "TAMBAH BOT SEWA - LANGKAH 3/4\n"
            "====================================\n"
            f"Bot Terverifikasi: @{bot_username}\n\n"
            "Masukkan ID Telegram Owner / Penyewa:\n\n"
            f"Ketik 'saya' untuk menggunakan ID Anda ({message.from_user.id})\n"
            "atau masukkan angka ID Telegram penyewa (contoh: 123456789):"
        )
        await loading.edit_text(text, reply_markup=tenant_cancel_keyboard())

    @dp.message(TenantFSM.waiting_owner_id)
    async def msg_owner_id(message: Message, state: FSMContext):
        txt = message.text.strip().lower()
        if txt == "saya":
            owner_id = message.from_user.id
        else:
            try:
                owner_id = int(txt)
            except ValueError:
                return await message.answer("ID Telegram harus berupa angka atau ketik 'saya'. Coba lagi:")

        await state.update_data(owner_id=owner_id)
        await state.set_state(TenantFSM.waiting_days)

        text = (
            "====================================\n"
            "TAMBAH BOT SEWA - LANGKAH 4/4\n"
            "====================================\n"
            f"Owner ID: {owner_id}\n\n"
            "Masukkan Durasi Masa Sewa (dalam hari):\n\n"
            "Contoh: ketik 30 untuk 30 hari atau 365 untuk 1 tahun:"
        )
        await message.answer(text, reply_markup=tenant_cancel_keyboard())

    @dp.message(TenantFSM.waiting_days)
    async def msg_days(message: Message, state: FSMContext):
        txt = message.text.strip()
        try:
            days = int(txt)
            if days <= 0:
                days = 30
        except ValueError:
            days = 30

        data = await state.get_data()
        await state.clear()

        store_name = data["store_name"]
        token = data["bot_token"]
        bot_username = data["bot_username"]
        owner_id = data["owner_id"]

        progress = await message.answer(f"Sedang mengaktifkan bot sewa @{bot_username} di PM2...")

        success, msg, tenant = tenant_manager.add_tenant(
            bot_code=bot_code,
            name=store_name,
            token=token,
            owner_id=owner_id,
            days=days
        )

        if not success:
            return await progress.edit_text(f"Gagal mengaktifkan bot sewa: {msg}")

        exp_date = tenant.get("expires_at", "").split("T")[0]
        pm2_name = f"{bot_code}-tenant-{tenant.get('id')}"

        res_text = (
            "====================================\n"
            f"BOT SEWA {bot_name.upper()} AKTIF!\n"
            "====================================\n"
            f"Nama Toko    : {store_name}\n"
            f"Bot Telegram : @{bot_username}\n"
            f"ID Owner     : {owner_id}\n"
            f"Masa Sewa    : {days} Hari (s/d {exp_date})\n"
            f"Status PM2   : ONLINE ({pm2_name})\n"
            "====================================\n"
            f"Bot penyewa sudah aktif dan berjalan!\n"
            f"Silakan buka @{bot_username} dan klik /start."
        )

        kb = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text=f"Buka @{bot_username}", url=f"https://t.me/{bot_username}")],
            [InlineKeyboardButton(text="Kembali ke Menu Sewa", callback_data="tenant_btn_menu", style="primary")]
        ])
        await progress.edit_text(res_text, reply_markup=kb)

    @dp.callback_query(F.data == "tenant_btn_list")
    async def cb_tenant_list(call: CallbackQuery):
        if not is_master_owner(call.from_user.id):
            return await call.answer("Akses Ditolak.", show_alert=True)

        tenants = tenant_manager.list_tenants_info()
        if not tenants:
            text = (
                "====================================\n"
                "DAFTAR BOT SEWA\n"
                "====================================\n"
                "Belum ada bot sewa yang terdaftar."
            )
            kb = InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(text="Tambah Sekarang", callback_data="tenant_btn_add", style="success")],
                [InlineKeyboardButton(text="Kembali", callback_data="tenant_btn_menu", style="primary")]
            ])
            return await call.message.edit_text(text, reply_markup=kb)

        lines = [
            "====================================\n"
            f"DAFTAR BOT SEWA {bot_name.upper()} ({len(tenants)} Bot)\n"
            "===================================="
        ]
        for i, t in enumerate(tenants, 1):
            lines.append(
                f"{i}. [{t['id']}] {t['name']}\n"
                f"   Bot: @{t['bot_username']} | Owner: {t['owner_id']}\n"
                f"   Status: {t['status']} ({t['days_left']} hari sisa)\n"
                f"   Expired: {t['expires_at']}"
            )
        lines.append("====================================")

        kb = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="Tambah Bot Sewa", callback_data="tenant_btn_add", style="success")],
            [InlineKeyboardButton(text="Hapus Bot Sewa", callback_data="tenant_btn_delete", style="danger")],
            [InlineKeyboardButton(text="Kembali", callback_data="tenant_btn_menu", style="primary")]
        ])
        await call.message.edit_text("\n".join(lines), reply_markup=kb)
        await call.answer()

    @dp.callback_query(F.data == "tenant_btn_delete")
    async def cb_tenant_delete(call: CallbackQuery):
        if not is_master_owner(call.from_user.id):
            return await call.answer("Akses Ditolak.", show_alert=True)

        tenants = tenant_manager.list_tenants_info()
        if not tenants:
            return await call.answer("Tidak ada bot sewa untuk dihapus.", show_alert=True)

        buttons = []
        for t in tenants:
            buttons.append([
                InlineKeyboardButton(
                    text=f"Hapus: {t['name']} (@{t['bot_username']})",
                    callback_data=f"del_tenant_{t['id']}",
                    style="danger"
                )
            ])
        buttons.append([InlineKeyboardButton(text="Batal", callback_data="tenant_btn_menu", style="primary")])

        text = (
            "====================================\n"
            "HAPUS BOT SEWA\n"
            "====================================\n"
            "Pilih bot sewa yang ingin dihentikan & dihapus:"
        )
        await call.message.edit_text(text, reply_markup=InlineKeyboardMarkup(inline_keyboard=buttons))
        await call.answer()

    @dp.callback_query(F.data.startswith("del_tenant_"))
    async def cb_tenant_delete_confirm(call: CallbackQuery):
        if not is_master_owner(call.from_user.id):
            return await call.answer("Akses Ditolak.", show_alert=True)

        tenant_id = call.data.replace("del_tenant_", "")
        success, msg = tenant_manager.delete_tenant(tenant_id, bot_code)

        await call.answer(msg, show_alert=True)
        return await cb_tenant_menu(call, None)
