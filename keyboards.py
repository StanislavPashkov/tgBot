from telegram import ReplyKeyboardMarkup, InlineKeyboardMarkup, InlineKeyboardButton
from config import EXPENSE_CATEGORIES, SPREADSHEET_ID

# ── Reply keyboards ──────────────────────────────────────────────────────────

# Главное постоянное меню внизу экрана — отображается во всех основных состояниях бота
MAIN_MENU = ReplyKeyboardMarkup(
    [
        ["➕ Добавить доход", "➖ Добавить расход"],
        ["📊 Моя статистика", "👥 Статистика группы"],
        ["📋 Последние записи"],
    ],
    resize_keyboard=True,
)

# Клавиатура с единственной кнопкой отмены — используется во время ввода суммы
CANCEL_KB = ReplyKeyboardMarkup([["❌ Отмена"]], resize_keyboard=True)


# ── Inline keyboards ─────────────────────────────────────────────────────────

def welcome_kb() -> InlineKeyboardMarkup:
    """Возвращает inline-меню приветствия с кнопками всех основных действий бота."""
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("➕ Добавить доход",     callback_data="menu_income")],
        [InlineKeyboardButton("➖ Добавить расход",    callback_data="menu_expense")],
        [InlineKeyboardButton("📊 Моя статистика",    callback_data="menu_mystats")],
        [InlineKeyboardButton("👥 Статистика группы", callback_data="menu_groupstats")],
        [InlineKeyboardButton("📋 Последние записи",  callback_data="menu_history")],
    ])


def spreadsheet_link_kb() -> InlineKeyboardMarkup:
    """Возвращает inline-кнопку с прямой ссылкой на Google Таблицу проекта."""
    url = f"https://docs.google.com/spreadsheets/d/{SPREADSHEET_ID}"
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("📄 Открыть Google Таблицу", url=url)]
    ])


def categories_kb() -> InlineKeyboardMarkup:
    """
    Динамически генерирует inline-клавиатуру категорий расходов из списка EXPENSE_CATEGORIES.
    Кнопки располагаются по 2 в ряд, в конце добавляется кнопка отмены.
    """
    rows = []
    pair = []
    for i, cat in enumerate(EXPENSE_CATEGORIES):
        # callback_data содержит префикс "cat|" для однозначного распознавания в ConversationHandler
        pair.append(InlineKeyboardButton(cat, callback_data=f"cat|{cat}"))
        if len(pair) == 2:
            rows.append(pair)
            pair = []
    # Если категорий нечётное число — добавляем последнюю неполную строку
    if pair:
        rows.append(pair)
    rows.append([InlineKeyboardButton("❌ Отмена", callback_data="cancel")])
    return InlineKeyboardMarkup(rows)
