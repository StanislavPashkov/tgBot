import os
from dotenv import load_dotenv

load_dotenv()

BOT_TOKEN = os.getenv("BOT_TOKEN")
SPREADSHEET_ID = os.getenv("SPREADSHEET_ID")
CREDENTIALS_FILE = os.getenv("CREDENTIALS_FILE", "credentials.json")

EXPENSE_CATEGORIES = [
    "🛒 Продукты",
    "👗 Одежда",
    "💪 Фитнес",
    "🚗 Транспорт",
    "🍕 Кафе / Рестораны",
    "💊 Здоровье",
]
