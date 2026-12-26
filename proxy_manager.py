import os
from dotenv import load_dotenv
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
load_dotenv(os.path.join(BASE_DIR, ".env"), override=(os.getenv("IS_TENANT") != "true"))
import os
from dotenv import load_dotenv
_cur_dir = os.path.dirname(os.path.abspath(__file__))
import os
import re
import requests
import random
import string
from concurrent.futures import ThreadPoolExecutor

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
PROXIES_FILE = os.path.join(BASE_DIR, "proxies.txt")

_active_proxies = []
_current_index = 0

def rand_session(k=8):
    return ''.join(random.choices(string.ascii_lowercase + string.digits, k=k))

def make_sticky_proxy(proxy_url: str, ttl_minutes: int = 30) -> str:
    """
    Ensures any IPNON or DataImpulse proxy URL has a sticky session ID and TTL.
    """
    if not proxy_url:
        return proxy_url

    sess_id = rand_session()

    if "dataimpulse.com" in proxy_url:
        scheme = "http://"
        rest = proxy_url
        if "://" in proxy_url:
            scheme, rest = proxy_url.split("://", 1)
            scheme += "://"
        if "@" in rest:
            auth_part, host_part = rest.split("@", 1)
            if ":" in auth_part:
                user, pwd = auth_part.split(":", 1)
                base_user = re.sub(r'__session\.[a-zA-Z0-9]+', '', user)
                new_user = f"{base_user}__session.{sess_id}"
                return f"{scheme}{new_user}:{pwd}@{host_part}"
        return proxy_url

    if "ipnon.com" not in proxy_url:
        return proxy_url

    scheme = "http://"
    if "://" in proxy_url:
        scheme, rest = proxy_url.split("://", 1)
        scheme += "://"
    else:
        rest = proxy_url

    if "@" not in rest:
        return proxy_url

    auth_part, host_part = rest.split("@", 1)
    host_part = host_part.replace(":8080", ":893").replace(":80", ":893")
    if ":" not in host_part:
        host_part += ":893"

    if ":" not in auth_part:
        return proxy_url

    user, pwd = auth_part.split(":", 1)
    pwd = re.sub(r'_session-[a-zA-Z0-9]+', '', pwd)
    pwd = re.sub(r'_ttl-\d+', '', pwd)
    if "_country-" not in pwd:
        pwd += "_country-ID"

    new_pwd = f"{pwd}_session-{sess_id}_ttl-{ttl_minutes}"
    return f"{scheme}{user}:{new_pwd}@{host_part}"

def normalize_proxy(raw: str) -> str:
    raw = raw.strip().replace("ipnon.com:8080", "ipnon.com:893").replace("ipnon.com:80", "ipnon.com:893")
    if raw.startswith("http://") or raw.startswith("https://") or raw.startswith("socks5://"):
        return raw
    parts = raw.split(":")
    if len(parts) == 4:
        host, port, user, pwd = parts
        return f"http://{user}:{pwd}@{host}:{port}"
    if "@" in raw:
        return f"http://{raw}"
    return f"http://{raw}"

def test_single_proxy(proxy_url: str, timeout: int = 7) -> dict:
    proxies = {"http": proxy_url, "https": proxy_url}
    try:
        r = requests.get("https://api.ipify.org?format=json", proxies=proxies, timeout=timeout)
        if r.status_code == 200:
            ip = r.json().get("ip", "Unknown")
            return {"url": proxy_url, "alive": True, "ip": ip, "error": None}
        return {"url": proxy_url, "alive": False, "ip": None, "error": f"HTTP {r.status_code}"}
    except Exception as e:
        err = str(e)
        if "407" in err:
            err = "Auth / Kuota Habis (407)"
        elif "timeout" in err.lower():
            err = "Connection Timeout"
        else:
            err = "Koneksi Gagal"
        return {"url": proxy_url, "alive": False, "ip": None, "error": err}

def init_proxies(auto_check: bool = False, max_workers: int = 10):
    global _active_proxies, _current_index
    _active_proxies = []
    _current_index = 0

    if os.path.exists(PROXIES_FILE):
        with open(PROXIES_FILE, "r", encoding="utf-8-sig") as f:
            raw_lines = [l.strip() for l in f if l.strip() and not l.strip().startswith("#")]
        if raw_lines:
            _active_proxies = [normalize_proxy(l) for l in raw_lines]

    if not _active_proxies:
        env_p = os.getenv("PROXY_URL")
        if env_p:
            _active_proxies = [normalize_proxy(env_p)]

    return _active_proxies

def get_proxy_dict():
    global _current_index, _active_proxies
    if not _active_proxies:
        init_proxies(auto_check=False)

    if not _active_proxies:
        env_p = os.getenv("PROXY_URL", "")
        sticky = make_sticky_proxy(env_p, ttl_minutes=30)
        return {"http": sticky, "https": sticky}

    url = _active_proxies[_current_index % len(_active_proxies)]
    _current_index += 1
    sticky = make_sticky_proxy(url, ttl_minutes=30)
    return {"http": sticky, "https": sticky}

def get_active_count() -> int:
    return len(_active_proxies)
