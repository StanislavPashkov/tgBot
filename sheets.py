import gspread
from google.oauth2.service_account import Credentials
from datetime import datetime
from config import CREDENTIALS_FILE, SPREADSHEET_ID

SCOPES = [
    "https://www.googleapis.com/auth/spreadsheets",
    "https://www.googleapis.com/auth/drive",
]

HEADERS = ["Дата", "Чат ID", "User ID", "Имя", "Тип", "Категория", "Сумма"]


def _client():
    """Создаёт и возвращает авторизованный клиент gspread на основе сервисного аккаунта Google."""
    creds = Credentials.from_service_account_file(CREDENTIALS_FILE, scopes=SCOPES)
    return gspread.authorize(creds)


def _sheet(chat_id: int):
    """
    Возвращает лист таблицы для указанного чата.
    Если лист с именем Chat_<chat_id> не существует — создаёт его с заголовками и форматированием.
    """
    spreadsheet = _client().open_by_key(SPREADSHEET_ID)
    name = f"Chat_{chat_id}"
    try:
        return spreadsheet.worksheet(name)
    except gspread.WorksheetNotFound:
        # Создаём новый лист с запасом строк и фиксированным числом колонок по HEADERS
        ws = spreadsheet.add_worksheet(title=name, rows=2000, cols=len(HEADERS))
        ws.append_row(HEADERS)
        # Жирное выделение строки заголовков для удобства чтения в таблице
        ws.format("A1:G1", {"textFormat": {"bold": True}})
        return ws


def add_transaction(chat_id: int, user_id: int, username: str,
                    trans_type: str, category: str, amount: float) -> None:
    """Добавляет новую строку транзакции (доход или расход) в лист соответствующего чата."""
    sheet = _sheet(chat_id)
    now = datetime.now().strftime("%d.%m.%Y %H:%M")
    # Порядок полей строго совпадает с HEADERS
    sheet.append_row([now, str(chat_id), str(user_id), username, trans_type, category, amount])


def get_user_stats(chat_id: int, user_id: int) -> tuple[float, float, float]:
    """Возвращает суммарные доходы, расходы и баланс конкретного пользователя в указанном чате."""
    records = _sheet(chat_id).get_all_records()
    # User ID сравниваем как строки — gspread может вернуть int или str в зависимости от содержимого ячейки
    income = sum(float(r["Сумма"]) for r in records
                 if str(r["User ID"]) == str(user_id) and r["Тип"] == "Доход")
    expense = sum(float(r["Сумма"]) for r in records
                  if str(r["User ID"]) == str(user_id) and r["Тип"] == "Расход")
    return income, expense, income - expense


def get_user_category_stats(chat_id: int, user_id: int) -> dict[str, float]:
    """Возвращает словарь расходов пользователя по категориям, отсортированный по убыванию суммы."""
    records = _sheet(chat_id).get_all_records()
    cats: dict[str, float] = {}
    for r in records:
        if str(r["User ID"]) == str(user_id) and r["Тип"] == "Расход":
            # Накапливаем сумму по каждой категории
            cats[r["Категория"]] = cats.get(r["Категория"], 0) + float(r["Сумма"])
    # Сортировка по убыванию — самая затратная категория идёт первой
    return dict(sorted(cats.items(), key=lambda x: x[1], reverse=True))


def get_group_stats(chat_id: int) -> dict[str, dict]:
    """
    Возвращает статистику по всем пользователям чата в виде словаря:
    { user_id: { name, income, expense } }.
    """
    records = _sheet(chat_id).get_all_records()
    stats: dict[str, dict] = {}
    for r in records:
        uid = str(r["User ID"])
        if uid not in stats:
            # Инициализируем запись при первом появлении пользователя в листе
            stats[uid] = {"name": r["Имя"], "income": 0.0, "expense": 0.0}
        if r["Тип"] == "Доход":
            stats[uid]["income"] += float(r["Сумма"])
        else:
            stats[uid]["expense"] += float(r["Сумма"])
    return stats


def get_last_transactions(chat_id: int, user_id: int, limit: int = 5) -> list[dict]:
    """Возвращает последние `limit` транзакций пользователя из листа указанного чата."""
    records = _sheet(chat_id).get_all_records()
    # Фильтруем только записи нужного пользователя, затем берём хвост списка
    user_records = [r for r in records if str(r["User ID"]) == str(user_id)]
    return user_records[-limit:]
