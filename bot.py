import logging
from telegram import Update
from telegram.constants import ChatAction
from telegram.ext import (
    Application, CommandHandler, MessageHandler,
    CallbackQueryHandler, ConversationHandler, filters, ContextTypes,
)
from config import BOT_TOKEN
from keyboards import MAIN_MENU, CANCEL_KB, categories_kb, welcome_kb, spreadsheet_link_kb
import sheets

logging.basicConfig(
    format="%(asctime)s | %(levelname)s | %(message)s",
    level=logging.INFO,
)

# ── Conversation states ───────────────────────────────────────────────────────
MAIN, INCOME_AMOUNT, PICK_CATEGORY, EXPENSE_AMOUNT = range(4)


# ── Helpers ───────────────────────────────────────────────────────────────────

def _parse_amount(text: str):
    """Преобразует строку в число с плавающей точкой. Возвращает None если строка не является числом."""
    try:
        # Нормализуем: запятая → точка, убираем пробелы (разделители тысяч)
        return float(text.replace(",", ".").replace(" ", ""))
    except ValueError:
        return None


def _fmt(n: float) -> str:
    """Форматирует число в читаемый вид с пробелами в качестве разделителя тысяч (например: 1 234.56)."""
    # Python использует запятую как разделитель тысяч — заменяем на пробел для русской локали
    return f"{n:,.2f}".replace(",", " ")


def _build_my_stats(income: float, expense: float, balance: float, cats: dict) -> str:
    """Формирует текст личной статистики пользователя: доходы, расходы, баланс и разбивку по категориям."""
    lines = [
        "📊 *Ваша статистика*\n",
        f"💰 Доходы:   *{_fmt(income)}*",
        f"💸 Расходы:  *{_fmt(expense)}*",
        f"💼 Баланс:   *{_fmt(balance)}*",
    ]
    if cats:
        lines.append("\n📂 *Расходы по категориям:*")
        for cat, val in cats.items():
            lines.append(f"  {cat} — {_fmt(val)}")
    return "\n".join(lines)


def _build_group_stats(stats: dict) -> tuple[str, float, float]:
    """Формирует текст статистики всех участников чата. Возвращает текст, суммарные доходы и расходы группы."""
    total_in = total_ex = 0.0
    lines = ["👥 *Статистика группы*\n"]
    for data in stats.values():
        bal = data["income"] - data["expense"]
        lines.append(
            f"👤 *{data['name']}*\n"
            f"  💰 {_fmt(data['income'])}  💸 {_fmt(data['expense'])}  💼 {_fmt(bal)}"
        )
        total_in += data["income"]
        total_ex += data["expense"]
    lines += [
        "\n📈 *Итого по чату*",
        f"💰 Доходы:  *{_fmt(total_in)}*",
        f"💸 Расходы: *{_fmt(total_ex)}*",
        f"💼 Баланс:  *{_fmt(total_in - total_ex)}*",
    ]
    return "\n".join(lines), total_in, total_ex


def _build_last_records(records: list) -> str:
    """Формирует текст последних транзакций пользователя в обратном хронологическом порядке."""
    lines = ["📋 *Последние 5 записей:*\n"]
    for r in reversed(records):
        icon = "💰" if r["Тип"] == "Доход" else "💸"
        lines.append(f"{icon} {r['Дата']}  {r['Категория']}  *{_fmt(float(r['Сумма']))}*")
    return "\n".join(lines)


# ── /start ────────────────────────────────────────────────────────────────────

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Обрабатывает команду /start. Отправляет приветствие, выводит reply-меню и inline быстрое меню."""
    name = update.effective_user.first_name
    await update.message.reply_text(
        f"👋 Привет, {name}!\n\n"
        "Я помогу вести учёт доходов и расходов.\n"
        "Все данные сохраняются в Google Таблице.\n\n"
        "Выберите действие:",
        reply_markup=MAIN_MENU,
    )
    await update.message.reply_text("📋 Быстрое меню:", reply_markup=welcome_kb())
    return MAIN


# ── Add income ────────────────────────────────────────────────────────────────

async def ask_income(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Запрашивает у пользователя сумму дохода и переводит диалог в состояние ожидания ввода суммы."""
    await update.message.reply_text("💰 Введите сумму дохода:", reply_markup=CANCEL_KB)
    return INCOME_AMOUNT


async def save_income(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Валидирует введённую сумму дохода, сохраняет транзакцию в Google Таблицу и подтверждает запись."""
    if update.message.text == "❌ Отмена":
        return await _cancel(update, context)

    amount = _parse_amount(update.message.text)
    if amount is None or amount <= 0:
        await update.message.reply_text("⚠️ Введите положительное число:")
        return INCOME_AMOUNT

    await context.bot.send_chat_action(update.effective_chat.id, ChatAction.TYPING)
    u = update.effective_user
    sheets.add_transaction(update.effective_chat.id, u.id, u.full_name, "Доход", "—", amount)
    await update.message.reply_text(
        f"✅ Доход *{_fmt(amount)}* сохранён!", parse_mode="Markdown", reply_markup=MAIN_MENU,
    )
    return MAIN


# ── Add expense ───────────────────────────────────────────────────────────────

async def ask_category(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Показывает inline-клавиатуру с категориями расходов для выбора пользователем."""
    await update.message.reply_text("📂 Выберите категорию расхода:", reply_markup=categories_kb())
    return PICK_CATEGORY


async def category_chosen(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Обрабатывает нажатие кнопки категории. Сохраняет выбор в user_data и запрашивает сумму расхода."""
    query = update.callback_query
    await query.answer()

    if query.data == "cancel":
        await query.message.reply_text("❌ Отменено.", reply_markup=MAIN_MENU)
        return MAIN

    category = query.data.split("|", 1)[1]
    context.user_data["category"] = category
    await query.message.reply_text(
        f"Категория: *{category}*\n\nВведите сумму расхода:",
        parse_mode="Markdown", reply_markup=CANCEL_KB,
    )
    return EXPENSE_AMOUNT


async def save_expense(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Валидирует введённую сумму расхода, сохраняет транзакцию с категорией в Google Таблицу и подтверждает запись."""
    if update.message.text == "❌ Отмена":
        return await _cancel(update, context)

    amount = _parse_amount(update.message.text)
    if amount is None or amount <= 0:
        await update.message.reply_text("⚠️ Введите положительное число:")
        return EXPENSE_AMOUNT

    await context.bot.send_chat_action(update.effective_chat.id, ChatAction.TYPING)
    u = update.effective_user
    category = context.user_data.get("category", "Другое")
    sheets.add_transaction(update.effective_chat.id, u.id, u.full_name, "Расход", category, amount)
    await update.message.reply_text(
        f"✅ Расход *{_fmt(amount)}* в категории *{category}* сохранён!",
        parse_mode="Markdown", reply_markup=MAIN_MENU,
    )
    return MAIN


# ── Statistics ────────────────────────────────────────────────────────────────

async def my_stats(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Загружает из таблицы личную статистику пользователя (доходы, расходы, баланс, категории) и отправляет её."""
    u = update.effective_user
    chat_id = update.effective_chat.id

    loading = await update.message.reply_text("⏳ Загружаю данные...")
    income, expense, balance = sheets.get_user_stats(chat_id, u.id)
    cats = sheets.get_user_category_stats(chat_id, u.id)
    await loading.edit_text(_build_my_stats(income, expense, balance, cats), parse_mode="Markdown")
    return MAIN


async def group_stats(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Загружает из таблицы статистику всех участников чата и отправляет её вместе с кнопкой-ссылкой на таблицу."""
    chat_id = update.effective_chat.id

    loading = await update.message.reply_text("⏳ Загружаю данные...")
    stats = sheets.get_group_stats(chat_id)
    if not stats:
        await loading.edit_text("📊 Нет данных для этого чата.")
        return MAIN

    text, _, _ = _build_group_stats(stats)
    await loading.edit_text(text, parse_mode="Markdown")
    await update.message.reply_text("📄 Смотреть полные данные:", reply_markup=spreadsheet_link_kb())
    return MAIN


async def last_records(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Загружает из таблицы последние 5 транзакций пользователя и отправляет их в виде списка."""
    u = update.effective_user
    chat_id = update.effective_chat.id

    loading = await update.message.reply_text("⏳ Загружаю данные...")
    records = sheets.get_last_transactions(chat_id, u.id, limit=5)
    if not records:
        await loading.edit_text("📋 Записей пока нет.")
        return MAIN

    await loading.edit_text(_build_last_records(records), parse_mode="Markdown")
    return MAIN


# ── Welcome menu callbacks ────────────────────────────────────────────────────

async def menu_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Обрабатывает нажатия inline-кнопок быстрого меню приветствия. Маршрутизирует действие по полю callback_data."""
    query = update.callback_query
    await query.answer()
    action = query.data
    msg = query.message
    u = update.effective_user
    chat_id = update.effective_chat.id

    if action == "menu_income":
        # Запускает сценарий добавления дохода
        await msg.reply_text("💰 Введите сумму дохода:", reply_markup=CANCEL_KB)
        return INCOME_AMOUNT

    if action == "menu_expense":
        # Запускает сценарий добавления расхода
        await msg.reply_text("📂 Выберите категорию расхода:", reply_markup=categories_kb())
        return PICK_CATEGORY

    if action == "menu_mystats":
        # Показывает личную статистику
        loading = await msg.reply_text("⏳ Загружаю данные...")
        income, expense, balance = sheets.get_user_stats(chat_id, u.id)
        cats = sheets.get_user_category_stats(chat_id, u.id)
        await loading.edit_text(_build_my_stats(income, expense, balance, cats), parse_mode="Markdown")
        return MAIN

    if action == "menu_groupstats":
        # Показывает статистику всей группы и ссылку на таблицу
        loading = await msg.reply_text("⏳ Загружаю данные...")
        stats = sheets.get_group_stats(chat_id)
        if not stats:
            await loading.edit_text("📊 Нет данных для этого чата.")
            return MAIN
        text, _, _ = _build_group_stats(stats)
        await loading.edit_text(text, parse_mode="Markdown")
        await msg.reply_text("📄 Смотреть полные данные:", reply_markup=spreadsheet_link_kb())
        return MAIN

    if action == "menu_history":
        # Показывает последние 5 транзакций
        loading = await msg.reply_text("⏳ Загружаю данные...")
        records = sheets.get_last_transactions(chat_id, u.id, limit=5)
        if not records:
            await loading.edit_text("📋 Записей пока нет.")
            return MAIN
        await loading.edit_text(_build_last_records(records), parse_mode="Markdown")
        return MAIN

    return MAIN


# ── Cancel ────────────────────────────────────────────────────────────────────

async def _cancel(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Отменяет текущее действие и возвращает пользователя в главное меню."""
    await update.message.reply_text("❌ Отменено.", reply_markup=MAIN_MENU)
    return MAIN


# ── Main ──────────────────────────────────────────────────────────────────────

def main() -> None:
    """Инициализирует приложение, регистрирует ConversationHandler со всеми состояниями и запускает polling."""
    app = Application.builder().token(BOT_TOKEN).build()

    conv = ConversationHandler(
        entry_points=[
            CommandHandler("start", start),
            CallbackQueryHandler(menu_callback, pattern="^menu_"),
        ],
        states={
            MAIN: [
                MessageHandler(filters.Regex("^➕ Добавить доход$"), ask_income),
                MessageHandler(filters.Regex("^➖ Добавить расход$"), ask_category),
                MessageHandler(filters.Regex("^📊 Моя статистика$"), my_stats),
                MessageHandler(filters.Regex("^👥 Статистика группы$"), group_stats),
                MessageHandler(filters.Regex("^📋 Последние записи$"), last_records),
                CallbackQueryHandler(menu_callback, pattern="^menu_"),
            ],
            INCOME_AMOUNT: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, save_income)
            ],
            PICK_CATEGORY: [
                CallbackQueryHandler(category_chosen, pattern=r"^cat\||^cancel$")
            ],
            EXPENSE_AMOUNT: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, save_expense)
            ],
        },
        fallbacks=[CommandHandler("start", start)],
        per_user=True,
        per_chat=False,
    )

    app.add_handler(conv)
    logging.info("Bot started.")
    app.run_polling(drop_pending_updates=True)


if __name__ == "__main__":
    main()
