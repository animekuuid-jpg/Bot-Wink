"""
==================================================================
      WINK AUTO CREATE & CHECKER SUBS FULL API                   
              Developer: t.me/Drosek                              
==================================================================
Pure API Subscription & Account Checker for Wink.
Authenticates email + password via official OAuth API and checks VIP status.
"""
import os
import sys
import time
import json
import random
import uuid
import requests
from datetime import datetime

# Line buffering for real-time console output
sys.stdout.reconfigure(line_buffering=True)

from meitu_signer import sign_params

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
ACCOUNTS_FILE = os.path.join(BASE_DIR, "created_accounts")
FALLBACK_ACCOUNTS = os.path.join(BASE_DIR, "accounts")
RESULT_DIR = os.path.join(BASE_DIR, "results")
RESULT_VIP = os.path.join(RESULT_DIR, "vip_accounts.txt")
RESULT_FREE = os.path.join(RESULT_DIR, "free_accounts.txt")
RESULT_INVALID = os.path.join(RESULT_DIR, "invalid_accounts.txt")
RESULT_ALL = os.path.join(RESULT_DIR, "all_results.txt")
PROXIES_FILE = os.path.join(BASE_DIR, "proxies.txt")

os.makedirs(RESULT_DIR, exist_ok=True)

API_BASE_URL = "https://api.account.meitu.com"
CLIENT_ID = "1089867602"
CLIENT_SECRET = "337d1a47af29b4736672"

# ─────────────────────────────────────────────────────────────────
# SMART PROXY MANAGER (Auto-Check & Auto-Rotation)
# ─────────────────────────────────────────────────────────────────
from proxy_manager import init_proxies, get_proxy_dict as get_next_proxy, get_active_count

def banner():
    print("==================================================================")
    print("      WINK AUTO CREATE & CHECKER SUBS FULL API                   ")
    print("              Developer: t.me/Drosek                              ")
    print("==================================================================")

def load_accounts():
    target_file = None
    if os.path.exists(ACCOUNTS_FILE) and os.path.getsize(ACCOUNTS_FILE) > 0:
        target_file = ACCOUNTS_FILE
    elif os.path.exists(FALLBACK_ACCOUNTS) and os.path.getsize(FALLBACK_ACCOUNTS) > 0:
        target_file = FALLBACK_ACCOUNTS
        
    if not target_file:
        print("[!] No accounts file found. Please create 'created_accounts' or 'accounts'.")
        return []

    print(f"[+] Loading accounts from: {os.path.basename(target_file)}")
    accounts = []
    with open(target_file, "r", encoding="utf-8", errors="ignore") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            if ":" in line:
                parts = line.split(":", 1)
                accounts.append((parts[0].strip(), parts[1].strip()))
            elif "|" in line:
                parts = line.split("|", 1)
                accounts.append((parts[0].strip(), parts[1].strip()))
    return accounts

def check_wink_account_login_and_vip(email, password):
    """
    Autentikasi akun Wink/Meitu via OAuth grant_type=email
    dengan native MD5 signature generator dan proxy support.
    """
    gnum = str(random.randint(10000000000000000, 99999999999999999))
    unlogin_token = uuid.uuid4().hex
    
    path = "/oauth/access_token.json"
    params = {
        "abroad": "1",
        "client_channel_id": "google",
        "client_model": "SM-A536E",
        "zip_version": "4.14.0.1.0",
        "version": "1.8.0",
        "client_id": CLIENT_ID,
        "client_language": "en",
        "gnum": gnum,
        "device_name": "Samsung-SM-A536E",
        "os_type": "android",
        "sdk_version": "4.2.9",
        "client_os": "12",
        "client_network": "WIFI",
        "grant_type": "email",
        "email": email,
        "password": password,
        "client_secret": CLIENT_SECRET,
        "agreed_authorization": "1"
    }
    
    headers = {
        "User-Agent": f"wink-10800-Samsung-SM-A536E-android-12-{uuid.uuid4().hex[:8]}",
        "Content-Type": "application/x-www-form-urlencoded",
        "Host": "api.account.meitu.com",
        "Connection": "Keep-Alive",
        "Accept-Encoding": "gzip",
        "Unlogin-Token": unlogin_token
    }
    
    signed_data = sign_params(path, params)
    proxies = get_next_proxy()
    
    status_info = {
        "email": email,
        "status": "UNKNOWN",
        "vip_status": "FREE",
        "tier": "Free User",
        "uid": "N/A",
        "details": "",
        "checked_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    }
    
    try:
        r = requests.post(API_BASE_URL + path, data=signed_data, headers=headers, proxies=proxies, timeout=15)
        res_data = r.json()
        meta = res_data.get("meta", {})
        code = meta.get("code")
        msg = meta.get("msg", "")
        
        if code == 0:
            status_info["status"] = "LIVE"
            user_data = res_data.get("response", {}).get("user", {})
            uid = user_data.get("id") or res_data.get("response", {}).get("uid")
            status_info["uid"] = str(uid) if uid else "N/A"
            
            # Check VIP object inside user info
            vip_obj = user_data.get("vip", {})
            if isinstance(vip_obj, dict) and vip_obj.get("is_vip"):
                status_info["vip_status"] = "VIP"
                status_info["tier"] = vip_obj.get("vip_name") or vip_obj.get("type_name") or "Wink VIP Active"
                expire = vip_obj.get("expire_time") or vip_obj.get("expire_date") or "Active"
                status_info["details"] = f"Expired: {expire}"
            else:
                status_info["vip_status"] = "FREE"
                status_info["tier"] = "Free Tier"
                status_info["details"] = "Akun Normal (Non-VIP)"
        elif code == 10115:
            status_info["status"] = "RATE_LIMITED"
            status_info["details"] = "Server Rate Limit (Code 10115)"
        elif code == 45102:
            status_info["status"] = "SECURITY_RISK"
            status_info["details"] = "Akun Terdeteksi Security Risk (Code 45102)"
        elif code == 21302 or code == 21301 or "password" in msg.lower() or "not exist" in msg.lower():
            status_info["status"] = "DIE"
            status_info["details"] = f"Password Salah / Akun Tidak Ada ({msg})"
        else:
            status_info["status"] = "DIE"
            status_info["details"] = f"Code {code}: {msg}"
            
    except Exception as e:
        status_info["status"] = "ERROR"
        status_info["details"] = str(e)
        
    return status_info

def save_result(email, password, info):
    record = f"{email}:{password} | UID: {info['uid']} | Status: {info['status']} | VIP: {info['vip_status']} ({info['tier']}) | {info['details']} | {info['checked_at']}\n"
    
    with open(RESULT_ALL, "a", encoding="utf-8") as f:
        f.write(record)
        
    if info["status"] == "LIVE":
        if info["vip_status"] == "VIP":
            with open(RESULT_VIP, "a", encoding="utf-8") as f:
                f.write(f"{email}:{password} | UID: {info['uid']} | {info['tier']} | {info['details']}\n")
        else:
            with open(RESULT_FREE, "a", encoding="utf-8") as f:
                f.write(f"{email}:{password} | UID: {info['uid']} | {info['tier']}\n")
    else:
        with open(RESULT_INVALID, "a", encoding="utf-8") as f:
            f.write(f"{email}:{password} | Status: {info['status']} | {info['details']}\n")

def run_checker():
    banner()
    init_proxies(auto_check=True)
    accounts = load_accounts()
    total = len(accounts)
    if total == 0:
        print("[!] No accounts to check. Exiting.")
        return

    print(f"[+] Total Accounts Loaded : {total}")
    print("[+] Starting Wink Live Authentication Process...\n")

    stats = {"vip": 0, "free": 0, "die": 0, "error": 0}

    for idx, (email, password) in enumerate(accounts, 1):
        print(f"[{idx}/{total}] Checking: {email}...", end=" ", flush=True)
        try:
            info = check_wink_account_login_and_vip(email, password)
            save_result(email, password, info)
            
            if info["status"] == "LIVE":
                if info["vip_status"] == "VIP":
                    stats["vip"] += 1
                    print(f"[VIP ACTIVE] UID: {info['uid']} | {info['tier']}")
                else:
                    stats["free"] += 1
                    print(f"[LIVE - FREE] UID: {info['uid']} | Login Sukses!")
            elif info["status"] == "DIE":
                stats["die"] += 1
                print(f"[DIE] {info['details']}")
            else:
                stats["error"] += 1
                print(f"[{info['status']}] {info['details']}")
        except Exception as err:
            stats["error"] += 1
            print(f"[!] Error: {err}")

        time.sleep(1)

    print("\n" + "="*66)
    print("                  WINK CHECKER SUMMARY                    ")
    print("="*66)
    print(f"[*] Total Accounts Checked : {total}")
    print(f"[+] VIP Accounts           : {stats['vip']} -> {RESULT_VIP}")
    print(f"[+] Free Live Accounts     : {stats['free']} -> {RESULT_FREE}")
    print(f"[-] Invalid / Die          : {stats['die']} -> {RESULT_INVALID}")
    print(f"[!] Errors / Other         : {stats['error']}")
    print(f"[*] Complete Log Saved To  : {RESULT_ALL}")
    print("="*66)

if __name__ == "__main__":
    run_checker()

# Alias for bot compatibility
check_account_login_and_vip = check_wink_account_login_and_vip
