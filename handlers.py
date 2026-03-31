import os
import uuid
import logging
import re
from datetime import datetime
from typing import Optional
from telegram import Update
from telegram.ext import ContextTypes
import easyocr
import cv2
from PIL import Image
from openai import OpenAI
from config import DEEPSEEK_API_KEY
from google_integration import upload_to_drive, append_to_sheet
from keyboards import main_menu_inline, main_menu_keyboard

logger = logging.getLogger(__name__)

TEMP_DIR = os.path.join(os.path.dirname(__file__), "temp")
os.makedirs(TEMP_DIR, exist_ok=True)

# Inisialisasi OCR
reader = easyocr.Reader(['id', 'en'], gpu=False)

# Inisialisasi DeepSeek client (jika API key tersedia)
deepseek_client = None
if DEEPSEEK_API_KEY:
    deepseek_client = OpenAI(
        api_key=DEEPSEEK_API_KEY,
        base_url="https://api.deepseek.com"
    )

# ---------- Fungsi pembantu ----------
def is_blurry(image_path, threshold=100):
    img = cv2.imread(image_path, cv2.IMREAD_GRAYSCALE)
    if img is None:
        logger.warning(f"Gambar tidak bisa dibaca: {image_path}")
        return True
    variance = cv2.Laplacian(img, cv2.CV_64F).var()
    logger.info(f"Blur variance: {variance:.2f}")
    return variance < threshold

def format_with_deepseek(raw_text: str) -> Optional[str]:
    """Kirim teks OCR ke DeepSeek API untuk diformat rapi."""
    if not deepseek_client:
        return None
    
    prompt = """Analisis teks hasil OCR dari struk/invoice berikut. Ekstrak data pengeluaran dengan ketentuan:

1. 📋 **Daftar Item**: List semua produk/jasa yang dibeli (Format: "- Nama Item: Harga").
2. ➕ **Biaya Tambahan & Penyesuaian**: Cantumkan semua biaya di luar harga barang jika ada (seperti Pajak/PPN, Service Charge, Biaya Pengiriman, atau Diskon/Potongan). 
   - Gunakan format "- Nama Biaya: Nilai". 
   - Jika ada diskon, tulis nilainya dengan tanda minus (contoh: - Diskon: -5.000).
3. 💰 **Subtotal**: Total harga sebelum biaya tambahan/diskon.
4. 💎 **Total Akhir**: Nominal akhir yang dibayarkan.

Aturan Output:
- Hanya tampilkan poin-poin di atas.
- Jangan berikan kata pengantar atau penjelasan tambahan.
- Jika sebuah informasi (misal: Pajak atau Subtotal) benar-benar tidak tertera di teks, tulis "Tidak terdeteksi".
- Pastikan semua angka dalam format mata uang yang konsisten sesuai teks asli.

Teks OCR:
"""
    try:
        response = deepseek_client.chat.completions.create(
            model="deepseek-chat",
            messages=[
                {"role": "system", "content": "Anda adalah asisten yang merapikan struk belanja."},
                {"role": "user", "content": prompt + raw_text[:2000]}
            ],
            temperature=0.2,
            max_tokens=600
        )
        return response.choices[0].message.content.strip()
    except Exception as e:
        logger.error(f"DeepSeek API error: {e}")
        return None

def compress_image(input_path, output_path, max_width=800, quality=50):
    """Kompres gambar dengan resize dan kualitas rendah."""
    img = Image.open(input_path)
    if img.width > max_width:
        ratio = max_width / img.width
        new_size = (max_width, int(img.height * ratio))
        img = img.resize(new_size, Image.Resampling.LANCZOS)
    img.save(output_path, quality=quality, optimize=True)
    logger.info(f"Image compressed: {os.path.basename(output_path)}")

def extract_text_from_image(image_path):
    """OCR pada gambar dan kembalikan teks."""
    result = reader.readtext(image_path, detail=0, paragraph=True)
    return " ".join(result).strip() if result else "(Tidak ada teks)"

def parse_deepseek_response(formatted, extracted_text):
    """Parsing output DeepSeek untuk mendapatkan total dan item."""
    if formatted:
        total_match = re.search(r'Total Akhir:\s*Rp\s*([\d.,]+)', formatted)
        amount = total_match.group(1).replace(".", "").replace(",", "") if total_match else "0"
        pattern = r'Daftar Item:\s+((?:(?!Biaya Tambahan|Subtotal|Total Akhir).)*)'
        items_match = re.search(pattern, formatted, re.DOTALL)
        items_text = items_match.group(1).strip() if items_match else formatted
    else:
        amount_match = re.search(r'Rp\s*([\d.,]+)', extracted_text)
        amount = amount_match.group(1).replace(".", "").replace(",", "") if amount_match else "0"
        items_text = extracted_text
    return amount, items_text

def save_to_google(compressed_path, upload_time, amount, items_text):
    """Upload gambar ke Drive dan append ke Sheets (sinkron)."""
    image_url = upload_to_drive(compressed_path)
    logger.info("Step 6: Uploaded to Drive, URL: {}".format(image_url))
    os.remove(compressed_path)

    date_obj = datetime.strptime(upload_time.split()[0], "%d/%m/%Y")
    sheet_date = date_obj.strftime("%Y-%m-%d")
    waktu_part = upload_time.split()[1]
    deskripsi = "Pengeluaran dari foto"

    append_to_sheet(sheet_date, waktu_part, amount, deskripsi, items_text, image_url)
    logger.info("Step 7: Appended to Sheets successfully")
    return image_url

# ---------- Handler untuk Telegram ----------
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    await update.message.reply_text(
        f"👋 Halo {user.first_name}!\n\n"
        "Kirimkan foto bukti pengeluaran. Bot akan membaca teksnya dan merapikannya dengan AI.\n"
        "Gunakan tombol di bawah untuk memulai.",
        reply_markup=main_menu_keyboard(),
    )
    await update.message.reply_text("📋 Menu Utama", reply_markup=main_menu_inline())

async def handle_text(update: Update, context: ContextTypes.DEFAULT_TYPE):
    text = update.message.text
    if "Pengeluaran" in text:
        await update.message.reply_text("📸 Silakan upload foto bukti pengeluaran.")
    else:
        await update.message.reply_text("Gunakan tombol '📸 Catat Pengeluaran' untuk memulai.")

async def add_expense_start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    await query.edit_message_text("📸 Silakan upload foto bukti pengeluaran (kirim gambar).")

async def add_expense_photo(update: Update, _context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    photo = update.message.photo[-1]
    file = await photo.get_file()

    filename = f"{user_id}_{int(update.message.date.timestamp())}_{uuid.uuid4().hex}.jpg"
    temp_path = os.path.join(TEMP_DIR, filename)
    compressed_path = os.path.join(TEMP_DIR, f"compressed_{filename}")

    try:
        # 1. Download
        logger.info("Step 1: Downloading photo...")
        await file.download_to_drive(temp_path)
        logger.info("Step 1: Photo downloaded")

        # 2. Cek blur
        logger.info("Step 2: Checking blur...")
        if is_blurry(temp_path):
            os.remove(temp_path)
            await update.message.reply_text("😞 Gambar buram, upload ulang.")
            return
        logger.info("Step 2: Blur check passed")

        # 3. Kompres gambar
        logger.info("Step 3: Compressing image...")
        compress_image(temp_path, compressed_path)
        os.remove(temp_path)
        logger.info("Step 3: Image compressed and saved")

        # 4. OCR
        logger.info("Step 4: Running OCR...")
        extracted_text = extract_text_from_image(compressed_path)
        logger.info(f"Step 4: OCR done, extracted {len(extracted_text)} chars")

        upload_time = datetime.now().strftime("%d/%m/%Y %H:%M:%S")

        # 5. Format dengan DeepSeek
        logger.info("Step 5: Calling DeepSeek API...")
        formatted = format_with_deepseek(extracted_text)
        logger.info("Step 5: DeepSeek response received")

        # 6. Parse output DeepSeek
        amount, items_text = parse_deepseek_response(formatted, extracted_text)

        # 7. Upload ke Google Drive dan simpan ke Sheets
        logger.info("Step 6: Uploading image to Google Drive...")
        image_url = save_to_google(compressed_path, upload_time, amount, items_text)

        # 8. Kirim balasan sukses
        await update.message.reply_text(
            f"✅ Data berhasil disimpan!\n\n"
            f"📸 Gambar: {image_url}\n"
            f"💰 Jumlah: {amount}\n"
            f"📝 Item: {items_text[:200]}",
            parse_mode="HTML"
        )

    except Exception as e:
        logger.error(f"Error in add_expense_photo: {e}", exc_info=True)
        for path in [temp_path, compressed_path]:
            if os.path.exists(path):
                try:
                    os.remove(path)
                except Exception:
                    pass
        await update.message.reply_text("❌ Terjadi kesalahan. Coba lagi.")

async def cancel(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("❌ Dibatalkan. Kirim /start untuk memulai lagi.")