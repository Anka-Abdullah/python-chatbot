import os
import json
from google.oauth2 import service_account
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload

# Konfigurasi
BASE_DIR = os.path.dirname(__file__)
SERVICE_ACCOUNT_FILE = os.path.join(BASE_DIR, "credentials.json")
SPREADSHEET_ID = "1jPjmHGq2HA1cZ2q25JKKs_TubJyIwMIo6u52vjzDjXc"
FOLDER_ID = "1hQokFy4y9emumQubO9XenwJ8LEzH_vwN"
SHEET_NAME = "Sheet1"

# Cek file
if not os.path.exists(SERVICE_ACCOUNT_FILE):
    raise FileNotFoundError(
        f"File credentials.json tidak ditemukan di {SERVICE_ACCOUNT_FILE}\n"
        "Pastikan file ada di folder yang sama dengan bot.py"
    )

# Cek apakah file bisa dibaca sebagai JSON
try:
    with open(SERVICE_ACCOUNT_FILE, 'r') as f:
        json.load(f)
except json.JSONDecodeError as e:
    raise ValueError(
        f"File credentials.json tidak valid JSON: {e}\n"
        "Periksa kembali isi file, pastikan tidak ada karakter aneh di awal."
    )

SCOPES = [
    "https://www.googleapis.com/auth/drive.file",
    "https://www.googleapis.com/auth/spreadsheets"
]
creds = service_account.Credentials.from_service_account_file(
    SERVICE_ACCOUNT_FILE, scopes=SCOPES
)

# Buat service langsung dengan credentials
drive_service = build("drive", "v3", credentials=creds)
sheets_service = build("sheets", "v4", credentials=creds)

# google_integration.py (tambahkan di akhir file)

def check_access():
    """Cek akses ke Google Drive folder dan Google Sheets.
    Return dictionary dengan status dan daftar error.
    """
    results = {"drive": False, "sheets": False, "errors": []}
    import logging
    logger = logging.getLogger(__name__)

    # Cek Drive: coba list 1 file di folder (atau shared drive)
    try:
        if FOLDER_ID:
            drive_service.files().list(
                q=f"'{FOLDER_ID}' in parents",
                pageSize=1,
                fields="files(id, name)",
                supportsAllDrives=True,
                includeItemsFromAllDrives=True
            ).execute()
        else:
            # Jika folder tidak ditentukan, coba list root
            drive_service.files().list(pageSize=1).execute()
        results["drive"] = True
        logger.info("✅ Akses ke Google Drive folder berhasil.")
    except Exception as e:
        error_msg = f"Drive access error: {e}"
        results["errors"].append(error_msg)
        logger.error(error_msg)

    # Cek Sheets: baca satu sel
    try:
        sheets_service.spreadsheets().values().get(
            spreadsheetId=SPREADSHEET_ID,
            range=f"{SHEET_NAME}!A1:A1"
        ).execute()
        results["sheets"] = True
        logger.info("✅ Akses ke Google Sheets berhasil.")
    except Exception as e:
        error_msg = f"Sheets access error: {e}"
        results["errors"].append(error_msg)
        logger.error(error_msg)

    return results

def upload_to_drive(file_path: str, folder_id: str = None) -> str:
    """Upload file ke Google Drive, set permission publik, return URL."""
    file_name = os.path.basename(file_path)
    file_metadata = {"name": file_name}
    if folder_id:
        file_metadata["parents"] = [folder_id]

    media = MediaFileUpload(file_path, resumable=True)
    uploaded = drive_service.files().create(
        body=file_metadata,
        media_body=media,
        fields="id",
        supportsAllDrives=True  # tambahkan parameter ini
    ).execute()

    file_id = uploaded.get("id")
    # Set permission publik
    drive_service.permissions().create(
        fileId=file_id,
        body={"type": "anyone", "role": "reader"},
        supportsAllDrives=True  # tambahkan juga di sini
    ).execute()
    return f"https://drive.google.com/uc?id={file_id}&export=view"

def append_to_sheet(date: str, waktu: str, jumlah: str, deskripsi: str, items: str, image_url: str):
    """Tambahkan baris baru ke Google Sheets."""
    values = [[date, waktu, jumlah, deskripsi, items, image_url]]
    body = {"values": values}
    result = sheets_service.spreadsheets().values().append(
        spreadsheetId=SPREADSHEET_ID,
        range=f"{SHEET_NAME}!A:F",
        valueInputOption="USER_ENTERED",
        body=body
    ).execute()
    return result