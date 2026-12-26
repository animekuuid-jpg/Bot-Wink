import os
from dotenv import load_dotenv
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
load_dotenv(os.path.join(BASE_DIR, ".env"), override=(os.getenv("IS_TENANT") != "true"))
import os
from dotenv import load_dotenv
_cur_dir = os.path.dirname(os.path.abspath(__file__))
"""
==================================================================
           WINK PURE HTTP AUTOMATED SIGNUP ENGINE (v5.0 PRO)
                    Developer: t.me/Drosek
==================================================================
Pure API Registration without ADB / Emulator dependency.
Uses native reverse-engineered libnativeff.so signature generator.

CHOICE A - 7-STEP FLOW:
  Step 1  : Generate credentials + fresh device context (anti-45130)
  Step 2  : Send OTP 1 (type=register) ke email
  Step 3  : Poll OTP 1 dari EmailQu
  Step 4  : OAuth register via email_by_verify_code
  Step 4b : Jika register_token ada -> finalize via /account/create.json
  Step 5  : Send OTP 2 (type=reset_password) ke email yang sama
  Step 6  : Poll OTP 2 (exclude_code=otp1 agar tidak salah ambil)
  Step 7  : POST /account/reset_password_by_email.json -> set password permanen
  Step 8  : Simpan email:password ke created_accounts
"""
import os
import sys
import time
import json
import requests
import random
import uuid
import base64

from generator_email import generate_account
from otp_fetcher import get_latest_otp
from meitu_signer import sign_params
from captcha_solver import solve_tcaptcha

# Force unbuffered output agar log real-time
sys.stdout.reconfigure(line_buffering=True)

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(BASE_DIR, "data")
os.makedirs(DATA_DIR, exist_ok=True)
CREATED_ACCOUNTS_FILE = os.path.join(DATA_DIR, "created_accounts")
LEGACY_ACCOUNTS_FILE = os.path.join(BASE_DIR, "created_accounts")
PROXIES_FILE = os.path.join(BASE_DIR, "proxies.txt")

def _append_to_created_files(line: str):
    for fpath in [CREATED_ACCOUNTS_FILE, LEGACY_ACCOUNTS_FILE]:
        try:
            with open(fpath, "a", encoding="utf-8") as f:
                f.write(line)
        except Exception:
            pass

API_BASE_URL = "https://api.account.meitu.com"
CLIENT_SECRET = "337d1a47af29b4736672"

# Password statis default (fallback)
STATIC_PASSWORD = "Masuk@12345"

def get_current_default_password() -> str:
    try:
        import database
        return database.get_default_password()
    except Exception:
        return os.getenv("DEFAULT_PASSWORD", STATIC_PASSWORD)


# ─────────────────────────────────────────────────────────────────
# SMART PROXY MANAGER (Auto-Check & Auto-Rotation)
# ─────────────────────────────────────────────────────────────────
from proxy_manager import init_proxies, make_sticky_proxy, get_proxy_dict as get_next_proxy, get_active_count

# ─────────────────────────────────────────────────────────────────
# DEVICE CONTEXT GENERATOR (anti-rate-limit 45130)
# ─────────────────────────────────────────────────────────────────
def generate_device_context():
    """
    Generates a unique fresh Android device telemetry context per account
    to bypass device registration limits (code 45130).
    """
    gnum = str(random.randint(10000000000000000, 99999999999999999))
    unlogin_token = uuid.uuid4().hex
    android_id = uuid.uuid4().hex[:8]

    models = [
        ("Samsung-SM-A536E", "SM-A536E"),
        ("Samsung-SM-S908B", "SM-S908B"),
        ("Samsung-SM-A528B", "SM-A528B"),
        ("Samsung-SM-G998B", "SM-G998B"),
        ("Samsung-SM-G991B", "SM-G991B"),
    ]
    dev_name, client_model = random.choice(models)

    client_info = {
        "ext_info": {"app_version": "12.17.8"},
        "app_id": "18",
        "os_type": "android",
        "country_code": "CA",
        "gnum": gnum
    }
    x_mtcc = base64.b64encode(json.dumps(client_info, separators=(",", ":")).encode()).decode()

    headers = {
        "User-Agent": f"mtxx-121708-{client_model}-android-12-{android_id}",
        "x-mtcc-client": x_mtcc,
        "Content-Type": "application/x-www-form-urlencoded",
        "Host": "api.account.meitu.com",
        "Connection": "Keep-Alive",
        "Accept-Encoding": "gzip",
        "Skip-Access-Token": "true",
        "Ignore_Access_Token": "true",
        "Unlogin-Token": unlogin_token
    }

    params = {
        "abroad": "1",
        "client_channel_id": "google",
        "client_model": client_model,
        "zip_version": "4.14.0.1.0",
        "version": "12.17.8",
        "client_id": "1089867602",
        "client_language": "en",
        "gnum": gnum,
        "device_name": dev_name,
        "os_type": "android",
        "sdk_version": "4.2.9",
        "client_os": "12",
        "client_network": "WIFI"
    }

    return headers, params

# ─────────────────────────────────────────────────────────────────
# BANNER
# ─────────────────────────────────────────────────────────────────
def banner():
    print("==================================================================")
    print("             WINK AUTO CREATE & CHECKER SUBS FULL API             ")
    print("                      Developer: t.me/Drosek                      ")
    print("==================================================================")

# ─────────────────────────────────────────────────────────────────
# SEND OTP EMAIL (dipakai untuk OTP 1 dan OTP 2)
# ─────────────────────────────────────────────────────────────────
def _rotate_proxies_in_place(proxies: dict, ttl_minutes: int = 1) -> dict:
    current_url = None
    if isinstance(proxies, dict) and proxies.get("http"):
        current_url = proxies.get("http")
    env_p = current_url or os.getenv("PROXY_URL", "")
    if env_p and os.getenv("USE_PROXY", "true").lower() == "true":
        new_sticky = make_sticky_proxy(env_p, ttl_minutes=ttl_minutes)
        new_dict = {"http": new_sticky, "https": new_sticky}
        if isinstance(proxies, dict):
            proxies.clear()
            proxies.update(new_dict)
            return proxies
        return new_dict
    return proxies or {"http": "", "https": ""}


def request_email_otp(email: str, headers: dict, base_params: dict,
                      otp_type: str = "register",
                      ticket: str = None, randstr: str = None, proxies: dict = None) -> dict:
    path = "/common/send_email_verify_code.json"
    params = dict(base_params)
    params["type"] = otp_type
    params["email"] = email

    if ticket and randstr:
        params["tc_ticket"] = ticket
        params["tc_randstr"] = randstr

    signed_data = sign_params(path, params)
    url = API_BASE_URL + path
    for attempt in range(3):
        if attempt > 0:
            proxies = _rotate_proxies_in_place(proxies)
        use_proxies = proxies if proxies is not None else (get_next_proxy() if os.getenv("USE_PROXY", "false").lower() == "true" else {"http": "", "https": ""})
        try:
            res = requests.post(url, data=signed_data, headers=headers, timeout=20, proxies=use_proxies)
            return res.json()
        except Exception as e:
            print(f"[!] Network error sending OTP ({otp_type}, attempt {attempt+1}/3): {e}")
            if attempt < 2:
                time.sleep(1)
                continue
            return {"meta": {"code": -1, "msg": str(e)}}


def _send_otp_with_captcha(email, headers, base_params, otp_type, label, custom_proxies: dict = None, captcha_provider: str = None, captcha_key: str = None, progress_cb=None, cancel_check=None):
    if cancel_check and cancel_check():
        return None, False
    
    current_proxies = custom_proxies if custom_proxies is not None else (get_next_proxy() if os.getenv("USE_PROXY", "false").lower() == "true" else {"http": "", "https": ""})
    res = request_email_otp(email, headers, base_params, otp_type=otp_type, proxies=current_proxies)
    meta = res.get("meta", {})
    code = meta.get("code")

    retries = 0
    while (code in [10114, 24001, 26110, -1]) and retries < 6:
        if cancel_check and cancel_check():
            return None, False
        retries += 1
        
        if code in [26110, -1]:
            current_proxies = _rotate_proxies_in_place(custom_proxies if custom_proxies is not None else current_proxies)
            new_h, new_p = generate_device_context()
            headers.clear()
            headers.update(new_h)
            base_params.clear()
            base_params.update(new_p)
            if otp_type == "register":
                prefix = email.split("_")[0] if "_" in email else "wink"
                email = generate_account(prefix=prefix, domain="random")["email"]
                print(f"[*] Server rate limit / network error ({code}) detected. Rotating proxy, device ID (gnum: {base_params['gnum'][:6]}...), & fresh email ({email}) ({retries}/6)...")
            else:
                print(f"[*] Server rate limit / network error ({code}) detected. Rotating proxy & device ID (gnum: {base_params['gnum'][:6]}...) ({retries}/6)...")
            if progress_cb:
                progress_cb(f"Server limit ({code}), ganti proxy & device ({retries}/6)...")
            for _ in range(3):
                if cancel_check and cancel_check():
                    return None, False
                time.sleep(1)
            res = request_email_otp(email, headers, base_params, otp_type=otp_type, proxies=current_proxies)
            meta = res.get("meta", {})
            code = meta.get("code")
            if code == 0:
                break
            if code in [26110, -1]:
                continue

        prov_name = "2Captcha" if (captcha_provider in ["2captcha", "capsolver"] or not captcha_provider) else captcha_provider.capitalize()
        if progress_cb:
            progress_cb(f"Menyelesaikan captcha ({retries}/6) via {prov_name}...")
        print(f"[*] Captcha triggered ({label}, attempt {retries}/6, code={code}). Solving via {prov_name}...")
        captcha_data = res.get("response", {}).get("captcha_data", {})
        app_id = str(captcha_data.get("captcha_app_id", "198067043"))
        
        ticket, randstr = solve_tcaptcha(app_id=app_id, provider=captcha_provider, api_key=captcha_key, progress_cb=progress_cb, retries=retries, max_retries=6)
        if cancel_check and cancel_check():
            return None, False
        if not ticket or not randstr:
            print(f"[!] Captcha attempt {retries}/6 failed, retrying...")
            time.sleep(2)
            if retries >= 6:
                return None, False
            continue
            
        print(f"[+] Captcha solved! Retrying {label} with ticket...")
        if progress_cb:
            progress_cb(f"Captcha selesai! Mengirim ulang {label}...")
        time.sleep(2)
        res = request_email_otp(email, headers, base_params, otp_type=otp_type,
                                ticket=ticket, randstr=randstr, proxies=current_proxies)
        meta = res.get("meta", {})
        code = meta.get("code")
        if code in [26110, -1]:
            current_proxies = _rotate_proxies_in_place(custom_proxies if custom_proxies is not None else current_proxies)
            # FIX-26110: regenerate device fingerprint after post-captcha 26110
            new_h26, new_p26 = generate_device_context()
            headers.clear(); headers.update(new_h26)
            base_params.clear(); base_params.update(new_p26)
            if otp_type == "register":
                _pfx = email.split("_")[0] if "_" in email else "wink"
                email = generate_account(prefix=_pfx, domain="random")["email"]
            print(f"[*] 26110 post-captcha: regenerated device (gnum: {base_params['gnum'][:6]}...) new_email={email}")
            time.sleep(5)


    if code != 0:
        print(f"[X] Failed to send OTP ({label}). Server: {meta.get('msg')} (code: {code})")
        return None, False

    if isinstance(res, dict):
        res["_used_email"] = email
    return res, True


def verify_code_oauth(email: str, otp_code: str, headers: dict, base_params: dict, proxies: dict = None) -> dict:
    """
    Calls /oauth/access_token.json with email_by_verify_code.
    Auto backoff eksponensial jika rate-limited (code 10115).
    Auto retry jika timeout / network error.
    """
    path = "/oauth/access_token.json"
    url = API_BASE_URL + path
    MAX_RETRIES = 5
    curr_proxies = proxies if proxies is not None else (get_next_proxy() if os.getenv("USE_PROXY", "false").lower() == "true" else None)

    for attempt in range(MAX_RETRIES):
        if attempt > 0:
            print(f"[*] Retrying OAuth submission (attempt {attempt+1}/{MAX_RETRIES})...")

        params = dict(base_params)
        params["grant_type"] = "email_by_verify_code"
        params["email"] = email
        params["verify_code"] = otp_code
        params["agreed_authorization"] = "1"
        params["client_secret"] = CLIENT_SECRET

        signed_data = sign_params(path, params)
        if curr_proxies:
            p_val = list(curr_proxies.values())[0]
            p_disp = p_val.split("@")[1] if "@" in p_val else p_val[:30]
            print(f"[*] Using proxy: {p_disp}...")
        try:
            res = requests.post(url, data=signed_data, headers=headers, timeout=20, proxies=curr_proxies)
            data = res.json()
            code = data.get("meta", {}).get("code")
            if code == 10115 and attempt < MAX_RETRIES - 1:
                wait = 10 * (attempt + 1)
                print(f"[!] Rate limit (code 10115). Waiting {wait}s before retry [{attempt+1}/{MAX_RETRIES-1}]...")
                time.sleep(wait)
                continue
            return data
        except Exception as e:
            print(f"[!] Network error in oauth access_token (attempt {attempt+1}/{MAX_RETRIES}): {e}")
            if attempt < MAX_RETRIES - 1:
                time.sleep(2)
                continue
            return {"meta": {"code": -1, "msg": str(e)}}
    return {"meta": {"code": -1, "msg": "Exceeded max retries (10115)"}}


def submit_registration(email: str, password: str, register_token: str,
                        headers: dict, base_params: dict, proxies: dict = None) -> dict:
    path = "/account/create.json"
    params = dict(base_params)
    params["email"] = email
    params["password"] = password
    params["register_token"] = register_token
    params["type"] = "email"

    signed_data = sign_params(path, params)
    url = API_BASE_URL + path
    use_proxies = proxies if proxies is not None else (get_next_proxy() if os.getenv("USE_PROXY", "false").lower() == "true" else None)
    for attempt in range(3):
        if attempt > 0:
            use_proxies = _rotate_proxies_in_place(proxies if proxies is not None else use_proxies)
        try:
            res = requests.post(url, data=signed_data, headers=headers, timeout=20, proxies=use_proxies)
            return res.json()
        except Exception as e:
            print(f"[!] Network error creating account (attempt {attempt+1}/3): {e}")
            if attempt < 2:
                time.sleep(1)
                continue
            return {"meta": {"code": -1, "msg": str(e)}}


def reset_password_by_email(email: str, otp2_code: str, password: str,
                             headers: dict, base_params: dict, proxies: dict = None) -> dict:
    path = "/account/reset_password_by_email.json"
    params = dict(base_params)
    params["email"] = email
    params["verify_code"] = otp2_code
    params["password"] = password

    signed_data = sign_params(path, params)
    url = API_BASE_URL + path
    for attempt in range(3):
        if attempt > 0:
            proxies = _rotate_proxies_in_place(proxies)
        use_proxies = proxies if proxies is not None else (get_next_proxy() if os.getenv("USE_PROXY", "false").lower() == "true" else {"http": "", "https": ""})
        try:
            res = requests.post(url, data=signed_data, headers=headers, timeout=20, proxies=use_proxies)
            return res.json()
        except Exception as e:
            print(f"[!] Network error in reset_password_by_email (attempt {attempt+1}/3): {e}")
            if attempt < 2:
                time.sleep(1)
                continue
            return {"meta": {"code": -1, "msg": str(e)}}

# ─────────────────────────────────────────────────────────────────
# MAIN FLOW: CHOICE A (7 Steps)
# ─────────────────────────────────────────────────────────────────
def create_single_account_direct(status_callback=None, custom_password=None, cancel_check=None,
                                user_proxy: str = None, captcha_provider: str = None, captcha_key: str = None) -> dict:
    # Establish a dedicated sticky proxy session for THIS entire account lifecycle
    custom_proxies = None
    target_proxy = user_proxy
    if not target_proxy and os.getenv("USE_PROXY", "true").lower() == "true":
        target_proxy = os.getenv("PROXY_URL", "")

    if target_proxy:
        sticky_url = make_sticky_proxy(target_proxy, ttl_minutes=30)
        custom_proxies = {"http": sticky_url, "https": sticky_url}
        try:
            p_display = sticky_url.split("@")[1] if "@" in sticky_url else sticky_url
            print(f"[+] Sticky Proxy established for account: {p_display}")
        except Exception:
            pass
    else:
        custom_proxies = {"http": "", "https": ""}
    if cancel_check and cancel_check():
        return {"success": False, "cancelled": True, "error": "Proses dibatalkan oleh pengguna"}

    headers, base_params = generate_device_context()

    # STEP 1: Generate Credentials
    acc = generate_account(prefix="wink", domain="random")
    email = acc["email"]
    
    if custom_password and str(custom_password).strip():
        password = str(custom_password).strip()
    else:
        password = get_current_default_password()

    if status_callback:
        status_callback(f"[1/7] Menyiapkan email: {email}")

    print(f"\n[+] [1/7] Generating New Account Credentials:")
    print(f"    Email    : {email}")
    print(f"    Password : {password}  (will be permanently set after registration)")
    print(f"    Device   : {base_params['client_model']} (gnum: {base_params['gnum'][:6]}...)")

    if cancel_check and cancel_check():
        return {"success": False, "cancelled": True, "error": "Proses dibatalkan oleh pengguna"}

    # STEP 2: Send OTP 1
    if status_callback:
        status_callback(f"[2/7] Mengirim OTP 1 ke {email}...")

    print(f"\n[+] [2/7] Sending OTP 1 (register) to {email}...")
    res1, ok = _send_otp_with_captcha(email, headers, base_params, "register", "OTP-1/register", custom_proxies, captcha_provider, captcha_key, progress_cb=status_callback, cancel_check=cancel_check)
    if not ok:
        return {"success": False, "email": email, "password": password, "error": "Gagal kirim OTP 1"}
    if isinstance(res1, dict) and res1.get("_used_email"):
        email = res1["_used_email"]
    print(f"[+] OTP 1 dispatched to {email}!")

    if cancel_check and cancel_check():
        return {"success": False, "cancelled": True, "error": "Proses dibatalkan oleh pengguna"}

    # STEP 3: Poll OTP 1
    if status_callback:
        status_callback(f"[3/7] Menunggu kedatangan OTP 1...")

    print(f"\n[+] [3/7] Polling EmailQu for OTP 1...")
    otp1 = get_latest_otp(email, timeout_seconds=90, poll_interval=2, cancel_check=cancel_check)
    if cancel_check and cancel_check():
        return {"success": False, "cancelled": True, "error": "Proses dibatalkan oleh pengguna"}
    if not otp1:
        print(f"[X] Timeout waiting for OTP 1 for {email}")
        return {"success": False, "email": email, "password": password, "error": "Timeout OTP 1"}
    print(f"[+] OTP 1 Received: {otp1}")

    # STEP 4: OAuth Register
    if status_callback:
        status_callback(f"[4/7] Verifikasi OTP 1 via OAuth...")

    print(f"\n[+] [4/7] Submitting OAuth Register (email_by_verify_code)...")
    for _ in range(8):
        if cancel_check and cancel_check():
            return {"success": False, "cancelled": True, "error": "Proses dibatalkan oleh pengguna"}
        time.sleep(0.5)

    oauth_res = verify_code_oauth(email, otp1, headers, base_params, proxies=custom_proxies)
    oauth_meta = oauth_res.get("meta", {})
    oauth_code = oauth_meta.get("code")
    oauth_resp = oauth_res.get("response", {})

    if oauth_code != 0:
        err_msg = oauth_meta.get('msg', f"Code {oauth_code}")
        print(f"[X] OAuth register failed: {err_msg} (code: {oauth_code})")
        return {"success": False, "email": email, "password": password, "error": f"OAuth failed: {err_msg}"}

    uid = str(oauth_resp.get('uid', 'N/A'))
    print(f"[+] OAuth Register SUCCESS! UID: {uid}")

    register_token = oauth_resp.get("register_token")
    access_token = oauth_resp.get("access_token")

    if cancel_check and cancel_check():
        return {"success": False, "cancelled": True, "error": "Proses dibatalkan oleh pengguna"}

    # STEP 4b: Finalize via create.json
    if register_token:
        print(f"[*] Register token detected. Finalizing via /account/create.json...")
        create_res = submit_registration(email, password, register_token, headers, base_params, proxies=custom_proxies)
        create_meta = create_res.get("meta", {})
        create_code = create_meta.get("code")
        if create_code == 0:
            print(f"[+] Account finalized via create.json!")
        else:
            print(f"[!] create.json note: {create_meta.get('msg')} (code: {create_code}) - continuing...")

    if cancel_check and cancel_check():
        return {"success": False, "cancelled": True, "error": "Proses dibatalkan oleh pengguna"}

    # STEP 5: Send OTP 2
    if status_callback:
        status_callback(f"[5/7] Mengirim OTP 2 (setup password)...")

    print(f"\n[+] [5/7] Sending OTP 2 (reset_password) to {email}...")
    for _ in range(6):
        if cancel_check and cancel_check():
            return {"success": False, "cancelled": True, "error": "Proses dibatalkan oleh pengguna"}
        time.sleep(0.5)

    _, ok2 = _send_otp_with_captcha(email, headers, base_params, "reset_password", "OTP-2/reset_password", custom_proxies, captcha_provider, captcha_key, progress_cb=status_callback, cancel_check=cancel_check)
    if not ok2:
        print(f"[!] WARNING: Could not send OTP 2. Account EXISTS but password NOT set.")
        _append_to_created_files(f"{email}:NO_PASSWORD_SET\n")
        return {"success": False, "email": email, "password": password, "uid": uid, "error": "Gagal kirim OTP 2"}
    print(f"[+] OTP 2 dispatched!")

    if cancel_check and cancel_check():
        return {"success": False, "cancelled": True, "error": "Proses dibatalkan oleh pengguna"}

    # STEP 6: Poll OTP 2
    if status_callback:
        status_callback(f"[6/7] Menunggu kedatangan OTP 2...")

    print(f"\n[+] [6/7] Polling EmailQu for OTP 2 (ignoring OTP 1: {otp1})...")
    otp2 = get_latest_otp(email, timeout_seconds=120, poll_interval=2, exclude_code=otp1, cancel_check=cancel_check)
    if cancel_check and cancel_check():
        return {"success": False, "cancelled": True, "error": "Proses dibatalkan oleh pengguna"}
    if not otp2:
        print(f"[X] Timeout waiting for OTP 2. Account EXISTS but password NOT set.")
        _append_to_created_files(f"{email}:NO_PASSWORD_SET\n")
        return {"success": False, "email": email, "password": password, "uid": uid, "error": "Timeout OTP 2"}
    print(f"[+] OTP 2 Received: {otp2}")

    if cancel_check and cancel_check():
        return {"success": False, "cancelled": True, "error": "Proses dibatalkan oleh pengguna"}

    # STEP 7: Set Password Permanen
    if status_callback:
        status_callback(f"[7/7] Menyimpan password permanen...")

    print(f"\n[+] [7/7] Setting permanent password via /account/reset_password_by_email.json...")
    reset_res = reset_password_by_email(email, otp2, password, headers, base_params, proxies=custom_proxies)
    reset_meta = reset_res.get("meta", {})
    reset_code = reset_meta.get("code")

    if reset_code != 0:
        err_msg = reset_meta.get('msg', f"Code {reset_code}")
        print(f"[X] Password set FAILED: {err_msg} (code: {reset_code})")
        _append_to_created_files(f"{email}:PASSWORD_SET_FAILED\n")
        return {"success": False, "email": email, "password": password, "uid": uid, "error": f"Set password failed: {err_msg}"}

    # STEP 8: Save & Report
    _append_to_created_files(f"{email}:{password}\n")

    print(f"\n{'=' * 66}")
    print(f"  [SUCCESS] AKUN WINK BERHASIL DIBUAT & PASSWORD TERPASANG!")
    print(f"{'=' * 66}")
    print(f"  Email    : {email}")
    print(f"  Password : {password}")
    if access_token:
        print(f"  UID      : {uid}")
        print(f"  Token    : {access_token[:30]}...")
    print(f"  Saved To : {CREATED_ACCOUNTS_FILE}")
    print(f"{'=' * 66}")
    print(f"  [OK] Akun SIAP LOGIN di Aplikasi Wink & Website wink.ai!")
    print(f"{'=' * 66}")

    return {
        "success": True,
        "email": email,
        "password": password,
        "uid": uid,
        "token": access_token or ""
    }


def register_single_account() -> bool:
    res = create_single_account_direct()
    return res.get("success", False)


def run_signup_engine(count=1):
    banner()
    init_proxies(auto_check=False)
    success_count = 0
    fail_count = 0

    for i in range(count):
        print(f"\n>>> Running Wink Registration Task [{i+1}/{count}] <<<")
        ok = register_single_account()
        if ok:
            success_count += 1
        else:
            fail_count += 1

        if i < count - 1:
            cooldown = random.randint(10, 15)
            print(f"\n[*] Cooldown {cooldown}s before next task...")
            time.sleep(cooldown)

    print("\n" + "=" * 66)
    print(f"[*] Batch Completed: {success_count} SUCCESS / {fail_count} FAILED / {count} TOTAL")
    print(f"[*] Account Database: {CREATED_ACCOUNTS_FILE}")
    print("=" * 66)

if __name__ == "__main__":
    count = 1
    if len(sys.argv) > 1 and sys.argv[1].isdigit():
        count = int(sys.argv[1])
    run_signup_engine(count)
