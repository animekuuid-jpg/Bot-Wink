"""
Inline Keyboards for Wink Auto Create & Checker Telegram Bot.
Rules:
1. No emojis in button text (clean, minimalist layout).
2. Styled buttons using 'style' attribute (primary, success, danger).
3. 2-column grid layout for customer and admin menus.
"""
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton


def main_menu_keyboard(is_admin_user: bool = False) -> InlineKeyboardMarkup:
    """
    Main menu keyboard in 2-column grid format with styles and no emojis.
    """
    buttons = [
        [
            InlineKeyboardButton(text="Buat 1 Akun Wink", callback_data="btn_create_single", style="primary"),
            InlineKeyboardButton(text="Buat Multi Akun", callback_data="btn_create_multi", style="primary")
        ],
        [
            InlineKeyboardButton(text="Cek 1 Akun Wink", callback_data="btn_check_single", style="primary"),
            InlineKeyboardButton(text="Cek Multi Akun", callback_data="btn_check_multi", style="primary")
        ],
        [
            InlineKeyboardButton(text="Riwayat Akun", callback_data="btn_history", style="success"),
            InlineKeyboardButton(text="Status Akun", callback_data="btn_my_status", style="success")
        ]
    ]

    if is_admin_user:
        buttons.append([
            InlineKeyboardButton(text="Pengaturan Config", callback_data="btn_config_menu", style="primary"),
            InlineKeyboardButton(text="Panel Admin", callback_data="btn_admin_panel", style="danger")
        ])
        buttons.append([
            InlineKeyboardButton(text="Panduan", callback_data="btn_guide", style="success")
        ])
    else:
        buttons.append([
            InlineKeyboardButton(text="Pengaturan Config", callback_data="btn_config_menu", style="primary"),
            InlineKeyboardButton(text="Panduan", callback_data="btn_guide", style="success")
        ])
        buttons.append([
            InlineKeyboardButton(text="Hubungi Admin", callback_data="btn_contact_admin", style="primary")
        ])

    return InlineKeyboardMarkup(inline_keyboard=buttons)


def admin_panel_keyboard(is_master: bool = False) -> InlineKeyboardMarkup:
    """
    Admin control panel in 2-column grid format with styles and no emojis.
    """
    buttons = [
        [
            InlineKeyboardButton(text="Statistik Server", callback_data="btn_admin_stats", style="primary"),
            InlineKeyboardButton(text="Daftar Pengguna", callback_data="btn_admin_users", style="primary")
        ],
        [
            InlineKeyboardButton(text="Unduh Database Akun", callback_data="btn_admin_download", style="success"),
            InlineKeyboardButton(text="Status Proxy", callback_data="btn_admin_proxy", style="success")
        ],
        [
            InlineKeyboardButton(text="Broadcast Pesan", callback_data="btn_admin_broadcast", style="primary"),
            InlineKeyboardButton(text="Pengaturan", callback_data="btn_admin_settings", style="primary")
        ]
    ]
    if is_master:
        buttons.append([
            InlineKeyboardButton(text="Kelola Bot Sewa", callback_data="tenant_btn_menu", style="success")
        ])
    buttons.append([
        InlineKeyboardButton(text="Kembali ke Menu", callback_data="btn_main_menu", style="danger")
    ])
    return InlineKeyboardMarkup(inline_keyboard=buttons)


def multi_create_keyboard() -> InlineKeyboardMarkup:
    """
    Batch creation selection in 2-column grid format.
    """
    buttons = [
        [
            InlineKeyboardButton(text="2 Akun", callback_data="create_batch_2", style="primary"),
            InlineKeyboardButton(text="3 Akun", callback_data="create_batch_3", style="primary")
        ],
        [
            InlineKeyboardButton(text="5 Akun", callback_data="create_batch_5", style="primary"),
            InlineKeyboardButton(text="10 Akun", callback_data="create_batch_10", style="primary")
        ],
        [
            InlineKeyboardButton(text="Jumlah Kustom", callback_data="create_batch_custom", style="primary"),
            InlineKeyboardButton(text="Kembali ke Menu", callback_data="btn_main_menu", style="danger")
        ]
    ]
    return InlineKeyboardMarkup(inline_keyboard=buttons)


def history_keyboard(has_accounts: bool = True) -> InlineKeyboardMarkup:
    """
    User account history actions in 2-column grid format.
    """
    buttons = []
    if has_accounts:
        buttons.append([
            InlineKeyboardButton(text="Unduh File TXT", callback_data="btn_download_history", style="success"),
            InlineKeyboardButton(text="Segarkan Data", callback_data="btn_history", style="primary")
        ])
    buttons.append([
        InlineKeyboardButton(text="Kembali ke Menu", callback_data="btn_main_menu", style="danger")
    ])
    return InlineKeyboardMarkup(inline_keyboard=buttons)


def cancel_keyboard(target_action: str = "btn_main_menu") -> InlineKeyboardMarkup:
    """
    Single cancel action button with danger style.
    """
    buttons = [
        [
            InlineKeyboardButton(text="Batal Operasi", callback_data=target_action, style="danger")
        ]
    ]
    return InlineKeyboardMarkup(inline_keyboard=buttons)


def back_to_main_keyboard() -> InlineKeyboardMarkup:
    """
    Back button to return to main menu.
    """
    buttons = [
        [
            InlineKeyboardButton(text="Kembali ke Menu Utama", callback_data="btn_main_menu", style="primary")
        ]
    ]
    return InlineKeyboardMarkup(inline_keyboard=buttons)


def back_to_admin_keyboard() -> InlineKeyboardMarkup:
    """
    Back button to return to admin panel.
    """
    buttons = [
        [
            InlineKeyboardButton(text="Kembali ke Panel Admin", callback_data="btn_admin_panel", style="danger")
        ]
    ]
    return InlineKeyboardMarkup(inline_keyboard=buttons)


def password_choice_keyboard(mode: str, count: int = 1, default_pwd: str = "Akunlama@123") -> InlineKeyboardMarkup:
    """
    Password mode selection (Default vs Custom).
    mode: 'single' or 'multi'
    """
    buttons = [
        [
            InlineKeyboardButton(text=f"Default: {default_pwd}", callback_data=f"pwd_def_{mode}_{count}", style="primary")
        ],
        [
            InlineKeyboardButton(text="Kustom Password", callback_data=f"pwd_cust_{mode}_{count}", style="primary")
        ],
        [
            InlineKeyboardButton(text="Kembali ke Menu", callback_data="btn_main_menu", style="danger")
        ]
    ]
    return InlineKeyboardMarkup(inline_keyboard=buttons)


def stop_task_keyboard(user_id: int) -> InlineKeyboardMarkup:
    """
    Cancel/Stop running process button.
    """
    buttons = [
        [
            InlineKeyboardButton(text="Batalkan / Stop Proses", callback_data=f"btn_stop_task_{user_id}", style="danger")
        ]
    ]
    return InlineKeyboardMarkup(inline_keyboard=buttons)


def admin_settings_keyboard() -> InlineKeyboardMarkup:
    """
    Settings menu keyboard with option to change default password.
    """
    buttons = [
        [
            InlineKeyboardButton(text="Ubah Default Password", callback_data="btn_admin_change_def_pwd", style="primary")
        ],
        [
            InlineKeyboardButton(text="Kembali ke Panel Admin", callback_data="btn_admin_panel", style="danger")
        ]
    ]
    return InlineKeyboardMarkup(inline_keyboard=buttons)



# -----------------------------------------------------------------
# BYOC CONFIGURATION KEYBOARDS
# -----------------------------------------------------------------
def config_menu_keyboard(has_captcha: bool = True) -> InlineKeyboardMarkup:
    buttons = []
    if has_captcha:
        buttons.append([
            InlineKeyboardButton(text="Set Captcha Key", callback_data="cfg_set_captcha", style="primary"),
            InlineKeyboardButton(text="Set Proxy", callback_data="cfg_set_proxy", style="primary")
        ])
    else:
        buttons.append([
            InlineKeyboardButton(text="Set Proxy", callback_data="cfg_set_proxy", style="primary")
        ])
    
    buttons.append([
        InlineKeyboardButton(text="Test Koneksi Config", callback_data="cfg_test_conn", style="success"),
        InlineKeyboardButton(text="Reset Config", callback_data="cfg_reset", style="danger")
    ])
    buttons.append([
        InlineKeyboardButton(text="Set Password Default Saya", callback_data="cfg_set_default_password", style="success")
    ])
    buttons.append([
        InlineKeyboardButton(text="Kembali ke Menu", callback_data="btn_main_menu", style="primary")
    ])
    return InlineKeyboardMarkup(inline_keyboard=buttons)


def captcha_provider_keyboard() -> InlineKeyboardMarkup:
    buttons = [
        [
            InlineKeyboardButton(text="CapSolver", callback_data="cfg_prov_capsolver", style="primary"),
            InlineKeyboardButton(text="2Captcha", callback_data="cfg_prov_2captcha", style="primary")
        ],
        [
            InlineKeyboardButton(text="Batal", callback_data="btn_config_menu", style="danger")
        ]
    ]
    return InlineKeyboardMarkup(inline_keyboard=buttons)


def cancel_config_keyboard() -> InlineKeyboardMarkup:
    buttons = [
        [InlineKeyboardButton(text="Batal", callback_data="btn_config_menu", style="danger")]
    ]
    return InlineKeyboardMarkup(inline_keyboard=buttons)