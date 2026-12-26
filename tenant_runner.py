"""
Tenant Runner - Runs an isolated bot instance for a tenant under PM2.
"""
import os
import sys
import json
import asyncio
from datetime import datetime

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
TENANTS_FILE = os.path.join(BASE_DIR, "tenants.json")

tenant_id = os.getenv("TENANT_ID")
if not tenant_id:
    print("[TENANT ERROR] TENANT_ID env variable is not set!")
    sys.exit(1)

if not os.path.exists(TENANTS_FILE):
    print(f"[TENANT ERROR] tenants.json missing at {TENANTS_FILE}")
    sys.exit(1)

try:
    with open(TENANTS_FILE, "r", encoding="utf-8") as f:
        tenants = json.load(f)
except Exception as e:
    print(f"[TENANT ERROR] Cannot read tenants.json: {e}")
    sys.exit(1)

tenant = next((t for t in tenants if t.get("id") == tenant_id), None)
if not tenant:
    print(f"[TENANT ERROR] Tenant {tenant_id} not found in tenants.json")
    sys.exit(1)

if not tenant.get("active", True):
    print(f"[TENANT INACTIVE] Tenant {tenant_id} is marked inactive. Exiting.")
    sys.exit(0)

# Check expiry
exp_str = tenant.get("expires_at", "")
if exp_str:
    try:
        exp_dt = datetime.fromisoformat(exp_str.replace("Z", ""))
        if datetime.now() > exp_dt:
            print(f"[TENANT EXPIRED] Tenant {tenant_id} expired at {exp_str}. Exiting.")
            sys.exit(0)
    except Exception:
        pass

# Configure isolated environment
data_dir = os.path.join(BASE_DIR, "tenants_data", tenant_id, "data")
results_dir = os.path.join(BASE_DIR, "tenants_data", tenant_id, "results")
os.makedirs(data_dir, exist_ok=True)
os.makedirs(results_dir, exist_ok=True)

os.environ["BOT_TOKEN"] = tenant["bot_token"]
os.environ["OWNER_ID"] = str(tenant["owner_id"])
os.environ["STORE_NAME"] = tenant.get("name", "Store Bot")
os.environ["DATA_DIR"] = data_dir
os.environ["DB_PATH"] = os.path.join(data_dir, "bot.db")
os.environ["RESULTS_DIR"] = results_dir
os.environ["IS_TENANT"] = "true"
os.environ["TENANT_ID"] = tenant_id

# Import database and bot AFTER environment is configured
import database
import bot

# Ensure database is initialized and tenant owner has owner role
try:
    database.init_db()
    database.register_or_update_user(
        user_id=tenant["owner_id"],
        username=tenant.get("bot_username", ""),
        first_name=tenant.get("name", "Owner")
    )
    # Set role to owner
    conn = database.get_connection()
    c = conn.cursor()
    c.execute("UPDATE users SET role = 'owner' WHERE user_id = ?", (tenant["owner_id"],))
    conn.commit()
    conn.close()
    print(f"[TENANT INIT] Tenant {tenant_id} ({tenant['name']}) initialized successfully.")
except Exception as e:
    print(f"[TENANT WARNING] DB initialization notice: {e}")

if __name__ == "__main__":
    try:
        asyncio.run(bot.main())
    except (KeyboardInterrupt, SystemExit):
        print(f"[TENANT SHUTDOWN] Tenant {tenant_id} stopped.")
