import os
import requests
import time
import re
import random
import string

def _get_api_key():
    env_key = os.getenv("EMAILQU_API_KEY")
    if env_key:
        return env_key
    env_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env")
    if os.path.exists(env_path):
        with open(env_path, "r", encoding="utf-8") as f:
            for line in f:
                if line.strip().startswith("EMAILQU_API_KEY="):
                    return line.strip().split("=", 1)[1].strip()
    return ""

API_KEY = _get_api_key()
BASE_URL = "https://emailqu.com/api/emails"
DOMAIN = "emailqu.com"

def get_latest_otp(email_address, timeout_seconds=60, poll_interval=3, code_length=6, exclude_code=None, cancel_check=None):
    """
    Polls EmailQu API for the latest incoming email to the target address and extracts the OTP code.
    Optionally ignores exclude_code if looking for a subsequent new email.
    Supports cancel_check callback for immediate cancellation.
    """
    headers = {"X-API-Key": API_KEY}
    url = f"{BASE_URL}/{email_address}/latest"
    
    start_time = time.time()
    print(f"[OTP Fetcher] Waiting for OTP email to: {email_address} (Timeout: {timeout_seconds}s)...", flush=True)
    
    while time.time() - start_time < timeout_seconds:
        if cancel_check and cancel_check():
            print(f"[OTP Fetcher] Polling cancelled by user for: {email_address}", flush=True)
            return None

        try:
            res = requests.get(url, headers=headers, timeout=10)
            if res.status_code == 200:
                data = res.json()
                if data.get("success") and data.get("email"):
                    email_data = data["email"]
                    subject = email_data.get("subject", "")
                    body_text = email_data.get("body_text", "") or email_data.get("body_html", "")
                    
                    full_content = f"{subject} {body_text}"
                    
                    # Regex match for N-digit OTP codes
                    match = re.search(r'\b\d{' + str(code_length) + r'}\b', full_content)
                    if not match:
                        match = re.search(r'\b\d{4,8}\b', full_content)
                        
                    if match:
                        otp_code = match.group(0)
                        if exclude_code and otp_code == exclude_code:
                            # Still old email, keep polling for new one
                            pass
                        else:
                            print(f"[+] Email Received! Subject: '{subject}'", flush=True)
                            print(f"[+] OTP Successfully Extracted: {otp_code}", flush=True)
                            return otp_code
                    else:
                        print(f"[!] Email received but could not parse OTP digits.", flush=True)
            elif res.status_code == 429:
                print("[!] Rate limit hit (429). Waiting 5 seconds...", flush=True)
                for _ in range(10):
                    if cancel_check and cancel_check():
                        return None
                    time.sleep(0.5)
        except Exception as e:
            print(f"[!] Polling error: {e}", flush=True)
            
        for _ in range(int(poll_interval * 2)):
            if cancel_check and cancel_check():
                return None
            time.sleep(0.5)
        
    print(f"[X] Timeout! Kode OTP tidak diterima dalam waktu {timeout_seconds} detik.", flush=True)
    return None


if __name__ == "__main__":
    from generator_email import generate_email
    test_email = generate_email()
    print(f"Generated test email: {test_email}")
    print("Testing EmailQu API Connection...")
    headers = {"X-API-Key": API_KEY}
    try:
        r = requests.get(f"{BASE_URL}/{test_email}/latest", headers=headers, timeout=10)
        print(f"Status Code: {r.status_code}")
        print(f"Response: {r.json()}")
        print("[+] Module EmailQu OTP Fetcher Siap Digunakan!")
    except Exception as err:
        print(f"Connection test error: {err}")
