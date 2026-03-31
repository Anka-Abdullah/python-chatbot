from telegram import InlineKeyboardButton, InlineKeyboardMarkup, ReplyKeyboardMarkup

def main_menu_keyboard():
    """Keyboard reply yang selalu muncul di bawah."""
    return ReplyKeyboardMarkup(
        [["📸 Catat Pengeluaran"]],
        resize_keyboard=True,
        input_field_placeholder="Pilih menu..."
    )

def main_menu_inline():
    """Tombol inline untuk aksi cepat."""
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("📸 Pengeluaran", callback_data="add_expense")]
    ])