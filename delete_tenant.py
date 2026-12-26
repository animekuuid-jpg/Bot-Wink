"""
CLI: List & Delete Tenant Bots
"""
import sys
import argparse
import tenant_manager

def list_cmd():
    tenants = tenant_manager.list_tenants_info()
    if not tenants:
        print("\nBelum ada bot sewa yang terdaftar.\n")
        return

    print(f"\n=== DAFTAR BOT SEWA TERDAFTAR ({len(tenants)} Bot) ===")
    for i, t in enumerate(tenants, 1):
        print(f"{i}. [{t['id']}] {t['name']}")
        print(f"   Bot      : @{t['bot_username']}")
        print(f"   Owner ID : {t['owner_id']}")
        print(f"   Status   : {t['status']} ({t['days_left']} hari lagi)")
        print(f"   Expired  : {t['expires_at']}")
        print("--------------------------------------------------")
    print()

def delete_cmd():
    parser = argparse.ArgumentParser(description="Hapus Bot Sewa")
    parser.add_argument("--id", type=str, required=True, help="ID Tenant (contoh: tenant_68dcf0)")
    parser.add_argument("--code", type=str, default="bot", help="Kode bot")
    args = parser.parse_args()

    success, msg = tenant_manager.delete_tenant(args.id, args.code)
    if success:
        print(f"\n[+] {msg}\n")
    else:
        print(f"\n[-] {msg}\n")

if __name__ == "__main__":
    if len(sys.argv) > 1 and "--id" in sys.argv[1]:
        delete_cmd()
    else:
        list_cmd()
