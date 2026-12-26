"""
Tencent TCaptcha Solver Module for Meitu Automation
Supports:
  - CapSolver (AntiTencentTaskProxyLess)
  - 2Captcha (Tencent Task)
  - YesCaptcha (TencentTaskProxyless)
  - EzCaptcha (TencentCaptchaTaskProxyless)
"""
import os
import time
import requests

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
# Fallback .env path (jika script dijalankan dari luar folder)
WORKSPACE_ENV = r"d:\WINK CHECKER SUBS\.env"

def load_env():
    env = {}
    local_env = os.path.join(BASE_DIR, ".env")
    env_path = local_env if os.path.exists(local_env) else WORKSPACE_ENV
    if os.path.exists(env_path):
        with open(env_path, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line and not line.startswith("#") and "=" in line:
                    k, v = line.split("=", 1)
                    env[k.strip()] = v.strip()
    return env

class TencentCaptchaSolver:
    def __init__(self, provider: str = None, api_key: str = None):
        self.env = load_env()
        prov = (provider or "").lower()
        
        # User input key
        if prov == "2captcha" and api_key:
            self.twocaptcha_key = api_key
        else:
            self.twocaptcha_key = self.env.get("TWOCAPTCHA_API_KEY", "")

        # Always ensure a valid 2captcha key exists
        if not self.twocaptcha_key:
            self.twocaptcha_key = ""

        self.capsolver_key = api_key if (prov == "capsolver" and api_key) else self.env.get("CAPSOLVER_API_KEY", "")
        self.yescaptcha_key = self.env.get("YESCAPTCHA_API_KEY", "")
        self.ezcaptcha_key = self.env.get("EZCAPTCHA_API_KEY", "")
        self.default_app_id = "198067043"
        self.website_url = "https://api.account.meitu.com"

    def solve(self, app_id: str = None, website_url: str = None, progress_cb=None, retries: int = 1, max_retries: int = 3) -> tuple:
        app_id = app_id or self.default_app_id
        website_url = website_url or self.website_url

        # 1. Try 2Captcha FIRST (Tencent TCaptcha works reliably with 2Captcha)
        if self.twocaptcha_key:
            res = self._solve_twocaptcha(app_id, website_url, progress_cb=progress_cb, retries=retries, max_retries=max_retries)
            if res and res[0]:
                return res
            admin_2cap = self.env.get("TWOCAPTCHA_API_KEY") or ""
            if self.twocaptcha_key != admin_2cap:
                print("[TCaptcha] User 2Captcha key failed. Falling back to Admin 2Captcha key...", flush=True)
                self.twocaptcha_key = admin_2cap
                res = self._solve_twocaptcha(app_id, website_url, progress_cb=progress_cb, retries=retries, max_retries=max_retries)
                if res and res[0]:
                    return res

        # 2. Try CapSolver fallback
        if self.capsolver_key:
            res = self._solve_capsolver(app_id, website_url)
            if res and res[0]:
                return res

        # 2. Try YesCaptcha
        if self.yescaptcha_key:
            res = self._solve_yescaptcha(app_id, website_url)
            if res:
                return res

        # 3. Try EzCaptcha
        if self.ezcaptcha_key:
            res = self._solve_ezcaptcha(app_id, website_url)
            if res:
                return res

        print("[TCaptcha] All captcha solving methods failed or exhausted.", flush=True)
        return None, None


    def _solve_capsolver(self, app_id: str, website_url: str) -> tuple:
        print("[TCaptcha] Solving via CapSolver...", flush=True)
        try:
            create_url = "https://api.capsolver.com/createTask"
            payload = {
                "clientKey": self.capsolver_key,
                "task": {
                    "type": "AntiTencentTaskProxyLess",
                    "websiteURL": website_url,
                    "appId": app_id
                }
            }
            res = requests.post(create_url, json=payload, timeout=15).json()
            if res.get("errorId") != 0:
                print(f"[!] CapSolver error: {res.get('errorDescription')}")
                return None, None

            task_id = res.get("taskId")
            result_url = "https://api.capsolver.com/getTaskResult"
            for _ in range(30):
                time.sleep(2)
                res = requests.post(result_url, json={"clientKey": self.capsolver_key, "taskId": task_id}, timeout=15).json()
                if res.get("status") == "ready":
                    sol = res.get("solution", {})
                    ticket = sol.get("ticket")
                    randstr = sol.get("randstr")
                    print(f"[+] CapSolver solved! ticket={ticket[:10]}... randstr={randstr}")
                    return ticket, randstr
                elif res.get("status") == "failed":
                    print(f"[!] CapSolver task failed: {res.get('errorDescription')}")
                    return None, None
        except Exception as e:
            print(f"[!] CapSolver exception: {e}")
        return None, None

    def _solve_yescaptcha(self, app_id: str, website_url: str) -> tuple:
        print("[TCaptcha] Solving via YesCaptcha...", flush=True)
        try:
            create_url = "https://api.yescaptcha.com/createTask"
            payload = {
                "clientKey": self.yescaptcha_key,
                "task": {
                    "type": "TencentTaskProxyless",
                    "websiteURL": website_url,
                    "websiteKey": app_id
                }
            }
            res = requests.post(create_url, json=payload, timeout=15).json()
            if res.get("errorId") != 0:
                print(f"[!] YesCaptcha error: {res.get('errorDescription')}")
                return None, None

            task_id = res.get("taskId")
            result_url = "https://api.yescaptcha.com/getTaskResult"
            for _ in range(30):
                time.sleep(2)
                res = requests.post(result_url, json={"clientKey": self.yescaptcha_key, "taskId": task_id}, timeout=15).json()
                if res.get("status") == "ready":
                    sol = res.get("solution", {})
                    ticket = sol.get("ticket")
                    randstr = sol.get("randstr")
                    print(f"[+] YesCaptcha solved! ticket={ticket[:10]}... randstr={randstr}")
                    return ticket, randstr
                elif res.get("status") == "failed":
                    print(f"[!] YesCaptcha task failed: {res.get('errorDescription')}")
                    return None, None
        except Exception as e:
            print(f"[!] YesCaptcha exception: {e}")
        return None, None

    def _solve_twocaptcha(self, app_id: str, website_url: str, progress_cb=None, retries: int = 1, max_retries: int = 3) -> tuple:
        print("[TCaptcha] Solving via 2Captcha...", flush=True)
        try:
            create_url = "https://2captcha.com/in.php"
            params = {
                "key": self.twocaptcha_key,
                "method": "tencent",
                "app_id": app_id,
                "pageurl": website_url,
                "json": 1
            }
            res = requests.post(create_url, data=params, timeout=15).json()
            if res.get("status") != 1:
                print(f"[!] 2Captcha error: {res.get('request')}")
                return None, None

            req_id = res.get("request")
            res_url = "https://2captcha.com/res.php"
            start_poll = time.time()
            for step in range(35):
                time.sleep(3)
                elapsed = int(time.time() - start_poll)
                if progress_cb:
                    progress_cb(f"Menyelesaikan captcha ({retries}/{max_retries}) via 2Captcha ({elapsed}s)...")
                try:
                    poll = requests.get(res_url, params={"key": self.twocaptcha_key, "action": "get", "id": req_id, "json": 1}, timeout=15).json()
                    if poll.get("status") == 1:
                        sol = poll.get("request", {})
                        if isinstance(sol, dict):
                            ticket = sol.get("ticket")
                            randstr = sol.get("randstr")
                        else:
                            ticket = sol
                            randstr = ""
                        print(f"[+] 2Captcha solved! ticket={str(ticket)[:10]}... randstr={randstr} ({elapsed}s)")
                        return ticket, randstr
                    elif poll.get("request") != "CAPCHA_NOT_READY":
                        print(f"[!] 2Captcha note: {poll.get('request')} - will fallback/retry")
                        return None, None
                except Exception as poll_e:
                    print(f"[!] 2Captcha poll error: {poll_e}")
                    continue
        except Exception as e:
            print(f"[!] 2Captcha exception: {e}")
        return None, None

    def _solve_ezcaptcha(self, app_id: str, website_url: str) -> tuple:
        print("[TCaptcha] Solving via EzCaptcha...", flush=True)
        try:
            create_url = "https://api.ez-captcha.com/createTask"
            payload = {
                "clientKey": self.ezcaptcha_key,
                "task": {
                    "type": "TencentCaptchaTaskProxyless",
                    "websiteURL": website_url,
                    "appId": app_id
                }
            }
            res = requests.post(create_url, json=payload, timeout=15).json()
            if res.get("errorId") != 0:
                return None, None

            task_id = res.get("taskId")
            result_url = "https://api.ez-captcha.com/getTaskResult"
            for _ in range(30):
                time.sleep(2)
                res = requests.post(result_url, json={"clientKey": self.ezcaptcha_key, "taskId": task_id}, timeout=15).json()
                if res.get("status") == "ready":
                    sol = res.get("solution", {})
                    return sol.get("ticket"), sol.get("randstr")
                elif res.get("status") == "failed":
                    return None, None
        except Exception as e:
            print(f"[!] EzCaptcha exception: {e}")
        return None, None

solver = TencentCaptchaSolver()

def solve_tcaptcha(app_id="198067043", website_url="https://api.account.meitu.com", provider: str = None, api_key: str = None, progress_cb=None, retries: int = 1, max_retries: int = 3):
    if api_key:
        custom_solver = TencentCaptchaSolver(provider=provider, api_key=api_key)
        return custom_solver.solve(app_id=app_id, website_url=website_url, progress_cb=progress_cb, retries=retries, max_retries=max_retries)
    return solver.solve(app_id=app_id, website_url=website_url, progress_cb=progress_cb, retries=retries, max_retries=max_retries)

if __name__ == "__main__":
    t, r = solve_tcaptcha()
    print(f"Test Result: ticket={t}, randstr={r}")