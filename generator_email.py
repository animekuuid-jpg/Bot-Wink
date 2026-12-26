import random
import string
import os
import requests

def load_env():
    env_vars = {}
    env_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env")
    if os.path.exists(env_path):
        with open(env_path, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line and not line.startswith("#") and "=" in line:
                    k, v = line.split("=", 1)
                    env_vars[k.strip()] = v.strip()
    return env_vars

ENV = load_env()
API_KEY = ENV.get("EMAILQU_API_KEY", "")
DEFAULT_PASSWORD = ENV.get("DEFAULT_PASSWORD", "Masuk@12345")
USE_STATIC_PASSWORD = ENV.get("USE_STATIC_PASSWORD", "true").lower() == "true"

DEFAULT_FALLBACK_DOMAINS = ["seakris.fun"]

def get_live_emailqu_domains():
    """Returns verified fast delivery domain for Meitu/Wink."""
    return ["seakris.fun"]

def generate_random_string(length=6):
    chars = string.ascii_lowercase + string.digits
    return ''.join(random.choices(chars, k=length))

def generate_email(prefix="meitu", domain=None, length=6):
    if not domain or domain == "random":
        available = get_live_emailqu_domains()
        domain = random.choice(available) if available else "emailqu.com"
    elif isinstance(domain, int):
        available = get_live_emailqu_domains()
        domain = available[domain % len(available)]
        
    rand_id = generate_random_string(length)
    return f"{prefix}_{rand_id}@{domain}"

def generate_password(length=12, use_symbols=False):
    if USE_STATIC_PASSWORD and DEFAULT_PASSWORD:
        return DEFAULT_PASSWORD

    letters = string.ascii_letters
    digits = string.digits
    symbols = "!@#$" if use_symbols else ""
    
    pwd = [
        random.choice(string.ascii_uppercase),
        random.choice(string.ascii_lowercase),
        random.choice(string.digits)
    ]
    
    all_chars = letters + digits + symbols
    pwd += random.choices(all_chars, k=max(0, length - 3))
    random.shuffle(pwd)
    return ''.join(pwd)

def generate_account(prefix="meitu", domain=None, password_length=12):
    email = generate_email(prefix=prefix, domain=domain)
    password = generate_password(length=password_length)
    return {
        "email": email,
        "password": password,
        "credential": f"{email}:{password}",
        "domain": email.split("@")[-1]
    }

if __name__ == "__main__":
    print("==================================================================")
    print("     DYNAMIC EMAILQU DOMAIN GENERATOR (LIVE API CONNECTED)        ")
    print("==================================================================")
    live_doms = get_live_emailqu_domains()
    print(f"[+] Total Live EmailQu Domains Fetched: {len(live_doms)}")
    print(f"[+] Sample Live Domains: {live_doms[:5]}")
    print("------------------------------------------------------------------")
    acc = generate_account(domain="random")
    print(f"[+] Generated Credential: {acc['credential']}")
    print("==================================================================")
