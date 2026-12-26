"""
CLI: Add Tenant Bot
Usage: python add_tenant.py --name="Nama Toko" --token="BOT_TOKEN" --owner=123456789 --days=30
"""
import sys
import argparse
import tenant_manager

def main():
    parser = argparse.ArgumentParser(description="Tambah / Perpanjang Bot Sewa (Tenant)")
    parser.add_argument("--name", type=str, required=True, help="Nama Toko / Brand Penyewa")
    parser.add_argument("--token", type=str, required=True, help="Bot Token Telegram dari @BotFather")
    parser.add_argument("--owner", type=int, required=True, help="ID Telegram Owner / Penyewa")
    parser.add_argument("--days", type=int, default=30, help="Durasi sewa dalam hari (default 30)")
    parser.add_argument("--code", type=str, default="bot", help="Kode bot (contoh: wink, meitu, picsart, hma, nordvpn)")

    args = parser.parse_args()

    print(f"\n[+] Memverifikasi token & mendaftarkan bot sewa '{args.name}'...")
    success, msg, tenant = tenant_manager.add_tenant(
        bot_code=args.code,
        name=args.name,
        token=args.token,
        owner_id=args.owner,
        days=args.days
    )

    if not success:
        print(f"\n[-] GAGAL: {msg}\n")
        sys.exit(1)

    print("\n====================================")
    print("✅ BOT SEWA BERHASIL DIAKTIFKAN!")
    print("====================================")
    print(f"ID Tenant    : {tenant.get('id')}")
    print(f"Nama Toko    : {tenant.get('name')}")
    print(f"Bot Username : @{tenant.get('bot_username')}")
    print(f"Owner ID     : {tenant.get('owner_id')}")
    print(f"Expired Pada : {tenant.get('expires_at')}")
    print(f"PM2 Process  : {args.code}-tenant-{tenant.get('id')} (ONLINE)")
    print("====================================\n")

if __name__ == "__main__":
    main()
