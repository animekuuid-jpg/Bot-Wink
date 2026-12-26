"""
Helper module for User Configuration (Bring Your Own Config - BYOC)
Supports:
- Proxy normalization & masking
- Captcha key masking
- Real-time connectivity & balance testing for 2Captcha, CapSolver, and Proxy
"""
import re
import time
import requests

def mask_key(key: str) -> str:
    if not key:
        return "Belum Diatur"
    k = key.strip()
    if len(k) <= 8:
        return "****"
    return f"{k[:6]}••••{k[-4:]}"

def normalize_proxy(p: str) -> str:
    if not p:
        return ""
    p = p.strip().replace("ipnon.com:893", "ipnon.com:893")
    if p.startswith("http://") or p.startswith("https://") or p.startswith("socks5://"):
        return p
    parts = p.split(":")
    if len(parts) == 4:
        host, port, user, pwd = parts
        return f"http://{user}:{pwd}@{host}:{port}"
    elif len(parts) == 2:
        host, port = parts
        return f"http://{host}:{port}"
    return f"http://{p}"

def mask_proxy(p: str) -> str:
    if not p:
        return "Belum Diatur"
    norm = normalize_proxy(p)
    match = re.match(r"(https?://|socks5://)([^:]+):([^@]+)@(.+)", norm)
    if match:
        proto, user, pwd, host_port = match.groups()
        return f"{proto}{user}:••••@{host_port}"
    return norm

def test_captcha_key(provider: str, key: str) -> dict:
    if not key:
        return {"success": False, "error": "API Key belum diisi."}
    key = key.strip()
    prov = (provider or "capsolver").lower()
    try:
        if prov == "2captcha":
            url = f"https://2captcha.com/res.php?key={key}&action=getbalance&json=1"
            r = requests.get(url, timeout=10).json()
            if r.get("status") == 1:
                return {"success": True, "balance": float(r.get("request", 0)), "provider": "2Captcha"}
            return {"success": False, "error": r.get("request", "API Key 2Captcha tidak valid.")}
        else: # CapSolver
            url = "https://api.capsolver.com/getBalance"
            r = requests.post(url, json={"clientKey": key}, timeout=10).json()
            if r.get("errorId") == 0:
                return {"success": True, "balance": float(r.get("balance", 0)), "provider": "CapSolver"}
            return {"success": False, "error": r.get("errorDescription", "API Key CapSolver tidak valid.")}
    except Exception as e:
        return {"success": False, "error": f"Koneksi timeout / error: {str(e)}"}

def test_proxy_connection(proxy_str: str) -> dict:
    if not proxy_str:
        return {"success": False, "error": "Proxy belum diisi."}
    norm = normalize_proxy(proxy_str)
    proxies = {"http": norm, "https": norm}
    t0 = time.time()
    try:
        r = requests.get("https://api.ipify.org?format=json", proxies=proxies, timeout=10)
        latency = int((time.time() - t0) * 1000)
        if r.status_code == 200:
            ip = r.json().get("ip", "Unknown")
            return {"success": True, "ip": ip, "latency_ms": latency}
        return {"success": False, "error": f"HTTP Error {r.status_code}"}
    except Exception as e:
        return {"success": False, "error": f"Proxy tidak dapat terhubung ({str(e)})"}
