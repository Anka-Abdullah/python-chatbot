import logging
import os
from logging.handlers import RotatingFileHandler
from telegram.ext import Application, CommandHandler, CallbackQueryHandler, MessageHandler, filters, ContextTypes 
from telegram import Update
from config import BOT_TOKEN
from handlers import start, handle_text, add_expense_start, add_expense_photo, cancel
from google_integration import check_access
from telegram.request import HTTPXRequest

# ===== KONFIGURASI LOGGING =====
LOG_DIR = "logs"
os.makedirs(LOG_DIR, exist_ok=True)

log_formatter = logging.Formatter("%(asctime)s - %(name)s - %(levelname)s - %(message)s")

# Handler untuk console (menampilkan INFO ke atas)
console_handler = logging.StreamHandler()
console_handler.setFormatter(log_formatter)
console_handler.setLevel(logging.INFO)

# Handler untuk file (hanya ERROR dan di atasnya)
file_handler = RotatingFileHandler(
    os.path.join(LOG_DIR, "bot.log"),
    maxBytes=10 * 1024 * 1024,  # 10 MB
    backupCount=5
)
file_handler.setFormatter(log_formatter)
file_handler.setLevel(logging.ERROR)  # <-- hanya error yang masuk ke file

# Konfigurasi root logger
root_logger = logging.getLogger()
root_logger.setLevel(logging.INFO)
root_logger.addHandler(console_handler)
root_logger.addHandler(file_handler)
# ==================================

# ===== ERROR HANDLER =====
async def error_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Log errors and optionally notify admin."""
    logger = logging.getLogger(__name__)
    logger.error("Exception while handling an update:", exc_info=context.error)

    # Opsional: kirim pesan ke admin jika Anda punya ADMIN_ID
    # if ADMIN_ID:
    #     await context.bot.send_message(
    #         chat_id=ADMIN_ID,
    #         text=f"⚠️ Error: {context.error}"
    #     )

# ===== MAIN =====
def main():
    access = check_access()
    if not access["drive"] or not access["sheets"]:
        logging.error("Google Drive or Sheets access failed. Stopping bot.")
        logging.error("Errors: %s", access["errors"])
        return

    logging.info("Google Drive & Sheets accessible. Starting bot...")
    
    request = HTTPXRequest(read_timeout=30, write_timeout=30, connect_timeout=30)
    app = Application.builder().token(BOT_TOKEN).request(request).build()

    # Daftarkan handler
    app.add_handler(CommandHandler("start", start))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_text))
    app.add_handler(CallbackQueryHandler(add_expense_start, pattern="^add_expense$"))
    app.add_handler(MessageHandler(filters.PHOTO, add_expense_photo))
    app.add_handler(CommandHandler("cancel", cancel))

    # Daftarkan error handler
    app.add_error_handler(error_handler)

    logging.info("Bot berjalan...")
    app.run_polling()

if __name__ == "__main__":
    main()