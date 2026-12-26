"""
Tenant Manager for Bot Sewa (Multi-Tenant System)
Handles tenant registration, token verification, PM2 process management, and isolated storage.
"""
import os
import sys
import json
import time
import requests
import subprocess
from datetime import datetime, timedelta

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
TENANTS_FILE = os.path.join(BASE_DIR, "tenants.json")
TENANTS_DATA_DIR = os.path.join(BASE_DIR, "tenants_data")
VENV_PYTHON = os.path.join(BASE_DIR, "venv", "bin", "python")


def get_tenants() -> list:
    if not os.path.exists(TENANTS_FILE):
        return []
    try:
        with open(TENANTS_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return []


def save_tenants(tenants: list):
    with open(TENANTS_FILE, "w", encoding="utf-8") as f:
        json.dump(tenants, f, indent=2, ensure_ascii=False)


def verify_bot_token(token: str) -> tuple[bool, str, dict]:
    """
    Verifies bot token with Telegram API getMe.
    Returns: (is_valid, message_or_username, bot_info_dict)
    """
    token = token.strip()
    if not token or ":" not in token:
        return False, "Format token tidak valid (harus berisi titik dua)", {}

    url = f"https://api.telegram.org/bot{token}/getMe"
    try:
        res = requests.get(url, timeout=10)
        data = res.json()
        if data.get("ok") and "result" in data:
            username = data["result"].get("username", "")
            return True, username, data["result"]
        else:
            desc = data.get("description", "Token ditolak oleh Telegram API")
            return False, desc, {}
    except Exception as e:
        return False, f"Gagal menghubungi Telegram API: {str(e)}", {}


def add_tenant(bot_code: str, name: str, token: str, owner_id: int, days: int = 30) -> tuple[bool, str, dict]:
    """
    Registers a new tenant or extends an existing one, and starts the PM2 process.
    """
    is_valid, bot_username, bot_info = verify_bot_token(token)
    if not is_valid:
        return False, f"Token bot tidak valid: {bot_username}", {}

    tenants = get_tenants()
    existing_idx = next((i for i, t in enumerate(tenants) if t.get("bot_token") == token or (str(t.get("owner_id")) == str(owner_id) and t.get("bot_code") == bot_code)), None)

    now = datetime.now()
    exp_date = now + timedelta(days=days)

    if existing_idx is not None:
        tenant = tenants[existing_idx]
        tenant["name"] = name or tenant.get("name", "Store Bot")
        tenant["bot_token"] = token
        tenant["bot_username"] = bot_username
        tenant["owner_id"] = int(owner_id)
        tenant["bot_code"] = bot_code

        # Extend expiry
        curr_exp_str = tenant.get("expires_at")
        if curr_exp_str:
            try:
                curr_exp = datetime.fromisoformat(curr_exp_str.replace("Z", ""))
                base_time = curr_exp if curr_exp > now else now
                tenant["expires_at"] = (base_time + timedelta(days=days)).isoformat()
            except Exception:
                tenant["expires_at"] = exp_date.isoformat()
        else:
            tenant["expires_at"] = exp_date.isoformat()
        tenant["active"] = True
    else:
        tenant_id = f"tenant_{int(time.time()):x}"
        tenant = {
            "id": tenant_id,
            "bot_code": bot_code,
            "name": name,
            "bot_token": token,
            "bot_username": bot_username,
            "owner_id": int(owner_id),
            "expires_at": exp_date.isoformat(),
            "active": True,
            "created_at": now.isoformat()
        }
        tenants.append(tenant)

    save_tenants(tenants)

    # Setup isolated directories
    t_id = tenant["id"]
    t_dir = os.path.join(TENANTS_DATA_DIR, t_id)
    os.makedirs(os.path.join(t_dir, "data"), exist_ok=True)
    os.makedirs(os.path.join(t_dir, "results"), exist_ok=True)

    # Launch or restart via PM2
    pm2_name = f"{bot_code}-tenant-{t_id}"
    runner_script = os.path.join(BASE_DIR, "tenant_runner.py")
    py_exec = VENV_PYTHON if os.path.exists(VENV_PYTHON) else sys.executable

    try:
        # Delete if already existing
        subprocess.run(["pm2", "delete", pm2_name], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        # Start new PM2 process
        env_cmd = os.environ.copy()
        env_cmd["TENANT_ID"] = t_id

        cmd = [
            "pm2", "start", py_exec,
            "--name", pm2_name,
            "--", runner_script
        ]
        res = subprocess.run(cmd, env=env_cmd, capture_output=True, text=True)
        if res.returncode != 0:
            return False, f"Gagal menjalankan PM2: {res.stderr}", tenant

        subprocess.run(["pm2", "save"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except Exception as e:
        return False, f"Error eksekusi PM2: {str(e)}", tenant

    return True, "Berhasil", tenant


def delete_tenant(tenant_id: str, bot_code: str) -> tuple[bool, str]:
    tenants = get_tenants()
    tenant = next((t for t in tenants if t.get("id") == tenant_id), None)
    if not tenant:
        return False, f"Tenant dengan ID {tenant_id} tidak ditemukan."

    pm2_name = f"{bot_code}-tenant-{tenant_id}"
    try:
        subprocess.run(["pm2", "delete", pm2_name], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        subprocess.run(["pm2", "save"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except Exception:
        pass

    tenants = [t for t in tenants if t.get("id") != tenant_id]
    save_tenants(tenants)
    return True, f"Berhasil menghapus bot sewa {tenant.get('name')} ({tenant_id})"


def list_tenants_info() -> list:
    tenants = get_tenants()
    now = datetime.now()
    results = []

    for t in tenants:
        exp_str = t.get("expires_at", "")
        days_left = 0
        is_expired = False
        if exp_str:
            try:
                exp_dt = datetime.fromisoformat(exp_str.replace("Z", ""))
                delta = exp_dt - now
                days_left = max(0, delta.days)
                if delta.total_seconds() <= 0:
                    is_expired = True
            except Exception:
                pass

        status = "EXPIRED" if is_expired else ("ONLINE" if t.get("active", True) else "OFFLINE")
        results.append({
            "id": t.get("id"),
            "name": t.get("name"),
            "bot_username": t.get("bot_username", "unknown"),
            "owner_id": t.get("owner_id"),
            "expires_at": exp_str.split("T")[0] if "T" in exp_str else exp_str,
            "days_left": days_left,
            "status": status,
            "bot_code": t.get("bot_code", "")
        })
    return results
