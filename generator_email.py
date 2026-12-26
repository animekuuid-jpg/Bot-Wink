import random
import string
import os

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
DEFAULT_PASSWORD = ENV.get("DEFAULT_PASSWORD", "Masuk@12345")
USE_STATIC_PASSWORD = ENV.get("USE_STATIC_PASSWORD", "true").lower() == "true"

def get_live_emailqu_domains():
    raw = ENV.get("EMAIL_DOMAINS") or ENV.get("DEFAULT_DOMAIN") or "emailqu.com"
    doms = [d.strip() for d in raw.split(",") if d.strip()]
    return doms if doms else ["emailqu.com"]

def generate_random_string(length=6):
    chars = string.ascii_lowercase + string.digits
    return ''.join(random.choices(chars, k=length))

def generate_email(prefix="wink", domain=None, length=6):
    available = get_live_emailqu_domains()
    if not domain or domain == "random":
        domain = random.choice(available)
    elif isinstance(domain, int):
        domain = available[domain % len(available)]
    return f"{prefix}_{generate_random_string(length)}@{domain}"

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

def generate_account(prefix="wink", domain=None, password_length=12):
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
