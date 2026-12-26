"""
Approval gate untuk bot Telegram (aiogram 3.x).

Alur:
  1. User baru kirim /start  -> dicatat sebagai 'pending', admin dapat notifikasi
     dengan tombol [Setujui] / [Tolak].
  2. Selama pending/rejected semua pesan & tombol user diblokir.
  3. Admin menekan tombol -> status berubah, user diberi tahu.
  4. User lama (yang sudah ada sebelum modul ini dipasang) otomatis 'approved'.

Admin = OWNER_ID (env / .env) + semua user dengan role 'admin' atau 'owner'.
Perintah admin: /pending, /approve <id>, /reject <id>.

Nonaktif otomatis untuk bot tenant (IS_TENANT=true) atau APPROVAL_REQUIRED=false.
"""
import logging
import os
from datetime import datetime

from aiogram import BaseMiddleware
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup

log = logging.getLogger("Approval")

CB_PREFIX = "apr:"


def _now() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def _enabled() -> bool:
    if os.getenv("IS_TENANT", "").strip().lower() == "true":
        return False
    return os.getenv("APPROVAL_REQUIRED", "true").strip().lower() != "false"


# ── Database helpers ─────────────────────────────────────────────────────────
def _ensure_schema(db) -> None:
    """Tambah kolom approval. User yang sudah ada otomatis 'approved' (sekali saja)."""
    db.init_db()
    conn = db.get_connection()
    try:
        cur = conn.cursor()
        cols = [r[1] for r in cur.execute("PRAGMA table_info(users)").fetchall()]
        if "approval" not in cols:
            cur.execute("ALTER TABLE users ADD COLUMN approval TEXT")
            cur.execute("ALTER TABLE users ADD COLUMN approval_at TEXT")
            cur.execute("UPDATE users SET approval = 'approved', approval_at = ?", (_now(),))
            log.info("Kolom approval dibuat; %s user lama di-approve otomatis", cur.rowcount)
        conn.commit()
    finally:
        conn.close()


def _admin_ids(db) -> set:
    ids = set()
    try:
        ids.add(int(db.get_owner_id()))
    except Exception:
        pass
    env_owner = os.getenv("OWNER_ID", "").strip()
    if env_owner.isdigit():
        ids.add(int(env_owner))
    conn = db.get_connection()
    try:
        rows = conn.execute("SELECT user_id FROM users WHERE role IN ('admin', 'owner')").fetchall()
        ids.update(int(r[0]) for r in rows)
    finally:
        conn.close()
    return ids


def _get_row(db, uid: int):
    conn = db.get_connection()
    try:
        row = conn.execute(
            "SELECT user_id, username, first_name, approval FROM users WHERE user_id = ?", (uid,)
        ).fetchone()
        return dict(row) if row else None
    finally:
        conn.close()


def _create_pending(db, user) -> None:
    now = _now()
    conn = db.get_connection()
    try:
        conn.execute(
            "INSERT OR IGNORE INTO users (user_id, username, first_name, role, created_at, last_active, "
            "approval, approval_at) VALUES (?, ?, ?, 'user', ?, ?, 'pending', ?)",
            (user.id, user.username or "", user.first_name or "", now, now, now),
        )
        conn.commit()
    finally:
        conn.close()


def _set_status(db, uid: int, status: str) -> bool:
    conn = db.get_connection()
    try:
        cur = conn.execute(
            "UPDATE users SET approval = ?, approval_at = ? WHERE user_id = ?", (status, _now(), uid)
        )
        conn.commit()
        return cur.rowcount > 0
    finally:
        conn.close()


def _pending_rows(db) -> list:
    conn = db.get_connection()
    try:
        rows = conn.execute(
            "SELECT user_id, username, first_name, approval_at FROM users "
            "WHERE approval = 'pending' ORDER BY approval_at ASC LIMIT 50"
        ).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


# ── Message builders ─────────────────────────────────────────────────────────
def _label(row: dict) -> str:
    uname = f"@{row['username']}" if row.get("username") else "-"
    return f"Nama     : {row.get('first_name') or '-'}\nUsername : {uname}\nID       : {row['user_id']}"


def _admin_keyboard(uid: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text="Setujui", callback_data=f"{CB_PREFIX}ok:{uid}"),
        InlineKeyboardButton(text="Tolak", callback_data=f"{CB_PREFIX}no:{uid}"),
    ]])


def _wait_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text="Cek Status", callback_data=f"{CB_PREFIX}chk"),
    ]])


WAIT_TEXT = (
    "Permintaan akses kamu sudah dikirim ke admin.\n"
    "Mohon tunggu persetujuan. Kamu akan diberi tahu otomatis setelah diproses."
)
REJECTED_TEXT = "Akses ditolak oleh admin. Hubungi admin jika merasa ini keliru."
APPROVED_TEXT = "Akses kamu sudah disetujui admin. Kirim /start untuk mulai memakai bot."


async def _notify_admins(bot, db, row: dict) -> int:
    text = "PERMINTAAN AKSES BARU\n\n" + _label(row)
    sent = 0
    for admin_id in _admin_ids(db):
        try:
            await bot.send_message(admin_id, text, reply_markup=_admin_keyboard(row["user_id"]))
            sent += 1
        except Exception as exc:
            log.warning("Gagal notifikasi admin %s: %s", admin_id, exc)
    return sent


async def _safe_send(bot, chat_id: int, text: str, **kwargs) -> None:
    try:
        await bot.send_message(chat_id, text, **kwargs)
    except Exception as exc:
        log.warning("Gagal kirim ke %s: %s", chat_id, exc)


async def _apply_decision(bot, db, admin, target_uid: int, approve: bool) -> str:
    """Terapkan keputusan; return teks hasil untuk admin."""
    row = _get_row(db, target_uid)
    if row is None:
        return "User tidak ditemukan."
    wanted = "approved" if approve else "rejected"
    if row.get("approval") == wanted:
        return f"User {target_uid} sudah berstatus {wanted}."
    _set_status(db, target_uid, wanted)
    log.info("Admin %s -> %s user %s", admin.id, wanted, target_uid)
    await _safe_send(bot, target_uid, APPROVED_TEXT if approve else REJECTED_TEXT)
    return f"User {target_uid} {'DISETUJUI' if approve else 'DITOLAK'}."


# ── Middleware ───────────────────────────────────────────────────────────────
class ApprovalMiddleware(BaseMiddleware):
    def __init__(self, db):
        self.db = db

    async def __call__(self, handler, event, data):
        user = getattr(event, "from_user", None)
        if user is None or getattr(user, "is_bot", False):
            return await handler(event, data)

        bot = data["bot"]
        is_cb = isinstance(event, CallbackQuery)
        msg = event.message if is_cb else event
        chat = getattr(msg, "chat", None)
        if chat is not None and getattr(chat, "type", "private") != "private":
            return await handler(event, data)

        admins = _admin_ids(self.db)
        is_admin = user.id in admins

        if is_cb and (event.data or "").startswith(CB_PREFIX):
            return await self._on_approval_callback(bot, event, is_admin)

        if is_admin:
            if not is_cb and await self._on_admin_command(bot, event):
                return None
            return await handler(event, data)

        row = _get_row(self.db, user.id)
        if row is None:
            _create_pending(self.db, user)
            row = _get_row(self.db, user.id)
            await _notify_admins(bot, self.db, row)
            return await self._reply_block(bot, event, is_cb, WAIT_TEXT, _wait_keyboard())

        status = row.get("approval") or "pending"
        if status == "approved":
            return await handler(event, data)
        if status == "rejected":
            return await self._reply_block(bot, event, is_cb, REJECTED_TEXT, None)
        return await self._reply_block(bot, event, is_cb, WAIT_TEXT, _wait_keyboard())

    @staticmethod
    async def _reply_block(bot, event, is_cb: bool, text: str, keyboard):
        if is_cb:
            await bot.answer_callback_query(event.id, text, show_alert=True)
        else:
            await bot.send_message(event.chat.id, text, reply_markup=keyboard)
        return None

    async def _on_approval_callback(self, bot, event, is_admin: bool):
        parts = (event.data or "").split(":")
        action = parts[1] if len(parts) > 1 else ""

        if action == "chk":
            row = _get_row(self.db, event.from_user.id)
            status = (row or {}).get("approval") or "pending"
            text = {"approved": APPROVED_TEXT, "rejected": REJECTED_TEXT}.get(
                status, "Masih menunggu persetujuan admin."
            )
            await bot.answer_callback_query(event.id, text, show_alert=True)
            return None

        if not is_admin:
            await bot.answer_callback_query(event.id, "Tidak diizinkan.", show_alert=True)
            return None

        if action not in ("ok", "no") or len(parts) < 3 or not parts[2].isdigit():
            await bot.answer_callback_query(event.id, "Data tidak valid.", show_alert=True)
            return None

        target_uid = int(parts[2])
        result = await _apply_decision(bot, self.db, event.from_user, target_uid, action == "ok")
        row = _get_row(self.db, target_uid)
        if row and event.message is not None:
            try:
                await bot.edit_message_text(
                    f"{result}\n\n{_label(row)}\nOleh     : {event.from_user.first_name or event.from_user.id}",
                    chat_id=event.message.chat.id,
                    message_id=event.message.message_id,
                )
            except Exception as exc:
                log.warning("Gagal edit pesan admin: %s", exc)
        await bot.answer_callback_query(event.id, result)
        return None

    async def _on_admin_command(self, bot, message) -> bool:
        text = (message.text or "").strip()
        if not text.startswith("/"):
            return False
        parts = text.split()
        cmd = parts[0].split("@")[0].lower()

        if cmd == "/pending":
            rows = _pending_rows(self.db)
            if not rows:
                await bot.send_message(message.chat.id, "Tidak ada permintaan akses yang menunggu.")
                return True
            await bot.send_message(message.chat.id, f"{len(rows)} permintaan menunggu:")
            for row in rows:
                await bot.send_message(
                    message.chat.id, _label(row), reply_markup=_admin_keyboard(row["user_id"])
                )
            return True

        if cmd in ("/approve", "/reject"):
            if len(parts) < 2 or not parts[1].isdigit():
                await bot.send_message(message.chat.id, f"Format: {cmd} <user_id>")
                return True
            result = await _apply_decision(
                bot, self.db, message.from_user, int(parts[1]), cmd == "/approve"
            )
            await bot.send_message(message.chat.id, result)
            return True

        return False


def install(dp, db) -> bool:
    """Pasang gate approval ke Dispatcher. Return True kalau aktif."""
    if not _enabled():
        log.info("Approval gate NONAKTIF (tenant / APPROVAL_REQUIRED=false)")
        return False
    _ensure_schema(db)
    mw = ApprovalMiddleware(db)
    dp.message.outer_middleware(mw)
    dp.callback_query.outer_middleware(mw)
    log.info("Approval gate AKTIF")
    return True
