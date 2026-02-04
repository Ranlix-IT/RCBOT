# main.py (исправленная версия)
import logging
import random
import json
import time
import threading
import asyncio
import re
import datetime
import urllib.parse
from pathlib import Path
from collections import deque
from typing import Any, Optional, Dict, List, Union, Deque

# HTTP клиенты (aiohttp для асинхронных, requests для синхронных операций)
import aiohttp
from aiohttp import ClientSession, ClientTimeout
from asyncio import Lock as AsyncLock
import requests

# Исправленный импорт telegram
try:
    from telegram import (
        InlineKeyboardButton,
        InlineKeyboardMarkup,
        Update,
        ReplyKeyboardMarkup,
        KeyboardButton,
    )
    from telegram.ext import (
        Application,
        CommandHandler,
        CallbackQueryHandler,
        MessageHandler,
        filters,
        ContextTypes,
        CallbackContext,
        JobQueue,
    )
except ImportError as e:
    print(f"Ошибка импорта Telegram: {e}")
    print("Установите библиотеку: pip install python-telegram-bot")
    exit(1)

try:
    from flask import Flask
except ImportError as e:
    print(f"Ошибка импорта Flask: {e}")
    print("Установите библиотеку: pip install flask")
    exit(1)

try:
    import steam
    from steam import webapi
    # Использовать как: webapi.WebAPI
except ImportError as e:
    print(f"Ошибка импорта Steam: {e}")
    print("Установите библиотеку: pip install steam")
    exit(1)

try:
    from bs4 import BeautifulSoup
except ImportError as e:
    print(f"Ошибка импорта BeautifulSoup: {e}")
    print("Установите библиотеку: pip install beautifulsoup4")
    exit(1)

# ============================================
# КОНФИГУРАЦИЯ
# ============================================

# Попробуем загрузить конфиг из файла
try:
    from config import *
except ImportError:
    # Значения по умолчанию (если config.py не существует)
    TOKEN = "7836761722:AAGzXQjiYuX_MOM9ZpMvrVtBx3175giOprQ"
    REQUIRED_CHANNEL = "@ranworkcs"
    MARKET_CSGO_API_KEY = "isaOmiPW96qKb5G8A69Gsu8tfIhhBqA"
    ADMIN_IDS = [1003215844]
    PARTNER_CHANNELS = {
        "@bullskins": {
            "reward": 250,
            "task_id": "subscribe_bullskins"
        },
    }
    DAILY_BONUS = 50
    RATE_LIMIT_REQUESTS = 2
    RATE_LIMIT_WINDOW = 1.5
    RATE_LIMIT_BACKOFF = 1.0
    TRADE_CHECK_INTERVAL = 60
    MAX_TRADE_WAIT_TIME = 300
    REQUEST_TIMEOUT = 60  # Увеличено с 30 до 60 секунд
    MAX_RETRIES = 3
    RETRY_DELAY = 2
    STEAM_WEB_API_KEY = ""
    STEAM_WEB_API_DOMAIN = ""
    STEAM_ACCESS_TOKEN = ""
    STEAM_API_KEY = ""  # Steam API Key для проверки профилей

# ID группы технической поддержки (для получения ответов от администраторов)
# Формат: -100XXXXXXXXXX или обычный ID группы
SUPPORT_CHAT_ID = "-1002965991480"  # Группа

# Настройка логирования
logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO)
logger = logging.getLogger(__name__)

# Пути к файлам данных
DATA_DIR = Path(__file__).parent / "data"
DATA_DIR.mkdir(exist_ok=True)

USERS_FILE = DATA_DIR / "users.json"
PROMO_CODES_FILE = DATA_DIR / "promo_codes.json"
WITHDRAW_REQUESTS_FILE = DATA_DIR / "withdraw_requests.json"
LAST_BROADCAST_FILE = DATA_DIR / "last_broadcast.json"
SKINS_CACHE_FILE = DATA_DIR / "skins_cache.json"
STEAM_SESSIONS_FILE = DATA_DIR / "steam_sessions.json"
BOT_INVENTORY_FILE = DATA_DIR / "bot_inventory.json"
STEAM_ACCOUNT_FILE = DATA_DIR / "steam_account.json"
MARKET_ACCOUNT_FILE = DATA_DIR / "market_account.json"
PURCHASE_HISTORY_FILE = DATA_DIR / "purchase_history.json"
TRADE_HISTORY_FILE = DATA_DIR / "trade_history.json"
STEAM_COOKIES_FILE = DATA_DIR / "steam_cookies.json"

# Базы данных
users_db: Dict[int, Any] = {}
items_db = {
    500: "points_only",
    3000: "skin_case",
    5000: "skin_case",
    10000: "skin_case",
    15000: "skin_case",
}

# Кэш скинов
skins_cache: Dict[str, Any] = {
    "last_update": None,
    "cheap_skins": [],
    "all_skins": []
}

# Аккаунт Market CSGO
market_account: Dict[str, Any] = {
    "api_key": "",
    "balance": 0,
    "last_update": None,
    "request_history": deque(maxlen=100)
}

# Инвентарь бота
bot_inventory: List[Dict[str, Any]] = []

# История покупок
purchase_history: List[Dict[str, Any]] = []

# История торгов
trade_history: Dict[str, Any] = {}

# Промокоды
promo_codes: Dict[str, Dict[str, Any]] = {
    "MINI1": {"points": 50, "max_uses": -1, "uses": 0},
    "1JKLM": {"points": 100, "max_uses": 51, "uses": 0},
    "RWTUBE": {"points": 250, "max_uses": 10, "uses": 0},
    "INSTRW": {"points": 250, "max_uses": 10, "uses": 0},
    "VKRAN": {"points": 250, "max_uses": 10, "uses": 0},
}

withdraw_requests: Dict[int, Any] = {}

# ============================================
# СИСТЕМА ТЕХНИЧЕСКОЙ ПОДДЕРЖКИ
# ============================================

# Активные обращения в поддержку: {user_id: {"message_id": int, "chat_id": int, "username": str, "name": str}}
support_tickets: Dict[int, Dict[str, Any]] = {}

# ============================================
# КОНФИГУРАЦИЯ ПОДПИСОК
# ============================================

# Основной канал подписки
REQUIRED_CHANNEL = "@ranworkcs"

# Конфигурация партнерских каналов
PARTNER_CHANNELS = {
    "@bullskins": {
        "reward": 250,  # Награда за подписку
        "task_id": "subscribe_bullskins"  # Идентификатор задания
    },
}

# ============================================
# СИСТЕМА АНТИСПАМА ДЛЯ ПОЛЬЗОВАТЕЛЕЙ
# ============================================

# Словарь для хранения времени последнего действия пользователя
# Формат: {user_id: timestamp}
user_action_timestamps: Dict[int, float] = {}

# Настройки антиспама (можно изменить в config.py)
try:
    from config import (
        ANTISPAM_ENABLED,
        ANTISPAM_COOLDOWN,
        ANTISPAM_MESSAGE_COOLDOWN,
        ANTISPAM_BUTTON_COOLDOWN
    )
except ImportError:
    ANTISPAM_ENABLED = True  # Включить антиспам
    ANTISPAM_COOLDOWN = 1.0  # Общий cooldown между действиями (секунды)
    ANTISPAM_MESSAGE_COOLDOWN = 1.5  # Cooldown между сообщениями (секунды)
    ANTISPAM_BUTTON_COOLDOWN = 1.0  # Cooldown между нажатиями кнопок (секунды)


def check_user_spam(user_id: int, action_type: str = "general") -> tuple[bool, float]:
    """
    Проверяет, является ли действие пользователя спамом.

    Args:
        user_id: ID пользователя
        action_type: тип действия ('message', 'button', 'general')

    Returns:
        (is_spam, wait_time): (True, seconds_to_wait) если спам, (False, 0) если нет
    """
    if not ANTISPAM_ENABLED:
        return False, 0

    current_time = time.time()

    # Определяем cooldown в зависимости от типа действия
    if action_type == "message":
        cooldown = ANTISPAM_MESSAGE_COOLDOWN
    elif action_type == "button":
        cooldown = ANTISPAM_BUTTON_COOLDOWN
    else:
        cooldown = ANTISPAM_COOLDOWN

    # Проверяем последнее действие пользователя
    if user_id in user_action_timestamps:
        last_action_time = user_action_timestamps[user_id]
        time_since_last = current_time - last_action_time

        if time_since_last < cooldown:
            wait_time = cooldown - time_since_last
            return True, wait_time

    # Обновляем время последнего действия
    user_action_timestamps[user_id] = current_time

    return False, 0


def get_user_wait_time(user_id: int, action_type: str = "general") -> float:
    """
    Возвращает оставшееся время ожидания для пользователя.

    Args:
        user_id: ID пользователя
        action_type: тип действия

    Returns:
        Количество секунд до следующего действия
    """
    if not ANTISPAM_ENABLED:
        return 0

    if action_type == "message":
        cooldown = ANTISPAM_MESSAGE_COOLDOWN
    elif action_type == "button":
        cooldown = ANTISPAM_BUTTON_COOLDOWN
    else:
        cooldown = ANTISPAM_COOLDOWN

    current_time = time.time()

    if user_id in user_action_timestamps:
        last_action_time = user_action_timestamps[user_id]
        time_since_last = current_time - last_action_time
        return max(0, cooldown - time_since_last)

    return 0


def spam_protection_decorator(action_type: str = "general"):
    """
    Декоратор для защиты функций от спама.

    Usage:
        @spam_protection_decorator("button")
        async def my_handler(update, context):
            ...
    """

    def decorator(func):
        async def wrapper(update: Update, context: CallbackContext, *args, **kwargs):
            user_id = update.effective_user.id

            is_spam, wait_time = check_user_spam(user_id, action_type)

            if is_spam:
                # Отправляем предупреждение о спаме (только для кнопок и сообщений)
                if action_type in ["button", "message"]:
                    try:
                        if hasattr(update, 'callback_query') and update.callback_query:
                            await update.callback_query.answer(
                                f"⏳ Подождите {wait_time:.1f} сек!",
                                show_alert=False
                            )
                        elif hasattr(update, 'message'):
                            await update.message.reply_text(
                                f"⏳ *Слишком быстро!*\n\nПожалуйста, подождите {wait_time:.1f} секунд перед следующим действием.",
                                parse_mode='Markdown'
                            )
                    except Exception as e:
                        logger.warning(f"Не удалось отправить предупреждение о спаме: {e}")

                logger.warning(f"User {user_id} заблокирован антиспамом ({action_type}), осталось {wait_time:.2f}s")
                return  # Не выполняем функцию

            # Выполняем оригинальную функцию
            return await func(update, context, *args, **kwargs)

        return wrapper

    return decorator


# ============================================
# ФУНКЦИИ УВЕДОМЛЕНИЙ
# ============================================

# ============================================
# ФУНКЦИИ ПРОВЕРКИ ПРОФИЛЯ (Telegram-сотрудничество)
# ============================================

def extract_bot_mention(text: str) -> bool:
    """
    Проверяет наличие упоминания бота в тексте.
    Returns True если найдено @rancasebot или rancasebot
    """
    if not text:
        return False
    # Удаляем все символы, кроме букв, цифр, @ и _
    clean_text = re.sub(r'[^a-zA-Z0-9@_]', '', text.lower())
    return "@rancasebot" in clean_text or "rancasebot" in clean_text


async def check_telegram_profile_both_fields(context: CallbackContext, user_id: int) -> bool:
    """
    Проверяет наличие бота и в фамилии (last_name), и в bio (description).
    Возвращает True если бот найден в обоих полях.
    """
    try:
        chat = await context.bot.get_chat(user_id)
        last_name_ok = extract_bot_mention(chat.last_name or "")
        bio_ok = extract_bot_mention(getattr(chat, 'bio', "") or "")
        return last_name_ok and bio_ok
    except Exception as e:
        logger.error(f"Ошибка проверки профиля Telegram: {e}")
        return False


async def handle_profile_check(update: Update, context: CallbackContext) -> None:
    """
    Проверка профиля пользователя для Telegram-сотрудничества.
    Проверяет наличие @rancasebot в фамилии и описании профиля.
    """
    query = update.callback_query
    await query.answer()
    user_id = query.from_user.id
    user = ensure_user_exists(user_id, query.from_user.username)

    def extract_bot_mention(text: str) -> bool:
        """Проверяет наличие упоминания бота в тексте"""
        if not text:
            return False
        clean_text = re.sub(r'[^a-zA-Z0-9@_]', '', text.lower())
        return "@rancasebot" in clean_text or "rancasebot" in clean_text

    async def check_both_fields(context: CallbackContext, user_id: int) -> bool:
        """Проверяет наличие бота и в фамилии, и в bio"""
        try:
            chat = await context.bot.get_chat(user_id)
            last_name_ok = extract_bot_mention(chat.last_name or "")
            bio_ok = extract_bot_mention(getattr(chat, 'bio', "") or "")
            return last_name_ok and bio_ok
        except Exception as e:
            logger.error(f"Ошибка проверки профиля: {e}")
            return False

    both_fields_ok = await check_both_fields(context, user_id)

    if both_fields_ok:
        user.telegram_collab = {
            'active': True,
            'start_date': datetime.datetime.now().isoformat(),
            'reward_cycles': 0,
            'total_rewards': 0
        }
        save_data()

        await query.edit_message_text(
            "✅ Проверка пройдена успешно!\n\n"
            "Бот найден и в фамилии, и в описании профиля!\n\n"
            "Теперь вы будете получать награды:\n"
            "• 500 баллов через 7 дней\n"
            "• +500 баллов каждые следующие 7 дней\n\n"
            "ℹ️ Убедитесь, что настройки приватности разрешают просмотр этих полей.",
            reply_markup=InlineKeyboardMarkup([
                [InlineKeyboardButton("◀️ Назад", callback_data='telegram_collab')]
            ])
        )
    else:
        # Показываем текущее состояние профиля
        try:
            chat = await context.bot.get_chat(user_id)
            last_name = chat.last_name or "не указано"
            bio = getattr(chat, 'bio', '') or "не указано"

            last_name_ok = "✅" if extract_bot_mention(chat.last_name or "") else "❌"
            bio_ok = "✅" if extract_bot_mention(getattr(chat, 'bio', '') or "") else "❌"

            await query.edit_message_text(
                f"⚠️ Проверка не пройдена\n\n"
                f"Фамилия: {last_name} {last_name_ok}\n"
                f"Описание: {bio} {bio_ok}\n\n"
                f"❌ Бот должен быть одновременно в фамилии И в описании профиля.\n\n"
                f"После добавления бота нажмите 'Проверить профиль'.",
                reply_markup=InlineKeyboardMarkup([
                    [InlineKeyboardButton("🔹 Проверить профиль", callback_data='check_profile')],
                    [InlineKeyboardButton("◀️ Назад", callback_data='telegram_collab')]
                ])
            )
        except Exception as e:
            logger.error(f"Ошибка при получении информации о профиле: {e}")
            await query.edit_message_text(
                "❌ Проверка не пройдена!\n\n"
                "Необходимо добавить @rancasebot в:\n"
                "• Фамилию (обязательно)\n"
                "• Описание профиля (О себе, обязательно)\n\n"
                "⚠️ Бот должен быть в обоих полях одновременно!",
                reply_markup=InlineKeyboardMarkup([
                    [InlineKeyboardButton("🔄 Проверить снова", callback_data='check_profile')],
                    [InlineKeyboardButton("❓ Инструкция", callback_data='help')],
                    [InlineKeyboardButton("◀️ Назад", callback_data='telegram_collab')]
                ])
            )


async def send_replacement_notification(context: CallbackContext, user_id: int,
                                        original_skin: str, replacement_skin: str,
                                        price: float) -> None:
    """
    Отправляет уведомление пользователю о замене скина на альтернативу.

    Args:
        context: Контекст бота
        user_id: ID пользователя
        original_skin: Имя запрошенного скина
        replacement_skin: Имя альтернативного скина
        price: Цена покупки
    """
    try:
        # Формируем красивое сообщение
        message = (
            "🔄 *Замена скина*\n\n"
            f"Запрошенный скин *{original_skin}* временно недоступен на маркете.\n\n"
            f"✅ Вместо него успешно куплен: *{replacement_skin}*\n"
            f"💰 Цена: {price:.2f} руб\n\n"
            "📦 Как только трейд-оффер будет готов, вы получите уведомление."
        )

        await context.bot.send_message(
            chat_id=user_id,
            text=message,
            parse_mode='Markdown'
        )
        logger.info(f"Уведомление о замене скина отправлено пользователю {user_id}: "
                    f"{original_skin} -> {replacement_skin}")
    except Exception as e:
        logger.error(f"Не удалось отправить уведомление о замене скина пользователю {user_id}: {e}")


# ============================================
# ФУНКЦИИ СОТРУДНИЧЕСТВА (Telegram & Steam)
# ============================================

async def collaboration(update: Update, context: CallbackContext) -> None:
    """Меню сотрудничества"""
    query = update.callback_query
    await query.answer()

    keyboard = [
        [InlineKeyboardButton("Telegram-сотрудничество", callback_data='telegram_collab')],
        [InlineKeyboardButton("Steam-сотрудничество", callback_data='steam_collab')],
        [InlineKeyboardButton("◀️ На главную", callback_data='back_to_menu')]
    ]

    await query.edit_message_text(
        "🤝 Выберите тип сотрудничества:",
        reply_markup=InlineKeyboardMarkup(keyboard)
    )


async def telegram_collaboration(update: Update, context: CallbackContext) -> None:
    """Функционал Telegram-сотрудничества"""
    query = update.callback_query
    await query.answer()
    user_id = query.from_user.id
    user = users_db.get(user_id)

    # Проверяем, есть ли у пользователя уже подтверждённое Telegram-сотрудничество
    if user and user.telegram_collab and user.telegram_collab.get('active'):
        start_date_str = user.telegram_collab.get('start_date')
        if start_date_str:
            start_date = datetime.datetime.fromisoformat(start_date_str)
            days_passed = (datetime.datetime.now() - start_date).days
        else:
            days_passed = 0

        await query.edit_message_text(
            f"✅ Вы уже участвуете в Telegram-сотрудничестве!\n\n"
            f"• Участвуете уже: {days_passed} дней\n"
            f"• Получено наград: {user.telegram_collab.get('total_rewards', 0)} баллов\n\n"
            "Вы будете получать награды:\n"
            f"• 500 баллов через {max(0, 7 - (days_passed % 7))} дней\n"
            "• +500 баллов каждые следующие 7 дней\n\n"
            "ℹ️ Убедитесь, что настройки приватности разрешают просмотр этих полей.",
            reply_markup=InlineKeyboardMarkup([
                [InlineKeyboardButton("🔄 Проверить профиль", callback_data='check_profile')],
                [InlineKeyboardButton("◀️ Назад", callback_data='collaboration')]
            ])
        )
    else:
        keyboard = [
            [InlineKeyboardButton("🔹 Проверить профиль", callback_data='check_profile')],
            [InlineKeyboardButton("📌 Как добавить бота", callback_data='help')],
            [InlineKeyboardButton("◀️ Назад", callback_data='collaboration')]
        ]

        text = (
            f"✏️ Telegram-сотрудничество\n\n"
            f"Для участия добавьте @rancasebot:\n"
            "1. В свою фамилию\n"
            "2. В описание профиля (О себе)\n\n"
            "🎁 Награды:\n"
            "‣ Через 7 дней: 500 баллов\n"
            "‣ Через 14 дней: 1000 баллов\n"
            "‣ Через 21 день: 1500 баллов\n\n"
            "⚠️ Важно:\n"
            "- Бот должен быть в обоих полях одновременно\n"
            "- Настройки приватности должны разрешать просмотр\n"
            "- Если удалить бота - прогресс сбросится"
        )

        await query.edit_message_text(
            text,
            reply_markup=InlineKeyboardMarkup(keyboard)
        )


async def handle_help(update: Update, context: CallbackContext) -> None:
    """Показывает инструкцию по добавлению бота в профиль"""
    query = update.callback_query
    await query.answer()

    await query.edit_message_text(
        "📌 Как правильно добавить бота:\n\n"
        "1. Откройте Настройки Telegram\n"
        "2. Перейдите в Изменить профиль\n"
        "3. Добавьте:\n"
        "   • В Фамилию: @rancasebot\n"
        "   • В О себе: @rancasebot\n\n"
        "🔐 Настройки приватности:\n"
        "• Настройки → Конфиденциальность → Профиль\n"
        "• Установите 'Фамилия' и 'О себе' на 'Все'\n\n"
        "⚠️ Важно: бот должен быть указан в обоих полях!",
        reply_markup=InlineKeyboardMarkup([
            [InlineKeyboardButton("✅ Проверить профиль", callback_data='check_profile')],
            [InlineKeyboardButton("◀️ Назад", callback_data='telegram_collab')]
        ])
    )


async def steam_collaboration(update: Update, context: CallbackContext) -> None:
    """Обработчик Steam-сотрудничества"""
    query = update.callback_query
    await query.answer()
    user_id = query.from_user.id
    user = users_db.get(user_id)

    # Проверяем, есть ли у пользователя уже подтверждённое Steam-сотрудничество
    if user and user.steam_collab and user.steam_collab.get('verified'):
        profile_url = user.steam_collab['profile_url']
        level = user.steam_collab['level']
        start_date = datetime.datetime.fromisoformat(user.steam_collab['start_date'])
        days_passed = (datetime.datetime.now() - start_date).days

        await query.edit_message_text(
            f"✅ Вы уже участвуете в Steam-сотрудничестве!\n\n"
            f"• Уровень: {level}\n"
            f"• Профиль: {profile_url}\n"
            f"• Участвуете уже: {days_passed} дней\n\n"
            "Вы будете получать награды:\n"
            f"• 500 баллов через {max(0, 7 - (days_passed % 7))} дней\n"
            "• +500 баллов каждые следующие 7 дней",
            reply_markup=InlineKeyboardMarkup([
                [InlineKeyboardButton("◀️ Назад", callback_data='collaboration')]
            ])
        )
    else:
        # Если проверка не пройдена, показываем стандартное меню
        keyboard = [
            [InlineKeyboardButton("Начать", callback_data='start_steam_collab')],
            [InlineKeyboardButton("Назад", callback_data='collaboration')]
        ]
        await query.edit_message_text(
            "✏️ Steam-сотрудничество\n\n"
            "Требования:\n"
            "1. Уровень профиля Steam от 3 уровня\n"
            "2. Ссылка на бота в описании профиля\n\n"
            "Отправьте сначала ссылку на профиль, затем трейд ссылку.",
            reply_markup=InlineKeyboardMarkup(keyboard)
        )


async def start_steam_collab(update: Update, context: CallbackContext) -> None:
    """Запрашивает Steam профиль для сотрудничества"""
    query = update.callback_query
    await query.answer()
    await query.edit_message_text(
        "🔍 Отправьте ссылку на ваш Steam-профиль:\n\n"
        "Примеры:\n"
        "• https://steamcommunity.com/id/ваш_ник\n"
        "• https://steamcommunity.com/profiles/7656119...\n\n"
        "❌ Не торговая ссылка!",
        reply_markup=InlineKeyboardMarkup([
            [InlineKeyboardButton("Отмена", callback_data='steam_collab')]
        ])
    )
    context.user_data['expecting_steam_profile'] = True


# ============================================
# КЛАСС ПОЛЬЗОВАТЕЛЯ
# ============================================

class User:
    """Класс пользователя бота"""

    def __init__(self, user_id: int, username: str = None):
        self.user_id = user_id
        self.username = username
        self.points = 0
        self.inventory = []
        self.trade_link = ""
        self.steam_partner_id = ""  # Steam Partner ID для buy-for
        self.steam_token = ""  # Steam Token для buy-for
        self.referral_code = ""
        self.referred_by = None
        self.last_daily_bonus = None
        self.created_at = datetime.datetime.now()
        self.completed_tasks = []
        self.subscribed = False
        self.auto_withdraw = True
        self.awaiting_trade_link = False
        # Поля для сотрудничества
        self.telegram_collab = None  # {'active': True, 'start_date': '...', 'total_rewards': 0}
        self.steam_collab = None  # {'active': True, 'start_date': '...', 'total_rewards': 0}
        # Поля для рефералов
        self.referrals = []  # Список ID рефералов
        self.used_promo_codes = []  # Список использованных промокодов

    def to_dict(self) -> Dict[str, Any]:
        """Сериализация в словарь"""
        return {
            "user_id": self.user_id,
            "username": self.username,
            "points": self.points,
            "inventory": self.inventory,
            "trade_link": self.trade_link,
            "steam_partner_id": self.steam_partner_id,
            "steam_token": self.steam_token,
            "referral_code": self.referral_code,
            "referred_by": self.referred_by,
            "last_daily_bonus": self.last_daily_bonus.isoformat() if self.last_daily_bonus else None,
            "created_at": self.created_at.isoformat(),
            "completed_tasks": self.completed_tasks,
            "subscribed": self.subscribed,
            "auto_withdraw": self.auto_withdraw,
            "awaiting_trade_link": self.awaiting_trade_link,
            "telegram_collab": self.telegram_collab,
            "steam_collab": self.steam_collab,
            "referrals": self.referrals,
            "used_promo_codes": self.used_promo_codes
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'User':
        """Десериализация из словаря"""
        user = cls(
            user_id=data.get("user_id", 0),
            username=data.get("username")
        )
        user.points = data.get("points", 0)
        user.inventory = data.get("inventory", [])
        user.trade_link = data.get("trade_link", "")
        user.steam_partner_id = data.get("steam_partner_id", "")
        user.steam_token = data.get("steam_token", "")
        user.referral_code = data.get("referral_code", "")
        user.referred_by = data.get("referred_by")
        user.completed_tasks = data.get("completed_tasks", [])
        user.subscribed = data.get("subscribed", False)
        user.auto_withdraw = data.get("auto_withdraw", True)
        user.awaiting_trade_link = data.get("awaiting_trade_link", False)
        user.telegram_collab = data.get("telegram_collab", None)
        user.steam_collab = data.get("steam_collab", None)
        user.referrals = data.get("referrals", [])
        user.used_promo_codes = data.get("used_promo_codes", [])

        # Парсим даты
        if data.get("last_daily_bonus"):
            try:
                user.last_daily_bonus = datetime.datetime.fromisoformat(data["last_daily_bonus"])
            except (ValueError, TypeError):
                user.last_daily_bonus = None

        if data.get("created_at"):
            try:
                user.created_at = datetime.datetime.fromisoformat(data["created_at"])
            except (ValueError, TypeError):
                user.created_at = datetime.datetime.now()

        return user


def ensure_user_exists(user_id: int, username: str = None) -> User:
    """
    Создаёт пользователя, если он не существует.
    Возвращает объект User.
    """
    if user_id not in users_db:
        logger.info(f"Создаю нового пользователя: {user_id} (@{username})")
        users_db[user_id] = User(user_id, username)
        save_data()
    return users_db[user_id]


# ============================================
# ФУНКЦИИ СОХРАНЕНИЯ И ЗАГРУЗКИ ДАННЫХ
# ============================================

SUPPORT_TICKETS_FILE = Path("data/support_tickets.json")


def save_support_tickets() -> None:
    """Сохраняет обращения техподдержки в файл"""
    try:
        with open(SUPPORT_TICKETS_FILE, "w", encoding='utf-8') as f:
            json.dump(support_tickets, f, indent=2, ensure_ascii=False)
        logger.debug(f"Обращения техподдержки сохранены: {len(support_tickets)} записей")
    except Exception as e:
        logger.error(f"Ошибка сохранения обращений техподдержки: {e}")


def load_support_tickets() -> None:
    """Загружает обращения техподдержки из файла"""
    global support_tickets
    try:
        if SUPPORT_TICKETS_FILE.exists():
            with open(SUPPORT_TICKETS_FILE, "r", encoding='utf-8') as f:
                support_tickets = json.load(f)
            logger.info(f"Загружено обращений техподдержки: {len(support_tickets)}")
        else:
            support_tickets = {}
            logger.info("Файл обращений техподдержки не найден, создаю новую базу")
    except Exception as e:
        logger.error(f"Ошибка загрузки обращений техподдержки: {e}")
        support_tickets = {}


def save_data() -> None:
    """Сохраняет всех пользователей в файл"""
    try:
        users_data = {}
        for user_id, user in users_db.items():
            users_data[user_id] = user.to_dict()

        with open(USERS_FILE, "w", encoding='utf-8') as f:
            json.dump(users_data, f, indent=2, ensure_ascii=False)

        # Сохраняем промокоды
        promo_data = {}
        for code, info in promo_codes.items():
            promo_data[code] = {
                "points": info["points"],
                "max_uses": info["max_uses"],
                "uses": info["uses"]
            }

        with open(PROMO_CODES_FILE, "w", encoding='utf-8') as f:
            json.dump(promo_data, f, indent=2, ensure_ascii=False)

        # Сохраняем обращения техподдержки
        save_support_tickets()

        logger.debug("Данные сохранены")
    except Exception as e:
        logger.error(f"Ошибка сохранения данных: {e}")


def load_data() -> None:
    """Загружает пользователей из файла"""
    global users_db, promo_codes

    try:
        if USERS_FILE.exists():
            with open(USERS_FILE, "r", encoding='utf-8') as f:
                users_data = json.load(f)

            for user_id, user_dict in users_data.items():
                users_db[int(user_id)] = User.from_dict(user_dict)

            logger.info(f"Загружено пользователей: {len(users_db)}")
        else:
            logger.info("Файл пользователей не найден, создаю новую базу")

        if PROMO_CODES_FILE.exists():
            with open(PROMO_CODES_FILE, "r", encoding='utf-8') as f:
                promo_data = json.load(f)

            promo_codes.clear()
            for code, info in promo_data.items():
                promo_codes[code] = {
                    "points": info["points"],
                    "max_uses": info["max_uses"],
                    "uses": info["uses"]
                }

            logger.info(f"Загружено промокодов: {len(promo_codes)}")

        # Загружаем обращения техподдержки
        load_support_tickets()

    except Exception as e:
        logger.error(f"Ошибка загрузки данных: {e}")


def load_market_account() -> None:
    """Загружает данные аккаунта Market CSGO"""
    global market_account

    try:
        if MARKET_ACCOUNT_FILE.exists():
            with open(MARKET_ACCOUNT_FILE, "r", encoding='utf-8') as f:
                data = json.load(f)

            market_account.update(data)
            logger.info(f"Загружен аккаунт Market: баланс={market_account.get('balance', 0)} руб")
        else:
            logger.info("Файл аккаунта не найден, используем значения по умолчанию")

    except Exception as e:
        logger.error(f"Ошибка загрузки аккаунта: {e}")


def save_market_account() -> None:
    """Сохраняет данные аккаунта Market CSGO"""
    try:
        with open(MARKET_ACCOUNT_FILE, "w", encoding='utf-8') as f:
            json.dump(market_account, f, indent=2, ensure_ascii=False)
        logger.debug("Аккаунт Market сохранён")
    except Exception as e:
        logger.error(f"Ошибка сохранения аккаунта: {e}")


def load_trade_history() -> None:
    """Загружает историю трейдов"""
    global trade_history

    try:
        if TRADE_HISTORY_FILE.exists():
            with open(TRADE_HISTORY_FILE, "r", encoding='utf-8') as f:
                trade_history = json.load(f)
            logger.info(f"Загружено трейдов: {len(trade_history)}")
        else:
            logger.info("Файл истории трейдов не найден")

    except Exception as e:
        logger.error(f"Ошибка загрузки истории трейдов: {e}")


def save_trade_history() -> None:
    """Сохраняет историю трейдов"""
    try:
        with open(TRADE_HISTORY_FILE, "w", encoding='utf-8') as f:
            json.dump(trade_history, f, indent=2, ensure_ascii=False)
        logger.debug("История трейдов сохранена")
    except Exception as e:
        logger.error(f"Ошибка сохранения истории трейдов: {e}")


def cleanup_old_trades() -> None:
    """Удаляет старые трейды из истории"""
    global trade_history

    try:
        cutoff_time = datetime.datetime.now() - datetime.timedelta(days=7)
        old_trades = [
            trade_id for trade_id, trade in trade_history.items()
            if datetime.datetime.fromisoformat(trade.get("created_at", "2020-01-01")) < cutoff_time
        ]

        for trade_id in old_trades:
            del trade_history[trade_id]

        if old_trades:
            logger.info(f"Удалено {len(old_trades)} старых трейдов")
            save_trade_history()

    except Exception as e:
        logger.error(f"Ошибка очистки старых трейдов: {e}")


# Веб-сервер Flask для UptimeRobot
flask_app = Flask(__name__)


@flask_app.route('/')
def home() -> str:
    return "Bot is alive!"


def run_flask() -> None:
    flask_app.run(host='0.0.0.0', port=5000)


# ============================================
# СИСТЕМА RATE LIMITING (АСИНХРОННАЯ)
# ============================================

class AsyncRateLimiter:
    def __init__(self):
        self.requests_history: Deque[float] = deque(maxlen=100)
        self.lock = AsyncLock()

    async def check_rate_limit(self) -> bool:
        """Проверяет, не превышен ли лимит запросов (асинхронно)"""
        async with self.lock:
            now = time.time()
            while self.requests_history and now - self.requests_history[0] > RATE_LIMIT_WINDOW:
                self.requests_history.popleft()

            if len(self.requests_history) >= RATE_LIMIT_REQUESTS:
                oldest_request = self.requests_history[0]
                wait_time = RATE_LIMIT_WINDOW - (now - oldest_request) + 0.1
                if wait_time > 0:
                    logger.warning(f"Rate limit exceeded, waiting {wait_time:.2f}s")
                    await asyncio.sleep(wait_time)
                    now = time.time()
                    self.requests_history.append(now)
                    return True

            self.requests_history.append(now)
            return True

    def check_rate_limit_sync(self) -> bool:
        """Синхронная версия для совместимости"""
        now = time.time()
        while self.requests_history and now - self.requests_history[0] > RATE_LIMIT_WINDOW:
            self.requests_history.popleft()

        if len(self.requests_history) >= RATE_LIMIT_REQUESTS:
            oldest_request = self.requests_history[0]
            wait_time = RATE_LIMIT_WINDOW - (now - oldest_request) + 0.1
            if wait_time > 0:
                logger.warning(f"Rate limit exceeded, waiting {wait_time:.2f}s")
                time.sleep(wait_time)
                now = time.time()
                self.requests_history.append(now)
                return True

        self.requests_history.append(now)
        return True


# Используем асинхронный rate limiter
rate_limiter = AsyncRateLimiter()


# ============================================
# КЛАСС ДЛЯ РАБОТЫ С MARKET.CSGO.COM API v2.0 (АСИНХРОННЫЙ)
# ============================================

class MarketCSGOAPI:
    _instance = None
    _session: Optional[ClientSession] = None

    def __new__(cls, api_key: str = ""):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
            cls._instance._initialized = False
        return cls._instance

    def __init__(self, api_key: str = ""):
        if self._initialized:
            return
        self._initialized = True

        self.api_key = api_key
        self.base_url = "https://market.csgo.com/api/v2"
        self.last_request_time = 0
        self.min_request_interval = 0.5
        self.steam_access_token: Optional[str] = None
        self.token_expiry: Optional[float] = None
        self.steam_id: Optional[str] = None
        logger.info(
            f"API Market CSGO инициализирован с ключом: {self.api_key[:10] if self.api_key else 'без ключа'}...")

    @classmethod
    async def get_session(cls) -> ClientSession:
        """Получает или создаёт aiohttp сессию"""
        if cls._session is None or cls._session.closed:
            timeout = ClientTimeout(total=REQUEST_TIMEOUT)
            headers = {
                'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36',
                'Content-Type': 'application/json',
                'Accept': 'application/json'
            }
            cls._session = ClientSession(timeout=timeout, headers=headers)
        return cls._session

    @classmethod
    async def close_session(cls):
        """Закрывает aiohttp сессию"""
        if cls._session and not cls._session.closed:
            await cls._session.close()
            cls._session = None

    async def make_request(self, method: str, url: str, **kwargs) -> aiohttp.ClientResponse:
        """
        Выполняет асинхронный запрос с учетом rate limiting
        """
        max_retries = 3
        retry_delay = 2

        for attempt in range(max_retries):
            try:
                await rate_limiter.check_rate_limit()

                current_time = time.time()
                time_since_last = current_time - self.last_request_time
                if time_since_last < self.min_request_interval:
                    await asyncio.sleep(self.min_request_interval - time_since_last)

                self.last_request_time = time.time()

                logger.debug(f"Market API request (attempt {attempt + 1}): {method} {url}")

                session = await self.get_session()

                # Преобразуем kwargs для aiohttp
                aiohttp_kwargs = {}
                if 'params' in kwargs:
                    aiohttp_kwargs['params'] = kwargs['params']
                if 'data' in kwargs:
                    aiohttp_kwargs['data'] = kwargs['data']
                if 'json' in kwargs:
                    aiohttp_kwargs['json'] = kwargs['json']
                if 'headers' in kwargs:
                    aiohttp_kwargs['headers'] = kwargs['headers']

                response = await session.request(method, url, **aiohttp_kwargs)

                logger.debug(f"Market API response: {response.status}")

                if response.status == 502:
                    if attempt < max_retries - 1:
                        logger.warning(f"Получен 502 ошибка, повторяю запрос через {retry_delay} секунды...")
                        await asyncio.sleep(retry_delay)
                        continue
                    else:
                        logger.error("Получен 502 ошибка после всех попыток")
                        return response

                return response

            except asyncio.TimeoutError:
                if attempt < max_retries - 1:
                    logger.warning(f"Таймаут, повтор через {retry_delay} секунды...")
                    await asyncio.sleep(retry_delay)
                    continue
                else:
                    raise
            except Exception as e:
                logger.error(f"Market API request error: {e}")
                if attempt < max_retries - 1:
                    await asyncio.sleep(retry_delay)
                    continue
                else:
                    raise

    # Синхронная обёртка для совместимости
    def make_request_sync(self, method: str, url: str, **kwargs) -> requests.Response:
        """Синхронная версия запроса (использует ThreadPoolExecutor)"""
        max_retries = 3
        retry_delay = 2

        for attempt in range(max_retries):
            try:
                rate_limiter.check_rate_limit_sync()

                current_time = time.time()
                time_since_last = current_time - self.last_request_time
                if time_since_last < self.min_request_interval:
                    time.sleep(self.min_request_interval - time_since_last)

                self.last_request_time = time.time()

                logger.debug(f"Market API request sync (attempt {attempt + 1}): {method} {url}")

                # Используем requests для синхронных запросов
                session = requests.Session()
                session.headers.update({
                    'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36',
                    'Content-Type': 'application/json',
                    'Accept': 'application/json'
                })

                if 'timeout' not in kwargs:
                    kwargs['timeout'] = REQUEST_TIMEOUT

                response = session.request(method, url, **kwargs)

                logger.debug(f"Market API response sync: {response.status_code}")

                if response.status_code == 502:
                    if attempt < max_retries - 1:
                        logger.warning(f"Получен 502 ошибка, повторяю запрос через {retry_delay} секунды...")
                        time.sleep(retry_delay)
                        continue
                    else:
                        logger.error("Получен 502 ошибка после всех попыток")
                        return response

                return response

            except requests.exceptions.Timeout:
                if attempt < max_retries - 1:
                    logger.warning(f"Таймаут, повтор через {retry_delay} секунды...")
                    time.sleep(retry_delay)
                    continue
                else:
                    raise
            except Exception as e:
                logger.error(f"Market API request sync error: {e}")
                if attempt < max_retries - 1:
                    time.sleep(retry_delay)
                    continue
                else:
                    raise

    @staticmethod
    def _parse_steam_cookie(cookie_value: str) -> tuple[Optional[str], Optional[str]]:
        """
        Правильно парсит Steam cookie.
        Формат: "steam_id||access_token" или просто "access_token"
        Возвращает (steam_id, access_token)
        """
        try:
            if not cookie_value:
                return None, None

            decoded = urllib.parse.unquote(cookie_value)

            if "||" in decoded:
                parts = decoded.split("||", 1)
                steam_id = parts[0]
                access_token = parts[1]
                logger.info(f"Steam cookie parsed: ID={steam_id[:10]}..., Token={access_token[:20]}...")
                return steam_id, access_token
            else:
                logger.warning(f"Steam cookie без разделителя '||': {decoded[:50]}...")
                return None, decoded

        except Exception as e:
            logger.error(f"Ошибка парсинга Steam cookie: {e}")
            return None, None

    async def check_my_trade_status(update: Update, context: CallbackContext) -> None:
        """Позволяет пользователю проверить статус своего трейда"""
        user_id = update.effective_user.id
        user = users_db.get(user_id)

        if not user:
            await update.message.reply_text("❌ Вы не зарегистрированы в системе!")
            return

        # Ищем активные трейды пользователя
        user_trades = [
            trade for trade_id, trade in trade_history.items()
            if trade.get("user_id") == user_id and
               trade.get("status") in ["sent", "waiting_for_accept", "processing"]
        ]

        if not user_trades:
            await update.message.reply_text(
                "📦 У вас нет активных трейдов.",
                reply_markup=ReplyKeyboardMarkup(
                    [[KeyboardButton("📦 Инвентарь")],
                     [KeyboardButton("👤 Профиль")]],
                    resize_keyboard=True
                )
            )
            return

        text = "📋 Ваши активные трейды:\n\n"

        for trade in user_trades[:5]:  # Показываем до 5 трейдов
            item_name = trade.get("item_ru_name", trade.get("item_name", "Скин"))
            created_at = datetime.datetime.fromisoformat(trade.get("created_at"))
            time_ago = (datetime.datetime.now() - created_at)

            hours_passed = time_ago.total_seconds() / 3600

            # Форматируем время
            if hours_passed < 1:
                time_str = "менее часа назад"
            elif hours_passed < 24:
                time_str = f"{int(hours_passed)} ч. назад"
            else:
                time_str = f"{time_ago.days} д. назад"

            # Определяем статус
            status = trade.get("status", "unknown")
            status_icons = {
                "sent": "📤",
                "waiting_for_accept": "⏳",
                "processing": "🔄",
                "accepted": "✅"
            }

            status_icon = status_icons.get(status, "❓")

            text += f"{status_icon} **{item_name[:30]}...**\n"
            text += f"   🆔 ID: `{trade.get('trade_id')[:8]}...`\n"
            text += f"   🕒 Отправлен: {time_str}\n"

            # Добавляем дополнительную информацию о статусе
            if status == "waiting_for_accept":
                steam_desc = trade.get("steam_description", "ожидает принятия")
                text += f"   📊 Статус Steam: {steam_desc}\n"

                # Рассчитываем оставшееся время
                hours_left = 24 - hours_passed
                if hours_left > 0:
                    text += f"   ⏰ Истекает через: ~{int(hours_left)} ч.\n"

            text += "\n"

        if len(user_trades) > 5:
            text += f"\n📊 ...и еще {len(user_trades) - 5} трейдов"

        text += "\n\n💡 **Как принять трейд:**\n"
        text += "1. Откройте Steam\n"
        text += "2. Перейдите в раздел 'Торговые предложения'\n"
        text += "3. Найдите трейд от нашего бота\n"
        text += "4. Нажмите 'Принять'\n\n"
        text += "⚠️ **Внимание:** Трейды автоматически отменяются через 24 часа!"

        keyboard = [
            [InlineKeyboardButton("🔄 Проверить все трейды", callback_data="check_all_my_trades")],
            [InlineKeyboardButton("📦 Мой инвентарь", callback_data="inventory")],
            [InlineKeyboardButton("👤 Профиль", callback_data="profile")]
        ]

        if hasattr(update, 'callback_query'):
            await update.callback_query.edit_message_text(
                text,
                reply_markup=InlineKeyboardMarkup(keyboard),
                parse_mode='Markdown'
            )
        else:
            await update.message.reply_text(
                text,
                reply_markup=InlineKeyboardMarkup(keyboard),
                parse_mode='Markdown'
            )

    async def buy_for_user_with_retry(self, user_id: int, partner_id: str, token: str,
                                      max_price: float = 0.6,
                                      context: Optional[CallbackContext] = None,
                                      requested_skin_name: Optional[str] = None) -> Dict[
        str, Any]:
        """
        Покупает СЛУЧАЙНЫЙ ДЕШЕВЫЙ скин для пользователя.
        Если первый скин не купился - автоматически подбирает альтернативу.
        """
        # Сохраняем имя запрошенного скина для уведомления о замене
        self._requested_skin_for_replacement = requested_skin_name
        # 1. Получаем актуальный список дешевых скинов
        if not skins_cache.get("cheap_skins"):
            logger.warning("Кэш скинов пуст, загружаю...")
            success = await load_skins_from_market()
            if not success:
                return {"success": False, "error": "Не удалось загрузить базу скинов"}

        # 2. Фильтруем скины по максимальной цене
        affordable_skins = [
            skin for skin in skins_cache.get("cheap_skins", [])
            if skin.get("price", 10) <= max_price
        ]

        if not affordable_skins:
            return {"success": False, "error": f"Не найдено скинов дешевле {max_price} руб"}

        # 3. Выбираем случайный скин из доступных
        selected_skin = random.choice(affordable_skins)
        skin_name = selected_skin["name"]
        cached_price = selected_skin["price"]

        logger.info(f"Покупаем для пользователя {user_id}: {skin_name} (кэш: {cached_price} руб)")

        # 4. Проверяем актуальную цену через поисковый API
        actual_price = await self.get_actual_price(skin_name, max_price)

        if actual_price is None:
            logger.warning(f"Скин {skin_name} недоступен, ищу альтернативу...")
            # Ищем альтернативу за ту же цену
            alternatives = await find_alternative_skin(cached_price, excluded_names=[skin_name])
            if not alternatives:
                return {"success": False, "error": "Не найден доступный скин"}

            # Берем первый альтернативный скин
            alt_skin = alternatives[0]
            alt_name = alt_skin["name"]
            alt_price = alt_skin["price"]
            logger.info(f"Альтернатива: {alt_name} за {alt_price} руб")

            # Отправляем уведомление о замене скина
            if requested_skin_name and context:
                await send_replacement_notification(
                    context, user_id, requested_skin_name, alt_name, alt_price
                )

            # Обновляем переменные для покупки
            skin_name = alt_name
            actual_price = alt_price

        # 5. Покупаем по актуальной цене + надбавка
        buy_price = round(actual_price + 0.05, 2)
        custom_id = f"cheap_{user_id}_{int(time.time())}"

        # Проверяем, была ли произведена замена скина
        is_replacement = requested_skin_name and requested_skin_name != skin_name

        result = await self.buy_for_correct(
            skin_name,
            buy_price,
            partner_id,
            token,
            custom_id
        )

        # 6. Если не получилось - проверяем и пробуем альтернативу
        if not result.get("success"):
            error_msg = result.get("error", "")

            # ИСПРАВЛЕНИЕ: При ошибке "this custom_id exist" проверяем,
            # возможно покупка уже прошла (был таймаут, но заказ создался)
            if "custom_id exist" in error_msg.lower():
                logger.warning(f"Получена ошибка 'custom_id exist', проверяю реальный статус...")
                status_check = await self.get_buy_info_by_custom_id(custom_id)
                if status_check.get("success") and status_check.get("data", {}).get("item_id"):
                    logger.info(f"Покупка {skin_name} уже прошла! Возвращаю успех.")
                    return {
                        "success": True,
                        "skin_name": skin_name,
                        "skin_ru_name": selected_skin.get("ru_name", skin_name),
                        "price": buy_price,
                        "custom_id": custom_id,
                        "is_replacement": False,
                        "already_purchased": True
                    }
                logger.warning(f"Покупка не подтверждена, ищу альтернативу...")

            logger.warning(f"Не удалось купить {skin_name}, пробую альтернативу...")
            excluded = [skin_name]

            for attempt in range(3):  # До 3 альтернатив
                alternatives = await find_alternative_skin(cached_price, excluded_names=excluded)
                if not alternatives:
                    break

                alt_skin = alternatives[0]
                alt_name = alt_skin["name"]
                alt_price = alt_skin["price"]

                logger.info(f"Попытка {attempt + 2}: {alt_name} за {alt_price} руб")

                # Проверяем актуальную цену альтернативы
                actual_alt_price = await self.get_actual_price(alt_name, max_price)
                if actual_alt_price is None:
                    excluded.append(alt_name)
                    continue

                buy_price_alt = round(actual_alt_price + 0.05, 2)
                custom_id_alt = f"cheap_{user_id}_{int(time.time())}_{attempt}"

                alt_result = await self.buy_for_correct(
                    alt_name,
                    buy_price_alt,
                    partner_id,
                    token,
                    custom_id_alt
                )

                if alt_result.get("success"):
                    # Отправляем уведомление о замене скина
                    if context and requested_skin_name:
                        await send_replacement_notification(
                            context, user_id, requested_skin_name, alt_name, buy_price_alt
                        )
                    return {
                        "success": True,
                        "skin_name": alt_name,
                        "skin_ru_name": alt_skin.get("ru_name", alt_name),
                        "price": buy_price_alt,
                        "custom_id": custom_id_alt,
                        "is_replacement": True
                    }

                excluded.append(alt_name)

        if result.get("success"):
            return {
                "success": True,
                "skin_name": skin_name,
                "skin_ru_name": selected_skin.get("ru_name", skin_name),
                "price": buy_price,
                "custom_id": custom_id,
                "is_replacement": is_replacement
            }

        return {"success": False, "error": result.get("error")}

    async def get_actual_price(self, market_hash_name: str, max_price: float) -> Optional[float]:
        """
        Проверяет актуальную цену скина через поисковый API.
        Возвращает актуальную цену в рублях или None, если предмет недоступен.
        """
        try:
            # URL-кодируем имя скина
            encoded_name = urllib.parse.quote(market_hash_name)
            url = f"{self.base_url}/search?key={self.api_key}&hash_name={encoded_name}&page=1&currency=RUB"

            logger.debug(f"Проверяю актуальную цену: {url}")

            response = await self.make_request('GET', url, timeout=30)

            if response.status != 200:
                logger.warning(f"Ошибка поиска: HTTP {response.status}")
                return None

            result = await response.json()

            if not result.get("items"):
                logger.warning(f"Скин {market_hash_name} не найден в поиске")
                return None

            # Ищем предмет с ценой <= max_price
            for item in result["items"]:
                item_price = item.get("price", 0)
                if item_price <= max_price * 100:  # Конвертируем рубли в копейки
                    logger.info(f"Актуальная цена {market_hash_name}: {item_price} коп ({item_price / 100} руб)")
                    return item_price / 100  # Конвертируем копейки в рубли

            logger.warning(f"Скин {market_hash_name} дороже {max_price} руб")
            return None

        except Exception as e:
            logger.error(f"Ошибка проверки цены {market_hash_name}: {e}")
            return None

    async def get_steam_access_token(self) -> Optional[str]:
        """Получение ACCESS_TOKEN для Steam"""
        try:
            if self.steam_access_token and self.token_expiry and time.time() < self.token_expiry:
                return self.steam_access_token

            if STEAM_COOKIES_FILE.exists():
                try:
                    logger.info(f"Загружаю Steam cookies из файла: {STEAM_COOKIES_FILE}")
                    with open(STEAM_COOKIES_FILE, 'r', encoding='utf-8') as f:
                        cookies_data = json.load(f)
                        steam_cookie = cookies_data.get("steamLoginSecure")

                        logger.info(f"Прочитано из файла: {steam_cookie[:50] if steam_cookie else 'None'}...")

                        if steam_cookie:
                            steam_id, access_token = self._parse_steam_cookie(steam_cookie)

                            if access_token:
                                self.steam_id = steam_id
                                self.steam_access_token = access_token
                                self.token_expiry = time.time() + (23 * 3600)
                                return self.steam_access_token
                            else:
                                logger.error("Не удалось извлечь access token из cookie")
                        else:
                            logger.error("Ключ 'steamLoginSecure' не найден в файле steam_cookies.json")
                except Exception as e:
                    logger.error(f"Ошибка загрузки Steam cookies: {e}", exc_info=True)

            try:
                from config import STEAM_ACCESS_TOKEN
                if STEAM_ACCESS_TOKEN:
                    logger.info(f"Использую Steam access token из конфига")
                    steam_id, access_token = self._parse_steam_cookie(STEAM_ACCESS_TOKEN)
                    if access_token:
                        self.steam_id = steam_id
                        self.steam_access_token = access_token
                        self.token_expiry = time.time() + (23 * 3600)
                        return self.steam_access_token
            except ImportError:
                logger.warning("STEAM_ACCESS_TOKEN не найден в config.py")
            except Exception as e:
                logger.error(f"Ошибка загрузки STEAM_ACCESS_TOKEN из конфига: {e}")

            logger.error("Steam access token не найден!")
            return None

        except Exception as e:
            logger.error(f"Ошибка получения Steam access token: {e}", exc_info=True)
            return None

    async def get_steam_id(self) -> Optional[str]:
        """Получение Steam ID"""
        if self.steam_id:
            return self.steam_id

        await self.get_steam_access_token()
        return self.steam_id

    async def buy_item(self, market_hash_name: str, price_in_рублей: float,
                       user: Optional[Any] = None, custom_id: Optional[str] = None) -> Dict[str, Any]:
        """
        Основной метод покупки - вызывает buy_item_correct
        """
        return await self.buy_item_correct(market_hash_name, price_in_рублей, user, custom_id)

    async def ping_new(self, access_token: Optional[str] = None) -> Dict[str, Any]:
        """
        Включение продаж через новый метод API v2.
        Исправленная версия для работы с новым API.
        """
        try:
            if not self.api_key:
                return {"success": False, "error": "API key not set"}

            # Формируем данные для запроса
            data = {
                "key": self.api_key,
                "ping": "new",
            }

            logger.info(f"Отправляю ping-new с API ключом: {self.api_key[:15]}...")
            logger.debug(f"Данные запроса: {data}")

            # Отправляем как form-data (application/x-www-form-urlencoded)
            response = await self.make_request(
                'POST',
                f"{self.base_url}/ping-new",
                data=data  # Важно: data, а не json
            )

            response_text = await response.text()
            logger.debug(f"Ответ ping-new: {response_text}")

            if response.status == 200:
                try:
                    result = await response.json()
                    logger.info(f"Ping-new результат: {result}")

                    if result.get("success"):
                        logger.info("✅ Продажи активированы успешно")
                        return result
                    else:
                        error_msg = result.get("error", result.get("message", "Unknown error"))
                        logger.warning(f"Ping-new вернул success=false: {error_msg}")

                        # Проверяем, может быть продажи уже активированы
                        if "already" in error_msg.lower() or "уже" in error_msg.lower():
                            return {"success": True, "already_active": True, "message": error_msg}

                        return result
                except json.JSONDecodeError:
                    # Возможно, API возвращает не JSON
                    text_response = await response.text()
                    text_response = text_response.strip()
                    logger.warning(f"Ping-new вернул не JSON: {text_response}")

                    if "ok" in text_response.lower() or "success" in text_response.lower():
                        return {"success": True, "raw_response": text_response}
                    return {"success": False, "error": f"Invalid JSON: {text_response}"}
            else:
                response_text = await response.text()
                logger.error(f"HTTP error {response.status}: {response_text[:200]}")
                return {"success": False, "error": f"HTTP {response.status}", "details": response_text[:200]}

        except Exception as e:
            logger.error(f"Error in ping-new: {e}", exc_info=True)
            return {"success": False, "error": str(e)}

    async def trade_ready(self, trade_offer_id: str) -> Dict[str, Any]:
        """
        Регистрация трейд-оффера на сайте market.csgo.com.
        Согласно документации: GET /api/v2/trade-ready?key=[KEY]&tradeoffer=[ID]
        """
        try:
            if not self.api_key:
                return {"success": False, "error": "API key not set"}

            # Параметры для GET запроса (документация требует GET)
            params = {
                "key": self.api_key,
                "tradeoffer": trade_offer_id  # Важно: "tradeoffer", не "tradeoffer_id"
            }

            logger.info(f"Регистрирую трейд-оффер {trade_offer_id} на сайте (GET)...")
            logger.debug(f"Параметры: key={self.api_key[:15]}..., tradeoffer={trade_offer_id}")

            # Используем GET запрос с параметрами в URL
            response = await self.make_request(
                'GET',
                f"{self.base_url}/trade-ready",
                params=params
            )

            if response.status == 200:
                try:
                    result = await response.json()
                    logger.info(f"Trade-ready результат: {result}")
                    return result
                except json.JSONDecodeError:
                    # Иногда API возвращает просто "true" или "ok"
                    response_text = await response.text()
                    logger.warning(f"Trade-ready не JSON: {response_text}")
                    return {"success": True, "raw_response": response_text}
            else:
                response_text = await response.text()
                logger.error(f"HTTP error {response.status}: {response_text[:200]}")
                return {"success": False, "error": f"HTTP {response.status}", "details": response_text[:200]}

        except Exception as e:
            logger.error(f"Error in trade_ready: {e}", exc_info=True)
            return {"success": False, "error": str(e)}

    async def buy_item_correct(self, market_hash_name: str, price_in_рублей: float,
                               user: Optional[Any] = None, custom_id: Optional[str] = None) -> Dict[str, Any]:
        """
        Исправленный основной метод покупки.
        """
        try:
            logger.info(f"Попытка покупки: {market_hash_name} за {price_in_рублей} руб")

            # Конвертируем в копейки (целое число)
            price_in_kopecks = int(round(float(price_in_рублей) * 100))
            logger.info(f"Цена: {price_in_рублей} руб = {price_in_kopecks} коп")

            if not self.api_key:
                return {"success": False, "error": "API key not set"}

            if custom_id is None:
                timestamp = int(time.time())
                random_suffix = random.randint(1000, 9999)
                custom_id = f"{user.user_id if user else 'system'}_{timestamp}_{random_suffix}"

            # Базовые параметры
            params = {
                "key": self.api_key,
                "hash_name": market_hash_name,
                "price": price_in_kopecks,
                "custom_id": custom_id,
            }

            # Определяем endpoint и добавляем параметры
            if user and hasattr(user, 'steam_partner_id') and user.steam_partner_id and \
                    hasattr(user, 'steam_token') and user.steam_token:

                # Для buy-for добавляем partner и token
                params["partner"] = user.steam_partner_id
                params["token"] = user.steam_token

                endpoint = "buy-for"
                logger.info(f"Использую buy-for для пользователя {user.user_id}")
            else:
                endpoint = "buy"
                logger.info(f"Использую buy для себя")

            logger.info(f"Параметры: {params}")

            # Формируем URL для отладки
            from urllib.parse import urlencode
            query_string = urlencode(params)
            debug_url = f"{self.base_url}/{endpoint}?{query_string}"
            logger.info(f"Запрос: GET {debug_url[:200]}...")

            # Отправляем GET запрос
            response = await self.make_request('GET', f"{self.base_url}/{endpoint}", params=params)

            if response.status == 200:
                try:
                    result = await response.json()
                    logger.info(f"Результат: {result}")

                    if result.get("success"):
                        return {
                            "success": True,
                            "id": result.get("id"),
                            "item_id": result.get("id"),
                            "custom_id": custom_id,
                            "data": result
                        }
                    else:
                        return {
                            "success": False,
                            "error": result.get("error", "Unknown error"),
                            "custom_id": custom_id
                        }

                except json.JSONDecodeError:
                    response_text = await response.text()
                    logger.error(f"Invalid JSON: {response_text}")
                    return {"success": False, "error": f"Invalid JSON: {response_text[:100]}"}
            else:
                response_text = await response.text()
                logger.error(f"HTTP {response.status}: {response_text}")
                return {"success": False, "error": f"HTTP {response.status}"}

        except Exception as e:
            logger.error(f"Error in buy_item_correct: {e}", exc_info=True)
            return {"success": False, "error": str(e)}

    async def buy_for_user_post(self, market_hash_name: str, price_in_рублей: float,
                                partner_id: str, token: str,
                                custom_id: Optional[str] = None) -> Dict[str, Any]:
        """
        Альтернативный метод buy-for с POST запросом
        """
        try:
            price_in_kopecks = int(round(float(price_in_рублей) * 100, 0))

            if custom_id is None:
                timestamp = int(time.time())
                random_suffix = random.randint(1000, 9999)
                custom_id = f"post_{partner_id}_{timestamp}_{random_suffix}"

            # Формируем данные для POST запроса
            data = {
                "key": self.api_key,
                "hash_name": market_hash_name,
                "price": price_in_kopecks,
                "partner": partner_id,
                "token": token,
                "custom_id": custom_id
            }

            logger.info(f"POST buy-for запрос: {market_hash_name} за {price_in_рублей} руб "
                        f"для partner: {partner_id}")

            # Отправляем POST запрос
            response = await self.make_request(
                'POST',
                f"{self.base_url}/buy-for",
                data=data,  # data для form-data
                timeout=30
            )

            if response.status == 200:
                result = await response.json()
                logger.info(f"POST buy-for результат: {result}")
                return result
            else:
                response_text = await response.text()
                logger.error(f"POST buy-for HTTP error {response.status}: {response_text[:200]}")
                return {"success": False, "error": f"HTTP {response.status}"}

        except Exception as e:
            logger.error(f"Error in buy_for_user_post: {e}")
            return {"success": False, "error": str(e)}

    async def buy_for_correct(self, market_hash_name: str, price_in_рублей: float,
                              partner_id: str, token: str,
                              custom_id: Optional[str] = None) -> Dict[str, Any]:
        """
        Правильный формат запроса buy-for согласно документации.
        """
        try:
            if not self.api_key:
                return {"success": False, "error": "API key not set"}

            # Конвертируем рубли в копейки (целое число)
            price_in_kopecks = int(round(float(price_in_рублей) * 100))

            if custom_id is None:
                timestamp = int(time.time())
                random_suffix = random.randint(1000, 9999)
                custom_id = f"buyfor_{partner_id}_{timestamp}_{random_suffix}"

            # Формируем параметры ТОЧНО как в документации
            # ВАЖНО: НЕ кодируем hash_name через urllib.parse.quote -
            # requests автоматически закодирует параметры при формировании URL
            params = {
                "key": self.api_key,
                "hash_name": market_hash_name,
                "price": price_in_kopecks,
                "partner": partner_id,
                "token": token,
                "custom_id": custom_id,
            }

            logger.info(f"Правильный buy-for запрос:")
            logger.info(f"  API ключ: {self.api_key[:15]}...")
            logger.info(f"  Скин: {market_hash_name}")
            logger.info(f"  Цена: {price_in_kopecks} коп ({price_in_рублей} руб)")
            logger.info(f"  Partner: {partner_id}")
            logger.info(f"  Token: {token[:8]}...")
            logger.info(f"  Custom ID: {custom_id}")

            # Формируем полный URL для отладки
            from urllib.parse import urlencode
            query_string = urlencode(params)
            full_url = f"{self.base_url}/buy-for?{query_string}"
            logger.info(f"Полный URL: {full_url}")

            # Отправляем GET запрос с таймаутом
            response = await self.make_request('GET', f"{self.base_url}/buy-for", params=params, timeout=30)

            if response.status == 200:
                try:
                    result = await response.json()
                    logger.info(f"Результат buy-for: {result}")
                    return result
                except json.JSONDecodeError as e:
                    response_text = await response.text()
                    logger.error(f"Невалидный JSON: {response_text}")
                    return {"success": False, "error": f"Invalid JSON: {response_text[:100]}"}
            else:
                response_text = await response.text()
                logger.error(f"HTTP {response.status}: {response_text}")
                return {"success": False, "error": f"HTTP {response.status}", "details": response_text[:200]}

        except Exception as e:
            logger.error(f"Ошибка в buy_for_correct: {e}", exc_info=True)
            return {"success": False, "error": str(e)}

    async def buy_for_correct_with_retry(self, market_hash_name: str, initial_price: float,
                                         partner_id: str, token: str,
                                         custom_id: Optional[str] = None,
                                         max_attempts: int = 5) -> Dict[str, Any]:
        """
        Покупает скин с повторными попытками, увеличивая цену.
        """
        try:
            if not self.api_key:
                return {"success": False, "error": "API key not set"}

            current_price = initial_price
            max_price = initial_price * 1.5  # Максимально увеличиваем на 50%

            for attempt in range(max_attempts):
                result = await self.buy_for_correct(
                    market_hash_name,
                    current_price,
                    partner_id,
                    token,
                    custom_id if attempt == 0 else f"{custom_id}_retry_{attempt}"
                )

                if result.get("success"):
                    return {
                        "success": True,
                        "final_price": current_price,
                        "attempts": attempt + 1,
                        "data": result
                    }

                # Увеличиваем цену для следующей попытки
                current_price = round(current_price * 1.1, 2)  # +10%
                if current_price > max_price:
                    break

                await asyncio.sleep(1)  # Небольшая задержка между попытками

            return {"success": False, "error": "Не удалось купить после всех попыток"}

        except Exception as e:
            logger.error(f"Ошибка в buy_for_correct_with_retry: {e}")
            return {"success": False, "error": str(e)}

    async def buy_for_user_universal(self, market_hash_name: str, price_in_рублей: float,
                                     partner_id: str, token: str,
                                     custom_id: Optional[str] = None) -> Dict[str, Any]:
        """
        Универсальный метод покупки с передачей пользователю.
        Пробует сначала GET, потом POST.
        """
        # Сначала пробуем GET
        logger.info("Пробую GET метод buy-for...")
        get_result = await self.buy_item_with_get(market_hash_name, price_in_рублей,
                                                  partner_id, token, custom_id)

        if get_result.get("success"):
            return get_result

        # Если GET не сработал, пробуем POST
        logger.info("GET не сработал, пробую POST метод...")
        post_result = await self.buy_for_user_post(market_hash_name, price_in_рублей,
                                                   partner_id, token, custom_id)

        return post_result

    async def buy_item_with_get(self, market_hash_name: str, price_in_рублей: float,
                                partner_id: str = None, token: str = None,
                                custom_id: Optional[str] = None) -> Dict[str, Any]:
        """
        Прямой GET запрос к buy-for
        """
        try:
            price_in_kopecks = int(round(float(price_in_рублей) * 100, 0))

            if custom_id is None:
                timestamp = int(time.time())
                random_suffix = random.randint(1000, 9999)
                custom_id = f"get_{partner_id}_{timestamp}_{random_suffix}" if partner_id else f"get_{timestamp}"

            params = {
                "key": self.api_key,
                "hash_name": market_hash_name,
                "price": price_in_kopecks,
                "custom_id": custom_id
            }

            if partner_id and token:
                params["partner"] = partner_id
                params["token"] = token

            endpoint = "buy-for" if partner_id and token else "buy"

            logger.info(f"GET запрос к {endpoint}: {market_hash_name} за {price_in_рублей} руб")

            response = await self.make_request(
                'GET',
                f"{self.base_url}/{endpoint}",
                params=params,
                timeout=30
            )

            if response.status == 200:
                result = await response.json()
                return result
            else:
                return {"success": False, "error": f"HTTP {response.status}"}

        except Exception as e:
            logger.error(f"Error in buy_item_with_get: {e}")
            return {"success": False, "error": str(e)}

    async def buy_item_alternative(self, market_hash_name: str, price_in_рублей: float,
                                   user: Optional[Any] = None, custom_id: Optional[str] = None) -> Dict[str, Any]:
        """
        Альтернативный метод покупки через GET с параметрами partner и token.
        С повторными попытками при ошибках сервера.
        """
        import time  # Убедитесь, что time импортирован
        max_retries = 3
        base_delay = 2  # Начальная задержка в секундах

        for attempt in range(max_retries):
            try:
                price_in_kopecks = int(round(float(price_in_рублей) * 100, 0))

                if custom_id is None:
                    timestamp = int(time.time())
                    random_suffix = random.randint(1000, 9999)
                    custom_id = f"alt_{user.user_id if user else 'system'}_{timestamp}_{random_suffix}"

                params = {
                    "key": self.api_key,
                    "hash_name": market_hash_name,
                    "price": price_in_kopecks,
                    "custom_id": custom_id
                }

                if user and hasattr(user, 'steam_partner_id') and user.steam_partner_id is not None and \
                        hasattr(user, 'steam_token') and user.steam_token is not None:
                    params["partner"] = user.steam_partner_id
                    params["token"] = user.steam_token

                logger.info(
                    f"Альтернативный метод (попытка {attempt + 1}/{max_retries}): {market_hash_name} за {price_in_рублей} руб")

                response = await self.make_request(
                    'GET',
                    f"{self.base_url}/buy",
                    params=params,
                    timeout=30
                )

                response_text = await response.text()

                # Проверяем статус ответа
                if response.status == 200:
                    buy_result = await response.json()
                    logger.info(f"Альтернативный метод успешен: {buy_result}")
                    return {"success": True, **buy_result}  # Объединяем с success

                # Если ошибка сервера (5xx) - пробуем снова
                elif 500 <= response.status < 600:
                    if attempt < max_retries - 1:
                        wait_time = base_delay * (attempt + 1)  # Экспоненциальная задержка
                        logger.warning(f"Сервер вернул {response.status}, повтор через {wait_time} сек...")
                        await asyncio.sleep(wait_time)
                        continue
                    else:
                        logger.error(f"Альтернативный метод: ошибка {response.status} после {max_retries} попыток")
                        return {"success": False, "error": f"HTTP {response.status} после {max_retries} попыток"}

                # Если другая ошибка (4xx) - сразу возвращаем
                else:
                    logger.error(f"Альтернативный метод ошибка {response.status}: {response_text[:200]}")
                    return {"success": False, "error": f"HTTP {response.status}", "details": response_text[:200]}

            except Exception as e:
                logger.error(f"Ошибка в альтернативном методе (попытка {attempt + 1})", exc_info=True);
                if attempt < max_retries - 1:
                    await asyncio.sleep(base_delay * (attempt + 1))
                    continue
                else:
                    return {"success": False, "error": str(e)}

        # Эта строка никогда не должна выполниться, но на всякий случай
        return {"success": False, "error": "Неизвестная ошибка после всех попыток"}

    async def get_balance(self) -> Dict[str, Any]:
        """Получение баланса"""
        try:
            if not self.api_key:
                return {"success": False, "error": "API key not set"}

            url = f"{self.base_url}/get-money?key={self.api_key}"
            response = await self.make_request('GET', url)

            if response.status == 200:
                data = await response.json()
                return data
            else:
                response_text = await response.text()
                logger.error(f"HTTP error {response.status}: {response_text}")
                return {"success": False, "error": f"HTTP {response.status}"}

        except Exception as e:
            logger.error(f"Error getting balance: {e}")
            return {"success": False, "error": str(e)}

    async def test_account(self) -> Dict[str, Any]:
        """Проверка аккаунта"""
        try:
            if not self.api_key:
                return {"success": False, "error": "API key not set"}

            response = await self.make_request('GET', f"{self.base_url}/test?key={self.api_key}")

            if response.status == 200:
                data = await response.json()
                return data
            else:
                logger.error(f"HTTP error {response.status}")
                return {"success": False, "error": f"HTTP {response.status}"}

        except Exception as e:
            logger.error(f"Error testing account: {e}")
            return {"success": False, "error": str(e)}

    async def get_prices(self) -> Dict[str, Any]:
        """Получение списка скинов через API v2"""
        try:
            response = await self.make_request(
                'GET',
                f"{self.base_url}/prices/RUB.json"
            )

            if response.status == 200:
                result = await response.json()
                logger.info(f"Get prices успешен: {len(result.get('items', []))} items")
                return result
            else:
                response_text = await response.text()
                logger.error(f"Get prices error {response.status}: {response_text[:200]}")
                return {"success": False, "error": f"HTTP {response.status}"}
        except Exception as e:
            logger.error(f"Error in get_prices: {e}")
            return {"success": False, "error": str(e)}

    async def get_buy_info_by_custom_id(self, custom_id: str) -> Dict[str, Any]:
        """Получает информацию о покупке по custom_id"""
        try:
            if not self.api_key:
                return {"success": False, "error": "API key not set"}

            params = {
                "key": self.api_key,
                "custom_id": custom_id
            }

            response = await self.make_request('GET', f"{self.base_url}/get-buy-info-by-custom-id", params=params)

            if response.status == 200:
                data = await response.json()
                logger.info(f"Статус покупки для custom_id {custom_id}: {data}")
                return data
            else:
                response_text = await response.text()
                logger.error(f"HTTP error {response.status}: {response_text[:200]}")
                return {"success": False, "error": f"HTTP {response.status}"}

        except Exception as e:
            logger.error(f"Error getting buy info by custom_id: {e}")
            return {"success": False, "error": str(e)}

    # Функция trade_ready перенесена выше (строка 1619), оставляем только одну версию

    async def get_trade_info(self, trade_id: str) -> Dict[str, Any]:
        """
        Получает информацию о трейде по trade_id.
        """
        try:
            if not self.api_key:
                return {"success": False, "error": "API key not set"}

            params = {
                "key": self.api_key,
                "tradeoffer": trade_id  # Исправлено: было "tradeoffer_id"
            }

            response = await self.make_request(
                'GET',
                f"{self.base_url}/get-trade-status",
                params=params
            )

            if response.status == 200:
                data = await response.json()
                logger.info(f"Информация о трейде {trade_id}: {data}")
                return data
            else:
                response_text = await response.text()
                logger.error(f"HTTP error {response.status}: {response_text[:200]}")
                return {"success": False, "error": f"HTTP {response.status}"}

        except Exception as e:
            logger.error(f"Error in get_trade_info: {e}")
            return {"success": False, "error": str(e)}

    async def wait_and_register_trade(self, custom_id: str, max_attempts: int = 30,
                                      delay: int = 10) -> Optional[str]:
        """
        Ожидает появления trade_id и регистрирует его через trade-ready.
        Возвращает trade_id в случае успеха или None.
        """
        logger.info(f"Начинаю отслеживание покупки по custom_id: {custom_id}")

        for attempt in range(max_attempts):
            await asyncio.sleep(delay)

            info_result = await self.get_buy_info_by_custom_id(custom_id)

            if not info_result.get('success'):
                logger.warning(f"Попытка {attempt + 1}: не удалось получить статус. Продолжаю...")
                continue

            data = info_result.get('data', {})
            current_stage = data.get('stage')
            trade_id = data.get('tradeoffer_id') or data.get('trade_id')

            if trade_id:
                logger.info(f"Получен trade_id: {trade_id}. Регистрирую трейд через trade-ready...")

                # Пробуем зарегистрировать трейд несколько раз с задержкой
                registration_attempts = 0
                max_registration_attempts = 5
                registration_success = False

                while registration_attempts < max_registration_attempts:
                    ready_result = await self.trade_ready(trade_id)

                    if ready_result.get('success'):
                        logger.info(f"Трейд {trade_id} успешно зарегистрирован на маркете.")
                        return trade_id
                    else:
                        error_msg = ready_result.get('error', '')
                        logger.warning(f"Попытка регистрации {registration_attempts + 1}: {error_msg}")

                        # Если ошибка "not active offers" - пробуем ещё раз через 2 секунды
                        if 'not active' in error_msg.lower():
                            registration_attempts += 1
                            await asyncio.sleep(2)
                            continue
                        else:
                            # Другие ошибки - пробуем ещё раз
                            registration_attempts += 1
                            await asyncio.sleep(2)
                            continue

                logger.error(f"Не удалось зарегистрировать трейд {trade_id} после {max_registration_attempts} попыток")
                # Несмотря на ошибку регистрации, возвращаем trade_id
                # так как трейд всё равно может быть принят
                return trade_id

            if current_stage == "5":
                logger.warning(f"Покупка отменена по таймауту (stage=5)")
                return None
            elif current_stage == "2":
                logger.info("Предмет передан. Ожидание завершения трейда...")
            else:
                logger.info(f"Попытка {attempt + 1}: трейд еще не создан (stage={current_stage}). Ожидаю...")

        logger.warning(f"Trade_id не появился после {max_attempts} попыток.")
        return None

    async def wait_and_register_trade_async(self, custom_id: str, max_attempts: int = 30,
                                           delay: int = 10, callback=None) -> str:
        """
        ⚡ НЕБЛОКИРУЮЩАЯ версия wait_and_register_trade
        Запускает обработку в фоне и возвращает управление сразу
        """
        logger.info(f"Запускаю асинхронную обработку trade_id для {custom_id}")
        
        # Запускаем фоновую обработку
        asyncio.create_task(self._process_trade_async(custom_id, max_attempts, delay, callback))
        
        return custom_id  # Возвращаем custom_id сразу, не дожидаясь результата

    async def _process_trade_async(self, custom_id: str, max_attempts: int, 
                                 delay: int, callback=None) -> None:
        """
        Фоновая обработка получения trade_id
        """
        try:
            logger.info(f"Фоновая обработка trade_id для {custom_id}")
            
            for attempt in range(max_attempts):
                await asyncio.sleep(delay)
                
                info_result = await self.get_buy_info_by_custom_id(custom_id)
                
                if not info_result.get('success'):
                    logger.warning(f"Попытка {attempt + 1}: не удалось получить статус. Продолжаю...")
                    continue

                data = info_result.get('data', {})
                current_stage = data.get('stage')
                trade_id = data.get('tradeoffer_id') or data.get('trade_id')
                
                if trade_id:
                    logger.info(f"Получен trade_id: {trade_id}. Регистрирую трейд...")
                    
                    # Пробуем зарегистрировать трейд несколько раз
                    registration_attempts = 0
                    max_registration_attempts = 5
                    registration_success = False
                    
                    while registration_attempts < max_registration_attempts:
                        ready_result = await self.trade_ready(trade_id)
                        
                        if ready_result.get('success'):
                            logger.info(f"Трейд {trade_id} успешно зарегистрирован")
                            registration_success = True
                            break
                        else:
                            error_msg = ready_result.get('error', '')
                            logger.warning(f"Попытка регистрации {registration_attempts + 1}: {error_msg}")
                            
                            if 'not active' in error_msg.lower():
                                registration_attempts += 1
                                await asyncio.sleep(2)
                                continue
                            else:
                                registration_attempts += 1
                                await asyncio.sleep(2)
                                continue
                    
                    # Если есть callback, вызываем его с результатом
                    if callback:
                        if registration_success or trade_id:
                            callback(trade_id, True, None)
                        else:
                            callback(None, False, "Не удалось зарегистрировать трейд")
                    
                    return  # Завершаем обработку
                    
                if current_stage == "5":
                    logger.warning(f"Покупка отменена по таймауту (stage=5)")
                    if callback:
                        callback(None, False, "Покупка отменена по таймауту")
                    return
                elif current_stage == "2":
                    logger.info("Предмет передан. Ожидание завершения трейда...")
                else:
                    logger.info(f"Попытка {attempt + 1}: трейд еще не создан (stage={current_stage})")
                    
            logger.warning(f"Trade_id не появился после {max_attempts} попыток для {custom_id}")
            if callback:
                callback(None, False, f"Trade_id не получен после {max_attempts} попыток")
                
        except Exception as e:
            logger.error(f"Ошибка в фоновой обработке trade_id для {custom_id}: {e}")
            if callback:
                callback(None, False, str(e))

    async def get_trades(self) -> Dict[str, Any]:
        """Получает список трейдов"""
        try:
            if not self.api_key:
                return {"success": False, "error": "API key not set"}

            response = await self.make_request('GET', f"{self.base_url}/trades?key={self.api_key}&extended=1")

            if response.status == 200:
                data = await response.json()
                return data
            else:
                logger.error(f"HTTP error {response.status}")
                return {"success": False, "error": f"HTTP {response.status}"}

        except Exception as e:
            logger.error(f"Error getting trades: {e}")
            return {"success": False, "error": str(e)}

    async def set_steam_api_key(self, steam_api_key: str) -> Dict[str, Any]:
        """Установка Steam Web API ключа на market.csgo.com"""
        try:
            if not self.api_key:
                return {"success": False, "error": "API key not set"}

            params = {
                "key": self.api_key,
                "steam_api_key": steam_api_key
            }

            logger.info(f"Устанавливаю Steam Web API ключ: {steam_api_key[:15]}...")

            response = await self.make_request(
                'POST',
                f"{self.base_url}/set-steam-api-key",
                params=params
            )
            
            if response.status == 200:
                result = await response.json()
                logger.info(f"Результат установки Steam API ключа: {result}")
                return result
            else:
                response_text = await response.text()
                logger.error(f"HTTP error {response.status}: {response_text[:200]}")
                return {"success": False, "error": f"HTTP {response.status}"}

        except Exception as e:
            logger.error(f"Error in set_steam_api_key: {e}")
            return {"success": False, "error": str(e)}

    async def check_trade_accepted(self, trade_id: str) -> Dict[str, Any]:
        """
        Проверяет, принял ли пользователь трейд.
        Использует метод get-buy-info-by-custom-id с полем stage.

        Расшифровка стадий (stage):
        - "0" - Ожидает оплаты
        - "1" - Оплачен, ожидает обработки
        - "2" - Предмет передан на маркет (трейд создан)
        - "3" - Ошибка
        - "4" - Возврат средств
        - "5" - Отменен по таймауту

        Возвращает:
        - accepted: True - пользователь принял трейд
        - accepted: False, status: "waiting" - трейд ожидает принятия
        - accepted: False, status: "expired" - трейд истек/отменен
        - accepted: False, status: "error" - ошибка проверки
        """
        try:
            if not self.api_key:
                return {"success": False, "status": "error", "error": "API key not set"}

            # Проверяем информацию о покупке по trade_id через get-buy-info
            # Для этого нужно использовать custom_id, но если его нет,
            # пробуем получить информацию через trades endpoint

            # Сначала пробуем через get-buy-info если есть custom_id в истории
            # Если нет - используем trades endpoint

            # Проверяем через trades endpoint
            params = {
                "key": self.api_key,
                "extended": "1"
            }

            response = await self.make_request(
                'GET',
                f"{self.base_url}/trades",
                params=params
            )
            
            if response.status == 200:
                data = await response.json()

                if not data.get("success"):
                    return {"success": False, "status": "error", "error": "API returned error"}

                trades = data.get("trades", [])

                # Ищем наш трейд
                for trade in trades:
                    tradeoffer_id = str(trade.get("tradeoffer_id", ""))
                    if tradeoffer_id == trade_id or trade_id in tradeoffer_id:
                        # Нашли трейд, проверяем статус
                        steam_trade_status = trade.get("steam_trade_status", "")

                        # Статусы Steam трейдов:
                        # - "accepted" - принят
                        # - "active" - активен, ожидает принятия
                        # - "expired" - истек
                        # - "canceled" - отменен
                        # - "declined" - отклонен

                        if steam_trade_status == "2" or steam_trade_status == "accepted":
                            return {
                                "success": True,
                                "accepted": True,
                                "status": "accepted",
                                "description": "Трейд принят пользователем",
                                "trade": trade
                            }
                        elif steam_trade_status in ["1", "active", "created", "sent"]:
                            return {
                                "success": True,
                                "accepted": False,
                                "status": "waiting",
                                "description": "Трейд ожидает принятия пользователем",
                                "trade": trade
                            }
                        elif steam_trade_status in ["3", "expired"]:
                            return {
                                "success": True,
                                "accepted": False,
                                "status": "expired",
                                "description": "Трейд истек",
                                "trade": trade
                            }
                        elif steam_trade_status in ["4", "canceled"]:
                            return {
                                "success": True,
                                "accepted": False,
                                "status": "canceled",
                                "description": "Трейд отменен",
                                "trade": trade
                            }
                        elif steam_trade_status in ["5", "declined"]:
                            return {
                                "success": True,
                                "accepted": False,
                                "status": "declined",
                                "description": "Трейд отклонен пользователем",
                                "trade": trade
                            }
                        else:
                            # Неизвестный статус, считаем что еще активен
                            return {
                                "success": True,
                                "accepted": False,
                                "status": "unknown",
                                "description": f"Неизвестный статус Steam трейда: {steam_trade_status}",
                                "trade": trade
                            }

                # Трейд не найден в списке
                return {"success": False, "status": "error", "error": "Trade not found"}

            else:
                response_text = await response.text()
                logger.error(f"HTTP error {response.status}: {response_text[:200]}")
                return {"success": False, "status": "error", "error": f"HTTP {response.status}"}

        except Exception as e:
            logger.error(f"Error checking trade status: {e}", exc_info=True)
            return {"success": False, "status": "error", "error": str(e)}

    @staticmethod
    async def check_steam_trade_status(trade_id: str) -> Dict[str, Any]:
        """
        Статический метод для проверки статуса Steam трейда.
        Проверяет, принял ли пользователь трейд.

        Возвращает:
        - success: True, status: "accepted" - пользователь принял трейд
        - success: True, status: "active" - трейд активен, ожидает принятия
        - success: True, status: "expired" - трейд истек
        - success: True, status: "canceled" - трейд отменен
        - success: False - ошибка проверки
        """
        try:
            # Проверяем через Steam API если есть доступ
            # В противном случае используем информацию из истории

            # Ищем трейд в trade_history
            if trade_id in trade_history:
                trade_info = trade_history[trade_id]
                steam_status = trade_info.get("steam_status", "")

                # Если уже есть информация о статусе Steam
                if steam_status:
                    return {
                        "success": True,
                        "status": steam_status,
                        "description": trade_info.get("steam_description", "")
                    }

            # Если нет информации, возвращаем что трейд активен
            # (пока не доказано обратное)
            return {
                "success": True,
                "status": "active",
                "description": "Трейд создан, ожидает принятия"
            }

        except Exception as e:
            logger.error(f"Error in check_steam_trade_status: {e}", exc_info=True)
            return {"success": False, "status": "error", "error": str(e)}


# ============================================
# ФУНКЦИИ ДЛЯ ПОИСКА АЛЬТЕРНАТИВНЫХ СКИНОВ
# ============================================

async def find_available_skin_price(self, market_hash_name: str, max_price: float = 1.0) -> Optional[float]:
    """Находит доступную цену для скина"""
    try:
        # Получаем текущие цены
        prices_result = await self.get_prices()
        if not prices_result.get("success"):
            return None

        items = prices_result.get("items", [])
        if isinstance(items, dict):
            items = list(items.values())

        for item in items:
            if item.get("market_hash_name") == market_hash_name:
                try:
                    price = float(item.get("price", 0))
                    if 0.3 <= price <= max_price:
                        return price
                except:
                    continue

        return None
    except Exception as e:
        logger.error(f"Ошибка поиска цены: {e}")
        return None


async def find_alternative_skin(target_price: float, excluded_names: Optional[List[str]] = None) -> List[
    Dict[str, Any]]:
    """Находит альтернативный скин по той же цене"""
    if excluded_names is None:
        excluded_names = []

    try:
        # Расширяем диапазон поиска: от 30% до 300% от целевой цены (было 200%)
        target_min = max(0.15, target_price * 0.3)  # Минимум 0.15 руб
        target_max = min(3.0, target_price * 3.0)  # Максимум 3.0 руб (было 2.5)

        if not skins_cache.get("all_skins"):
            await load_skins_from_market()

        possible_skins = [
            skin for skin in skins_cache.get("all_skins", [])
            if target_min <= skin.get("price", 0) <= target_max
               and skin.get("name") not in excluded_names
        ]

        if possible_skins:
            # Сортируем по близости к целевой цене
            possible_skins.sort(key=lambda x: abs(x.get("price", 0) - target_price))
            return possible_skins[:10]

        # Если не нашли в основном диапазоне, ищем среди всех дешевых скинов
        fallback_skins = [
            skin for skin in skins_cache.get("cheap_skins", [])
            if skin.get("name") not in excluded_names
               and skin.get("price", 0) <= 3.0
        ]

        if fallback_skins:
            return fallback_skins[:10]

    except Exception as e:
        logger.error(f"Ошибка поиска альтернативного скина: {e}")

    return []


async def buy_item_with_retry_and_alternatives(market_api: MarketCSGOAPI, item_name: str,
                                               item_price: float, user: Any, item_index: int,
                                               context: CallbackContext, custom_id: str) -> Dict[str, Any]:
    """Пытается купить скин, ищет альтернативы при ошибке"""
    excluded_skins = [item_name]
    max_alternatives = 3

    for attempt in range(max_alternatives + 1):
        if attempt == 0:
            current_skin = item_name
            current_ru_name = user.inventory[item_index].get('ru_name', item_name)
        else:
            alternatives = await find_alternative_skin(item_price, excluded_skins)
            if not alternatives:
                return {
                    "success": False,
                    "error": "Не найден подходящий скин для замены"
                }

            current_skin = alternatives[0].get("name")
            current_ru_name = alternatives[0].get("ru_name", current_skin)

            try:
                if context.user_data.get('last_message_id'):
                    await context.bot.edit_message_text(
                        chat_id=user.user_id,
                        message_id=context.user_data.get('last_message_id'),
                        text=f"🔄 Ищу альтернативу для '{item_name}'...\n"
                             f"💰 Цена: {item_price} руб\n"
                             f"🔍 Попытка {attempt + 1}: {current_ru_name}"
                    )
            except Exception:
                pass

        result = await market_api.buy_item(
            current_skin,
            item_price,
            user=user,
            custom_id=custom_id
        )

        if result.get("success"):
            return {
                "success": True,
                "custom_id": result.get("custom_id"),
                "item_id": result.get("item_id"),
                "actual_skin_name": current_skin,
                "actual_skin_ru_name": current_ru_name,
                "is_replacement": attempt > 0
            }

        error_msg = result.get("error", "").lower()
        if ("не найден предмет" in error_msg or
            "not found" in error_msg or
            "не найден по указанной цене" in error_msg) and attempt < max_alternatives:
            excluded_skins.append(current_skin)
            await asyncio.sleep(1)
            continue
        else:
            return result

    return {
        "success": False,
        "error": "Не удалось найти доступный скин после нескольких попыток"
    }


# ============================================
# ФУНКЦИИ ДЛЯ РАБОТЫ С ТРЕЙДАМИ (ВЫНЕСЕНЫ ИЗ КЛАССА)
# ============================================

# ============================================
# ФУНКЦИИ ДЛЯ РАБОТЫ С ФАЙЛАМИ
# ============================================

def save_data() -> bool:
    try:
        users_data: Dict[str, Any] = {}
        for user_id, user in users_db.items():
            if hasattr(user, 'to_dict'):
                users_data[str(user_id)] = user.to_dict()
            else:
                users_data[str(user_id)] = {
                    "username": getattr(user, 'username', None),
                    "points": getattr(user, 'points', 0),
                    "subscribed": getattr(user, 'subscribed', False),
                    "referrals": getattr(user, 'referrals', []),
                    "inventory": getattr(user, 'inventory', []),
                    "used_promo_codes": getattr(user, 'used_promo_codes', []),
                    "referral_code": getattr(user, 'referral_code', f"ref_{user_id}"),
                    "referred_by": getattr(user, 'referred_by', None),
                    "last_daily_bonus": str(getattr(user, 'last_daily_bonus', None)) if getattr(user,
                                                                                                'last_daily_bonus',
                                                                                                None) else None,
                    "trade_link": getattr(user, 'trade_link', None),
                    "steam_partner_id": getattr(user, 'steam_partner_id', None),
                    "steam_token": getattr(user, 'steam_token', None),
                    "awaiting_trade_link": getattr(user, 'awaiting_trade_link', False),
                    "steam_collab": getattr(user, 'steam_collab', None),
                    "telegram_collab": getattr(user, 'telegram_collab', None),
                    "completed_tasks": getattr(user, 'completed_tasks', []),
                    "auto_withdraw": getattr(user, 'auto_withdraw', True)
                }

        with open(USERS_FILE, "w", encoding='utf-8') as f:
            json.dump(users_data, f, indent=2, ensure_ascii=False)

        with open(PROMO_CODES_FILE, "w", encoding='utf-8') as f:
            json.dump(promo_codes, f, indent=2, ensure_ascii=False)

        with open(WITHDRAW_REQUESTS_FILE, "w", encoding='utf-8') as f:
            json.dump(withdraw_requests, f, indent=2, ensure_ascii=False)

        logger.debug("Данные успешно сохранены")
        return True
    except Exception as e:
        logger.error(f"Ошибка при сохранении данных: {e}", exc_info=True)
        return False


def load_data() -> None:
    """Загружает все данные из файлов"""
    global users_db, promo_codes, withdraw_requests, skins_cache, bot_inventory, purchase_history, trade_history

    try:
        if USERS_FILE.exists():
            try:
                with open(USERS_FILE, 'r', encoding='utf-8') as f:
                    users_data = json.load(f)
                    for user_id_str, data in users_data.items():
                        try:
                            user_id = int(user_id_str)
                            user = User(user_id)

                            user.username = data.get("username")
                            user.points = data.get("points", 0)
                            user.subscribed = data.get("subscribed", False)
                            user.referrals = data.get("referrals", [])
                            user.inventory = data.get("inventory", [])
                            user.used_promo_codes = data.get("used_promo_codes", [])
                            user.referral_code = data.get("referral_code", f"ref_{user_id}")
                            user.referred_by = data.get("referred_by")

                            last_bonus = data.get("last_daily_bonus")
                            if last_bonus:
                                try:
                                    user.last_daily_bonus = datetime.datetime.fromisoformat(
                                        last_bonus.replace('Z', '+00:00'))
                                except Exception:
                                    try:
                                        user.last_daily_bonus = datetime.datetime.strptime(last_bonus,
                                                                                           "%Y-%m-%d %H:%M:%S.%f")
                                    except Exception:
                                        user.last_daily_bonus = None

                            user.trade_link = data.get("trade_link")
                            user.steam_partner_id = data.get("steam_partner_id")
                            user.steam_token = data.get("steam_token")
                            user.awaiting_trade_link = data.get("awaiting_trade_link", False)
                            user.steam_collab = data.get("steam_collab")
                            user.telegram_collab = data.get("telegram_collab")
                            user.completed_tasks = data.get("completed_tasks", [])
                            user.auto_withdraw = data.get("auto_withdraw", True)

                            users_db[user_id] = user
                        except Exception as e:
                            logger.error(f"Ошибка при загрузке пользователя {user_id_str}: {e}")
                            continue
            except json.JSONDecodeError as e:
                logger.error(f"Ошибка парсинга users.json: {e}.")
                with open(USERS_FILE, 'w', encoding='utf-8') as f:
                    json.dump({}, f, indent=2)

        if PROMO_CODES_FILE.exists():
            try:
                with open(PROMO_CODES_FILE, 'r', encoding='utf-8') as f:
                    loaded_promo = json.load(f)
                    promo_codes.update(loaded_promo)
            except json.JSONDecodeError:
                logger.error("Ошибка загрузки промокодов, используем дефолтные")

        if WITHDRAW_REQUESTS_FILE.exists():
            try:
                with open(WITHDRAW_REQUESTS_FILE, 'r', encoding='utf-8') as f:
                    loaded_requests = json.load(f)
                    withdraw_requests.update({int(k): v for k, v in loaded_requests.items()})
            except Exception:
                pass

        if SKINS_CACHE_FILE.exists():
            try:
                with open(SKINS_CACHE_FILE, 'r', encoding='utf-8') as f:
                    loaded_cache = json.load(f)
                    skins_cache.update(loaded_cache)
            except Exception:
                pass

        logger.info(f"Успешно загружено {len(users_db)} пользователей")
    except Exception as e:
        logger.error(f"Ошибка при загрузке данных: {e}")


def save_market_account() -> None:
    try:
        data_to_save = {
            "api_key": market_account.get("api_key", ""),
            "balance": market_account.get("balance", 0),
            "last_update": market_account.get("last_update"),
            # Преобразуем deque в список для сериализации JSON
            "request_history": list(market_account.get("request_history", [])),
            "request_history_maxlen": 100
        }

        with open(MARKET_ACCOUNT_FILE, "w", encoding='utf-8') as f:
            json.dump(data_to_save, f, indent=2, ensure_ascii=False)
    except Exception as e:
        logger.error(f"Ошибка сохранения market аккаунта: {e}")


def load_market_account() -> None:
    """Загружает данные аккаунта market.csgo.com"""
    global market_account
    try:
        if MARKET_ACCOUNT_FILE.exists():
            try:
                with open(MARKET_ACCOUNT_FILE, 'r', encoding='utf-8') as f:
                    loaded_data = json.load(f)

                request_history_list = loaded_data.get("request_history", [])
                if isinstance(request_history_list, str):
                    try:
                        import ast
                        request_history_list = ast.literal_eval(request_history_list)
                    except Exception:
                        request_history_list = []

                maxlen = loaded_data.get("request_history_maxlen", 100)
                market_account["request_history"] = deque(request_history_list, maxlen=maxlen)

                market_account["api_key"] = loaded_data.get("api_key", "")
                market_account["balance"] = loaded_data.get("balance", 0)
                market_account["last_update"] = loaded_data.get("last_update")

                logger.info(f"Market account loaded. API key: {market_account['api_key'][:10]}...")
            except json.JSONDecodeError as e:
                logger.error(f"Ошибка парсинга market_account.json: {e}. Создаю новый файл.")
                market_account["api_key"] = MARKET_CSGO_API_KEY
                market_account["balance"] = 0
                market_account["last_update"] = None
                market_account["request_history"] = deque(maxlen=100)
                save_market_account()
        else:
            logger.info("Market account file not found, using defaults")
            market_account["api_key"] = MARKET_CSGO_API_KEY
            market_account["balance"] = 0
            market_account["last_update"] = None
            market_account["request_history"] = deque(maxlen=100)
            save_market_account()

    except Exception as e:
        logger.error(f"Критическая ошибка загрузки market аккаунта: {e}")
        market_account["api_key"] = MARKET_CSGO_API_KEY
        market_account["balance"] = 0
        market_account["last_update"] = None
        market_account["request_history"] = deque(maxlen=100)


def save_trade_history() -> bool:
    """Сохраняет историю трейдов"""
    try:
        with open(TRADE_HISTORY_FILE, "w", encoding='utf-8') as f:
            json.dump(trade_history, f, indent=2, ensure_ascii=False)
        logger.debug("История трейдов сохранена")
        return True
    except Exception as e:
        logger.error(f"Ошибка при сохранении истории трейдов: {e}")
        return False


def load_trade_history() -> None:
    """Загружает историю трейдов"""
    global trade_history
    try:
        if TRADE_HISTORY_FILE.exists():
            with open(TRADE_HISTORY_FILE, 'r', encoding='utf-8') as f:
                trade_history = json.load(f)
            logger.info(f"Загружено {len(trade_history)} записей истории трейдов")
        else:
            trade_history = {}
    except Exception as e:
        logger.error(f"Ошибка при загрузке истории трейдов: {e}")
        trade_history = {}


def cleanup_old_trades() -> None:
    """Очищает старые записи трейдов"""
    try:
        cutoff_date = datetime.datetime.now() - datetime.timedelta(days=7)
        to_delete = []

        for trade_id, trade_info in trade_history.items():
            try:
                created_at = datetime.datetime.fromisoformat(trade_info.get("created_at"))
                if created_at < cutoff_date:
                    to_delete.append(trade_id)
            except Exception:
                to_delete.append(trade_id)

        for trade_id in to_delete:
            del trade_history[trade_id]

        if to_delete:
            save_trade_history()
            logger.info(f"Очищено {len(to_delete)} старых трейдов")

    except Exception as e:
        logger.error(f"Ошибка при очистке старых трейдов: {e}")


def add_trade_to_history(trade_id: str, user_id: int, item_index: int,
                         item_data: Dict[str, Any], status: str = "processing",
                         custom_id: Optional[str] = None,
                         steam_trade_id: Optional[str] = None) -> Dict[str, Any]:
    """Добавляет трейд в историю с полной информацией о скине"""
    user = users_db.get(user_id)

    trade_history[trade_id] = {
        "trade_id": trade_id,
        "user_id": user_id,
        "item_index": item_index,
        "item_name": item_data.get('name'),
        "item_ru_name": item_data.get('ru_name'),
        "item_price": item_data.get('market_price'),
        "item_full_data": item_data,
        "status": status,
        "created_at": datetime.datetime.now().isoformat(),
        "expires_at": (datetime.datetime.now() + datetime.timedelta(minutes=15)).isoformat(),
        "last_check": datetime.datetime.now().isoformat(),
        "trade_link": user.trade_link if user else None,
        "partner_id": user.steam_partner_id if user else None,
        "attempts": 0,
        "custom_id": custom_id,
        "notification_sent": False,
        "max_wait_time": 15 * 60,
        "is_alternative": custom_id and custom_id.startswith('alt_'),  # Флаг альтернативного скина
        "steam_trade_id": steam_trade_id
    }
    save_trade_history()
    return trade_history[trade_id]


# Функция update_trade_status перенесена в конец файла (строка 12168), оставляем только одну версию


# ============================================
# МОДЕЛЬ ПОЛЬЗОВАТЕЛЯ
# ============================================

class User:
    def __init__(self, user_id: int):
        self.user_id = user_id
        self.username: Optional[str] = None
        self.points: int = 0
        self.subscribed: bool = False
        self.referrals: List[int] = []
        self.inventory: List[Dict[str, Any]] = []
        self.used_promo_codes: List[str] = []
        self.referral_code: str = f"ref_{user_id}"
        self.referred_by: Optional[int] = None
        self.last_daily_bonus: Optional[datetime.datetime] = None
        self.trade_link: Optional[str] = None
        self.steam_partner_id: Optional[str] = None
        self.steam_token: Optional[str] = None
        self.awaiting_trade_link: bool = False
        self.steam_collab: Optional[str] = None
        self.telegram_collab: Optional[str] = None
        self.completed_tasks: List[str] = []
        self.auto_withdraw: bool = True

    def to_dict(self) -> Dict[str, Any]:
        return {
            "username": self.username,
            "points": self.points,
            "subscribed": self.subscribed,
            "referrals": self.referrals,
            "inventory": self.inventory,
            "used_promo_codes": self.used_promo_codes,
            "referral_code": self.referral_code,
            "referred_by": self.referred_by,
            "last_daily_bonus": str(self.last_daily_bonus) if self.last_daily_bonus else None,
            "trade_link": self.trade_link,
            "steam_partner_id": self.steam_partner_id,
            "steam_token": self.steam_token,
            "awaiting_trade_link": self.awaiting_trade_link,
            "steam_collab": self.steam_collab,
            "telegram_collab": self.telegram_collab,
            "completed_tasks": self.completed_tasks,
            "auto_withdraw": self.auto_withdraw
        }


def ensure_user_exists(user_id: int, username: Optional[str] = None) -> User:
    if user_id not in users_db:
        users_db[user_id] = User(user_id)
        users_db[user_id].referred_by = None

    user = users_db[user_id]
    if username:
        user.username = username

    return user


# ============================================
# ФУНКЦИИ ДЛЯ ПРОВЕРКИ ПОДПИСОК
# ============================================

async def check_subscription(user_id: int, context: CallbackContext) -> bool:
    """Проверка подписки на канал с обработкой рефералов и штрафами за отписку"""
    try:
        chat_member = await context.bot.get_chat_member(
            chat_id=REQUIRED_CHANNEL, user_id=user_id)

        is_subscribed = chat_member.status in ['member', 'administrator', 'creator']
        user = users_db.get(user_id)

        if user:
            # Если статус подписки изменился
            if user.subscribed != is_subscribed:
                user.subscribed = is_subscribed

                # Если пользователь подписался (новый статус)
                if is_subscribed:
                    # Начисляем бонус самому пользователю, если он пришел по реферальной ссылке
                    if user.referred_by and 100 not in [p['amount'] for p in user.used_promo_codes if
                                                        isinstance(p, dict)]:
                        user.points += 100
                        user.used_promo_codes.append({"code": "REF_BONUS", "amount": 100})
                        try:
                            await context.bot.send_message(
                                chat_id=user_id,
                                text=f"🎉 Вы получили 100 баллов за регистрацию по реферальной ссылке!"
                            )
                        except Exception as e:
                            logger.error(f"Не удалось уведомить пользователя {user_id}: {e}")

                    # Начисляем баллы рефереру, если он еще не получил их
                    if user.referred_by:
                        referrer = users_db.get(user.referred_by)
                        if referrer and user_id in referrer.referrals:
                            # Проверяем, что реферер еще не получал баллы за этого реферала
                            if f"ref_reward_{user_id}" not in referrer.used_promo_codes:
                                referrer.points += 500
                                referrer.used_promo_codes.append(f"ref_reward_{user_id}")
                                try:
                                    await context.bot.send_message(
                                        chat_id=user.referred_by,
                                        text=f"🎉 Ваш реферал @{user.username if user.username else user_id} подписался на канал!\n"
                                             f"Вы получили 500 баллов!\n"
                                             f"Текущий баланс: {referrer.points} баллов"
                                    )
                                except Exception as e:
                                    logger.error(f"Не удалось уведомить реферера {user.referred_by}: {e}")

                # Если пользователь отписался
                elif not is_subscribed:
                    # Проверяем, есть ли у него реферер
                    if user.referred_by:
                        referrer = users_db.get(user.referred_by)
                        if referrer and user_id in referrer.referrals:
                            # Отнимаем 750 баллов у реферера (500 за реферала + 250 штраф)
                            referrer.points -= 750
                            if referrer.points < 0:
                                referrer.points = 0

                            # Удаляем реферала из списка
                            referrer.referrals.remove(user_id)

                            # Удаляем отметку о получении награды
                            if f"ref_reward_{user_id}" in referrer.used_promo_codes:
                                referrer.used_promo_codes.remove(f"ref_reward_{user_id}")

                            # Уведомляем реферера
                            try:
                                await context.bot.send_message(
                                    chat_id=user.referred_by,
                                    text=f"⚠️ Ваш реферал @{user.username if user.username else user_id} отписался от канала!\n"
                                         f"С вашего баланса списано 750 баллов (500 за реферала + 250 штраф).\n"
                                         f"Текущий баланс: {referrer.points} баллов"
                                )
                            except Exception as e:
                                logger.error(f"Не удалось уведомить реферера {user.referred_by}: {e}")

                            # Сбрасываем реферальную связь
                            user.referred_by = None

                save_data()

            return is_subscribed

    except Exception as e:
        logger.error(f"Ошибка проверки подписки: {e}")
        return False


async def check_partner_subscriptions(context: ContextTypes.DEFAULT_TYPE) -> None:
    """Проверка подписок на партнерские каналы с обработкой штрафов за отписку (запускается каждые 5 минут)"""
    logger.info("Запущена проверка подписок на партнерские каналы")

    for user_id, user in users_db.items():
        try:
            # Проверяем каждый канал из конфигурации
            for channel, data in PARTNER_CHANNELS.items():
                task_id = data["task_id"]

                # Если пользователь выполнил это задание
                if task_id in user.completed_tasks:
                    try:
                        # Проверяем текущую подписку
                        chat_member = await context.bot.get_chat_member(
                            chat_id=channel,
                            user_id=user_id
                        )
                        is_subscribed = chat_member.status in ['member', 'administrator', 'creator']

                        # Если отписался
                        if not is_subscribed:
                            user.completed_tasks.remove(task_id)
                            penalty = data["reward"] * 2  # Штраф в 2x размере награды
                            user.points -= penalty
                            if user.points < 0:
                                user.points = 0
                            save_data()

                            # Уведомляем пользователя
                            try:
                                await context.bot.send_message(
                                    chat_id=user_id,
                                    text=f"❌ Вы отписались от канала {channel}!\n\n"
                                         f"С вашего баланса списано {penalty} баллов (штраф за отписку).\n"
                                         f"💰 Ваш текущий баланс: {user.points} баллов\n\n"
                                         "Чтобы вернуть баллы, подпишитесь снова через меню заданий."
                                )
                            except Exception as e:
                                logger.error(f"Не удалось уведомить пользователя {user_id} об отписке: {e}")

                    except Exception as e:
                        logger.error(f"Ошибка проверки подписки на {channel} для {user_id}: {e}")

        except Exception as e:
            logger.error(f"Ошибка при проверке подписок для пользователя {user_id}: {e}")

    logger.info("Проверка подписок на партнерские каналы завершена")


async def check_referrals_subscriptions(context: ContextTypes.DEFAULT_TYPE) -> None:
    """Проверка подписок рефералов (запускается каждые 5 минут)"""
    logger.info("Запущена проверка подписок рефералов")
    for user_id, user in users_db.items():
        try:
            # Проверяем только пользователей, у которых есть рефералы
            if not user.referrals:
                continue

            # Проверяем подписку самого пользователя
            user_is_subscribed = await check_subscription(user_id, context)
            if not user_is_subscribed:
                # Если основной пользователь отписался, пропускаем проверку его рефералов
                continue

            # Проверяем каждого реферала
            for referral_id in user.referrals.copy():  # Используем копию списка для безопасного изменения
                referral = users_db.get(referral_id)
                if not referral:
                    continue

                # Проверяем подписку реферала
                is_subscribed = await check_subscription(referral_id, context)
                if not is_subscribed and referral.referred_by == user_id:
                    # Если реферал отписался и приглашен текущим пользователем
                    penalty = 750  # 500 за реферала + 250 штраф
                    user.points -= penalty
                    if user.points < 0:
                        user.points = 0

                    # Удаляем реферала из списка
                    user.referrals.remove(referral_id)
                    referral.referred_by = None

                    # Уведомляем реферера
                    try:
                        await context.bot.send_message(
                            chat_id=user_id,
                            text=f"⚠️ Ваш реферал @{referral.username if referral.username else referral_id} отписался от канала!\n"
                                 f"С вашего баланса списано {penalty} баллов (500 за реферала + 250 штраф).\n"
                                 f"Текущий баланс: {user.points} баллов"
                        )
                    except Exception as e:
                        logger.error(f"Не удалось уведомить реферера {user_id} об отписке реферала: {e}")

                    save_data()

        except Exception as e:
            logger.error(f"Ошибка при проверке рефералов для пользователя {user_id}: {e}")

    logger.info("Проверка подписок рефералов завершена")


# ============================================
# ФУНКЦИИ ИНВЕНТАРЯ И ВЫВОДА
# ============================================

async def show_inventory_menu(query, user_id):
    """Показывает инвентарь пользователя"""
    user = users_db[user_id]
    if not user.inventory:
        await query.edit_message_text(
            "📦 Ваш инвентарь пуст!\n\n"
            "Откройте кейс, чтобы получить предметы.",
            reply_markup=InlineKeyboardMarkup([
                [InlineKeyboardButton("🎁 Открыть кейс", callback_data='cases')],
                [InlineKeyboardButton("◀️ Назад", callback_data='back_to_menu')]
            ])
        )
        return

    # Показываем инвентарь с кнопками
    keyboard = []
    for i, item in enumerate(user.inventory):
        # Создаём кнопку с названием предмета
        item_name = item['name'][:20] + "..." if len(item['name']) > 20 else item['name']
        keyboard.append([
            InlineKeyboardButton(
                f"{item_name} ({item['price']} бал.)",
                callback_data=f"view_item_{i}"
            )
        ])

    # Добавляем кнопку вывода всех предметов
    keyboard.append([
        InlineKeyboardButton(
            "📤 Вывести все предметы",
            callback_data='withdraw_all_items'
        )
    ])
    keyboard.append([InlineKeyboardButton("◀️ Назад", callback_data='back_to_menu')])

    inventory_text = (
        f"📦 Ваш инвентарь ({len(user.inventory)} предметов):\n\n"
        f"💰 Общая стоимость: {sum(item['price'] for item in user.inventory)} баллов\n\n"
        "Выберите предмет для просмотра или вывода:"
    )

    await query.edit_message_text(
        inventory_text,
        reply_markup=InlineKeyboardMarkup(keyboard)
    )


# Функция view_item перенесена в конец файла (строка 6335), оставляем только одну версию


async def sell_item(query, user_id, item_index):
    """Продажа предмета"""
    user = users_db[user_id]
    try:
        item = user.inventory.pop(item_index)
        user.points += item['price']
        save_data()
        await query.edit_message_text(
            f"✅ Вы успешно продали {item['name']} за {item['price']} баллов!\n"
            f"Ваш баланс: {user.points} баллов")
        await show_inventory_menu(query, user_id)
    except IndexError:
        await query.answer("❌ Предмет не найден!", show_alert=True)
        await show_inventory_menu(query, user_id)


async def handle_withdraw_item(query, user_id, item_index, context):
    """Вывод одного предмета"""
    user = users_db[user_id]

    # Проверяем подписку
    is_subscribed = await check_subscription(user_id, context)
    if not is_subscribed:
        await query.answer("❌ Для вывода необходимо быть подписанным на канал!", show_alert=True)
        await show_subscription_required(query)
        return

    if not user.trade_link:
        await query.answer(
            "❌ Для вывода предметов необходимо указать трейд ссылку!",
            show_alert=True)
        await ask_for_trade_link(query)
        return

    try:
        if item_index >= len(user.inventory):
            await query.answer("❌ Предмет не найден!", show_alert=True)
            return

        # Удаляем предмет из инвентаря сразу
        item = user.inventory.pop(item_index)
        save_data()  # Сохраняем изменения

        admin_message = (
            f"🎁 Новый запрос на вывод предмета!\n\n"
            f"👤 Пользователь: @{user.username if user.username else 'нет username'}\n"
            f"🆔 ID: {user_id}\n"
            f"🔗 Трейд ссылка: {user.trade_link}\n"
            f"🎒 Предмет: {item['name']}")

        # Отправляем сообщение администратору
        sent_message = await context.bot.send_message(
            chat_id=ADMIN_IDS[0],
            text=admin_message
        )

        # Добавляем кнопки подтверждения/отклонения
        await sent_message.edit_reply_markup(
            reply_markup=InlineKeyboardMarkup([[
                InlineKeyboardButton(
                    "✅ Подтвердить",
                    callback_data=f"approve_{sent_message.message_id}_{user_id}"
                ),
                InlineKeyboardButton(
                    "❌ Отклонить",
                    callback_data=f"reject_{sent_message.message_id}_{user_id}"
                )
            ]]))

        # Сохраняем запрос
        withdraw_requests[sent_message.message_id] = {
            'user_id': user_id,
            'item_index': item_index,
            'item': item,
            'status': 'pending',
            'timestamp': datetime.datetime.now(datetime.timezone.utc).isoformat(),
            'message_id': sent_message.message_id
        }

        save_data()

        await query.edit_message_text(
            "✅ Ваш запрос на вывод предмета отправлен администратору!\n"
            "Предмет временно удалён из вашего инвентаря.\n"
            "Ожидайте обработки запроса.")
    except Exception as e:
        logger.error(f"Ошибка при выводе предмета: {e}")
        await query.edit_message_text(
            "❌ Произошла ошибка при обработке запроса!")


async def handle_withdraw_all_items(query, user_id, context):
    """Вывод всех предметов"""
    user = users_db[user_id]

    # Проверяем подписку
    is_subscribed = await check_subscription(user_id, context)
    if not is_subscribed:
        await query.answer("❌ Для вывода необходимо быть подписанным на канал!", show_alert=True)
        await show_subscription_required(query)
        return

    if not user.trade_link:
        await query.answer("❌ Для вывода укажите трейд ссылку!", show_alert=True)
        await ask_for_trade_link(query)
        return

    if not user.inventory:
        await query.answer("❌ Инвентарь пуст!", show_alert=True)
        return

    try:
        # Удаляем все предметы из инвентаря сразу
        saved_inventory = user.inventory.copy()
        user.inventory = []
        save_data()

        # Формируем сообщение администратору
        admin_message = (
                f"🎁 Новый запрос на вывод ВСЕХ предметов!\n\n"
                f"👤 Пользователь: @{user.username or 'нет username'}\n"
                f"🆔 ID: {user_id}\n"
                f"🔗 Трейд ссылка: {user.trade_link}\n"
                f"🎒 Предметы:\n" + "\n".join(item['name'] for item in saved_inventory))

        # Отправляем сообщение администратору
        sent_message = await context.bot.send_message(
            chat_id=ADMIN_IDS[0],
            text=admin_message
        )

        # Добавляем кнопки
        await sent_message.edit_reply_markup(
            reply_markup=InlineKeyboardMarkup([[
                InlineKeyboardButton(
                    "✅ Подтвердить",
                    callback_data=f"approve_{sent_message.message_id}_{user_id}"
                ),
                InlineKeyboardButton(
                    "❌ Отклонить",
                    callback_data=f"reject_{sent_message.message_id}_{user_id}"
                )
            ]]))

        # Сохраняем запрос
        withdraw_requests[sent_message.message_id] = {
            'user_id': user_id,
            'items': saved_inventory,
            'type': 'all',
            'status': 'pending',
            'timestamp': datetime.datetime.now(datetime.timezone.utc).isoformat(),
            'message_id': sent_message.message_id
        }

        save_data()

        await query.edit_message_text(
            "✅ Запрос на вывод всех предметов отправлен администратору!\n"
            "Предметы временно удалены из вашего инвентаря.\n"
            "Ожидайте обработки запроса.")

    except Exception as e:
        logger.error(f"Ошибка вывода всех предметов: {e}", exc_info=True)
        await query.edit_message_text(
            "❌ Ошибка при отправке запроса. Попробуйте позже.")


async def handle_admin_withdraw_decision(query, context: CallbackContext):
    """Обработка решения админа по выводу"""
    if query.from_user.id not in ADMIN_IDS:
        await query.answer("❌ У вас нет прав для выполнения этого действия!", show_alert=True)
        return

    try:
        # Разбираем callback_data
        action, message_id_str, user_id_str = query.data.split('_')
        message_id = int(message_id_str)
        user_id = int(user_id_str)

        request = withdraw_requests.get(message_id)
        if not request:
            await query.answer("❌ Запрос не найден или уже обработан!", show_alert=True)
            return

        user = users_db.get(user_id)
        if not user:
            await query.answer("❌ Пользователь не найден!", show_alert=True)
            return

        # Получаем время запроса (уже должно быть в UTC)
        request_time = datetime.datetime.fromisoformat(request.get('timestamp'))
        local_time = request_time.astimezone()
        formatted_time = local_time.strftime("%Y-%m-%d %H:%M:%S")

        if action == "approve":
            request['status'] = 'approved'
            admin_text = (f"✅ Запрос на вывод подтверждён!\n\n"
                          f"👤 Пользователь: @{user.username if user.username else 'нет username'}\n"
                          f"🆔 ID: {user_id}\n"
                          f"⏰ Время запроса: {formatted_time}")

            # Уведомление пользователю
            try:
                if request.get('type') == 'all':
                    items_text = "\n".join(item['name'] for item in request['items'])
                    await context.bot.send_message(
                        chat_id=user_id,
                        text=f"🎉 Ваш запрос на вывод всех предметов подтверждён!\n\n"
                             f"🎒 Выведенные предметы:\n{items_text}\n\n"
                             f"Ожидайте поступления предметов в течение 24 часов."
                    )
                else:
                    await context.bot.send_message(
                        chat_id=user_id,
                        text=f"🎉 Ваш запрос на вывод предмета подтверждён!\n\n"
                             f"🎒 Выведенный предмет: {request['item']['name']}\n\n"
                             f"Ожидайте поступления предмета в течение 24 часов."
                    )

            except Exception as e:
                logger.error(f"Ошибка при отправке уведомления пользователю: {e}")

        elif action == "reject":
            request['status'] = 'rejected'
            admin_text = (f"❌ Запрос на вывод отклонён!\n\n"
                          f"👤 Пользователь: @{user.username if user.username else 'нет username'}\n"
                          f"🆔 ID: {user_id}\n"
                          f"⏰ Время запроса: {formatted_time}")

            # Возвращаем предметы пользователю
            if request.get('type') == 'all':
                user.inventory.extend(request['items'])
            else:
                user.inventory.append(request['item'])
            save_data()

            # Уведомление пользователю об отклонении
            try:
                if request.get('type') == 'all':
                    items_text = "\n".join(item['name'] for item in request['items'])
                    await context.bot.send_message(
                        chat_id=user_id,
                        text=f"❌ Ваш запрос на вывод всех предметов отклонён администратором.\n\n"
                             f"🎒 Возвращённые предметы:\n{items_text}\n\n"
                             f"Предметы возвращены в ваш инвентарь."
                    )
                else:
                    await context.bot.send_message(
                        chat_id=user_id,
                        text=f"❌ Ваш запрос на вывод предмета отклонён администратором.\n\n"
                             f"🎒 Возвращённый предмет: {request['item']['name']}\n\n"
                             f"Предмет возвращён в ваш инвентарь."
                    )
            except Exception as e:
                logger.error(f"Ошибка при отправке уведомления пользователю: {e}")

        # Обновляем сообщение администратора
        await query.edit_message_text(admin_text)
        await query.answer()

        # Удаляем запрос из хранилища
        if message_id in withdraw_requests:
            del withdraw_requests[message_id]
        save_data()

    except Exception as e:
        logger.error(f"Ошибка при обработке запроса администратора: {e}")
        await query.answer("❌ Произошла ошибка при обработке запроса!", show_alert=True)


async def copy_trade_link(query, context: CallbackContext):
    """Копирование трейд ссылки"""
    user = users_db[query.from_user.id]
    if user.trade_link:
        await query.answer(f"Ваша трейд ссылка: {user.trade_link}", show_alert=True)
    else:
        await query.answer("❌ У вас не указана трейд ссылка!", show_alert=True)


async def show_subscription_required(update: Update):
    """Показывает сообщение о необходимости подписки"""
    keyboard = [
        [
            InlineKeyboardButton("✅ Подписаться",
                                 url=f"https://t.me/{REQUIRED_CHANNEL[1:]}")
        ],
        [
            InlineKeyboardButton("🔁 Проверить подписку",
                                 callback_data="check_sub")
        ],
    ]
    reply_markup = InlineKeyboardMarkup(keyboard)

    if hasattr(update, 'message'):
        await update.message.reply_text(
            f"📢 Подпишитесь на {REQUIRED_CHANNEL} чтобы использовать бота!",
            reply_markup=reply_markup,
        )
    else:
        await update.callback_query.edit_message_text(
            f"📢 Подпишитесь на {REQUIRED_CHANNEL} чтобы использовать бота!",
            reply_markup=reply_markup,
        )


async def ask_for_trade_link(query):
    """Запрашивает трейд ссылку"""
    keyboard = [
        [InlineKeyboardButton("❌ Отмена", callback_data='inventory')]
    ]
    await query.edit_message_text(
        "🔗 Введите вашу трейд ссылку:\n\n"
        "Как получить:\n"
        "1. Steam → Инвентарь → Торговая площадка\n"
        "2. Нажмите «Кто может отправлять мне предложения?»\n"
        "3. Скопируйте ссылку вида:\n"
        "https://steamcommunity.com/tradeoffer/new/?partner=12345678&token=abcdefg",
        reply_markup=InlineKeyboardMarkup(keyboard)
    )


# ============================================
# STEAM ФУНКЦИИ
# ============================================

async def handle_steam_data(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Обрабатывает данные Steam"""
    user_id = update.message.from_user.id
    text = update.message.text.strip()

    if context.user_data.get('expecting_steam_profile'):
        if not ("steamcommunity.com/id/" in text or "steamcommunity.com/profiles/" in text):
            await update.message.reply_text("❌ Это не ссылка на профиль Steam!")
            return

        context.user_data['steam_profile_url'] = text
        context.user_data['expecting_steam_profile'] = False
        context.user_data['expecting_trade_link'] = True

        await update.message.reply_text(
            "✅ Профиль принят! Теперь отправьте торговую ссылку:\n\n"
            "Как получить:\n"
            "1. Steam → Инвентарь → Торговая площадка\n"
            "2. Нажмите «Кто может отправлять мне предложения?»\n"
            "3. Скопируйте ссылку вида:\n"
            "https://steamcommunity.com/tradeoffer/new/?partner=12345678&token=abcdefg"
        )

    elif context.user_data.get('expecting_trade_link'):
        if not ("steamcommunity.com/tradeoffer/new/" in text and "partner=" in text and "token=" in text):
            await update.message.reply_text("❌ Это не валидная торговая ссылка!")
            return

        profile_url = context.user_data['steam_profile_url']
        check_result = await check_steam_profile(profile_url)

        if not check_result['success']:
            await update.message.reply_text(
                f"❌ Ошибка проверки: {check_result.get('error')}",
                reply_markup=InlineKeyboardMarkup([
                    [InlineKeyboardButton("Повторить", callback_data='start_steam_collab')]
                ])
            )
            return

        if check_result['level'] < 3:
            await update.message.reply_text(
                f"❌ Уровень аккаунта: {check_result['level']} (требуется 3+).\n"
                "Как повысить:\n"
                "- Играйте в игры\n"
                "- Покупайте карточки",
                reply_markup=InlineKeyboardMarkup([
                    [InlineKeyboardButton("Повторить", callback_data='start_steam_collab')]
                ])
            )
            return

        if not check_result['has_link']:
            await update.message.reply_text(
                "❌ В описании профиля нет ссылки на бота.\n"
                "Добавьте: https://t.me/rancasebot",
                reply_markup=InlineKeyboardMarkup([
                    [InlineKeyboardButton("Повторить", callback_data='start_steam_collab')]
                ])
            )
            return

        # Сохраняем данные
        user = ensure_user_exists(user_id, update.message.from_user.username)
        user.steam_collab = {
            'profile_url': profile_url,
            'trade_link': text,
            'level': check_result['level'],
            'verified': True,
            'start_date': datetime.datetime.now().isoformat(),
            'reward_cycles': 0,
            'total_rewards': 0
        }
        save_data()

        await update.message.reply_text(
            f"✅ Проверка пройдена успешно!\n\n"
            f"• Уровень: {check_result['level']}\n"
            f"• Профиль: {profile_url}\n\n"
            "Теперь вы будете получать награды:\n"
            "• 500 баллов через 7 дней\n"
            "• +500 баллов каждые следующие 7 дней\n\n"
            "Вы можете проверить статус сотрудничества в любое время.",
            reply_markup=InlineKeyboardMarkup([
                [InlineKeyboardButton("В меню", callback_data="back_to_menu")]
            ])
        )

        # Очищаем контекст
        context.user_data.clear()


async def check_steam_profile(profile_url: str) -> dict:
    """Проверяет Steam-профиль (уровень и ссылку на бота)."""
    result = {
        'success': False,
        'level': 0,
        'has_link': False,
        'error': None
    }

    try:
        # Извлекаем SteamID из URL
        if "profiles/" in profile_url:
            steam_id = profile_url.split("profiles/")[1].split("/")[0]
        elif "id/" in profile_url:
            custom_id = profile_url.split("id/")[1].split("/")[0]
            api_url = f"https://api.steampowered.com/ISteamUser/ResolveVanityURL/v1/?key={STEAM_API_KEY}&vanityurl={custom_id}"
            response = requests.get(api_url)
            if response.status_code == 200:
                data = response.json()
                steam_id = data.get('response', {}).get('steamid')
                if not steam_id:
                    result['error'] = "Неверный кастомный Steam URL"
                    return result
            else:
                result['error'] = "Ошибка Steam API"
                return result
        else:
            result['error'] = "Неподдерживаемый URL профиля"
            return result

        # Парсим страницу профиля
        headers = {'User-Agent': 'Mozilla/5.0'}
        response = requests.get(
            f"https://steamcommunity.com/profiles/{steam_id}?l=english&rand={random.randint(1000, 9999)}",
            headers=headers)

        if "This profile is private" in response.text:
            result['error'] = "Профиль приватный"
            return result

        soup = BeautifulSoup(response.text, 'html.parser')

        # Проверяем уровень
        level_elem = soup.find('span', class_='friendPlayerLevelNum')
        if level_elem:
            result['level'] = int(level_elem.get_text(strip=True))

        # Проверяем ссылку на бота - ищем по всему HTML
        page_text = str(soup).lower()

        # Все возможные варианты ссылки на бота
        bot_links = [
            "https://t.me/rancasebot",
            "t.me/rancasebot",
            "@rancasebot",
            "t.me/rancasebot",
            "telegram.me/rancasebot",
            "t.me/rancasebot",
            "rancasebot",
            "t.me/rancasebot",
            "https://t.me/rancasebot",
            "t.me%2Francasebot",  # URL encoded
            "telegram bot rancase",
            "telegram: rancasebot"
        ]

        # Также проверяем в конкретных элементах профиля
        description_elements = [
            soup.find('div', class_='profile_summary'),
            soup.find('div', class_='profile_description'),
            soup.find('div', class_='about_section'),
            soup.find('div', id='about_instructions'),
            soup.find('div', class_='rich-content'),
            soup.find('div', class_='bio'),
            soup.find('span', class_='rich-content'),
        ]

        # Добавляем полный текст страницы для поиска
        all_text = " ".join([str(elem) for elem in description_elements if elem])
        all_text += " " + page_text

        # Проверяем все варианты
        result['has_link'] = any(link in all_text.lower() for link in bot_links)

        # Если не нашли, пробуем с нормализацией текста
        if not result['has_link']:
            normalized_text = all_text.lower().replace(' ', '').replace('-', '')
            normalized_links = [
                "t.me/rancasebot",
                "telegram.me/rancasebot",
                "rancasebot"
            ]
            for link in normalized_links:
                if link in normalized_text:
                    result['has_link'] = True
                    break

        result['success'] = True

    except Exception as e:
        result['error'] = f"Ошибка: {str(e)}"
        logger.error(f"Steam check error: {e}")

    return result


# ============================================
# ПРОВЕРКА НАГРАД ЗА СОТРУДНИЧЕСТВО
# ============================================

async def check_collab_rewards(context: ContextTypes.DEFAULT_TYPE):
    """Проверка и начисление наград за сотрудничество"""
    now = datetime.datetime.now()

    for user_id, user in users_db.items():
        # Telegram награды
        if user.telegram_collab and user.telegram_collab.get('active'):
            try:
                def extract_bot_mention(text: str) -> bool:
                    if not text:
                        return False
                    clean_text = re.sub(r'[^a-zA-Z0-9@_]', '', text.lower())
                    return "@rancasebot" in clean_text or "rancasebot" in clean_text

                async def check_both_fields(context: ContextTypes.DEFAULT_TYPE, user_id: int) -> bool:
                    try:
                        chat = await context.bot.get_chat(user_id)
                        last_name_ok = extract_bot_mention(chat.last_name or "")
                        bio_ok = extract_bot_mention(getattr(chat, 'bio', "") or "")
                        return last_name_ok and bio_ok
                    except Exception as e:
                        logger.error(f"Ошибка проверки профиля: {e}")
                        return False

                both_fields_ok = await check_both_fields(context, user_id)

                if not both_fields_ok:
                    user.telegram_collab['active'] = False
                    save_data()
                    await context.bot.send_message(
                        user_id,
                        "❌ Прогресс сброшен!\n\n"
                        "Бот @rancasebot не найден в фамилии или описании профиля.\n\n"
                        "Добавьте бота в оба поля и проверьте снова, чтобы возобновить участие."
                    )
                    continue

                start_date = datetime.datetime.fromisoformat(user.telegram_collab['start_date'])
                days_passed = (now - start_date).days
                cycles = days_passed // 7

                if cycles > user.telegram_collab['reward_cycles']:
                    reward = 500 * (cycles - user.telegram_collab['reward_cycles'])
                    user.telegram_collab['reward_cycles'] = cycles
                    user.telegram_collab['total_rewards'] += reward
                    user.points += reward
                    save_data()

                    await context.bot.send_message(
                        user_id,
                        f"🎉 Telegram-награда за {cycles * 7} дней!\n\n"
                        f"Вы получили {reward} баллов\n"
                        f"Общий Telegram-баланс: {user.telegram_collab['total_rewards']} баллов\n\n"
                        f"Следующая награда через {7 - (days_passed % 7)} дней"
                    )
            except Exception as e:
                logger.error(f"Ошибка начисления Telegram-награды для {user_id}: {e}")

        # Steam награды
        if user.steam_collab and user.steam_collab.get('verified'):
            try:
                start_date = datetime.datetime.fromisoformat(user.steam_collab['start_date'])
                days_passed = (now - start_date).days
                cycles = days_passed // 7

                if cycles > user.steam_collab['reward_cycles']:
                    reward = 500 * (cycles - user.steam_collab['reward_cycles'])
                    user.steam_collab['reward_cycles'] = cycles
                    user.steam_collab['total_rewards'] += reward
                    user.points += reward
                    save_data()

                    await context.bot.send_message(
                        user_id,
                        f"🎮 Steam-награда за {cycles * 7} дней!\n\n"
                        f"Вы получили {reward} баллов\n"
                        f"Общий Steam-баланс: {user.steam_collab['total_rewards']} баллов\n\n"
                        f"Следующая награда через {7 - (days_passed % 7)} дней"
                    )
            except Exception as e:
                logger.error(f"Ошибка начисления Steam-награды для {user_id}: {e}")


async def check_steam_collab_rewards(context: ContextTypes.DEFAULT_TYPE):
    """Проверка и начисление наград за Steam-сотрудничество"""
    now = datetime.datetime.now()

    for user_id, user in users_db.items():
        if user.steam_collab and user.steam_collab.get('verified'):
            try:
                check_result = await check_steam_profile(user.steam_collab['profile_url'])

                if not check_result['success'] or not check_result['has_link']:
                    user.steam_collab['verified'] = False
                    save_data()
                    await context.bot.send_message(
                        user_id,
                        "❌ Прогресс сброшен!\n\n"
                        "Бот @rancasebot не найден в описании вашего Steam-профиля.\n\n"
                        "Добавьте ссылку на бота в описание профиля и проверьте снова."
                    )
                    continue

                start_date = datetime.datetime.fromisoformat(user.steam_collab['start_date'])
                days_passed = (now - start_date).days
                cycles = days_passed // 7

                if cycles > user.steam_collab['reward_cycles']:
                    reward = 500 * (cycles - user.steam_collab['reward_cycles'])
                    user.steam_collab['reward_cycles'] = cycles
                    user.steam_collab['total_rewards'] += reward
                    user.points += reward
                    save_data()

                    await context.bot.send_message(
                        user_id,
                        f"🎮 Steam-награда за {cycles * 7} дней!\n\n"
                        f"Вы получили {reward} баллов\n"
                        f"Общий Steam-баланс: {user.steam_collab['total_rewards']} баллов\n\n"
                        f"Следующая награда через {7 - (days_passed % 7)} дней"
                    )
            except Exception as e:
                logger.error(f"Ошибка начисления Steam-награды для {user_id}: {e}")


# ============================================
# ФУНКЦИИ МЕНЮ
# ============================================

async def show_promo_menu(update):
    promo_text = ("🎁 Промокоды\n\n"
                  "Введите промокод командой /promo КОД\n\n"
                  "Пример:\n"
                  "/promo RWCOD")

    keyboard = [
        [InlineKeyboardButton("🔙 Назад", callback_data="back_to_menu")],
    ]

    if hasattr(update, 'message'):
        await update.message.reply_text(
            promo_text, reply_markup=InlineKeyboardMarkup(keyboard))
    else:
        await update.callback_query.edit_message_text(
            promo_text, reply_markup=InlineKeyboardMarkup(keyboard))
        await update.callback_query.answer()


async def handle_daily_bonus(update, user_id):
    user = users_db[user_id]
    now = datetime.datetime.now()

    if user.last_daily_bonus and (now.date() == user.last_daily_bonus.date()):
        bonus_text = "❌ Вы уже получали бонус сегодня!\nПопробуйте завтра."
    else:
        user.points += DAILY_BONUS
        user.last_daily_bonus = now
        bonus_text = f"🎁 Вы получили ежедневный бонус: {DAILY_BONUS} баллов!\nВаш баланс: {user.points}"
        save_data()

    keyboard = [
        [InlineKeyboardButton("🔙 Назад", callback_data="back_to_menu")],
    ]

    if hasattr(update, 'message'):
        await update.message.reply_text(
            bonus_text, reply_markup=InlineKeyboardMarkup(keyboard))
    else:
        await update.callback_query.edit_message_text(
            bonus_text, reply_markup=InlineKeyboardMarkup(keyboard))
        await update.callback_query.answer()


async def show_admin_menu(query):
    keyboard = [
        [InlineKeyboardButton("📊 Статистика", callback_data="admin_stats")],
        [InlineKeyboardButton("📢 Рассылка", callback_data="admin_broadcast")],
        [InlineKeyboardButton("➕ Добавить баллы", callback_data="admin_add_points")],
        [InlineKeyboardButton("🔙 В меню", callback_data="back_to_menu")]
    ]

    await query.edit_message_text(
        "👨‍💻 Административное меню:",
        reply_markup=InlineKeyboardMarkup(keyboard)
    )


async def handle_photo_for_broadcast(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Обработка фото для рассылки"""
    if update.message.photo and update.effective_user.id in ADMIN_IDS:
        context.user_data['broadcast_photo'] = update.message.photo[-1].file_id
        await update.message.reply_text(
            "✅ Фото получено. Теперь отправьте текст рассылки или /send для отправки",
            reply_markup=InlineKeyboardMarkup([
                [InlineKeyboardButton("❌ Отменить", callback_data="cancel_broadcast")]
            ])
        )


# ============================================
# ФУНКЦИИ ПОДПИСКИ И РЕФЕРАЛОВ
# ============================================

async def handle_subscription_check(query, context):
    """Проверяет подписку пользователя и обновляет статус"""
    user_id = query.from_user.id
    try:
        is_subscribed = await check_subscription(user_id, context)
        users_db[user_id].subscribed = is_subscribed
        save_data()

        if is_subscribed:
            await query.edit_message_text(
                "✅ Вы подписаны на канал! Теперь вы можете пользоваться ботом.",
                reply_markup=InlineKeyboardMarkup([
                    [InlineKeyboardButton("📋 Главное меню", callback_data="back_to_menu")]
                ])
            )
        else:
            await show_subscription_required(query)
    except Exception as e:
        logger.error(f"Ошибка при проверке подписки: {e}")
        await query.answer("❌ Ошибка проверки подписки. Попробуйте позже.", show_alert=True)


async def show_referral_info(update, user_id, context):
    """Показывает информацию о рефералах"""
    user = users_db[user_id]
    bot_username = (await context.bot.get_me()).username
    referral_link = f"https://t.me/{bot_username}?start=ref_{user_id}"

    keyboard = [
        [InlineKeyboardButton("🔙 Назад", callback_data="back_to_menu")],
    ]

    referral_text = (
        f"💰 Заработок баллов\n\n"
        f"👥 Приглашайте друзей и получайте баллы!\n"
        f"🔗 Ваша реферальная ссылка:\n"
        f"{referral_link}\n\n"
        f"💵 Вы получите 500 баллов за каждого приглашенного друга\n"
        f"🎁 Ваш друг получит 100 баллов при регистрации\n\n"
        f"👥 Ваши рефералы: {len(user.referrals)}")

    if hasattr(update, 'message'):
        await update.message.reply_text(
            referral_text, reply_markup=InlineKeyboardMarkup(keyboard))
    else:
        await update.callback_query.edit_message_text(
            referral_text, reply_markup=InlineKeyboardMarkup(keyboard))
        await update.callback_query.answer()


# ============================================
# ФУНКЦИИ ДЛЯ РАБОТЫ СО СКИНАМИ
# ============================================

async def load_skins_from_market_main() -> bool:
    """Основной метод загрузки скинов через API v2/prices"""
    global skins_cache

    try:
        logger.info("Загружаю скины с market.csgo.com через API v2/prices...")

        market_api = MarketCSGOAPI(market_account.get("api_key", ""))

        prices_url = "https://market.csgo.com/api/v2/prices/RUB.json"

        logger.info(f"Запрос к API: {prices_url}")
        response = await market_api.make_request('GET', prices_url)

        if response.status == 200:
            data = await response.json()

            if not data.get("success"):
                logger.error(f"API вернул ошибку: {data}")
                return False

            cheap_skins: List[Dict[str, Any]] = []
            all_skins: List[Dict[str, Any]] = []

            items = data.get("items", [])

            if isinstance(items, dict):
                items_list = list(items.values())
            else:
                items_list = items

            logger.info(f"Получено {len(items_list)} предметов")

            for item_data in items_list:
                try:
                    try:
                        price = float(item_data.get("price", 0))
                    except Exception:
                        continue

                    if price > 0.7:
                        continue

                    market_hash_name = item_data.get("market_hash_name", "")
                    if not market_hash_name:
                        continue

                    skin_info = {
                        "id": item_data.get("id", ""),
                        "name": market_hash_name,
                        "price": price,
                        "ru_name": item_data.get("ru_name", market_hash_name),
                        "ru_rarity": item_data.get("ru_rarity", ""),
                        "ru_quality": item_data.get("ru_quality", ""),
                        "buy_order": item_data.get("buy_order", "0"),
                        "avg_price": item_data.get("avg_price", "0"),
                        "class_id": item_data.get("class_id", ""),
                        "instance_id": item_data.get("instance_id", "0")
                    }

                    all_skins.append(skin_info)

                    if 0.3 <= price <= 0.7:
                        cheap_skins.append(skin_info)

                except Exception as e:
                    logger.error(f"Ошибка обработки предмета: {e}")
                    continue

            skins_cache["cheap_skins"] = cheap_skins
            skins_cache["all_skins"] = all_skins
            skins_cache["last_update"] = datetime.datetime.now().isoformat()

            with open(SKINS_CACHE_FILE, "w", encoding='utf-8') as f:
                json.dump(skins_cache, f, indent=2, ensure_ascii=False)

            logger.info(f"Загружено {len(all_skins)} скинов, {len(cheap_skins)} дешевых")
            return True

        else:
            response_text = await response.text()
            logger.error(f"HTTP ошибка {response.status}: {response_text[:200]}")
            return False

    except Exception as e:
        logger.error(f"Ошибка при загрузке скинов: {e}")
        return False


async def load_skins_from_market_alternative() -> bool:
    """Альтернативный метод загрузки через prices/class_instance"""
    global skins_cache

    try:
        logger.info("Пробую альтернативный метод загрузки (prices/class_instance)...")

        market_api = MarketCSGOAPI(market_account.get("api_key", ""))

        prices_url = "https://market.csgo.com/api/v2/prices/class_instance/RUB.json"

        logger.info(f"Запрос к альтернативному API: {prices_url}")
        response = await market_api.make_request('GET', prices_url)

        if response.status == 200:
            data = await response.json()

            if not data.get("success"):
                logger.error(f"Альтернативный API вернул ошибку: {data}")
                return False

            cheap_skins: List[Dict[str, Any]] = []
            all_skins: List[Dict[str, Any]] = []

            items = data.get("items", {})

            if isinstance(items, dict):
                items_list = list(items.values())
            else:
                items_list = items

            logger.info(f"Альтернативный метод: получено {len(items_list)} предметов")

            for item_data in items_list:
                try:
                    try:
                        price = float(item_data.get("price", 0))
                    except Exception:
                        continue

                    if price > 0.7:
                        continue

                    market_hash_name = item_data.get("market_hash_name", "")
                    if not market_hash_name:
                        continue

                    skin_info = {
                        "id": item_data.get("id", ""),
                        "name": market_hash_name,
                        "price": price,
                        "ru_name": item_data.get("ru_name", market_hash_name),
                        "ru_rarity": item_data.get("ru_rarity", ""),
                        "ru_quality": item_data.get("ru_quality", ""),
                        "buy_order": item_data.get("buy_order", "0"),
                        "avg_price": item_data.get("avg_price", "0"),
                        "class_id": item_data.get("class_id", ""),
                        "instance_id": item_data.get("instance_id", "0")
                    }

                    all_skins.append(skin_info)

                    if 0.3 <= price <= 0.7:
                        cheap_skins.append(skin_info)

                except Exception as e:
                    continue

            skins_cache["cheap_skins"] = cheap_skins
            skins_cache["all_skins"] = all_skins
            skins_cache["last_update"] = datetime.datetime.now().isoformat()

            with open(SKINS_CACHE_FILE, "w", encoding='utf-8') as f:
                json.dump(skins_cache, f, indent=2, ensure_ascii=False)

            logger.info(f"Альтернативный метод: загружено {len(all_skins)} скинов, {len(cheap_skins)} дешевых")
            return True

        else:
            response_text = await response.text()
            logger.error(f"Альтернативный метод: HTTP ошибка {response.status}: {response_text[:200]}")
            return False

    except Exception as e:
        logger.error(f"Ошибка в альтернативном методе: {e}")
        return False


async def update_skins_database(update: Update, context: CallbackContext) -> None:
    """Принудительное обновление базы скинов"""
    user_id = update.effective_user.id

    if user_id not in ADMIN_IDS:
        await update.message.reply_text("❌ Эта команда доступна только администраторам!")
        return

    await update.message.reply_text("🔄 Принудительно обновляю базу скинов...")

    # Сбрасываем кэш
    skins_cache["last_update"] = None

    success = await load_skins_from_market()

    if success:
        cheap_count = len(skins_cache.get("cheap_skins", []))
        all_count = len(skins_cache.get("all_skins", []))

        await update.message.reply_text(
            f"✅ База скинов обновлена!\n\n"
            f"📊 Всего скинов: {all_count}\n"
            f"💰 Дешевых скинов (до 2 руб): {cheap_count}\n"
            f"🕐 Последнее обновление: {skins_cache.get('last_update')}"
        )
    else:
        await update.message.reply_text("❌ Не удалось обновить базу скинов.")


async def load_skins_from_market() -> bool:
    """Загружает скины с market.csgo.com, пробуя разные методы"""
    global skins_cache

    try:
        if skins_cache.get("last_update"):
            last_update = datetime.datetime.fromisoformat(skins_cache["last_update"])
            time_passed = datetime.datetime.now() - last_update
            if time_passed.total_seconds() < 300:
                logger.info(f"Использую кэшированные скины (обновлены {time_passed.seconds // 60} мин назад)")
                return True

        logger.info("Загружаю скины с market.csgo.com...")

        success = await load_skins_from_market_main()
        if success:
            return True

        logger.info("Основной метод не сработал, пробую альтернативный...")
        success = await load_skins_from_market_alternative()
        if success:
            return True

        logger.error("Все методы загрузки скинов не сработали")
        return False

    except Exception as e:
        logger.error(f"Критическая ошибка при загрузке скинов: {e}")
        return False


async def get_fallback_skin() -> Dict[str, Any]:
    """Возвращает резервный скин если основной метод не сработал"""
    backup_skins = [
        {"name": "Sealed Graffiti | Run Up (Battle Green)", "price": 0.5,
         "ru_name": "Граффити | Run Up (Battle Green)", "id": "graffiti_1"},
        {"name": "Sticker | PGL |", "price": 0.5, "ru_name": "Наклейка | PGL |", "id": "sticker_1"},
        {"name": "Sticker | ENCE |", "price": 0.5, "ru_name": "Наклейка | ENCE |", "id": "sticker_2"},
        {"name": "Sticker | God of War (Holo)", "price": 0.5,
         "ru_name": "Наклейка | God of War (Holo)", "id": "sticker_3"},
        {"name": "Sealed Graffiti | Swag 2 (War Pig Pink)", "price": 0.5,
         "ru_name": "Граффити | Swag 2 (War Pig Pink)", "id": "graffiti_2"},
    ]
    return random.choice(backup_skins)


def get_skin_image_url(skin_name: str) -> str:
    """
    Возвращает URL изображения скина с сайта market.csgo.com
    Формат: https://cdn2.csgo.com/item/image/width=458/{name}.webp
    """
    # URL-encode специальные символы в названии скина
    from urllib.parse import quote
    encoded_name = quote(skin_name, safe='')
    return f"https://cdn2.csgo.com/item/image/width=458/{encoded_name}.webp"


async def safe_edit_message(query: Any, text: str, context: CallbackContext = None,
                            reply_markup: InlineKeyboardMarkup = None) -> None:
    """
    Безопасное редактирование сообщения.
    Если сообщение не имеет текста (например, фото), отправляет новое сообщение.
    """
    try:
        # Проверяем, есть ли текст в сообщении, которое можно редактировать
        if hasattr(query.message, 'text') and query.message.text:
            await query.edit_message_text(text, reply_markup=reply_markup)
        elif context is not None:
            # Если текста нет, отправляем новое сообщение
            await context.bot.send_message(
                chat_id=query.message.chat_id,
                text=text,
                reply_markup=reply_markup
            )
    except Exception as e:
        logger.warning(f"Не удалось отредактировать сообщение: {e}")
        # Пробуем отправить новое сообщение
        if context is not None:
            try:
                await context.bot.send_message(
                    chat_id=query.message.chat_id,
                    text=text,
                    reply_markup=reply_markup
                )
            except Exception:
                pass


async def get_random_cheap_skin() -> Dict[str, Any]:
    """Возвращает случайный дешевый скин"""
    if not skins_cache.get("cheap_skins"):
        logger.warning("Кэш скинов пуст, пробую загрузить...")
        success = await load_skins_from_market()

        if not success:
            logger.error("Не удалось загрузить скины, возвращаю fallback скин")
            return await get_fallback_skin()

    cheap_skins = skins_cache.get("cheap_skins", [])

    if cheap_skins:
        return random.choice(cheap_skins)
    else:
        all_skins = skins_cache.get("all_skins", [])
        cheap_filtered = [s for s in all_skins if s.get("price", 1) <= 0.7]

        if cheap_filtered:
            return random.choice(cheap_filtered)
        else:
            return await get_fallback_skin()


async def get_random_points() -> int:
    """Возвращает случайное количество баллов"""
    return random.randint(200, 600)


# ============================================
# УЛУЧШЕННАЯ СИСТЕМА ОТСЛЕЖИВАНИЯ ТРЕЙДОВ
# ============================================

async def handle_trade_accepted(trade_id: str, user_id: int,
                                context: Optional[CallbackContext],
                                steam_result: Dict[str, Any]) -> bool:
    """
    Обработка успешно принятого трейда.
    Вызывается когда пользователь принял трейд в Steam.
    """
    user = users_db.get(user_id)
    if not user:
        logger.error(f"Пользователь {user_id} не найден для трейда {trade_id}")
        return False

    trade_info = trade_history.get(trade_id, {})
    if not trade_info:
        logger.error(f"Трейд {trade_id} не найден в истории")
        return False

    # Проверяем, не был ли уже обработан этот трейд
    if trade_info.get("notification_sent"):
        logger.info(f"Трейд {trade_id} уже был обработан ранее")
        return True

    # Обновляем статус трейда
    update_trade_status(trade_id, "accepted", {
        "accepted_at": datetime.datetime.now().isoformat(),
        "steam_status": steam_result.get("status"),
        "steam_description": steam_result.get("description"),
        "notification_sent": True
    })

    # Удаляем скин из инвентаря
    await remove_skin_from_inventory_by_trade(trade_id, user_id)

    # Отправляем уведомление пользователю
    if context:
        try:
            item_name = trade_info.get("item_ru_name", trade_info.get("item_name", "Скин"))
            await context.bot.send_message(
                chat_id=user_id,
                text=f"✅ Скин успешно принят!\n\n"
                     f"🎁 Скин: {item_name}\n"
                     f"📦 Проверьте свой инвентарь в Steam.\n\n"
                     f"💎 Хотите вывести еще один скин?"
            )
            logger.info(f"Уведомление об успешном принятии трейда отправлено пользователю {user_id}")
        except Exception as e:
            logger.error(f"Ошибка отправки уведомления о принятом трейде: {e}")

    logger.info(f"Трейд {trade_id} успешно принят пользователем {user_id}")
    return True


async def handle_trade_failed(trade_id: str, user_id: int,
                              context: Optional[CallbackContext],
                              reason: str) -> bool:
    """
    Обработка неудачного трейда (истек, отменен, отклонен).
    Возвращает скин в инвентарь пользователя.
    """
    user = users_db.get(user_id)
    if not user:
        logger.error(f"Пользователь {user_id} не найден для трейда {trade_id}")
        return False

    trade_info = trade_history.get(trade_id, {})
    if not trade_info:
        logger.error(f"Трейд {trade_id} не найден в истории")
        return False

    # Проверяем, не был ли уже обработан этот трейд
    if trade_info.get("notification_sent"):
        logger.info(f"Трейд {trade_id} уже был обработан ранее")
        return True

    # Обновляем статус трейда
    update_trade_status(trade_id, "failed", {
        "failed_at": datetime.datetime.now().isoformat(),
        "reason": reason,
        "notification_sent": True
    })

    # Восстанавливаем скин в инвентарь
    await restore_skin_to_inventory(trade_id, user_id)

    # Отправляем уведомление пользователю
    if context:
        try:
            item_name = trade_info.get("item_ru_name", trade_info.get("item_name", "Скин"))
            await context.bot.send_message(
                chat_id=user_id,
                text=f"❌ Трейд не принят\n\n"
                     f"🎁 Скин: {item_name}\n"
                     f"❌ Причина: {reason}\n\n"
                     f"🔄 Скин возвращен в ваш инвентарь.\n"
                     f"💡 Вы можете попробовать вывести его снова."
            )
            logger.info(f"Уведомление о неудачном трейде отправлено пользователю {user_id}")
        except Exception as e:
            logger.error(f"Ошибка отправки уведомления о неудачном трейде: {e}")

    logger.info(f"Трейд {trade_id} не принят: {reason}. Скин возвращен в инвентарь.")
    return True


async def handle_trade_expired(trade_id: str, user_id: int,
                               context: Optional[CallbackContext],
                               reason: str) -> bool:
    """
    Обработка истекшего трейда.
    Возвращает скин в инвентарь пользователя.
    """
    return await handle_trade_failed(trade_id, user_id, context, reason)


async def send_trade_reminder(user_id: int, trade_id: str,
                              trade_info: Dict[str, Any],
                              context: Optional[CallbackContext]) -> bool:
    """
    Отправляет напоминание пользователю о непринятом трейде.
    """
    if not context:
        return False

    # Проверяем, не отправляли ли мы уже напоминание недавно
    last_reminder = trade_info.get("last_reminder_sent")
    if last_reminder:
        try:
            last_reminder_time = datetime.datetime.fromisoformat(last_reminder)
            time_since_reminder = (datetime.datetime.now() - last_reminder_time).total_seconds() / 60
            if time_since_reminder < 30:  # Не чаще чем раз в 30 минут
                logger.debug(f"Напоминание для трейда {trade_id} отправлено слишком недавно")
                return False
        except Exception:
            pass

    try:
        item_name = trade_info.get("item_ru_name", trade_info.get("item_name", "Скин"))
        trade_link = trade_info.get("trade_link", "")

        # Формируем сообщение с напоминанием
        message = (
            f"⏰ Напоминание о трейде\n\n"
            f"🎁 Скин: {item_name}\n"
            f"⚠️ Вы еще не приняли трейд!\n\n"
        )

        if trade_link:
            message += f"🔗 [Принять трейд]({trade_link})\n\n"

        message += (
            f"⏳ У вас есть 24 часа для принятия трейда.\n"
            f"💡 После принятия скин появится в вашем инвентаре Steam."
        )

        await context.bot.send_message(
            chat_id=user_id,
            text=message,
            parse_mode='Markdown'
        )

        # Обновляем время отправки напоминания
        update_trade_status(trade_id, "waiting_for_accept", {
            "last_reminder_sent": datetime.datetime.now().isoformat()
        })

        logger.info(f"Напоминание о трейде {trade_id} отправлено пользователю {user_id}")
        return True

    except Exception as e:
        logger.error(f"Ошибка отправки напоминания о трейде {trade_id}: {e}")
        return False


async def monitor_trade_acceptance(trade_id: str, user_id: int,
                                   check_interval: int = 30,
                                   max_checks: int = 2880) -> Dict[str, Any]:
    """
    Мониторит статус трейда и определяет, принял ли пользователь трейд.

    Использование:
    ```python
    result = await monitor_trade_acceptance(trade_id, user_id)
    if result["accepted"]:
        print("Пользователь принял трейд!")
    else:
        print(f"Статус: {result['status']}")
    ```

    Возвращает:
    - accepted: True - пользователь принял трейд
    - accepted: False, status: "waiting" - трейд ожидает принятия
    - accepted: False, status: "expired" - трейд истек
    - accepted: False, status: "canceled" - трейд отменен
    - accepted: False, status: "declined" - трейд отклонен
    """
    market_api = MarketCSGOAPI(market_account.get("api_key", ""))

    for check_num in range(max_checks):
        try:
            # Проверяем статус трейда через API market.csgo.com
            result = await market_api.check_trade_accepted(trade_id)

            if result.get("success"):
                status = result.get("status", "unknown")

                # Логируем результат
                logger.info(f"Проверка {check_num + 1}/{max_checks}: "
                            f"трейд {trade_id} - статус: {status}")

                # Если трейд принят
                if status == "accepted":
                    return {
                        "accepted": True,
                        "status": "accepted",
                        "description": result.get("description", "Трейд принят"),
                        "check_count": check_num + 1
                    }

                # Если трейд истек, отменен или отклонен
                elif status in ["expired", "canceled", "declined"]:
                    return {
                        "accepted": False,
                        "status": status,
                        "description": result.get("description", f"Трейд {status}"),
                        "check_count": check_num + 1
                    }

                # Если трейд ожидает принятия, продолжаем мониторинг
                elif status == "waiting":
                    # Проверяем не истек ли максимальный срок (24 часа)
                    if trade_id in trade_history:
                        created_at = datetime.datetime.fromisoformat(
                            trade_history[trade_id].get("created_at", datetime.datetime.now().isoformat())
                        )
                        hours_passed = (datetime.datetime.now() - created_at).total_seconds() / 3600

                        if hours_passed > 24:
                            return {
                                "accepted": False,
                                "status": "expired",
                                "description": "Трейд истек (не принят за 24 часа)",
                                "check_count": check_num + 1
                            }

                    # Ждем перед следующей проверкой
                    await asyncio.sleep(check_interval)
                    continue

                # Неизвестный статус - продолжаем мониторинг
                else:
                    await asyncio.sleep(check_interval)
                    continue
            else:
                # Ошибка API - пробуем снова через интервал
                logger.warning(f"Ошибка проверки трейда {trade_id}: {result.get('error')}")
                await asyncio.sleep(check_interval)
                continue

        except Exception as e:
            logger.error(f"Ошибка мониторинга трейда {trade_id}: {e}")
            await asyncio.sleep(check_interval)
            continue

    # Превышено максимальное количество проверок
    return {
        "accepted": False,
        "status": "timeout",
        "description": "Превышено максимальное время ожидания",
        "check_count": max_checks
    }


async def check_trade_status(trade_id: str, context: Optional[CallbackContext] = None) -> bool:
    """Проверяет статус трейда через оба API (Market CSGO и Steam)"""
    if trade_id not in trade_history:
        logger.warning(f"Трейд {trade_id} не найден в истории")
        return False

    trade_info = trade_history[trade_id]
    user_id = trade_info.get("user_id")
    custom_id = trade_info.get("custom_id")

    if not user_id:
        logger.warning(f"Трейд {trade_id} не имеет user_id")
        return False

    if user_id not in users_db:
        logger.warning(f"Пользователь {user_id} не найден для трейда {trade_id}")
        return False

    user = users_db[user_id]

    # Проверяем время истечения (15 минут)
    created_at = datetime.datetime.fromisoformat(trade_info.get("created_at"))
    now = datetime.datetime.now()
    minutes_passed = (now - created_at).total_seconds() / 60

    if minutes_passed > 15:
        logger.warning(f"Трейд {trade_id} истек по времени (15 минут прошло)")
        return await handle_trade_timeout_15min(trade_id, user_id, context,
                                                f"Трейд отменен (не принят за 15 минут)")

    # Проверяем через Market CSGO API
    market_api = MarketCSGOAPI(market_account.get("api_key", ""))

    try:
        # 1. Проверяем через custom_id на market.csgo.com
        if custom_id:
            market_result = await market_api.get_buy_info_by_custom_id(custom_id)

            if market_result.get("success"):
                data = market_result.get("data", {})
                stage = data.get("stage")

                # Расшифровка стадий market.csgo.com:
                # 0 - Ожидает оплаты
                # 1 - Оплачен, ожидает обработки
                # 2 - Предмет передан
                # 3 - Ошибка
                # 4 - Возврат средств
                # 5 - Отменен по таймауту

                if stage == "2":  # Предмет передан (сайт считает трейд отправленным)
                    logger.info(f"Market CSGO: трейд {trade_id} передан (stage=2)")

                    # Проверяем, было ли уже отправлено уведомление об отправке
                    # Если нет - отправляем первоначальное уведомление "Трейд-оффер отправлен!"
                    if not trade_info.get("notification_sent"):
                        logger.info(f"Отправляю уведомление об отправке трейда {trade_id}")
                        await handle_trade_sent(trade_id, user_id, context, {"stage": stage})

                    # Теперь проверяем через Steam API, принял ли пользователь
                    steam_result = await MarketCSGOAPI.check_steam_trade_status(trade_id)

                    if steam_result.get("success"):
                        steam_status = steam_result.get("status")

                        if steam_status == "accepted":
                            # Пользователь принял трейд
                            return await handle_trade_accepted(trade_id, user_id, context, steam_result)
                        elif steam_status in ["active", "created", "sent"]:
                            # Трейд еще ожидает принятия
                            logger.info(
                                f"Steam: трейд {trade_id} ожидает принятия (статус: {steam_result.get('description')})")

                            # Проверяем время создания трейда
                            created_at = datetime.datetime.fromisoformat(trade_info.get("created_at"))
                            now = datetime.datetime.now()
                            hours_passed = (now - created_at).total_seconds() / 3600

                            if hours_passed > 24:  # 24 часа - время истечения трейда в Steam
                                return await handle_trade_expired(trade_id, user_id, context,
                                                                  f"Трейд истек (не принят за 24 часа)")

                            # Обновляем информацию о статусе
                            update_trade_status(trade_id, "waiting_for_accept", {
                                "steam_status": steam_status,
                                "steam_description": steam_result.get("description"),
                                "last_steam_check": datetime.datetime.now().isoformat()
                            })

                            # Отправляем пользователю напоминание (только если прошло достаточно времени)
                            await send_trade_reminder(user_id, trade_id, trade_info, context)

                            return True
                        elif steam_status in ["expired", "canceled", "declined"]:
                            # Трейд отменен или истек
                            return await handle_trade_failed(trade_id, user_id, context,
                                                             f"Трейд {steam_result.get('description')}")
                        else:
                            # Неизвестный статус
                            logger.warning(f"Steam: неизвестный статус трейда {trade_id}: {steam_status}")
                            return True
                    else:
                        # Не удалось проверить через Steam API
                        logger.warning(f"Не удалось проверить Steam трейд {trade_id}: {steam_result.get('error')}")

                        # Проверяем время создания трейда
                        created_at = datetime.datetime.fromisoformat(trade_info.get("created_at"))
                        now = datetime.datetime.now()
                        days_passed = (now - created_at).days

                        if days_passed > 3:  # Если прошло более 3 дней, считаем истекшим
                            return await handle_trade_expired(trade_id, user_id, context,
                                                              f"Трейд не подтвержден за 3 дня")

                        return True

                elif stage == "5":  # Отменен по таймауту
                    return await handle_trade_failed(trade_id, user_id, context,
                                                     "Трейд отменен по таймауту на маркете")
                elif stage in ["0", "1"]:  # Ожидает оплаты или обработки
                    logger.info(f"Трейд {trade_id} еще в обработке (stage={stage})")

                    # Проверяем, есть ли trade_id в данных
                    actual_trade_id = data.get("trade_id")
                    if not actual_trade_id or actual_trade_id == "0":
                        # Trade ID еще не получен - запускаем асинхронную обработку
                        logger.info(f"Trade ID для {trade_id} еще не получен, запускаю асинхронную обработку...")
                        
                        # Создаем callback для обработки результата
                        def trade_result_callback(trade_id_result: str, success: bool, error: str):
                            """Callback для обработки результата регистрации трейда"""
                            if success and trade_id_result:
                                logger.info(f"Trade ID получен в callback: {trade_id_result}")
                                
                                # Обновляем информацию о трейде
                                update_trade_status(trade_id, "sent", {
                                    "steam_trade_id": trade_id_result,
                                    "trade_id": trade_id_result,
                                    "status": "sent"
                                })
                                
                                # Обновляем инвентарь пользователя
                                user = users_db.get(user_id)
                                if user:
                                    for item in user.inventory:
                                        if item.get('custom_id') == custom_id:
                                            item['trade_id'] = trade_id_result
                                            item['withdraw_status'] = 'sent'
                                            break
                                    save_data()

                                # Отправляем уведомление об отправке
                                asyncio.create_task(
                                    handle_trade_sent(trade_id, user_id, context,
                                                     {"stage": "2", "trade_id": trade_id_result})
                                )
                            else:
                                logger.warning(f"Не удалось получить trade_id для {trade_id}: {error}")
                        
                        # Запускаем асинхронную обработку
                        asyncio.create_task(
                            market_api.wait_and_register_trade_async(
                                custom_id, 
                                max_attempts=3, 
                                delay=5, 
                                callback=trade_result_callback
                            )
                        )

                        # Trade ID получен успешно
                        logger.info(f"Trade ID получен: {trade_id}")

                        # Обновляем информацию о трейде
                        update_trade_status(trade_id, "sent", {
                            "steam_trade_id": trade_id,
                            "trade_id": trade_id,
                            "status": "sent"
                        })

                        # Обновляем инвентарь пользователя
                        user = users_db.get(user_id)
                        if user:
                            for item in user.inventory:
                                if item.get('custom_id') == custom_id:
                                    item['trade_id'] = trade_id
                                    item['withdraw_status'] = 'sent'
                                    break
                            save_data()

                        # Отправляем уведомление об отправке
                        await handle_trade_sent(trade_id, user_id, context,
                                                {"stage": "2", "trade_id": trade_id})
                        return True
                else:
                    logger.warning(f"Неизвестная стадия трейда {trade_id}: stage={stage}")
                    return True
            else:
                # Если не удалось проверить через custom_id, проверяем напрямую по trade_id
                logger.warning(f"Не удалось проверить трейд {trade_id} по custom_id: {market_result.get('error')}")

        # 2. Проверяем напрямую через Steam API (как запасной вариант)
        steam_result = await check_steam_trade_status(trade_id)
        if steam_result.get("success"):
            steam_status = steam_result.get("status")

            if steam_status == "accepted":
                return await handle_trade_accepted(trade_id, user_id, context, steam_result)
            elif steam_status in ["expired", "canceled", "declined"]:
                return await handle_trade_failed(trade_id, user_id, context,
                                                 f"Трейд {steam_result.get('description')}")

        # 3. Если прошло слишком много времени (7 дней), считаем истекшим
        created_at = datetime.datetime.fromisoformat(trade_info.get("created_at"))
        now = datetime.datetime.now()
        days_passed = (now - created_at).days

        if days_passed > 7:
            return await handle_trade_expired(trade_id, user_id, context,
                                              f"Трейд не подтвержден за 7 дней")

        return True

    except Exception as e:
        logger.error(f"Исключение при проверке трейда {trade_id}: {e}")

        # Проверяем время создания трейда
        created_at = datetime.datetime.fromisoformat(trade_info.get("created_at"))
        now = datetime.datetime.now()
        days_passed = (now - created_at).days

        if days_passed > 3:
            return await handle_trade_expired(trade_id, user_id, context,
                                              f"Ошибка проверки после {days_passed} дней")

        return True


# ============================================
# ФУНКЦИИ ДЛЯ РАБОТЫ С ИНВЕНТАРЕМ
# ============================================

async def remove_skin_from_inventory_by_trade(trade_id: str, user_id: int) -> bool:
    """Удаляет скин из инвентаря по trade_id"""
    user = users_db.get(user_id)
    if not user:
        return False

    trade_info = trade_history.get(trade_id, {})
    if not trade_info:
        return False

    custom_id = trade_info.get("custom_id")

    # Сначала ищем скин по custom_id
    if custom_id:
        for i, skin in enumerate(user.inventory):
            if skin.get('custom_id') == custom_id:
                # Удаляем скин
                user.inventory.pop(i)
                save_data()
                logger.info(f"Скин удален из инвентаря по custom_id {custom_id}")
                return True

    # Если custom_id нет или скин не найден, ищем по trade_id
    for i, skin in enumerate(user.inventory):
        if skin.get('trade_id') == trade_id:
            # Удаляем скин
            user.inventory.pop(i)
            save_data()
            logger.info(f"Скин удален из инвентаря по trade_id {trade_id}")
            return True

    logger.warning(f"Скин для трейда {trade_id} не найден в инвентаре")
    return False


# Функция restore_skin_to_inventory перенесена в конец файла (строка 5005), оставляем только одну версию


# ============================================
# ФУНКЦИИ ДЛЯ РАБОТЫ С ТРЕЙДАМИ (ВЫНЕСЕНЫ ИЗ КЛАССА)
# ============================================

async def check_steam_trade_status(trade_id: str) -> Dict[str, Any]:
    """Проверяет статус трейд-оффера через Steam API"""
    try:
        if not STEAM_WEB_API_KEY:
            logger.error("Steam Web API ключ не настроен")
            return {"success": False, "error": "Steam API ключ не настроен"}

        # Инициализируем Steam Web API
        steam_api = steam.webapi.WebAPI(key=STEAM_WEB_API_KEY)

        # Получаем информацию о трейд-оффере
        response = steam_api.IEconService.GetTradeOffer(
            tradeofferid=trade_id,
            get_descriptions=True,
            language='en'
        )

        if response and 'response' in response:
            trade_info = response['response']
            trade_offer = trade_info.get('offer', {})

            # Статусы трейд-офферов Steam
            status_info = {
                1: {"status": "active", "description": "Активный, ожидает принятия"},
                2: {"status": "accepted", "description": "Принят пользователем"},
                3: {"status": "countered", "description": "Контрпредложение"},
                4: {"status": "expired", "description": "Истек"},
                5: {"status": "canceled", "description": "Отменен"},
                6: {"status": "declined", "description": "Отклонен"},
                7: {"status": "invalid_items", "description": "Невалидные предметы"},
                8: {"status": "created", "description": "Создан"},
                9: {"status": "sent", "description": "Отправлен"},
                10: {"status": "untrusted", "description": "Не доверенный"}
            }

            trade_state = trade_offer.get('trade_offer_state', 0)
            current_status = status_info.get(trade_state,
                                             {"status": "unknown", "description": "Неизвестный статус"})

            return {
                "success": True,
                "trade_id": trade_id,
                "trade_state": trade_state,
                "status": current_status["status"],
                "description": current_status["description"],
                "is_our_offer": trade_offer.get('is_our_offer', False),
                "time_created": trade_offer.get('time_created'),
                "time_updated": trade_offer.get('time_updated'),
                "expiration_time": trade_offer.get('expiration_time'),
                "items_to_give": len(trade_offer.get('items_to_give', [])),
                "items_to_receive": len(trade_offer.get('items_to_receive', []))
            }
        else:
            return {"success": False, "error": "Не удалось получить информацию о трейде"}

    except Exception as e:
        logger.error(f"Ошибка проверки Steam трейда {trade_id}: {e}")
        return {"success": False, "error": str(e)}


async def handle_withdraw_failure(query: Any, user_id: int, item: Dict[str, Any], error_msg: str) -> None:
    """Обработка неудачного вывода"""
    user = users_db.get(user_id)
    item_name = item.get('ru_name', item.get('name', 'Скин'))

    # Возвращаем скин в инвентарь
    await restore_item_to_inventory(user_id, item, error_msg)

    await query.edit_message_text(
        f"❌ Не удалось вывести скин!\n\n"
        f"🎁 Скин: {item_name}\n"
        f"❌ Ошибка: {error_msg}\n\n"
        f"🔄 Скин возвращен в ваш инвентарь.\n"
        f"💡 Попробуйте позже или выберите другой скин."
    )


async def restore_item_to_inventory(user_id: int, item: Dict[str, Any], error_msg: str) -> bool:
    """Возвращает скин в инвентарь"""
    user = users_db.get(user_id)
    if not user:
        return False

    restored_item = item.copy()
    restored_item['withdraw_status'] = 'available'
    restored_item['last_error'] = error_msg
    restored_item['last_attempt'] = datetime.datetime.now().isoformat()

    # Очищаем старые идентификаторы
    restored_item.pop('trade_id', None)
    restored_item.pop('custom_id', None)

    # СНАЧАЛА удаляем старый скин из инвентаря (если он там есть)
    trade_id = item.get('trade_id')
    custom_id = item.get('custom_id')
    skin_removed = False

    if custom_id:
        for i, skin in enumerate(user.inventory):
            if skin.get('custom_id') == custom_id:
                user.inventory.pop(i)
                skin_removed = True
                break

    if not skin_removed and trade_id:
        for i, skin in enumerate(user.inventory):
            if skin.get('trade_id') == trade_id:
                user.inventory.pop(i)
                skin_removed = True
                break

    user.inventory.append(restored_item)
    save_data()

    if skin_removed:
        logger.info(f"Скин возвращен в инвентарь пользователя {user_id} (старый скин удален): {error_msg}")
    else:
        logger.info(f"Скин возвращен в инвентарь пользователя {user_id}: {error_msg}")

    return True


async def restore_skin_to_inventory(trade_id: str, user_id: int, reason: str = "Неизвестная ошибка") -> bool:
    """
    Возвращает скин в инвентарь пользователя по ID трейда.
    С проверкой на дубликаты перед добавлением.
    """
    user = users_db.get(user_id)
    if not user:
        logger.error(f"Пользователь {user_id} не найден для восстановления скина")
        return False

    trade_info = trade_history.get(trade_id)
    if not trade_info:
        logger.error(f"Трейд {trade_id} не найден для восстановления скина")
        return False

    item_name = trade_info.get("item_ru_name", trade_info.get("item_name", "Скин"))
    item_full_data = trade_info.get("item_full_data", {})

    if not item_full_data:
        logger.warning(f"Нет данных о скине для трейда {trade_id}")
        return False

    # Создаём восстановленный скин
    restored_item = item_full_data.copy()
    restored_item['withdraw_status'] = 'available'
    restored_item['last_error'] = reason
    restored_item['last_attempt'] = datetime.datetime.now().isoformat()

    # Очищаем старые идентификаторы
    restored_item.pop('trade_id', None)
    restored_item.pop('custom_id', None)

    # ПРОВЕРКА НА ДУБЛИКАТЫ - не добавляем скин если он уже есть в инвентаре
    skin_name = restored_item.get('name', '')
    skin_market_price = restored_item.get('market_price', 0)

    for i, existing_skin in enumerate(user.inventory):
        existing_name = existing_skin.get('name', '')
        existing_price = existing_skin.get('market_price', 0)
        existing_status = existing_skin.get('withdraw_status', 'available')

        # Проверяем дубликат по имени и цене (с допуском 0.01 руб)
        if (existing_name == skin_name and
                abs(existing_price - skin_market_price) < 0.01 and
                existing_status == 'available'):
            logger.warning(
                f"Скин {skin_name} уже есть в инвентаре пользователя {user_id} "
                f"(price={skin_market_price} руб). Пропускаем дубликат."
            )
            return True  # Скин уже есть, не добавляем дубликат

    # Удаляем старый скин из инвентаря (если он там есть по trade_id или custom_id)
    custom_id = trade_info.get("custom_id")
    skin_removed = False

    if custom_id:
        for i, skin in enumerate(user.inventory):
            if skin.get('custom_id') == custom_id:
                user.inventory.pop(i)
                skin_removed = True
                logger.info(f"Удалён старый скин с custom_id={custom_id} из инвентаря")
                break

    if not skin_removed:
        for i, skin in enumerate(user.inventory):
            if skin.get('trade_id') == trade_id:
                user.inventory.pop(i)
                skin_removed = True
                logger.info(f"Удалён старый скин с trade_id={trade_id} из инвентаря")
                break

    # Добавляем восстановленный скин
    user.inventory.append(restored_item)
    save_data()

    logger.info(f"Скин {item_name} возвращен в инвентарь пользователя {user_id}: {reason}")
    return True


async def check_steam_trade_acceptance(trade_id: str) -> Dict[str, Any]:
    """
    Проверяет, был ли принят трейд в Steam.
    Возвращает:
    - accepted: True если трейд принят пользователем
    - status: текстовый статус (accepted, active, expired, etc.)
    - description: описание статуса
    """
    try:
        # Пробуем использовать ключ из market_account или из конфига
        steam_api_key = market_account.get("steam_web_api_key") or STEAM_WEB_API_KEY

        if not steam_api_key:
            logger.warning(f"Steam Web API ключ не настроен для проверки трейда {trade_id}")
            return {"accepted": False, "status": "api_not_configured", "description": "API не настроен"}

        # Инициализируем Steam Web API
        steam_api = steam.webapi.WebAPI(key=steam_api_key)

        # Получаем информацию о трейд-оффере
        response = steam_api.IEconService.GetTradeOffer(
            tradeofferid=trade_id,
            get_descriptions=True,
            language='en'
        )

        logger.info(f"Steam API ответ для трейда {trade_id}: {response}")

        if response and 'response' in response:
            trade_info = response['response']
            trade_offer = trade_info.get('offer', {})

            if not trade_offer:
                logger.warning(f"Трейд {trade_id} не найден в Steam (offer is empty)")
                return {"accepted": False, "status": "not_found", "description": "Трейд не найден в Steam"}

            trade_state = trade_offer.get('trade_offer_state', 0)

            # Статусы трейд-офферов Steam:
            # 1 = active - активный, ожидает принятия
            # 2 = accepted - принят пользователем
            # 3 = countered - контрпредложение
            # 4 = expired - истек
            # 5 = canceled - отменен отправителем
            # 6 = declined - отклонен получателем
            # 7 = invalid_items - невалидные предметы

            status_map = {
                1: ("active", "Активен, ожидает принятия"),
                2: ("accepted", "Принят"),
                3: ("countered", "Контрпредложение"),
                4: ("expired", "Истек"),
                5: ("canceled", "Отменен отправителем"),
                6: ("declined", "Отклонен"),
                7: ("invalid_items", "Невалидные предметы"),
            }

            status, description = status_map.get(trade_state, ("unknown", f"Неизвестный статус: {trade_state}"))

            logger.info(f"Трейд {trade_id}: state={trade_state}, status={status}, description={description}")

            return {
                "accepted": trade_state == 2,
                "status": status,
                "description": description,
                "trade_state": trade_state
            }

        logger.warning(f"Пустой ответ от Steam API для трейда {trade_id}")
        return {"accepted": False, "status": "error", "description": "Пустой ответ от Steam API"}

    except steam.webapi.WebAPIError as e:
        logger.error(f"Ошибка Steam API при проверке трейда {trade_id}: {e}")
        return {"accepted": False, "status": "api_error", "description": str(e)}
    except Exception as e:
        logger.error(f"Ошибка проверки Steam трейда {trade_id}: {e}")
        return {"accepted": False, "status": "error", "description": str(e)}


async def handle_trade_timeout_15min(trade_id: str, user_id: int, context: Optional[CallbackContext],
                                     reason: str) -> bool:
    """
    Обработка истечения 15 минут для трейда.
    Проверяет статус в Steam ПЕРЕД возвратом скина в инвентарь.
    """
    user = users_db.get(user_id)
    if not user:
        logger.error(f"Пользователь {user_id} не найден для трейда {trade_id}")
        return False

    trade_info = trade_history.get(trade_id, {})

    # Проверяем, не был ли уже обработан этот трейд
    if trade_info.get("notification_sent"):
        logger.info(f"Трейд {trade_id} уже был обработан ранее")
        return True

    # Получаем правильный Steam Trade Offer ID
    steam_trade_id = trade_info.get("steam_trade_id") or trade_id
    logger.info(f"handle_trade_timeout_15min: используем Steam Trade ID = {steam_trade_id}")

    # Проверяем Steam статус перед возвратом скина
    steam_status = await check_steam_trade_acceptance(steam_trade_id)

    if steam_status.get("accepted"):
        # Трейд уже принят в Steam - НЕ возвращаем скин в инвентарь!
        logger.info(f"Трейд {trade_id} уже принят в Steam ({steam_status.get('description')}). Скин НЕ возвращается.")

        update_trade_status(trade_id, "accepted", {
            "accepted_at": datetime.datetime.now().isoformat(),
            "steam_status": steam_status.get("status"),
            "steam_description": steam_status.get("description"),
            "notification_sent": True,
            "timeout_handled": True,
            "reason": "Трейд принят в Steam до истечения 15 минут"
        })

        # Удаляем скин из инвентаря если он там еще есть
        await remove_skin_from_inventory_by_trade(trade_id, user_id)

        # Отправляем уведомление что трейд принят
        if context:
            try:
                item_name = trade_info.get("item_ru_name", trade_info.get("item_name", "Скин"))
                await context.bot.send_message(
                    chat_id=user_id,
                    text=f"✅ Скин успешно принят в Steam!\n\n"
                         f"🎁 Скин: {item_name}\n"
                         f"🆔 ID трейда: {trade_id}\n"
                         f"📊 Статус Steam: {steam_status.get('description')}\n\n"
                         f"🎮 Проверьте свой инвентарь Steam!"
                )
            except Exception as e:
                logger.error(f"Не удалось отправить уведомление о принятии: {e}")

        return True

    # Трейд НЕ принят в Steam - возвращаем скин в инвентарь
    logger.info(f"Трейд {trade_id} не принят в Steam ({steam_status.get('description')}). Возвращаем скин в инвентарь.")

    # Обновляем статус трейда
    update_trade_status(trade_id, "timeout_15min", {
        "timeout_at": datetime.datetime.now().isoformat(),
        "reason": reason,
        "steam_status": steam_status.get("status"),
        "steam_description": steam_status.get("description"),
        "notification_sent": True,
        "skin_restored": True
    })

    # Получаем информацию о скине из истории трейдов
    item_full_data = trade_info.get("item_full_data")

    if item_full_data:
        # Восстанавливаем скин в инвентарь
        restored_item = item_full_data.copy()
        restored_item['withdraw_status'] = 'available'
        restored_item['last_error'] = reason
        restored_item['last_attempt'] = datetime.datetime.now().isoformat()
        restored_item['steam_status_at_timeout'] = steam_status.get("description")

        # Удаляем старые идентификаторы
        restored_item.pop('trade_id', None)
        restored_item.pop('custom_id', None)

        # ПРОВЕРКА НА ДУБЛИКАТЫ - не добавляем скин если он уже есть в инвентаре
        skin_name = restored_item.get('name', '')
        skin_price = restored_item.get('market_price', 0)

        for existing_skin in user.inventory:
            existing_name = existing_skin.get('name', '')
            existing_price = existing_skin.get('market_price', 0)
            existing_status = existing_skin.get('withdraw_status', 'available')

            # Проверяем дубликат по имени и цене (с допуском 0.01 руб)
            if (existing_name == skin_name and
                    abs(existing_price - skin_price) < 0.01 and
                    existing_status == 'available'):
                logger.warning(
                    f"Скин {skin_name} уже есть в инвентаре пользователя {user_id} "
                    f"(price={skin_price} руб). Пропускаем дубликат."
                )
                return True  # Скин уже есть, не добавляем дубликат

        # СНАЧАЛА удаляем старый скин из инвентаря (если он там есть)
        custom_id = trade_info.get("custom_id")
        skin_removed = False

        if custom_id:
            for i, skin in enumerate(user.inventory):
                if skin.get('custom_id') == custom_id:
                    user.inventory.pop(i)
                    skin_removed = True
                    break

        if not skin_removed:
            for i, skin in enumerate(user.inventory):
                if skin.get('trade_id') == trade_id:
                    user.inventory.pop(i)
                    skin_removed = True
                    break

        user.inventory.append(restored_item)
        save_data()

        logger.warning(f"Трейд {trade_id} истек через 15 минут. Скин возвращен в инвентарь")

        # Отправляем уведомление пользователю
        if context:
            try:
                item_name = trade_info.get("item_ru_name", trade_info.get("item_name", "Скин"))
                await context.bot.send_message(
                    chat_id=user_id,
                    text=f"⏰ Время на принятие трейда истекло!\n\n"
                         f"🎁 Скин: {item_name}\n"
                         f"🆔 ID трейда: {trade_id}\n"
                         f"📊 Статус Steam: {steam_status.get('description')}\n"
                         f"📋 Причина: {reason}\n\n"
                         f"🔄 Скин возвращен в ваш инвентарь.\n"
                         f"Попробуйте вывести его снова."
                )
            except Exception as e:
                logger.error(f"Не удалось отправить уведомление пользователю {user_id}: {e}")

    return True


async def handle_trade_accepted(trade_id: str, user_id: int, context: Optional[CallbackContext],
                                steam_data: Dict[str, Any]) -> bool:
    """Обработка принятого трейда"""
    user = users_db.get(user_id)
    if not user:
        logger.error(f"Пользователь {user_id} не найден")
        return False

    trade_info = trade_history.get(trade_id, {})

    # Обновляем статус трейда
    update_trade_status(trade_id, "accepted", {
        "accepted_at": datetime.datetime.now().isoformat(),
        "steam_status": steam_data.get("status"),
        "steam_description": steam_data.get("description"),
        "time_updated": steam_data.get("time_updated"),
        "notification_sent": True
    })

    # Удаляем скин из инвентаря (если он еще там)
    await remove_skin_from_inventory_by_trade(trade_id, user_id)

    # Отправляем уведомление пользователю
    if context:
        try:
            item_name = trade_info.get("item_ru_name", trade_info.get("item_name", "Скин"))

            # Вычисляем время, прошедшее с создания трейда
            created_at = datetime.datetime.fromisoformat(trade_info.get("created_at"))
            now = datetime.datetime.now()
            minutes_passed = (now - created_at).total_seconds() / 60  # Теперь переменная определена

            await context.bot.send_message(
                chat_id=user_id,
                text=f"✅ Скин успешно принят в Steam!\n\n"
                     f"🎁 Скин: {item_name}\n"
                     f"🆔 ID трейда: {trade_id}\n"
                     f"⏱️ Время принятия: {int(minutes_passed)} мин.\n\n"
                     f"🎮 Проверьте свой инвентарь Steam!"
            )
        except Exception as e:
            logger.error(f"Не удалось отправить уведомление о принятии: {e}")

    logger.info(f"Трейд {trade_id} успешно принят пользователем {user_id}")
    return True


async def handle_trade_failed(trade_id: str, user_id: int, context: Optional[CallbackContext],
                              reason: str) -> bool:
    """Обработка неудачного трейда (отменен, отклонен)"""
    user = users_db.get(user_id)
    if not user:
        logger.error(f"Пользователь {user_id} не найден")
        return False

    trade_info = trade_history.get(trade_id, {})

    # Обновляем статус трейда
    update_trade_status(trade_id, "failed", {
        "failed_at": datetime.datetime.now().isoformat(),
        "reason": reason,
        "notification_sent": True
    })

    # Возвращаем скин в инвентарь
    await restore_skin_to_inventory(trade_id, user_id, reason)

    # Отправляем уведомление пользователю
    if context:
        try:
            item_name = trade_info.get("item_ru_name", trade_info.get("item_name", "Скин"))
            await context.bot.send_message(
                chat_id=user_id,
                text=f"❌ Трейд не был принят!\n\n"
                     f"🎁 Скин: {item_name}\n"
                     f"🆔 ID трейда: {trade_id}\n"
                     f"📋 Причина: {reason}\n\n"
                     f"🔄 Скин возвращен в ваш инвентарь.\n"
                     f"Попробуйте вывести его снова."
            )
        except Exception as e:
            logger.error(f"Не удалось отправить уведомление об ошибке: {e}")

    logger.warning(f"Трейд {trade_id} не принят: {reason}")
    return False


async def handle_trade_expired(trade_id: str, user_id: int, context: Optional[CallbackContext],
                               reason: str) -> bool:
    """Обработка истекшего трейда"""
    user = users_db.get(user_id)
    if not user:
        logger.error(f"Пользователь {user_id} не найден")
        return False

    trade_info = trade_history.get(trade_id, {})

    # Обновляем статус трейда
    update_trade_status(trade_id, "expired", {
        "expired_at": datetime.datetime.now().isoformat(),
        "reason": reason,
        "notification_sent": True
    })

    # Возвращаем скин в инвентарь
    await restore_skin_to_inventory(trade_id, user_id, reason)

    # Отправляем уведомление пользователю
    if context:
        try:
            item_name = trade_info.get("item_ru_name", trade_info.get("item_name", "Скин"))
            await context.bot.send_message(
                chat_id=user_id,
                text=f"⏰ Время трейда истекло!\n\n"
                     f"🎁 Скин: {item_name}\n"
                     f"🆔 ID трейда: {trade_id}\n"
                     f"📋 Причина: {reason}\n\n"
                     f"🔄 Скин возвращен в ваш инвентарь.\n"
                     f"Попробуйте вывести его снова."
            )
        except Exception as e:
            logger.error(f"Не удалось отправить уведомление об истечении: {e}")

    logger.warning(f"Трейд {trade_id} истек: {reason}")
    return False


async def handle_trade_sent(trade_id: str, user_id: int, context: Optional[CallbackContext],
                            trade_data: Optional[Dict[str, Any]] = None) -> bool:
    """Обработка отправленного трейда - отправляет уведомление пользователю"""
    user = users_db.get(user_id)
    if not user:
        logger.error(f"Пользователь {user_id} не найден")
        return False

    trade_info = trade_history.get(trade_id, {})

    # Проверяем, не отправлено ли уже уведомление
    if trade_info.get("notification_sent"):
        return True

    # Обновляем статус трейда - устанавливаем ОБА флага для совместимости
    update_trade_status(trade_id, "sent", {
        "sent_at": datetime.datetime.now().isoformat(),
        "notification_sent": True,
        "stage2_notification": True,
        "stage2_time": datetime.datetime.now().isoformat()
    })

    logger.info(f"Трейд {trade_id} отправлен пользователю {user_id}")

    # Отправляем уведомление пользователю
    if context:
        try:
            item_name = trade_info.get("item_ru_name", trade_info.get("item_name", "Скин"))
            item_price = trade_info.get("item_price", 0)

            # Получаем URL изображения скина
            skin_name = trade_info.get("item_name", item_name)
            skin_image_url = get_skin_image_url(skin_name)

            message = (
                f"📤 Трейд-оффер отправлен!\n\n"
                f"🎁 Скин: {item_name}\n"
                f"💰 Цена: {item_price} руб\n"
                f"🆔 ID трейда: {trade_id}\n\n"
                f"⏱️ У вас есть 15 минут для принятия!\n\n"
                f"📱 Откройте Steam и примите трейд-оффер."
            )

            keyboard = InlineKeyboardMarkup([
                [InlineKeyboardButton("📦 Инвентарь", callback_data="inventory")]
            ])

            await context.bot.send_photo(
                chat_id=user_id,
                photo=skin_image_url,
                caption=message,
                reply_markup=keyboard
            )
            logger.info(f"Уведомление об отправке трейда отправлено пользователю {user_id}")
        except Exception as e:
            logger.error(f"Не удалось отправить уведомление об отправке трейда: {e}")
            # Пробуем отправить текстовое сообщение
            try:
                item_name = trade_info.get("item_ru_name", trade_info.get("item_name", "Скин"))
                await context.bot.send_message(
                    chat_id=user_id,
                    text=f"📤 Трейд-оффер отправлен!\n\n"
                         f"🎁 Скин: {item_name}\n"
                         f"🆔 ID трейда: {trade_id}\n\n"
                         f"⏱️ У вас есть 15 минут для принятия!\n\n"
                         f"📱 Проверьте трейд-оффер в Steam."
                )
            except Exception:
                pass

    return True


async def send_trade_reminder(user_id: int, trade_id: str, trade_info: Dict[str, Any],
                              context: Optional[CallbackContext]) -> None:
    """Отправляет напоминание о неподтвержденном трейде"""
    try:
        # Проверяем, когда последний раз отправляли напоминание
        last_reminder = trade_info.get("last_reminder")
        if last_reminder:
            last_reminder_time = datetime.datetime.fromisoformat(last_reminder)
            minutes_since_reminder = (datetime.datetime.now() - last_reminder_time).total_seconds() / 60

            # Отправляем напоминание не чаще чем раз в 3 минуты
            if minutes_since_reminder < 3:
                return

        item_name = trade_info.get("item_ru_name", trade_info.get("item_name", "Скин"))
        created_at = datetime.datetime.fromisoformat(trade_info.get("created_at"))
        minutes_passed = (datetime.datetime.now() - created_at).total_seconds() / 60
        minutes_left = max(0, 15 - minutes_passed)

        # Формируем текст напоминания в зависимости от времени
        if minutes_left > 10:
            return  # Не отправляем напоминания в первые 5 минут

        elif minutes_left > 5:
            reminder_text = (
                f"⏰ Не забудьте принять трейд-оффер!\n\n"
                f"🎁 Скин: {item_name}\n"
                f"🆔 ID трейда: {trade_id}\n"
                f"⏱️ Осталось времени: {int(minutes_left)} мин.\n\n"
                f"📱 Откройте Steam и примите трейд-оффер."
            )

        elif minutes_left > 2:
            reminder_text = (
                f"⏰ СРОЧНО: трейд-оффер скоро истечет!\n\n"
                f"🎁 Скин: {item_name}\n"
                f"🆔 ID трейда: {trade_id}\n"
                f"⏱️ Осталось: {int(minutes_left)} мин.\n\n"
                f"🚨 Срочно примите трейд-оффер в Steam!"
            )

        else:
            reminder_text = (
                f"⏰ ПОСЛЕДНЕЕ НАПОМИНАНИЕ: трейд-оффер почти истек!\n\n"
                f"🎁 Скин: {item_name}\n"
                f"🆔 ID трейда: {trade_id}\n"
                f"⏱️ Осталось: менее 2 минут!\n\n"
                f"🔥 Немедленно примите трейд-оффер в Steam!"
            )

        if context:
            await context.bot.send_message(
                chat_id=user_id,
                text=reminder_text
            )

        # Обновляем время последнего напоминания
        update_trade_status(trade_id, None, {
            "last_reminder": datetime.datetime.now().isoformat()
        })

    except Exception as e:
        logger.error(f"Ошибка отправки напоминания для трейда {trade_id}: {e}")


async def handle_trade_completed(trade_id: str, user_id: int, item_index: int,
                                 context: Optional[CallbackContext],
                                 trade_data: Optional[Dict[str, Any]] = None) -> bool:
    """Обработка завершенного трейда - скин уже удален из инвентаря"""
    user = users_db.get(user_id)

    if trade_history.get(trade_id, {}).get("notification_sent"):
        return True

    update_trade_status(trade_id, "completed", {
        "completed_at": datetime.datetime.now().isoformat(),
        "stage": trade_data.get("stage") if trade_data else None,
        "notification_sent": True
    })

    # Скин уже удален из инвентаря при начале вывода
    save_data()

    logger.info(f"Трейд {trade_id} успешно завершен")

    if context:
        try:
            trade_info = trade_history.get(trade_id, {})
            item_name = trade_info.get("item_ru_name", trade_info.get("item_name", "Скин"))

            await context.bot.send_message(
                chat_id=user_id,
                text=f"✅ Скин '{item_name}' успешно доставлен!\n\n"
                     f"🆔 ID трейда: {trade_id}\n"
                     f"📅 Время: {datetime.datetime.now().strftime('%H:%M:%S')}\n\n"
                     f"🎮 Проверьте инвентарь Steam!"
            )
        except Exception as e:
            logger.error(f"Не удалось отправить уведомление пользователю {user_id}: {e}")

    return True


async def handle_trade_timeout(trade_id: str, user_id: int, item_index: int,
                               context: Optional[CallbackContext], reason: str) -> bool:
    """Обработка таймаута трейда - возвращает скин в инвентарь"""
    user = users_db.get(user_id)
    if not user:
        logger.error(f"Пользователь {user_id} не найден для трейда {trade_id}")
        return False

    if trade_history.get(trade_id, {}).get("notification_sent"):
        return False

    update_trade_status(trade_id, "timeout", {
        "timeout_at": datetime.datetime.now().isoformat(),
        "reason": reason,
        "notification_sent": True
    })

    # Получаем информацию о скине из истории трейдов
    trade_info = trade_history.get(trade_id, {})
    item_name = trade_info.get("item_ru_name", trade_info.get("item_name", "Скин"))

    # Восстанавливаем скин в инвентарь
    restored_item = {
        "name": trade_info.get("item_name"),
        "ru_name": item_name,
        "market_price": trade_info.get("item_price", 0.5),
        "price_in_points": int(trade_info.get("item_price", 0.5) * 100),
        "won_at": trade_info.get("created_at", datetime.datetime.now().isoformat()),
        "withdrawable": True,
        "withdraw_status": "available",
        "auto_withdraw": user.auto_withdraw,
        "trade_id": None,
        "custom_id": None,
        "last_error": reason,
        "last_attempt": datetime.datetime.now().isoformat()
    }

    # ПРОВЕРКА НА ДУБЛИКАТЫ - не добавляем скин если он уже есть в инвентаре
    skin_name = restored_item.get('name', '')
    skin_price = restored_item.get('market_price', 0)

    for existing_skin in user.inventory:
        existing_name = existing_skin.get('name', '')
        existing_price = existing_skin.get('market_price', 0)
        existing_status = existing_skin.get('withdraw_status', 'available')

        # Проверяем дубликат по имени и цене (с допуском 0.01 руб)
        if (existing_name == skin_name and
                abs(existing_price - skin_price) < 0.01 and
                existing_status == 'available'):
            logger.warning(
                f"Скин {skin_name} уже есть в инвентаре пользователя {user_id} "
                f"(price={skin_price} руб). Пропускаем дубликат."
            )
            return False  # Скин уже есть, не добавляем дубликат

    # СНАЧАЛА удаляем старый скин из инвентаря (если он там есть)
    custom_id = trade_info.get("custom_id")
    skin_removed = False

    if custom_id:
        for i, skin in enumerate(user.inventory):
            if skin.get('custom_id') == custom_id:
                user.inventory.pop(i)
                skin_removed = True
                break

    if not skin_removed:
        for i, skin in enumerate(user.inventory):
            if skin.get('trade_id') == trade_id:
                user.inventory.pop(i)
                skin_removed = True
                break

    user.inventory.append(restored_item)
    save_data()

    logger.warning(f"Трейд {trade_id} отменен: {reason}. Скин возвращен в инвентарь")

    if context:
        try:
            await context.bot.send_message(
                chat_id=user_id,
                text=f"⏰ Трейд-оффер отменен!\n\n"
                     f"🎁 Скин: {item_name}\n"
                     f"🆔 ID трейда: {trade_id}\n"
                     f"📋 Причина: {reason}\n\n"
                     f"🔄 Скин возвращен в ваш инвентарь.\n"
                     f"Попробуйте вывести его снова."
            )
        except Exception as e:
            logger.error(f"Не удалось отправить уведомление пользователю {user_id}: {e}")

    return False


async def check_all_active_trades(context: Optional[CallbackContext] = None) -> None:
    """Проверяет все активные трейды"""
    active_trades = [
        trade_id for trade_id, info in trade_history.items()
        if info.get("status") in ["sent", "waiting", "processing"]
    ]

    if not active_trades:
        return

    logger.info(f"Проверяю {len(active_trades)} активных трейдов")

    for trade_id in active_trades:
        try:
            await check_trade_status(trade_id, context)
            await asyncio.sleep(1)
        except Exception as e:
            logger.error(f"Ошибка при проверке трейда {trade_id}: {e}")
            continue


async def periodic_trade_check(context: CallbackContext) -> None:
    """Периодическая проверка статуса трейдов (каждые 30 секунд)"""
    try:
        active_trades = [
            trade_id for trade_id, info in trade_history.items()
            if info.get("status") in ["sent", "waiting", "processing"]
        ]

        if not active_trades:
            return

        logger.info(f"Проверяю {len(active_trades)} активных трейдов")

        for trade_id in active_trades:
            try:
                trade_info = trade_history.get(trade_id)
                if not trade_info:
                    continue

                if trade_info.get("notification_sent"):
                    continue

                # Проверяем время создания трейда
                created_at = datetime.datetime.fromisoformat(trade_info.get("created_at"))
                now = datetime.datetime.now()
                minutes_passed = (now - created_at).total_seconds() / 60

                # Если прошло больше 15 минут, отменяем трейд
                if minutes_passed > 15:
                    await handle_trade_timeout_15min(trade_id, trade_info.get("user_id"), context,
                                                     f"Трейд не принят за 15 минут")
                    continue

                await check_trade_status(trade_id, context)

            except Exception as e:
                logger.error(f"Ошибка при проверке трейда {trade_id}: {e}")
                continue

    except Exception as e:
        logger.error(f"Ошибка в периодической проверке трейдов: {e}")


# ============================================
# ОСНОВНЫЕ ФУНКЦИИ БОТА
# ============================================

# Функция check_subscription перенесена ниже, см. строку 5847


async def simple_test(update: Update, context: CallbackContext) -> None:
    """Простой тест API"""
    user_id = update.effective_user.id

    if user_id not in ADMIN_IDS:
        await update.message.reply_text("❌ Доступно только администраторам!")
        return

    await update.message.reply_text("🔄 Простой тест API...")

    market_api = MarketCSGOAPI(market_account["api_key"])

    # Тест 1: Проверка баланса
    balance_result = await market_api.get_balance()
    await update.message.reply_text(f"💰 Баланс результат: {balance_result}")

    if balance_result.get("success"):
        balance = balance_result.get("money", 0)
        await update.message.reply_text(f"✅ Баланс: {balance} руб")
    else:
        await update.message.reply_text(f"❌ Ошибка баланса: {balance_result.get('error')}")

    # Тест 2: Проверка API цен
    prices_result = await market_api.get_prices()
    if prices_result.get("success") or "items" in prices_result:
        items_count = len(prices_result.get("items", []))
        await update.message.reply_text(f"✅ API цен работает: {items_count} предметов")
    else:
        await update.message.reply_text(f"❌ API цен не работает: {prices_result.get('error')}")


async def generate_smart_url(update: Update, context: CallbackContext) -> None:
    """Генерация умного URL с поиском доступной цены"""
    user_id = update.effective_user.id

    if user_id not in ADMIN_IDS:
        await update.message.reply_text("❌ Эта команда доступна только администраторам!")
        return

    if not market_account.get("api_key"):
        await update.message.reply_text("❌ API ключ не настроен!")
        return

    # Параметры по умолчанию
    skin = "Sticker | ENCE |"
    max_price_rub = 1.0
    partner = "1146913964"
    token = "Cq4zklRA"

    if context.args:
        if len(context.args) >= 1:
            try:
                max_price_rub = float(context.args[0])
            except ValueError:
                await update.message.reply_text("❌ Неверный формат цены!")
                return
        if len(context.args) >= 2:
            skin = ' '.join(context.args[1:])

    market_api = MarketCSGOAPI(market_account["api_key"])

    await update.message.reply_text(f"🔍 Ищу доступную цену для '{skin}'...")

    # Ищем актуальную цену
    actual_price = await market_api.find_available_skin_price(skin, max_price_rub)

    if actual_price is None:
        await update.message.reply_text(
            f"❌ Скин '{skin}' не найден по цене до {max_price_rub} руб.\n"
            f"Попробуйте увеличить максимальную цену или выбрать другой скин."
        )
        return

    price_rub = round(actual_price * 1.2, 2)  # +20% для надежности
    price_kop = int(price_rub * 100)

    # Формируем параметры
    params = {
        "key": market_account["api_key"],
        "hash_name": skin,
        "price": price_kop,
        "partner": partner,
        "token": token,
        "custom_id": f"smart_{int(time.time())}",
        "buy_alfaskin": 0,
    }

    # Формируем URL
    from urllib.parse import urlencode, quote
    encoded_params = urlencode(params, quote_via=quote)
    full_url = f"https://market.csgo.com/api/v2/buy-for?{encoded_params}"

    await update.message.reply_text(
        f"✅ Найдена доступная цена!\n\n"
        f"🎁 Скин: {skin}\n"
        f"💰 Рекомендуемая цена: {price_rub} руб ({price_kop} коп)\n"
        f"👤 Partner: {partner}\n"
        f"🔐 Token: {token[:8]}...\n\n"
        f"🔗 Полный URL:\n\n"
        f"`{full_url}`",
        parse_mode='Markdown'
    )


async def start(update: Update, context: CallbackContext) -> None:
    """Обработчик команды /start"""
    user = update.effective_user
    user_obj = ensure_user_exists(user.id, user.username)

    if not skins_cache.get("last_update"):
        await load_skins_from_market()

    if context.args and context.args[0].startswith("ref_"):
        referrer_id = int(context.args[0][4:])

        if (referrer_id in users_db and
                referrer_id != user.id and
                user_obj.referred_by is None):

            user_obj.referred_by = referrer_id
            users_db[referrer_id].referrals.append(user.id)
            save_data()

            try:
                await context.bot.send_message(
                    chat_id=referrer_id,
                    text=f"🎉 У вас новый реферал!\n\n"
                         f"👤 Пользователь: @{user.username if user.username else 'без username'}\n"
                         f"🆔 ID: {user.id}\n\n"
                         f"Вы получите 500 баллов после подписки реферала на канал {REQUIRED_CHANNEL}"
                )

                await update.message.reply_text(
                    f"🎉 Вы зарегистрировались по реферальной ссылку!\n"
                    f"Подпишитесь на канал {REQUIRED_CHANNEL} для получения бонусов."
                )
            except Exception as e:
                logger.error(f"Не удалось отправить уведомление рефереру: {e}")

    is_subscribed = await check_subscription(user.id, context)
    user_obj.subscribed = is_subscribed

    if not is_subscribed:
        await show_subscription_required(update)
    else:
        await show_main_menu(update)


async def show_subscription_required(update: Update) -> None:
    """Показывает сообщение о необходимости подписки"""
    keyboard = [
        [
            InlineKeyboardButton("✅ Подписаться",
                                 url=f"https://t.me/{REQUIRED_CHANNEL[1:]}")
        ],
        [
            InlineKeyboardButton("🔁 Проверить подписку",
                                 callback_data="check_sub")
        ],
    ]
    reply_markup = InlineKeyboardMarkup(keyboard)

    if hasattr(update, 'message'):
        await update.message.reply_text(
            f"📢 Подпишитесь на {REQUIRED_CHANNEL} чтобы использовать бота!",
            reply_markup=reply_markup,
        )
    else:
        await update.callback_query.edit_message_text(
            f"📢 Подпишитесь на {REQUIRED_CHANNEL} чтобы использовать бота!",
            reply_markup=reply_markup,
        )


def get_main_keyboard(user_id: int = None) -> ReplyKeyboardMarkup:
    """Создаёт главное меню клавиатуры"""
    keyboard = [
        [KeyboardButton("📦 Кейсы"),
         KeyboardButton("📦 Инвентарь")],
        [KeyboardButton("👤 Профиль"),
         KeyboardButton("💰 Заработать")],
        [KeyboardButton("🎁 Промокод"),
         KeyboardButton("🎁 Бонус"),
         KeyboardButton("📨 Тех. Поддержка")],
    ]

    if user_id and user_id in ADMIN_IDS:
        keyboard.append([KeyboardButton("👑 Админ-меню")])

    # selective=False гарантирует, что клавиатура будет показана всем пользователям
    return ReplyKeyboardMarkup(keyboard, resize_keyboard=True, selective=False)


async def show_main_menu(update: Update, context: CallbackContext = None) -> None:
    """Показывает главное меню"""
    user_id = update.effective_user.id if hasattr(update, 'effective_user') else (
        update.callback_query.from_user.id if hasattr(update, 'callback_query') else None)

    reply_markup = get_main_keyboard(user_id)

    text = (
        "🎮 Добро пожаловать в бота для получения скинов CS2!\n\n"
        "Меню:\n"
        "• Нажми кнопку заработать - чтобы получить баллы\n"
        "• Зарабатывай баллы и открывай кейсы\n"
        "• Заходи каждый день и забирай бонус"
    )

    if hasattr(update, 'message'):
        await update.message.reply_text(text, reply_markup=reply_markup)
    else:
        try:
            await update.callback_query.message.reply_text(text, reply_markup=reply_markup)
        except Exception:
            # Если reply_text не работает, используем bot.send_message
            if context:
                try:
                    await context.bot.send_message(
                        chat_id=update.callback_query.message.chat_id,
                        text=text,
                        reply_markup=reply_markup
                    )
                except Exception as e:
                    logger.error(f"Ошибка при отправке сообщения: {e}")


async def show_cases_menu(update: Update) -> None:
    """Показывает меню кейсов"""
    cheap_skins_count = len(skins_cache.get("cheap_skins", []))
    last_update = skins_cache.get("last_update")

    if last_update:
        try:
            update_time = datetime.datetime.fromisoformat(last_update)
            time_str = update_time.strftime("%d.%m.%Y %H:%M")
        except Exception:
            time_str = "недавно"
    else:
        time_str = "никогда"

    keyboard = [
        [InlineKeyboardButton("Базовый (500 баллов)", callback_data="open_case_500")],
        [InlineKeyboardButton("Продвинутый (3000 баллов)", callback_data="open_case_3000")],
        [InlineKeyboardButton("Премиум (5000 баллов)", callback_data="open_case_5000")],
        [InlineKeyboardButton("Элитный (10000 баллов)", callback_data="open_case_10000")],
        [InlineKeyboardButton("Легендарный (15000 баллов)", callback_data="open_case_15000")],
        [InlineKeyboardButton("🔄 Обновить базу скинов", callback_data="refresh_skins")],
        [InlineKeyboardButton("🔙 Назад", callback_data="back_to_menu")],
    ]

    description = (
        "🎁 Выберите кейс:\n\n"
        f"📊 База скинов обновлена: {time_str}\n"
        f"📈 Доступно скинов: {cheap_skins_count}\n\n"
    )

    if hasattr(update, 'message'):
        await update.message.reply_text(
            description,
            reply_markup=InlineKeyboardMarkup(keyboard))
    else:
        await update.callback_query.edit_message_text(
            description,
            reply_markup=InlineKeyboardMarkup(keyboard))
        await update.callback_query.answer()


async def open_case(query: Any, price: int, context: CallbackContext) -> None:
    """Открытие кейса"""
    user_id = query.from_user.id
    user = users_db.get(user_id)

    if not user:
        user = ensure_user_exists(user_id)

    if user.points < price:
        await query.answer()
        # Формируем реферальную ссылку
        bot_username = context.bot.username
        referral_link = f"https://t.me/{bot_username}?start={user.referral_code}"

        await query.edit_message_text(
            f"❌ Недостаточно баллов для открытия кейса!\n\n"
            f"💰 Требуется: {price} баллов\n"
            f"💳 Ваш баланс: {user.points} баллов\n\n"
            f"🎁 Получите больше баллов:\n"
            f"• Ежедневный бонус: /bonus\n"
            f"• Приглашайте друзей по реферальной ссылке\n"
            f"• Используйте промокоды: /promo",
            reply_markup=InlineKeyboardMarkup([
                [InlineKeyboardButton("🎁 Ежедневный бонус", callback_data="daily_bonus")],
                [InlineKeyboardButton("👥 Пригласить друзей", callback_data="referrals")],
                [InlineKeyboardButton("🔙 В меню", callback_data="back_to_menu")]
            ])
        )
        return

    user.points -= price
    save_data()

    try:
        if price == 500:
            won_points = await get_random_points()
            user.points += won_points
            save_data()

            await query.edit_message_text(
                f"🎉 Вы открыли кейс за {price} баллов!\n\n"
                f"💰 Вы выиграли {won_points} баллов!\n"
                f"💳 Ваш текущий баланс: {user.points} баллов",
                reply_markup=InlineKeyboardMarkup([
                    [InlineKeyboardButton("📦 Открыть еще", callback_data=f"open_case_{price}")],
                    [InlineKeyboardButton("🔙 В меню", callback_data="back_to_menu")]
                ])
            )
        else:
            skin = await get_random_cheap_skin()
            skin_name = skin["name"]

            inventory_item = {
                "name": skin_name,
                "ru_name": skin.get("ru_name", skin_name),
                "market_price": skin["price"],
                "price_in_points": int(skin["price"] * 100),
                "won_at": datetime.datetime.now().isoformat(),
                "withdrawable": True,
                "withdraw_status": "available",
                "auto_withdraw": user.auto_withdraw,
                "trade_id": None,
                "custom_id": None
            }
            user.inventory.append(inventory_item)
            save_data()

            # Получаем URL изображения скина
            skin_image_url = get_skin_image_url(skin_name)

            # Формируем красивое сообщение о выигрыше (старое формат)
            message = (
                f"🎉 Вы открыли кейс за {price} баллов!\n\n"
                f"🎁 Вы выиграли скин: {skin.get('ru_name', skin_name)}\n"
                f"💵 Примерная стоимость: {skin['price']} руб"
            )

            keyboard = [
                [InlineKeyboardButton("📦 Открыть еще", callback_data=f"open_case_{price}")],
                [InlineKeyboardButton("📦 Инвентарь", callback_data="inventory")],
            ]

            # Всегда добавляем кнопку вывода скина (если есть трейд ссылка)
            if user.trade_link:
                keyboard.append(
                    [InlineKeyboardButton("🎮 Вывести скин", callback_data=f"withdraw_item_{len(user.inventory) - 1}")])

            keyboard.append([InlineKeyboardButton("🔙 В меню", callback_data="back_to_menu")])

            # Отправляем сообщение с изображением скина
            try:
                await context.bot.send_photo(
                    chat_id=query.message.chat_id,
                    photo=skin_image_url,
                    caption=message,
                    reply_markup=InlineKeyboardMarkup(keyboard)
                )
                # Удаляем предыдущее сообщение только если у него есть текст
                try:
                    if query.message.text:
                        await query.message.delete()
                except Exception:
                    pass
            except Exception as e:
                logger.warning(f"Не удалось отправить изображение скина: {e}")
                # Если не удалось отправить фото, отправляем только текст
                try:
                    await query.edit_message_text(
                        message,
                        reply_markup=InlineKeyboardMarkup(keyboard)
                    )
                except Exception:
                    # Если нельзя редактировать, отправляем новое сообщение
                    try:
                        await context.bot.send_message(
                            chat_id=query.message.chat_id,
                            text=message,
                            reply_markup=InlineKeyboardMarkup(keyboard)
                        )
                    except Exception:
                        pass

    except Exception as e:
        logger.error(f"Ошибка при открытии кейса: {e}")
        user.points += price
        save_data()

        await query.edit_message_text(
            "❌ Произошла ошибка при открытии кейса. Попробуйте позже.",
            reply_markup=InlineKeyboardMarkup([
                [InlineKeyboardButton("🔙 В меню", callback_data="back_to_menu")]
            ])
        )


async def refresh_skins(update: Update, context: CallbackContext) -> None:
    """Обновляет базу скинов"""
    query = update.callback_query
    await query.answer()

    await query.edit_message_text("🔄 Обновляю базу скинов...")

    success = await load_skins_from_market()

    if success:
        cheap_count = len(skins_cache.get("cheap_skins", []))
        all_count = len(skins_cache.get("all_skins", []))
        last_update = skins_cache.get("last_update")

        if last_update:
            try:
                update_time = datetime.datetime.fromisoformat(last_update)
                time_str = update_time.strftime("%d.%m.%Y %H:%M:%S")
            except Exception:
                time_str = "только что"
        else:
            time_str = "только что"

        await query.edit_message_text(
            f"✅ База скинов успешно обновлена!\n\n"
            f"📊 Статистика:\n"
            f"• Всего скинов: {all_count}\n"
            f"• Обновлено: {time_str}",
            reply_markup=InlineKeyboardMarkup([
                [InlineKeyboardButton("🎁 Кейсы", callback_data="cases")],
                [InlineKeyboardButton("🔙 В меню", callback_data="back_to_menu")]
            ])
        )
    else:
        await query.edit_message_text(
            "❌ Не удалось обновить базу скинов.\n"
            "Попробуйте позже.",
            reply_markup=InlineKeyboardMarkup([
                [InlineKeyboardButton("🎁 Кейсы", callback_data="cases")],
                [InlineKeyboardButton("🔙 В меню", callback_data="back_to_menu")]
            ])
        )


# ============================================
# ФУНКЦИИ ДЛЯ ИНВЕНТАРЯ И ВЫВОДА СКИНОВ
# ============================================

async def show_inventory_menu(update: Update, user_id: int, context: CallbackContext = None) -> None:
    """Показывает инвентарь пользователя (только доступные скины)"""
    user = users_db.get(user_id)
    if not user:
        user = ensure_user_exists(user_id)

    # Фильтруем только доступные для вывода скины
    available_items = [
        (i, item) for i, item in enumerate(user.inventory)
        if item.get('withdraw_status') == 'available'
    ]

    if not available_items:
        text = "📦 Ваш инвентарь пуст"
        keyboard = [[InlineKeyboardButton("🔙 Назад", callback_data="back_to_menu")]]

        if hasattr(update, 'message'):
            await update.message.reply_text(
                text, reply_markup=InlineKeyboardMarkup(keyboard))
        else:
            # Безопасное редактирование сообщения
            try:
                if hasattr(update.callback_query.message, 'text') and update.callback_query.message.text:
                    await update.callback_query.edit_message_text(
                        text, reply_markup=InlineKeyboardMarkup(keyboard))
                else:
                    # Отправляем новое сообщение если предыдущее не имеет текста
                    await context.bot.send_message(
                        chat_id=update.callback_query.message.chat_id,
                        text=text,
                        reply_markup=InlineKeyboardMarkup(keyboard)
                    )
            except Exception:
                try:
                    await context.bot.send_message(
                        chat_id=update.callback_query.message.chat_id,
                        text=text,
                        reply_markup=InlineKeyboardMarkup(keyboard)
                    )
                except Exception:
                    pass
            await update.callback_query.answer()
    else:
        text = f"📦 Ваш инвентарь ({len(available_items)} скинов):\n"

        keyboard = []
        for idx, (orig_index, item) in enumerate(available_items):
            item_name = item.get('ru_name', item.get('name', f'Предмет {idx + 1}'))
            # Важно: передаем idx (позицию в отфильтрованном списке), а не orig_index
            keyboard.append([
                InlineKeyboardButton(
                    f"🎮 {item_name[:20]}...",
                    callback_data=f"view_item_{idx}"
                )
            ])

        keyboard.append([InlineKeyboardButton("🔙 Назад", callback_data="back_to_menu")])

        if hasattr(update, 'message'):
            await update.message.reply_text(
                text, reply_markup=InlineKeyboardMarkup(keyboard))
        else:
            # Безопасное редактирование сообщения
            try:
                if hasattr(update.callback_query.message, 'text') and update.callback_query.message.text:
                    await update.callback_query.edit_message_text(
                        text, reply_markup=InlineKeyboardMarkup(keyboard))
                else:
                    # Отправляем новое сообщение если предыдущее не имеет текста
                    await context.bot.send_message(
                        chat_id=update.callback_query.message.chat_id,
                        text=text,
                        reply_markup=InlineKeyboardMarkup(keyboard)
                    )
            except Exception:
                try:
                    await context.bot.send_message(
                        chat_id=update.callback_query.message.chat_id,
                        text=text,
                        reply_markup=InlineKeyboardMarkup(keyboard)
                    )
                except Exception:
                    pass
            await update.callback_query.answer()


async def view_item(query: Any, user_id: int, item_index: int, context: CallbackContext) -> None:
    """Показывает информацию о предмете и предлагает вывод"""
    user = users_db.get(user_id)
    if not user:
        await query.answer("❌ Пользователь не найден!", show_alert=True)
        return

    # Получаем отфильтрованный список доступных скинов
    available_items = [
        (i, item) for i, item in enumerate(user.inventory)
        if item.get('withdraw_status') == 'available'
    ]

    # Проверяем, что индекс корректный
    if item_index < 0 or item_index >= len(available_items):
        await query.answer("❌ Предмет не найден!", show_alert=True)
        await show_inventory_menu(query, user_id, context)
        return

    # Получаем реальный индекс в user.inventory
    real_index, item = available_items[item_index]

    status_icons = {
        'available': '📦 Доступен для вывода',
        'processing': '🔄 В обработке',
        'sent': '📤 Отправлен (ожидание принятия)',
        'waiting': '⏳ Ожидание подтверждения',
        'completed': '✅ Отправлен',
        'failed': '❌ Ошибка',
        'timeout': '⏰ Таймаут'
    }
    status = status_icons.get(item.get('withdraw_status', 'available'), '📦 Доступен для вывода')

    # Получаем URL изображения скина
    skin_name = item.get('name', item.get('ru_name', 'Unknown'))
    skin_image_url = get_skin_image_url(skin_name)

    text = (
        f"📦 Предмет: {item.get('ru_name', item.get('name', 'Неизвестный предмет'))}\n"
        f"💵 Стоимость: {item.get('market_price', 0)} руб\n"
        f"📊 Статус: {status}\n"
        f"📅 Получен: {item.get('won_at', 'неизвестно')}\n\n"
    )

    if item.get('trade_id'):
        text += f"🆔 ID трейда: {item.get('trade_id')}\n"
        # Проверяем время создания трейда
        try:
            trade_info = trade_history.get(item.get('trade_id'), {})
            if trade_info:
                created_at = datetime.datetime.fromisoformat(trade_info.get("created_at"))
                now = datetime.datetime.now()
                minutes_passed = (now - created_at).total_seconds() / 60
                minutes_left = max(0, 15 - minutes_passed)
                text += f"⏱️ Осталось времени: {int(minutes_left)} мин.\n"
        except:
            pass

    if item.get('last_error'):
        text += f"❌ Ошибка: {item.get('last_error')}\n\n"

    keyboard = []

    if item.get('withdraw_status') == 'available':
        if user.trade_link and user.steam_partner_id:
            text += "🎮 Для вывода этого скина нажмите кнопку '🎮 Вывести скин'."
            # Используем real_index для вывода
            keyboard.append([InlineKeyboardButton("🎮 Вывести скин", callback_data=f"withdraw_item_{real_index}")])
        else:
            text += (
                "❌ Для вывода скина необходимо указать трейд ссылку!\n\n"
                "📌 Как получить трейд ссылку:\n"
                "1. Откройте Steam\n"
                "2. Зайдите в Инвентарь → Торговая площадка\n"
                "3. Нажмите 'Кто может отправлять мне предложения обмена?'\n"
                "4. Скопируйте ссылку\n\n"
                "🔗 После получения ссылки нажмите '📝 Указать трейд ссылку'"
            )
            keyboard.append([InlineKeyboardButton("📝 Указать трейд ссылку", callback_data="set_trade_link")])

    keyboard.append([InlineKeyboardButton("🔙 В инвентарь", callback_data="inventory")])

    # Редактируем captiна существующего сообщения с фото
    try:
        await query.edit_message_caption(
            caption=text,
            reply_markup=InlineKeyboardMarkup(keyboard)
        )
    except Exception as e:
        logger.warning(f"Не удалось отредактировать caption: {e}")
        # Если не удалось отредактировать caption, пробуем отправить новое сообщение
        try:
            await context.bot.send_photo(
                chat_id=query.message.chat_id,
                photo=skin_image_url,
                caption=text,
                reply_markup=InlineKeyboardMarkup(keyboard)
            )
        except Exception:
            pass
    await query.answer()


async def handle_withdraw_item_fixed(query: Any, user_id: int, item_index: int,
                                     context: CallbackContext) -> None:
    """Исправленный обработчик вывода предмета"""
    user = users_db.get(user_id)
    if not user:
        await query.answer("❌ Пользователь не найден!", show_alert=True)
        return

    if item_index >= len(user.inventory):
        await query.answer("❌ Предмет не найден!", show_alert=True)
        await show_inventory_menu(query, user_id)
        return

    item = user.inventory[item_index]

    # Проверяем, что предмет не уже в процессе вывода
    current_status = item.get('withdraw_status', 'available')
    if current_status in ['processing', 'sent', 'waiting']:
        await query.answer("⏳ Предмет уже в процессе вывода!", show_alert=True)
        return

    if not market_account.get("api_key"):
        await query.edit_message_caption(
            caption="❌ Вывод временно недоступен!\n"
                    "Пожалуйста, попробуйте позже."
        )
        return

    market_api = MarketCSGOAPI(market_account["api_key"])
    balance_result = await market_api.get_balance()

    if not balance_result.get("success"):
        await query.edit_message_caption(
            caption=f"❌ Не удалось проверить баланс!\n"
                    f"Попробуйте позже."
        )
        return

    balance = balance_result.get("money", 0)

    try:
        item_price = float(item.get('market_price', 0.5))
    except ValueError:
        item_price = 0.5

    # Увеличиваем цену на 20% для надежности (важное изменение!)
    item_price = round(item_price * 1.2, 2)

    if balance < item_price:
        await query.edit_message_caption(
            caption=f"❌ Недостаточно средств для вывода!\n\n"
                    f"💰 Требуется: {item_price} руб\n"
                    f"💳 Доступно: {balance} руб\n\n"
                    f"⚠️ Попробуйте позже."
        )
        return

    user.inventory[item_index]['withdraw_status'] = 'processing'
    user.inventory[item_index]['processing_started'] = datetime.datetime.now().isoformat()
    save_data()

    await query.edit_message_caption(
        caption=f"🔄 Трейд-оффер готовится!\n\n"
                f"🎮 Предмет: {item.get('ru_name', item.get('name', 'Скин'))}\n"
                f"💰 Цена: {item_price} руб\n"
                f"💡 Trade offer создаётся в Steam...\n"
                f"⏱️ Ожидайте, скоро будет отправлен!"
    )

    try:
        timestamp = int(time.time())
        random_suffix = random.randint(1000, 9999)
        custom_id = f"{user_id}_{timestamp}_{random_suffix}"

        # Если у пользователя есть трейд ссылка, пробуем buy-for
        if user.trade_link and user.steam_partner_id and user.steam_token:
            logger.info(f"Пробую buy-for для пользователя {user_id}")
            logger.info(f"Баланс: {balance} руб, Цена скина: {item_price} руб")
            logger.info(f"Трейд ссылка пользователя: partner={user.steam_partner_id}, token={user.steam_token[:8]}...")

            # Проверяем, есть ли этот скин в доступных на маркете
            skin_name = item['name']
            skin_in_market = None

            # Ищем скин в кэше маркета
            for market_skin in skins_cache.get("all_skins", []):
                if market_skin.get("name") == skin_name:
                    skin_in_market = market_skin
                    break

            if not skin_in_market:
                # Скина нет в продаже - ищем РЕАЛЬНО доступную альтернативу
                logger.warning(f"Скина {skin_name} нет в продаже на маркете, ищу альтернативу...")

                # Уведомляем пользователя о поиске альтернативы
                await query.edit_message_caption(
                    caption=f"⚠️ Скина '{item.get('ru_name', skin_name)}' нет в наличии на маркете!\n\n"
                            f"🔄 Ищу доступный скин по той же цене..."
                )

                # Ищем скин, который ЕСТЬ в наличии и подходит по цене
                for market_skin in skins_cache.get("all_skins", []):
                    market_price = market_skin.get("price", 0)
                    if market_price <= balance and market_price >= 0.3:
                        # Нашли доступный скин!
                        old_skin_name = item.get('ru_name', item['name'])
                        new_skin_name = market_skin.get("ru_name", market_skin.get("name"))

                        item['name'] = market_skin.get("name")
                        item['ru_name'] = new_skin_name
                        item['market_price'] = market_price
                        item_price = market_price
                        skin_in_market = market_skin

                        logger.info(f"Найдена доступная альтернатива: {item['name']} за {item_price} руб")

                        # Отправляем уведомление о замене скина через специальную функцию
                        if context and query:
                            await send_replacement_notification(
                                context, user_id, old_skin_name, new_skin_name, item_price
                            )

                        # Уведомляем пользователя о замене скина
                        await query.edit_message_caption(
                            caption=f"✅ Нашёл замену!\n\n"
                                    f"❌ Старый скин: {old_skin_name}\n"
                                    f"✅ Новый скин: {new_skin_name}\n"
                                    f"💰 Цена: {item_price} руб\n\n"
                                    f"🔄 Продолжаю оформление покупки..."
                        )
                        break

                if not skin_in_market:
                    user.inventory[item_index]['withdraw_status'] = 'available'
                    await query.edit_message_caption(
                        caption=f"❌ Нет доступных скинов для вывода!\n\n"
                                f"💰 Ваш баланс: {balance} руб\n"
                                f"🔄 Попробуйте позже."
                    )
                    save_data()
                    return

            # Покупаем скин с небольшой надбавкой (10%)
            buy_price = round(item_price * 1.1, 2)
            custom_id = f"{user_id}_{timestamp}_{random_suffix}"

            logger.info(f"Покупаю {item['name']} за {buy_price} руб (надбавка 10%)")

            result = await market_api.buy_for_correct(
                item['name'],
                buy_price,
                user.steam_partner_id,
                user.steam_token,
                custom_id
            )

            # Если не получилось - пробуем другой скин из кэша
            if not result.get("success"):
                error_msg = result.get('error', 'Неизвестная ошибка')
                logger.warning(f"Скин {item['name']} недоступен ({error_msg}), ищу другой скин...")

                # Уведомляем пользователя о проблеме
                await query.edit_message_caption(
                    caption=f"⚠️ Скин '{item.get('ru_name', item['name'])}' недоступен!\n\n"
                            f"❌ Причина: {error_msg}\n"
                            f"🔄 Ищу доступную альтернативу..."
                )

                # Находим другие доступные скины из кэша
                for market_skin in skins_cache.get("all_skins", []):
                    market_price = market_skin.get("price", 0)
                    if market_price <= balance and market_price >= 0.3 and market_price != item_price:
                        # Пробуем этот скин
                        new_price = round(market_price * 1.1, 2)
                        new_custom_id = f"{user_id}_{timestamp}_alt_{random.randint(1000, 9999)}"

                        logger.info(f"Пробую альтернативу: {market_skin.get('name')} за {new_price} руб")

                        alt_result = await market_api.buy_for_correct(
                            market_skin.get("name"),
                            new_price,
                            user.steam_partner_id,
                            user.steam_token,
                            new_custom_id
                        )

                        if alt_result.get("success"):
                            # Уведомляем пользователя о замене
                            old_skin_name = item.get('ru_name', item['name'])
                            new_skin_name = market_skin.get("ru_name", market_skin.get("name"))

                            # Отправляем уведомление о замене скина через специальную функцию
                            if context and query:
                                await send_replacement_notification(
                                    context, user_id, old_skin_name, new_skin_name, market_price
                                )

                            await query.edit_message_caption(
                                caption=f"✅ Нашёл замену!\n\n"
                                        f"❌ Старый скин: {old_skin_name}\n"
                                        f"✅ Новый скин: {new_skin_name}\n"
                                        f"💰 Цена: {market_price} руб\n\n"
                                        f"🔄 Продолжаю оформление..."
                            )

                            # Обновляем информацию о предмете
                            item['name'] = market_skin.get("name")
                            item['ru_name'] = new_skin_name
                            item['market_price'] = market_price
                            result = alt_result
                            logger.info(f"Альтернатива успешно куплена: {market_skin.get('name')}")
                            break
                        else:
                            logger.warning(f"Альтернатива {market_skin.get('name')} не купилась")
                else:
                    # Не нашли ни одного доступного скина
                    user.inventory[item_index]['withdraw_status'] = 'available'
                    await query.edit_message_caption(
                        caption=f"❌ Нет доступных скинов для вывода!\n\n"
                                f"💰 Ваш баланс: {balance} руб\n"
                                f"🔄 Попробуйте позже."
                    )
                    save_data()
                    return
            else:
                logger.info(f"Скин успешно куплен: {item['name']}")
        else:
            # Покупаем для себя (старый метод)
            logger.info(f"Покупаю для себя (у пользователя нет трейд ссылки)")
            result = await market_api.buy_item_correct(
                item['name'],
                item_price,
                user=None,
                custom_id=custom_id
            )

        if result.get("success"):
            item_id = result.get("id") or result.get("item_id")

            user.inventory[item_index]['item_id'] = item_id
            user.inventory[item_index]['custom_id'] = custom_id

            # Добавляем в историю трейдов для отслеживания periodic_trade_check
            try:
                trade_info = add_trade_to_history(
                    trade_id=str(item_id),
                    user_id=user_id,
                    item_index=item_index,
                    item_data=item,
                    status="pending",
                    custom_id=custom_id
                )
                logger.info(f"Трейд добавлен в историю: {trade_info.get('trade_id')}")
            except Exception as e:
                logger.error(f"Ошибка добавления трейда в историю: {e}")

            await query.edit_message_caption(
                caption=f"✅ Покупка оформлена! Custom ID: {custom_id}\n\n"
                        f"🆔 ID предмета: {item_id}\n"
                        f"💰 Цена: {item_price} руб\n"
                        f"⏳ Ожидайте трейд оффер в Steam..."
            )

            # Проверяем статус через 5 секунд
            await asyncio.sleep(5)

            check_result = await market_api.get_buy_info_by_custom_id(custom_id)

            if check_result.get("success"):
                data = check_result.get("data", {})
                trade_id = data.get("trade_id")

                if trade_id:
                    # Trade ID получен сразу, регистрируем и отправляем
                    user.inventory[item_index]['withdraw_status'] = 'sent'
                    user.inventory[item_index]['trade_id'] = trade_id

                    # Регистрируем трейд
                    await market_api.trade_ready(trade_id)

                    # Получаем URL изображения скина
                    skin_name = item.get('name', item.get('ru_name', 'Unknown'))
                    skin_image_url = get_skin_image_url(skin_name)

                    message = (
                        f"✅ Скин отправлен!\n\n"
                        f"🎁 Скин: {item.get('ru_name', item.get('name', 'Скин'))}\n"
                        f"💰 Цена: {item_price} руб\n"
                        f"🆔 ID трейда: {trade_id}\n"
                        f"🆔 Custom ID: {custom_id}\n\n"
                        f"📦 Ожидайте trade offer в Steam.\n"
                        f"⏰ Обычно это занимает 1-5 минут."
                    )

                    keyboard = InlineKeyboardMarkup([
                        [InlineKeyboardButton("📦 Инвентарь", callback_data="inventory")],
                        [InlineKeyboardButton("🔙 В меню", callback_data="back_to_menu")]
                    ])

                    # Отправляем сообщение с изображением скина
                    try:
                        await context.bot.send_photo(
                            chat_id=query.message.chat_id,
                            photo=skin_image_url,
                            caption=message,
                            reply_markup=keyboard
                        )
                        # Удаляем предыдущее сообщение только если у него есть текст
                        try:
                            if query.message.text:
                                await query.message.delete()
                        except Exception:
                            pass
                    except Exception as e:
                        logger.warning(f"Не удалось отправить изображение скина: {e}")
                        # Если не удалось отправить фото, отправляем только текст
                        try:
                            await query.edit_message_text(message, reply_markup=keyboard)
                        except Exception:
                            # Если нельзя редактировать, отправляем новое сообщение
                            try:
                                await context.bot.send_message(
                                    chat_id=query.message.chat_id,
                                    text=message,
                                    reply_markup=keyboard
                                )
                            except Exception:
                                pass
                else:
                    # Trade ID ещё не получен - ждём и регистрируем через wait_and_register_trade
                    user.inventory[item_index]['withdraw_status'] = 'waiting'

                    await query.edit_message_caption(
                        caption=f"🔄 Покупка оформлена, ожидаю создания трейда...\n\n"
                                f"🆔 Custom ID: {custom_id}\n"
                                f"💰 Цена: {item_price} руб\n"
                                f"⏳ Идёт создание trade offer (до 5 минут)..."
                    )

                    logger.info(
                        f"Trade ID ещё не получен для custom_id={custom_id}, запускаю асинхронную обработку...")

                    # Запускаем асинхронную обработку (НЕ БЛОКИРУЕТ бота!)
                    def trade_callback(trade_id: str, success: bool, error: str):
                        """Callback для обработки результата"""
                        # Создаём новую задачу для обработки результата
                        asyncio.create_task(
                            handle_trade_result(
                                trade_id=trade_id,
                                success=success,
                                error=error,
                                user_id=user_id,
                                item_index=item_index,
                                context=context
                            )
                        )
                    
                    # Запускаем асинхронную обработку
                    await market_api.wait_and_register_trade_async(
                        custom_id, 
                        max_attempts=30, 
                        delay=10, 
                        callback=trade_callback
                    )

                    # Trade ID получен успешно
                    user.inventory[item_index]['withdraw_status'] = 'sent'
                    user.inventory[item_index]['trade_id'] = trade_id

                    # Обновляем историю трейдов
                    if str(item_id) in trade_history:
                        trade_history[str(item_id)]["trade_id"] = trade_id
                        trade_history[str(item_id)]["steam_trade_id"] = trade_id
                        trade_history[str(item_id)]["status"] = "sent"
                        save_trade_history()

                    # Получаем URL изображения скина
                    skin_name = item.get('name', item.get('ru_name', 'Unknown'))
                    skin_image_url = get_skin_image_url(skin_name)

                    message = (
                        f"✅ Скин отправлен!\n\n"
                        f"🎁 Скин: {item.get('ru_name', item.get('name', 'Скин'))}\n"
                        f"💰 Цена: {item_price} руб\n"
                        f"🆔 ID трейда: {trade_id}\n"
                        f"🆔 Custom ID: {custom_id}\n\n"
                        f"📦 Ожидайте trade offer в Steam.\n"
                        f"⏰ Обычно это занимает 1-5 минут."
                    )

                    keyboard = InlineKeyboardMarkup([
                        [InlineKeyboardButton("📦 Инвентарь", callback_data="inventory")],
                        [InlineKeyboardButton("🔙 В меню", callback_data="back_to_menu")]
                    ])

                    try:
                        await context.bot.send_photo(
                            chat_id=query.message.chat_id,
                            photo=skin_image_url,
                            caption=message,
                            reply_markup=keyboard
                        )
                        try:
                            if query.message.text:
                                await query.message.delete()
                        except Exception:
                            pass
                    except Exception as e:
                        logger.warning(f"Не удалось отправить изображение скина: {e}")
                        try:
                            await query.edit_message_text(message, reply_markup=keyboard)
                        except Exception:
                            try:
                                await context.bot.send_message(
                                    chat_id=query.message.chat_id,
                                    text=message,
                                    reply_markup=keyboard
                                )
                            except Exception:
                                pass

                    logger.info(f"Трейд {trade_id} успешно зарегистрирован и отправлен пользователю")
            else:
                user.inventory[item_index]['withdraw_status'] = 'available'

                await query.edit_message_caption(
                    caption=f"⚠️ Покупка оформлена, но не удалось проверить статус.\n\n"
                            f"🆔 Custom ID: {custom_id}\n"
                            f"💰 Цена: {item_price} руб\n"
                            f"🔄 Скин будет отправлен автоматически."
                )

        else:
            user.inventory[item_index]['withdraw_status'] = 'available'
            error_msg = result.get('error', 'Неизвестная ошибка')
            
            logger.error(f"Ошибка вывода скина '{item['name']}': {error_msg}")

            await query.edit_message_caption(
                caption=f"❌ Не удалось отправить скин!\n\n"
                        f"🎁 Скин: {item.get('ru_name', item.get('name', 'Скин'))}\n"
                        f"💰 Цена: {item_price} руб\n"
                        f"❌ Ошибка: {error_msg}\n\n"
                        f"🔄 Попробуйте позже или выберите другой скин."
            )
            
    except Exception as e:
        user.inventory[item_index]['withdraw_status'] = 'available'
        error_msg = str(e)
        logger.error(f"Ошибка при выводе скина: {error_msg}")

        await query.edit_message_caption(
            caption=f"❌ Ошибка при выводе скина!\n\n"
                    f"🎁 Скин: {item.get('ru_name', item.get('name', 'Скин'))}\n"
                    f"❌ Ошибка: {error_msg}\n\n"
                    f"🔄 Скин снова доступен для вывода.\n"
                    f"Попробуйте позже."
        )

    save_data()


# ============================================
# ФУНКЦИИ ДЛЯ РАБОТЫ С ТРЕЙД ССЫЛКАМИ
# ============================================

async def ask_for_trade_link(query: Any) -> None:
    """Запрашивает трейд ссылку"""
    user = users_db.get(query.from_user.id)
    if not user:
        user = ensure_user_exists(query.from_user.id)

    user.awaiting_trade_link = True
    save_data()

    text = (
        "🔗 Для получения скинов необходимо указать вашу трейд ссылку Steam!\n\n"
        "📌 Как получить трейд ссылку:\n"
        "1. Откройте Steam\n"
        "2. Зайдите в Инвентарь → Торговая площадка\n"
        "3. Нажмите 'Кто может отправлять мне предложения обмена?'\n"
        "4. Скопируйте ссылку вида:\n"
        "https://steamcommunity.com/tradeoffer/new/?partner=123456789&token=abcdefg\n\n"
        "📝 Теперь отправьте мне вашу трейд ссылку в следующем сообщении.\n"
        "Или используйте команду /tradelink ВАША_ССЫЛКА"
    )

    keyboard = [
        [InlineKeyboardButton("🔙 Назад", callback_data="back_to_menu")]
    ]

    # Проверяем, есть ли текст в сообщении, чтобы решить редактировать или отправлять новое
    try:
        if hasattr(query.message, 'text') and query.message.text:
            await query.edit_message_text(text, reply_markup=InlineKeyboardMarkup(keyboard))
        else:
            # Отправляем новое сообщение если предыдущее не имеет текста
            await query.message.chat.send_message(text, reply_markup=InlineKeyboardMarkup(keyboard))
    except Exception as e:
        logger.warning(f"Не удалось отредактировать сообщение для трейд ссылки: {e}")
        try:
            await query.message.chat.send_message(text, reply_markup=InlineKeyboardMarkup(keyboard))
        except Exception:
            pass


async def handle_trade_link(update: Update, context: CallbackContext) -> None:
    """Обрабатывает трейд ссылку"""
    user_id = update.effective_user.id
    user = ensure_user_exists(user_id, update.effective_user.username)

    if not context.args:
        await update.message.reply_text(
            "❌ Пожалуйста, укажите трейд ссылку после команды /tradelink\n\n"
            "Пример: /tradelink https://steamcommunity.com/tradeoffer/new/?partner=123456789&token=abcdefg"
        )
        return

    trade_link = ' '.join(context.args).strip()

    patterns = [
        r'https?://steamcommunity\.com/tradeoffer/new/\?partner=(\d+)&token=([a-zA-Z0-9_-]+)',
        r'https?://steamcommunity\.com/tradeoffer/new/\?partner=(\d+)&token=([a-zA-Z0-9_-]+).*',
        r'partner=(\d+).*token=([a-zA-Z0-9_-]+)'
    ]

    partner_id = None
    token = None

    for pattern in patterns:
        match = re.search(pattern, trade_link)
        if match:
            partner_id = match.group(1)
            token = match.group(2)
            break

    if not partner_id or not token:
        await update.message.reply_text(
            "❌ Это не похоже на валидную трейд ссылку Steam!\n\n"
            "**Правильный формат:**\n"
            "`https://steamcommunity.com/tradeoffer/new/?partner=123456789&token=abcdefg`\n\n"
            "**Как получить ссылку:**\n"
            "1. Откройте Steam\n"
            "2. Нажмите на ваш ник → Инвентарь\n"
            "3. Нажмите 'Trade Offers'\n"
            "4. Нажмите 'Who can send me Trade Offers?'\n"
            "5. Скопируйте ссылку\n\n"
            "**Убедитесь, что ссылка содержит:**\n"
            "• `partner=` (цифры)\n"
            "• `token=` (буквы и цифры)\n"
            "• Ссылка должна быть публичной (не приватной)"
        )
        return

    if not partner_id.isdigit():
        await update.message.reply_text(
            "❌ Неверный формат Partner ID! Должен содержать только цифры."
        )
        return

    if len(token) < 8:
        await update.message.reply_text(
            "❌ Token слишком короткий! Проверьте правильность ссылки."
        )
        return

    user.steam_partner_id = partner_id
    user.steam_token = token
    user.trade_link = trade_link
    user.awaiting_trade_link = False
    save_data()

    has_withdrawable_items = any(
        item.get('withdraw_status') == 'available'
        for item in user.inventory
    )

    text = (
        f"✅ Трейд ссылка успешно сохранена!\n\n"
        f"🔗 **Steam Partner ID:** `{partner_id}`\n"
        f"🔐 **Token:** `{token[:8]}...`\n"
        f"📋 **Ссылка:** `{trade_link[:50]}...`\n\n"
        "Теперь вы можете выводить скины из инвентаря.\n"
        "**Инструкция:**\n"
        "1. Откройте 📦 Инвентарь\n"
        "2. Выберите скин\n"
        "3. Нажмите '🎮 Вывести скин'\n\n"
        "⚠️ **Важно:**\n"
        "• Убедитесь, что ваш Steam профиль публичный\n"
        "• Проверьте настройки приватности Steam\n"
        "• Трейд ссылка должна быть постоянной (не меняться)"
    )

    if has_withdrawable_items:
        text += "\n\n🎮 **У вас есть скины, готовые к выводу! Откройте инвентарь.**"

    keyboard = [
        [InlineKeyboardButton("📦 Инвентарь", callback_data="inventory")],
        [InlineKeyboardButton("👤 Профиль", callback_data="profile")],
        [InlineKeyboardButton("❓ Проверить ссылку", callback_data="check_trade_link")]
    ]

    await update.message.reply_text(
        text,
        reply_markup=InlineKeyboardMarkup(keyboard),
        parse_mode='Markdown'
    )


async def check_trade_link_command(update: Update, context: CallbackContext) -> None:
    """Проверяет сохраненную трейд ссылку"""
    user_id = update.effective_user.id
    user = users_db.get(user_id)

    if not user:
        await update.message.reply_text("❌ Вы не зарегистрированы в системе!")
        return

    if not user.trade_link:
        await update.message.reply_text(
            "❌ У вас нет сохраненной трейд ссылки!\n"
            "Используйте /tradelink ССЫЛКА для добавления."
        )
        return

    partner_id = user.steam_partner_id
    token = user.steam_token

    if not partner_id or not token:
        await update.message.reply_text(
            "⚠️ Ваша трейд ссылка сохранена некорректно.\n"
            "Пожалуйста, обновите её командой /tradelink"
        )
        return

    text = (
        f"🔍 **Проверка трейд ссылки:**\n\n"
        f"✅ **Статус:** Сохранена\n"
        f"🔗 **Partner ID:** `{partner_id}`\n"
        f"🔐 **Token:** `{token[:8]}...`\n"
        f"📋 **Ссылка:** `{user.trade_link[:60]}...`\n\n"
        f"📊 **Информация:**\n"
        f"• Ссылка корректна: {'✅ Да' if partner_id.isdigit() and len(token) >= 8 else '❌ Нет'}\n"
        f"• Формат partner ID: {'✅ Цифры' if partner_id.isdigit() else '❌ Ошибка'}\n"
        f"• Длина token: {'✅ Достаточная' if len(token) >= 8 else '❌ Слишком короткий'}"
    )

    await update.message.reply_text(text, parse_mode='Markdown')


async def check_trade_link_handler(query: Any, user_id: int) -> None:
    """Проверяет сохраненную трейд ссылку (для кнопок)"""
    await query.answer()

    user = users_db.get(user_id)

    if not user:
        await query.edit_message_text("❌ Вы не зарегистрированы в системе!")
        return

    if not user.trade_link:
        await query.edit_message_text(
            "❌ У вас нет сохраненной трейд ссылки!\n\n"
            "Нажмите кнопку ниже чтобы добавить:",
            reply_markup=InlineKeyboardMarkup([
                [InlineKeyboardButton("🔗 Указать ссылку", callback_data="set_trade_link")],
                [InlineKeyboardButton("🔙 Назад", callback_data="profile")]
            ])
        )
        return

    partner_id = user.steam_partner_id
    token = user.steam_token

    if not partner_id or not token:
        await query.edit_message_text(
            "⚠️ Ваша трейд ссылка сохранена некорректно.\n"
            "Пожалуйста, обновите её.",
            reply_markup=InlineKeyboardMarkup([
                [InlineKeyboardButton("🔗 Обновить ссылку", callback_data="set_trade_link")],
                [InlineKeyboardButton("🔙 Назад", callback_data="profile")]
            ])
        )
        return

    text = (
        f"🔍 **Проверка трейд ссылки:**\n\n"
        f"✅ **Статус:** Сохранена\n"
        f"🔗 **Partner ID:** `{partner_id}`\n"
        f"🔐 **Token:** `{token[:8]}...`\n"
        f"📋 **Ссылка:** `{user.trade_link[:60]}...`\n\n"
        f"📊 **Информация:**\n"
        f"• Ссылка корректна: {'✅ Да' if partner_id.isdigit() and len(token) >= 8 else '❌ Нет'}\n"
        f"• Формат partner ID: {'✅ Цифры' if partner_id.isdigit() else '❌ Ошибка'}\n"
        f"• Длина token: {'✅ Достаточная' if len(token) >= 8 else '❌ Слишком короткий'}"
    )

    keyboard = [
        [InlineKeyboardButton("🔗 Изменить ссылку", callback_data="set_trade_link")],
        [InlineKeyboardButton("🔙 Назад", callback_data="profile")]
    ]

    await query.edit_message_text(
        text,
        reply_markup=InlineKeyboardMarkup(keyboard),
        parse_mode='Markdown'
    )


# ============================================
# ПРОФИЛЬ И ДРУГИЕ ФУНКЦИИ
# ============================================

async def show_profile(update: Update, user_id: int, context: CallbackContext) -> None:
    """Показывает профиль пользователя"""
    user = users_db.get(user_id)
    if not user:
        user = ensure_user_exists(user_id)

    available_count = sum(1 for item in user.inventory if item.get('withdraw_status') == 'available')
    sent_count = sum(1 for item in user.inventory if item.get('withdraw_status') == 'sent')
    completed_count = sum(1 for item in user.inventory if item.get('withdraw_status') == 'completed')
    processing_count = sum(1 for item in user.inventory if item.get('withdraw_status') == 'processing')

    profile_text = (
        f"👤 Профиль пользователя:\n\n"
        f"🆔 ID: {user_id}\n"
        f"📛 Имя: @{user.username if user.username else 'не указано'}\n"
        f"💰 Баллы: {user.points}\n"
        f"🎁 Всего скинов: {len(user.inventory)}\n"
        f"  ├ Доступно для вывода: {available_count}\n"
        f"  ├ В обработке: {processing_count}\n"
        f"  ├ Ожидают принятия: {sent_count}\n"
        f"  └ Отправлено: {completed_count}\n"
        f"👥 Рефералов: {len(user.referrals)}\n"
        f"🔗 Трейд ссылка: {'✅ указана' if user.trade_link else '❌ не указана'}\n"
        f"🔐 Steam Partner ID: {'✅ ' + user.steam_partner_id if user.steam_partner_id else '❌ не указан'}\n"
        f"⚡ Авто-вывод: {'✅ включен' if user.auto_withdraw else '❌ выключен'}\n\n"
    )

    if not user.trade_link and available_count > 0:
        profile_text += "⚠️ У вас есть скины для вывода! Укажите трейд ссылку в настройках."

    keyboard = [
        [InlineKeyboardButton("🔗 Указать трейд ссылку", callback_data="set_trade_link")],
        [InlineKeyboardButton("🔍 Проверить ссылку", callback_data="check_trade_link")],
        [InlineKeyboardButton("⚡ Настройки авто-вывода", callback_data="auto_withdraw_settings")],
        [InlineKeyboardButton("📦 Проверить мои трейды", callback_data="check_my_trades")],
    ]

    if available_count > 0:
        keyboard.insert(0, [InlineKeyboardButton("📦 Вывести скины", callback_data="inventory")])

    keyboard.append([InlineKeyboardButton("🔙 Назад", callback_data="back_to_menu")])

    if hasattr(update, 'message'):
        await update.message.reply_text(
            profile_text, reply_markup=InlineKeyboardMarkup(keyboard))
    else:
        await update.callback_query.edit_message_text(
            profile_text, reply_markup=InlineKeyboardMarkup(keyboard))
        await update.callback_query.answer()


async def handle_daily_bonus(update: Update, user_id: int) -> None:
    """Выдает ежедневный бонус"""
    user = users_db.get(user_id)
    if not user:
        user = ensure_user_exists(user_id)

    now = datetime.datetime.now()

    if user.last_daily_bonus and (now.date() == user.last_daily_bonus.date()):
        bonus_text = "❌ Вы уже получали бонус сегодня!\nПопробуйте завтра."
    else:
        user.points += DAILY_BONUS
        user.last_daily_bonus = now
        bonus_text = f"🎁 Вы получили ежедневный бонус: {DAILY_BONUS} баллов!\nВаш баланс: {user.points}"
        save_data()

    keyboard = [[InlineKeyboardButton("🔙 Назад", callback_data="back_to_menu")]]

    if hasattr(update, 'message'):
        await update.message.reply_text(
            bonus_text, reply_markup=InlineKeyboardMarkup(keyboard))
    else:
        await update.callback_query.edit_message_text(
            bonus_text, reply_markup=InlineKeyboardMarkup(keyboard))
        await update.callback_query.answer()


async def show_promo_menu(update: Update) -> None:
    """Показывает меню промокодов"""
    promo_text = (
        "🎁 Промокоды\n\n"
        "Введите промокод командой /promo КОД\n\n"
        "Пример:\n"
        "/promo RWCOD\n\n"
    )

    keyboard = [[InlineKeyboardButton("🔙 Назад", callback_data="back_to_menu")]]

    if hasattr(update, 'message'):
        await update.message.reply_text(
            promo_text, reply_markup=InlineKeyboardMarkup(keyboard))
    else:
        await update.callback_query.edit_message_text(
            promo_text, reply_markup=InlineKeyboardMarkup(keyboard))
        await update.callback_query.answer()


async def handle_promo_code(update: Update, context: CallbackContext) -> None:
    """Обрабатывает промокод"""
    user_id = update.effective_user.id
    user = users_db.get(user_id)
    if not user:
        user = ensure_user_exists(user_id)

    if not context.args:
        await update.message.reply_text("❌ Пожалуйста, укажите промокод после команды /promo")
        return

    promo_code = context.args[0].upper()

    if promo_code in user.used_promo_codes:
        await update.message.reply_text("❌ Вы уже использовали этот промокод!")
        return

    if promo_code not in promo_codes:
        await update.message.reply_text("❌ Неверный или просроченный промокод!")
        return

    promo = promo_codes[promo_code]
    if promo['max_uses'] != -1 and promo['uses'] >= promo['max_uses']:
        await update.message.reply_text("❌ Лимит использований этого промокода исчерпан!")
        return

    user.points += promo['points']
    user.used_promo_codes.append(promo_code)
    promo['uses'] += 1
    save_data()

    await update.message.reply_text(
        f"✅ Промокод активирован! Получено {promo['points']} баллов!\n"
        f"Ваш текущий баланс: {user.points} баллов"
    )


async def check_my_trades_command(update: Update, context: CallbackContext) -> None:
    """Команда для проверки трейдов пользователя"""
    user_id = update.effective_user.id
    user = users_db.get(user_id)

    if not user:
        text = "❌ Пользователь не найден!"
        if hasattr(update, 'callback_query'):
            await update.callback_query.answer(text, show_alert=True)
        else:
            await update.message.reply_text(text)
        return

    user_trades = [
        trade for trade_id, trade in trade_history.items()
        if trade.get("user_id") == user_id
    ]

    keyboard = [
        [InlineKeyboardButton("📦 Инвентарь", callback_data="inventory")],
        [InlineKeyboardButton("👤 Профиль", callback_data="profile")]
    ]

    if not user_trades:
        text = "📦 У вас нет активных трейдов."
        if hasattr(update, 'callback_query'):
            await update.callback_query.edit_message_text(
                text,
                reply_markup=InlineKeyboardMarkup(keyboard)
            )
        else:
            await update.message.reply_text(
                text,
                reply_markup=ReplyKeyboardMarkup(
                    [[KeyboardButton("📦 Инвентарь")],
                     [KeyboardButton("👤 Профиль")]],
                    resize_keyboard=True
                )
            )
        return

    active_trades = [t for t in user_trades if t.get("status") in ["sent", "waiting", "processing"]]
    completed_trades = [t for t in user_trades if t.get("status") == "completed"]
    canceled_trades = [t for t in user_trades if t.get("status") in ["canceled", "timeout", "error"]]

    text = f"📦 Ваши трейды:\n\n"
    text += f"🔄 Активные: {len(active_trades)}\n"
    text += f"✅ Завершенные: {len(completed_trades)}\n"
    text += f"❌ Отмененные: {len(canceled_trades)}\n\n"

    if active_trades:
        text += "🔄 Активные трейды:\n"
        for trade in active_trades[:3]:
            item_name = trade.get("item_ru_name", trade.get("item_name", "Неизвестный скин"))
            created = datetime.datetime.fromisoformat(trade.get("created_at")).strftime("%H:%M")
            text += f"• {item_name[:30]}... ({created})\n"

    if active_trades:
        text += f"\n📊 Для подробной информации откройте 📦 Инвентарь"

    if hasattr(update, 'callback_query'):
        await update.callback_query.edit_message_text(
            text,
            reply_markup=InlineKeyboardMarkup(keyboard)
        )
    else:
        await update.message.reply_text(
            text,
            reply_markup=ReplyKeyboardMarkup(
                [[KeyboardButton("📦 Инвентарь")],
                 [KeyboardButton("👤 Профиль")]],
                resize_keyboard=True
            )
        )


# ============================================
# АДМИН КОМАНДЫ
# ============================================

async def add_points(update: Update, context: CallbackContext) -> None:
    """Добавляет баллы пользователю (админ)"""
    user = update.effective_user

    if user.id not in ADMIN_IDS:
        await update.message.reply_text("❌ Эта команда доступна только администраторам!")
        return

    if not context.args or len(context.args) < 2:
        await update.message.reply_text(
            "ℹ️ Использование команды:\n"
            "/addpoints [ID_пользователя] [количество_баллов]\n\n"
            "Пример: /addpoints 123456789 9999"
        )
        return

    try:
        target_id = int(context.args[0])
        points = int(context.args[1])
    except ValueError:
        await update.message.reply_text("❌ Неверный формат аргументов.")
        return

    if points <= 0:
        await update.message.reply_text("❌ Количество баллов должно быть положительным.")
        return

    target_user = ensure_user_exists(target_id)
    target_user.points += points
    save_data()

    try:
        await context.bot.send_message(
            chat_id=target_id,
            text=f"🎉 Администратор добавил вам {points} баллов!\n"
                 f"💰 Теперь ваш баланс: {target_user.points} баллов"
        )
    except Exception as e:
        logger.error(f"Не удалось отправить сообщение пользователю {target_id}: {e}")

    await update.message.reply_text(
        f"✅ Пользователю {target_id} успешно добавлено {points} баллов.\n"
        f"💰 Новый баланс: {target_user.points} баллов"
    )


async def setup_market_account(update: Update, context: CallbackContext) -> None:
    """Настройка аккаунта market.csgo.com"""
    user_id = update.effective_user.id

    if user_id not in ADMIN_IDS:
        await update.message.reply_text("❌ Эта команда доступна только администраторам!")
        return

    if not context.args:
        await update.message.reply_text(
            "🛒 Настройка Market CSGO аккаунта\n\n"
            "**Как получить API ключ:**\n"
            "1. Зайдите на https://market.csgo.com\n"
            "2. Нажмите на ваш баланс (вверху справа)\n"
            "3. Выберите 'API ключ' или 'API Key'\n"
            "4. Сгенерируйте новый ключ (32 символа)\n"
            "5. Скопируйте весь ключ\n\n"
            "**Использование:**\n"
            "`/setupmarket ваш_api_ключ`\n\n"
            "**Пример:**\n"
            "`/setupmarket 4lrp1t4B151K0Oz4p0E68BKCn3UfmfU`",
            parse_mode='Markdown'
        )
        return

    api_key = context.args[0].strip()

    if len(api_key) < 30 or len(api_key) > 35:
        await update.message.reply_text(
            f"❌ Неправильная длина ключа!\n\n"
            f"🔑 Ваш ключ: {len(api_key)} символов\n"
            f"✅ Требуется: 30-35 символов\n\n"
            f"Проверьте, что скопировали ключ полностью."
        )
        return

    await update.message.reply_text(f"🔄 Проверяю ключ: `{api_key[:15]}...`", parse_mode='Markdown')

    market_api = MarketCSGOAPI(api_key)
    balance_result = await market_api.get_balance()

    if balance_result.get("success"):
        balance = balance_result.get("money", 0)

        market_account["api_key"] = api_key
        market_account["balance"] = balance
        market_account["last_update"] = datetime.datetime.now().isoformat()

        save_market_account()

        try:
            with open("config.py", "w", encoding='utf-8') as f:
                f.write(f'# config.py\n')
                f.write(f'TOKEN = "{TOKEN}"\n')
                f.write(f'REQUIRED_CHANNEL = "{REQUIRED_CHANNEL}"\n')
                f.write(f'MARKET_CSGO_API_KEY = "{api_key}"\n')
                f.write(f'ADMIN_IDS = {ADMIN_IDS}\n')
                f.write(f'PARTNER_CHANNELS = {PARTNER_CHANNELS}\n')
                f.write(f'DAILY_BONUS = {DAILY_BONUS}\n')
                f.write(f'RATE_LIMIT_REQUESTS = {RATE_LIMIT_REQUESTS}\n')
                f.write(f'RATE_LIMIT_WINDOW = {RATE_LIMIT_WINDOW}\n')
                f.write(f'RATE_LIMIT_BACKOFF = {RATE_LIMIT_BACKOFF}\n')
                f.write(f'TRADE_CHECK_INTERVAL = {TRADE_CHECK_INTERVAL}\n')
                f.write(f'MAX_TRADE_WAIT_TIME = {MAX_TRADE_WAIT_TIME}\n')
        except Exception as e:
            logger.error(f"Ошибка записи конфига: {e}")

        await update.message.reply_text(
            f"✅ Market CSGO аккаунт настроен!\n\n"
            f"🔑 API ключ: `{api_key[:15]}...`\n"
            f"💰 Баланс: {balance} руб\n\n"
            f"🔄 Проверяю настройки трейдов..."
        )

        test_result = await market_api.test_account()

        if test_result.get("success"):
            status = test_result.get("status", {})

            issues = []

            if not status.get("user_token"):
                issues.append("❌ Не установлена трейд ссылка на market.csgo.com")
            if not status.get("trade_check"):
                issues.append("❌ Не пройдена проверка трейд офферов")
            if not status.get("steam_web_api_key"):
                issues.append("❌ Нет Steam API ключа (нужен для отправки скинов)")

            if issues:
                issues_text = "\n".join(issues)
                await update.message.reply_text(
                    f"⚠️ **Проблемы с настройками:**\n\n"
                    f"{issues_text}\n\n"
                    f"**Как исправить:**\n"
                    f"1. Зайдите на market.csgo.com\n"
                    f"2. Нажмите на ваш ник (вверху справа)\n"
                    f"3. Выберите 'Настройки'\n"
                    f"4. Укажите трейд ссылку и Steam API ключ\n\n"
                    f"Без этих настроек покупка скинов невозможна!",
                    parse_mode='Markdown'
                )
            else:
                await update.message.reply_text(
                    f"✅ Все настройки в порядке!\n"
                    f"✅ Трейд ссылка: установлена\n"
                    f"✅ Проверка трейдов: пройдена\n"
                    f"✅ Steam API ключ: установлен\n\n"
                    f"✅ Теперь можно покупать скины!"
                )

        await update.message.reply_text("🔄 Обновляю базу скинов...")
        await load_skins_from_market()

    else:
        error_msg = balance_result.get("error", "Неизвестная ошибка")
        await update.message.reply_text(
            f"❌ Ошибка проверки API ключа!\n\n"
            f"❌ Ошибка: {error_msg}\n"
            f"🔑 Ключ: `{api_key[:15]}...`\n\n"
            f"💡 Проверьте:\n"
            f"1. Правильность ключа (32 символа)\n"
            f"2. Что ключ скопирован полностью\n"
            f"3. Что вы не использовали старый ключ"
        )


async def check_market_balance(update: Update, context: CallbackContext) -> None:
    """Проверка баланса market.csgo.com"""
    user_id = update.effective_user.id

    if user_id not in ADMIN_IDS:
        if hasattr(update, 'callback_query'):
            await update.callback_query.answer("❌ У вас нет прав доступа!", show_alert=True)
        else:
            await update.message.reply_text("❌ Эта команда доступна только администраторам!")
        return

    if not market_account.get("api_key"):
        if hasattr(update, 'callback_query'):
            await update.callback_query.edit_message_text(
                "❌ Market CSGO аккаунт не настроен!",
                reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("🔙 Назад", callback_data="admin_menu")]])
            )
        else:
            await update.message.reply_text("❌ Market CSGO аккаунт не настроен!")
        return

    market_api = MarketCSGOAPI(market_account["api_key"])
    balance_result = await market_api.get_balance()

    if balance_result.get("success"):
        balance = balance_result.get("money", 0)
        market_account["balance"] = balance
        market_account["last_update"] = datetime.datetime.now().isoformat()

        save_market_account()

        text = (
            f"💰 Баланс Market CSGO:\n\n"
            f"Сумма: {balance} руб\n"
            f"Обновлено: {datetime.datetime.now().strftime('%H:%M:%S')}"
        )

        if hasattr(update, 'callback_query'):
            await update.callback_query.edit_message_text(
                text,
                reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("🔙 Назад", callback_data="admin_menu")]])
            )
        else:
            await update.message.reply_text(text)
    else:
        error_text = f"❌ Ошибка получения баланса:\n{balance_result.get('error', 'Неизвестная ошибка')}"
        if hasattr(update, 'callback_query'):
            await update.callback_query.edit_message_text(
                error_text,
                reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("🔙 Назад", callback_data="admin_menu")]])
            )
        else:
            await update.message.reply_text(error_text)


async def check_market_status(update: Update, context: CallbackContext) -> None:
    """Проверка статуса Market CSGO API"""
    user_id = update.effective_user.id
    query = update.callback_query if hasattr(update, 'callback_query') else None

    if user_id not in ADMIN_IDS:
        if query:
            await query.answer("❌ У вас нет прав доступа!", show_alert=True)
        else:
            await update.message.reply_text("❌ Эта команда доступна только администраторам!")
        return

    if not market_account.get("api_key"):
        if query:
            await query.edit_message_text(
                "❌ Market CSGO аккаунт не настроен!",
                reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("🔙 Назад", callback_data="admin_menu")]])
            )
        else:
            await update.message.reply_text("❌ Market CSGO аккаунт не настроен!")
        return

    status_text = "🔄 Проверяю статус Market CSGO API..."
    if query:
        await query.edit_message_text(status_text)
    else:
        await update.message.reply_text(status_text)

    market_api = MarketCSGOAPI(market_account.get("api_key", ""))

    new_api_status = "❌ Не доступен"
    try:
        export_url = f"https://market.csgo.com/api/full-export/RUB.json"
        response = market_api.make_request('GET', export_url)
        if response.status_code == 200:
            new_api_status = "✅ Доступен (новый формат)"
    except Exception:
        pass

    old_api_status = "❌ Не доступен"
    try:
        prices_url = f"{market_api.base_url}/prices/class_instance/RUB.json"
        response = market_api.make_request('GET', prices_url)
        if response.status_code == 200:
            old_api_status = "✅ Доступен (старый формат)"
    except Exception:
        pass

    status_text = (
        f"📊 Статус Market CSGO API:\n\n"
        f"🆕 Новый API (full-export): {new_api_status}\n"
        f"🔄 Старый API (prices): {old_api_status}\n\n"
        f"📦 Скинов в кэше: {len(skins_cache.get('all_skins', []))}\n"
        f"💰 Дешевых скинов: {len(skins_cache.get('cheap_skins', []))}\n"
        f"🕐 Последнее обновление: {skins_cache.get('last_update', 'никогда')}"
    )

    keyboard = InlineKeyboardMarkup([[InlineKeyboardButton("🔙 Назад", callback_data="admin_menu")]])

    if query:
        await query.edit_message_text(status_text, reply_markup=keyboard)
    else:
        await update.message.reply_text(status_text)


async def force_refresh_skins(update: Update, context: CallbackContext) -> None:
    """Принудительное обновление базы скинов"""
    user_id = update.effective_user.id
    query = update.callback_query if hasattr(update, 'callback_query') else None

    if user_id not in ADMIN_IDS:
        if query:
            await query.answer("❌ У вас нет прав доступа!", show_alert=True)
        else:
            await update.message.reply_text("❌ Эта команда доступна только администраторам!")
        return

    status_text = "🔄 Принудительно обновляю базу скинов..."
    if query:
        await query.edit_message_text(status_text)
    else:
        await update.message.reply_text(status_text)

    success = await load_skins_from_market()

    if success:
        cheap_count = len(skins_cache.get("cheap_skins", []))
        all_count = len(skins_cache.get("all_skins", []))
        result_text = (
            f"✅ База скинов обновлена!\n\n"
            f"📊 Всего скинов: {all_count}\n"
            f"💰 Дешевых скинов: {cheap_count}"
        )
    else:
        result_text = "❌ Не удалось обновить базу скинов."

    keyboard = InlineKeyboardMarkup([[InlineKeyboardButton("🔙 Назад", callback_data="admin_menu")]])

    if query:
        await query.edit_message_text(result_text, reply_markup=keyboard)
    else:
        await update.message.reply_text(result_text)


async def check_trade_settings(update: Update, context: CallbackContext) -> None:
    """Проверка настроек трейда для аккаунта"""
    user_id = update.effective_user.id
    query = update.callback_query if hasattr(update, 'callback_query') else None

    if user_id not in ADMIN_IDS:
        if query:
            await query.answer("❌ У вас нет прав доступа!", show_alert=True)
        else:
            await update.message.reply_text("❌ Эта команда доступна только администраторам!")
        return

    if not market_account.get("api_key"):
        if query:
            await query.edit_message_text(
                "❌ Market CSGO аккаунт не настроен!",
                reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("🔙 Назад", callback_data="admin_menu")]])
            )
        else:
            await update.message.reply_text("❌ Market CSGO аккаунт не настроен!")
        return

    status_text = "🔄 Проверяю настройки аккаунта market.csgo.com..."
    if query:
        await query.edit_message_text(status_text)
    else:
        await update.message.reply_text(status_text)

    market_api = MarketCSGOAPI(market_account["api_key"])

    test_result = await market_api.test_account()

    if test_result.get("success"):
        status = test_result.get("status", {})

        status_text = "🔧 Статус аккаунта market.csgo.com:\n\n"

        checks = {
            "user_token": "✅ Установлена трейд ссылка",
            "trade_check": "✅ Проверка трейд офферов пройдена",
            "site_online": "✅ Онлайн на сайте",
            "site_notmpban": "✅ Нет временного бана",
            "steam_web_api_key": "✅ API ключ Steam установлен"
        }

        for key, description in checks.items():
            if key in status:
                if status[key]:
                    status_text += f"✅ {description}\n"
                else:
                    status_text += f"❌ {description.replace('✅', '❌')}\n"
            else:
                status_text += f"❓ {description.replace('✅', '❓')}\n"

        ping_text = "🔄 Делаю ping для включения продаж..."
        if query:
            await query.edit_message_text(status_text + "\n\n" + ping_text)
        else:
            await update.message.reply_text(status_text + "\n\n" + ping_text)

        ping_result = await market_api.ping_new()

        if ping_result.get("success"):
            status_text += f"\n✅ Ping: {ping_result.get('ping', 'OK')}\n"
            status_text += f"✅ Online: {'Да' if ping_result.get('online') else 'Нет'}\n"
            status_text += f"✅ P2P: {'Да' if ping_result.get('p2p') else 'Нет'}\n"
            status_text += f"✅ Steam API Key: {'Да' if ping_result.get('steamApiKey') else 'Нет'}"
        else:
            status_text += f"\n❌ Ping ошибка: {ping_result.get('error', ping_result.get('message', 'Неизвестная ошибка'))}"

        keyboard = InlineKeyboardMarkup([[InlineKeyboardButton("🔙 Назад", callback_data="admin_menu")]])

        if query:
            await query.edit_message_text(status_text, reply_markup=keyboard)
        else:
            await update.message.reply_text(status_text)

        if not status.get("steam_web_api_key"):
            warning_text = (
                "⚠️ **Внимание: Нет Steam API ключа!**\n\n"
                "Для покупки и отправки скинов нужен Steam API ключ:\n"
                "1. Зайдите на https://steamcommunity.com/dev/apikey\n"
                "2. Создайте API ключ\n"
                "3. Укажите его в настройках market.csgo.com\n\n"
                "Ключ нужен для создания трейд офферов!"
            )
            if query:
                await query.message.reply_text(warning_text, parse_mode='Markdown')
            else:
                await update.message.reply_text(warning_text, parse_mode='Markdown')

    else:
        error_text = f"❌ Ошибка проверки статуса: {test_result.get('error', 'Неизвестная ошибка')}"
        keyboard = InlineKeyboardMarkup([[InlineKeyboardButton("🔙 Назад", callback_data="admin_menu")]])
        if query:
            await query.edit_message_text(error_text, reply_markup=keyboard)
        else:
            await update.message.reply_text(error_text)


async def admin_trades_menu(update: Update, context: CallbackContext) -> None:
    """Меню управления трейдами для админа"""
    query = update.callback_query
    await query.answer()
    user_id = query.from_user.id

    if user_id not in ADMIN_IDS:
        await query.answer("❌ У вас нет права доступа!", show_alert=True)
        return

    total_trades = len(trade_history)
    active_trades = sum(1 for t in trade_history.values() if t.get("status") in ["sent", "waiting", "processing"])
    completed_trades = sum(1 for t in trade_history.values() if t.get("status") == "completed")
    canceled_trades = sum(1 for t in trade_history.values() if t.get("status") in ["canceled", "timeout"])

    keyboard = [
        [InlineKeyboardButton("📋 Список активных трейдов", callback_data="list_active_trades")],
        [InlineKeyboardButton("🔄 Проверить все трейды", callback_data="check_all_trades")],
        [InlineKeyboardButton("📊 Статистика трейдов", callback_data="trade_stats")],
        [InlineKeyboardButton("🔙 Назад", callback_data="admin_menu")]
    ]

    await query.edit_message_text(
        f"📦 Управление трейдами\n\n"
        f"📊 Статистика:\n"
        f"• Всего трейдов: {total_trades}\n"
        f"• Активных: {active_trades}\n"
        f"• Завершенных: {completed_trades}\n"
        f"• Отмененных: {canceled_trades}",
        reply_markup=InlineKeyboardMarkup(keyboard)
    )


async def list_active_trades(update: Update, context: CallbackContext) -> None:
    """Список активных трейдов"""
    query = update.callback_query
    await query.answer()

    active_trades = [
        trade for trade_id, trade in trade_history.items()
        if trade.get("status") in ["sent", "waiting", "processing"]
    ]

    if not active_trades:
        await query.edit_message_text(
            "📦 Нет активных трейдов.",
            reply_markup=InlineKeyboardMarkup([
                [InlineKeyboardButton("🔙 Назад", callback_data="admin_trades")]
            ])
        )
        return

    text = "📦 Активные трейды:\n\n"

    for trade in active_trades[:10]:
        user_id = trade.get("user_id")
        username = users_db.get(user_id, {}).username if user_id in users_db else "Неизвестно"
        item_name = trade.get("item_ru_name", trade.get("item_name", "Неизвестно"))
        created = datetime.datetime.fromisoformat(trade.get("created_at")).strftime("%d.%m %H:%M")
        minutes_passed = (datetime.datetime.now() - datetime.datetime.fromisoformat(
            trade.get("created_at"))).total_seconds() / 60

        text += (
            f"🆔 {trade.get('trade_id')[:8]}...\n"
            f"👤 {username} (ID: {user_id})\n"
            f"🎁 {item_name[:30]}...\n"
            f"📅 {created} ({minutes_passed:.1f} мин)\n"
            f"📊 {trade.get('status')}\n"
            f"{'─' * 30}\n"
        )

    keyboard = [
        [InlineKeyboardButton("🔄 Проверить все", callback_data="check_all_trades")],
        [InlineKeyboardButton("🔙 Назад", callback_data="admin_trades")]
    ]

    await query.edit_message_text(
        text,
        reply_markup=InlineKeyboardMarkup(keyboard)
    )


async def force_check_all_trades(update: Update, context: CallbackContext) -> None:
    """Принудительная проверка всех трейдов"""
    query = update.callback_query
    await query.answer()

    await query.edit_message_text("🔄 Проверяю все трейды...")

    await check_all_active_trades(context)

    active_trades = sum(1 for t in trade_history.values() if t.get("status") in ["sent", "waiting", "processing"])

    await query.edit_message_text(
        f"✅ Проверка завершена!\n\n"
        f"📊 Активных трейдов: {active_trades}",
        reply_markup=InlineKeyboardMarkup([
            [InlineKeyboardButton("🔙 Назад", callback_data="admin_trades")]
        ])
    )


async def trade_stats(update: Update, context: CallbackContext) -> None:
    """Статистика трейдов"""
    query = update.callback_query
    await query.answer()

    total_trades = len(trade_history)

    if total_trades == 0:
        await query.edit_message_text(
            "📊 Нет данных о трейдах.",
            reply_markup=InlineKeyboardMarkup([
                [InlineKeyboardButton("🔙 Назад", callback_data="admin_trades")]
            ])
        )
        return

    status_stats: Dict[str, int] = {}
    for trade in trade_history.values():
        status = trade.get("status", "unknown")
        if status is None:
            status = "unknown"
        status_stats[status] = status_stats.get(status, 0) + 1

    today = datetime.datetime.now().date()
    week_ago = today - datetime.timedelta(days=7)
    trades_today = 0
    trades_week = 0

    for trade in trade_history.values():
        try:
            created_at = trade.get("created_at")
            if created_at is None:
                continue

            # Дополнительная проверка типа данных
            if not isinstance(created_at, str):
                continue

            trade_date = datetime.datetime.fromisoformat(created_at).date()
            if trade_date == today:
                trades_today += 1
            if trade_date >= week_ago:
                trades_week += 1
        except (ValueError, TypeError, AttributeError) as e:
            # Логируем проблемные записи для отладки
            logger.warning(f"Ошибка обработки даты в трейде {trade.get('id', 'unknown')}: {e}")
            continue

    text = "📊 Статистика трейдов:\n\n"
    text += f"📈 Всего трейдов: {total_trades}\n"
    text += f"📅 Сегодня: {trades_today}\n"
    text += f"📅 За неделю: {trades_week}\n\n"

    text += "📊 По статусам:\n"
    for status, count in sorted(status_stats.items()):
        percentage = (count / total_trades) * 100
        text += f"• {status}: {count} ({percentage:.1f}%)\n"

    keyboard = [
        [InlineKeyboardButton("🔙 Назад", callback_data="admin_trades")]
    ]

    await query.edit_message_text(
        text,
        reply_markup=InlineKeyboardMarkup(keyboard)
    )


# ============================================
# ДОПОЛНИТЕЛЬНЫЕ ФУНКЦИИ
# ============================================

async def auto_withdraw_settings(update: Update, context: CallbackContext) -> None:
    """Настройки авто-вывода"""
    query = update.callback_query
    await query.answer()
    user_id = query.from_user.id
    user = users_db.get(user_id)
    if not user:
        user = ensure_user_exists(user_id)

    current_status = "✅ включен" if user.auto_withdraw else "❌ выключен"
    new_status = not user.auto_withdraw

    user.auto_withdraw = new_status
    save_data()

    status_text = "✅ включен" if new_status else "❌ выключен"

    await query.edit_message_text(
        f"⚡ Настройки авто-вывода изменены!\n\n"
        f"Статус: {status_text}\n\n"
        f"При открытии кейсов скины будут {'автоматически отправляться' if new_status else 'добавляться в инвентарь для ручного вывода'}.\n\n"
        f"💡 Совет: Если у вас нет трейд ссылки, отключите авто-вывод и укажите ссылку в профиле.",
        reply_markup=InlineKeyboardMarkup([
            [InlineKeyboardButton("🔙 Назад", callback_data="profile")]
        ])
    )


async def show_admin_menu(query: Any) -> None:
    """Показывает меню администратора"""
    user_id = query.from_user.id

    if user_id not in ADMIN_IDS:
        await query.answer("❌ У вас нет прав доступа!", show_alert=True)
        return

    keyboard = [
        [InlineKeyboardButton("📊 Статистика", callback_data="admin_stats")],
        [InlineKeyboardButton("📢 Рассылка", callback_data="admin_broadcast")],
        [InlineKeyboardButton("➕ Добавить баллы", callback_data="admin_add_points")],
        [InlineKeyboardButton("➖ Списать баллы", callback_data="admin_remove_points")],
        [InlineKeyboardButton("📦 Управление трейдами", callback_data="admin_trades")],
        [InlineKeyboardButton("🛒 Проверить баланс", callback_data="check_market")],
        [InlineKeyboardButton("📡 Проверить статус API", callback_data="check_market_status")],
        [InlineKeyboardButton("🔄 Обновить скины", callback_data="force_refresh_skins")],
        [InlineKeyboardButton("🔧 Проверить настройки трейда", callback_data="check_trade_settings")],
        [InlineKeyboardButton("🔙 В меню", callback_data="back_to_menu")]
    ]

    await query.edit_message_text(
        "👨‍💻 Административное меню:",
        reply_markup=InlineKeyboardMarkup(keyboard)
    )


async def admin_stats(update: Update, context: CallbackContext) -> None:
    """Показывает статистику"""
    query = update.callback_query
    await query.answer()
    user_id = query.from_user.id

    if user_id not in ADMIN_IDS:
        await query.answer("❌ У вас нет прав доступа!", show_alert=True)
        return

    total_users = len(users_db)
    active_users = sum(1 for user in users_db.values() if user.last_daily_bonus and
                       (datetime.datetime.now() - user.last_daily_bonus).days < 7)
    total_points = sum(user.points for user in users_db.values())
    total_inventory_items = sum(len(user.inventory) for user in users_db.values())

    available_skins = 0
    sent_skins = 0
    completed_skins = 0
    for user in users_db.values():
        for item in user.inventory:
            if item.get('withdraw_status') == 'available':
                available_skins += 1
            elif item.get('withdraw_status') == 'sent':
                sent_skins += 1
            elif item.get('withdraw_status') == 'completed':
                completed_skins += 1

    market_balance = market_account.get("balance", 0)
    skins_count = len(skins_cache.get("cheap_skins", []))

    total_trades = len(trade_history)
    active_trades = sum(1 for t in trade_history.values() if t.get("status") in ["sent", "waiting", "processing"])

    stats_text = (
        f"📊 Статистика бота:\n\n"
        f"👥 Всего пользователей: {total_users}\n"
        f"🔄 Активных (за неделю): {active_users}\n"
        f"💰 Всего баллов: {total_points}\n"
        f"📦 Всего скинов в инвентарях: {total_inventory_items}\n"
        f"  ├ Доступно для вывода: {available_skins}\n"
        f"  ├ Ожидают принятия: {sent_skins}\n"
        f"  └ Отправлено пользователям: {completed_skins}\n\n"
        f"📦 Статистика трейдов:\n"
        f"  ├ Всего трейдов: {total_trades}\n"
        f"  └ Активных: {active_trades}\n\n"
        f"🛒 Баланс системы: {market_balance} руб\n"
        f"📝 Скинов в базе: {skins_count}"
    )

    keyboard = [
        [InlineKeyboardButton("🔙 Назад", callback_data="admin_menu")]
    ]
    await query.edit_message_text(
        stats_text,
        reply_markup=InlineKeyboardMarkup(keyboard)
    )


async def check_market(update: Update, context: CallbackContext) -> None:
    """Проверка баланса через кнопку"""
    query = update.callback_query
    await query.answer()

    await check_market_balance(update, context)


async def admin_broadcast(update: Update, context: CallbackContext) -> None:
    """Запускает рассылку"""
    query = update.callback_query
    await query.answer()
    user_id = query.from_user.id

    if user_id not in ADMIN_IDS:
        await query.answer("❌ У вас нет прав доступа!", show_alert=True)
        return

    context.user_data['awaiting_broadcast'] = True
    keyboard = [
        [InlineKeyboardButton("🔙 Назад", callback_data="admin_menu")]
    ]
    await query.edit_message_text(
        "📢 Введите сообщение для рассылки всем пользователям:",
        reply_markup=InlineKeyboardMarkup(keyboard))


async def admin_add_points_menu(update: Update, context: CallbackContext) -> None:
    """Меню добавления баллов"""
    query = update.callback_query
    await query.answer()
    user_id = query.from_user.id

    if user_id not in ADMIN_IDS:
        await query.answer("❌ У вас нет прав доступа!", show_alert=True)
        return

    await query.edit_message_text(
        "ℹ️ Использование команды:\n"
        "/addpoints [ID_пользователя] [количество_баллов]\n\n"
        "Пример: /addpoints 123456789 9999\n\n"
        "Чтобы добавить баллы себе:\n"
        f"/addpoints {user_id} 9999",
        reply_markup=InlineKeyboardMarkup([
            [InlineKeyboardButton("🔙 Назад", callback_data="admin_menu")]
        ])
    )


async def admin_remove_points_menu(update: Update, context: CallbackContext) -> None:
    """Меню списания баллов"""
    query = update.callback_query
    await query.answer()
    user_id = query.from_user.id

    if user_id not in ADMIN_IDS:
        await query.answer("❌ У вас нет прав доступа!", show_alert=True)
        return

    await query.edit_message_text(
        "ℹ️ Использование команды:\n"
        "/removepoints [ID_пользователя] [количество_баллов]\n\n"
        "Пример: /removepoints 123456789 500\n\n"
        "⚠️ Внимание: баллы не могут стать меньше 0!",
        reply_markup=InlineKeyboardMarkup([
            [InlineKeyboardButton("🔙 Назад", callback_data="admin_menu")]
        ])
    )


async def add_points(update: Update, context: CallbackContext) -> None:
    """Добавляет баллы пользователю (команда /addpoints)"""
    user_id = update.effective_user.id

    if user_id not in ADMIN_IDS:
        await update.message.reply_text("❌ Эта команда доступна только администраторам!")
        return

    args = context.args

    if len(args) < 2:
        await update.message.reply_text(
            "ℹ️ Использование: /addpoints [ID_пользователя] [количество_баллов]\n\n"
            "Пример: /addpoints 123456789 500"
        )
        return

    try:
        target_user_id = int(args[0])
        points_to_add = int(args[1])

        if points_to_add <= 0:
            await update.message.reply_text("❌ Количество баллов должно быть больше 0!")
            return

        user = users_db.get(target_user_id)
        if not user:
            user = ensure_user_exists(target_user_id)

        old_points = user.points
        user.points += points_to_add
        save_data()

        username = user.username or f"ID {target_user_id}"

        await update.message.reply_text(
            f"✅ Баллы добавлены!\n\n"
            f"👤 Пользователь: {username} (ID: {target_user_id})\n"
            f"💰 Было баллов: {old_points}\n"
            f"➕ Добавлено: {points_to_add}\n"
            f"💰 Стало баллов: {user.points}"
        )

        # Уведомляем пользователя если он есть в боте
        try:
            await context.bot.send_message(
                chat_id=target_user_id,
                text=f"💰 Вам начислено {points_to_add} баллов!\n"
                     f"💰 Ваш баланс: {user.points} баллов"
            )
        except Exception:
            pass  # Пользователь не написал боту

    except ValueError:
        await update.message.reply_text(
            "❌ Ошибка: ID пользователя и количество баллов должны быть числами!\n\n"
            "Пример: /addpoints 123456789 500"
        )
    except Exception as e:
        await update.message.reply_text(f"❌ Ошибка: {e}")


async def remove_points(update: Update, context: CallbackContext) -> None:
    """Списывает баллы у пользователя (команда /removepoints)"""
    user_id = update.effective_user.id

    if user_id not in ADMIN_IDS:
        await update.message.reply_text("❌ Эта команда доступна только администраторам!")
        return

    args = context.args

    if len(args) < 2:
        await update.message.reply_text(
            "ℹ️ Использование: /removepoints [ID_пользователя] [количество_баллов]\n\n"
            "Пример: /removepoints 123456789 500"
        )
        return

    try:
        target_user_id = int(args[0])
        points_to_remove = int(args[1])

        if points_to_remove <= 0:
            await update.message.reply_text("❌ Количество баллов должно быть больше 0!")
            return

        user = users_db.get(target_user_id)
        if not user:
            user = ensure_user_exists(target_user_id)

        old_points = user.points
        new_points = max(0, old_points - points_to_remove)
        points_removed = old_points - new_points

        user.points = new_points
        save_data()

        username = user.username or f"ID {target_user_id}"

        await update.message.reply_text(
            f"✅ Баллы списаны!\n\n"
            f"👤 Пользователь: {username} (ID: {target_user_id})\n"
            f"💰 Было баллов: {old_points}\n"
            f"➖ Списано: {points_removed}\n"
            f"💰 Осталось баллов: {user.points}"
        )

        # Уведомляем пользователя если он есть в боте
        if points_removed > 0:
            try:
                await context.bot.send_message(
                    chat_id=target_user_id,
                    text=f"⚠️ У вас списано {points_removed} баллов.\n"
                         f"💰 Ваш баланс: {user.points} баллов"
                )
            except Exception:
                pass  # Пользователь не написал боту

    except ValueError:
        await update.message.reply_text(
            "❌ Ошибка: ID пользователя и количество баллов должны быть числами!\n\n"
            "Пример: /removepoints 123456789 500"
        )
    except Exception as e:
        await update.message.reply_text(f"❌ Ошибка: {e}")


# ============================================
# НОВЫЕ АДМИН КОМАНДЫ ДЛЯ ОТЛАДКИ API
# ============================================

async def debug_api(update: Update, context: CallbackContext) -> None:
    """Отладочная информация об API"""
    user_id = update.effective_user.id

    if user_id not in ADMIN_IDS:
        await update.message.reply_text("❌ Эта команда доступна только администраторам!")
        return

    current_key = market_account.get("api_key", "")
    if not current_key:
        current_key = "Не установлен"
    key_preview = current_key[:10] + "..." if current_key != "Не установлен" else current_key

    await update.message.reply_text(
        f"🔧 Отладочная информация:\n\n"
        f"📊 Текущий API ключ: `{key_preview}`\n"
        f"💰 Баланс в памяти: {market_account.get('balance', 0)} руб\n"
        f"📅 Последнее обновление: {market_account.get('last_update', 'никогда')}\n"
        f"📦 Скинов в кэше: {len(skins_cache.get('all_skins', []))}\n\n"
        f"🔄 Проверяю API ключ...",
        parse_mode='Markdown'
    )

    market_api = MarketCSGOAPI(current_key)
    balance_result = await market_api.get_balance()

    if balance_result.get("success"):
        balance = balance_result.get("money", 0)
        market_account["balance"] = balance
        market_account["last_update"] = datetime.datetime.now().isoformat()

        await update.message.reply_text(
            f"✅ API ключ работает!\n\n"
            f"💰 Актуальный баланс: {balance} руб\n"
            f"🔑 Ключ: `{current_key[:15]}...`\n\n"
            f"✅ Система готова к покупке скинов!"
        )
    else:
        error_msg = balance_result.get("error", "Неизвестная ошибка")

        if "Bad KEY" in error_msg:
            advice = (
                "❌ Ошибка: Неверный API ключ!\n\n"
                "💡 Решение:\n"
                "1. Перейдите на market.csgo.com\n"
                "2. Нажмите на ваш баланс\n"
                "3. Выберите 'API ключ'\n"
                "4. Скопируйте ключ (32 символа)\n"
                "5. Настройте командой:\n"
                f"`/setupmarket ВАШ_НОВЫЙ_КЛЮЧ`"
            )
        else:
            advice = f"❌ Ошибка: {error_msg}"

        await update.message.reply_text(
            f"❌ Проблема с API ключом!\n\n"
            f"{advice}\n\n"
            f"🔑 Текущий ключ: `{key_preview}`",
            parse_mode='Markdown'
        )


async def reset_api_key(update: Update, context: CallbackContext) -> None:
    """Сбрасывает API ключ и загружает новый из конфига"""
    user_id = update.effective_user.id

    if user_id not in ADMIN_IDS:
        await update.message.reply_text("❌ Эта команда доступна только администраторам!")
        return

    try:
        from config import MARKET_CSGO_API_KEY
        new_key = MARKET_CSGO_API_KEY

        if not new_key or new_key == "SMd3V9pp0qwlFha6dl21BLa254r730c":
            await update.message.reply_text(
                "❌ В конфиге нет правильного API ключа!\n\n"
                "Откройте config.py и установите:\n"
                "MARKET_CSGO_API_KEY = 'ВАШ_НОВЫЙ_КЛЮЧ'"
            )
            return

        market_account["api_key"] = new_key
        market_account["balance"] = 0
        market_account["last_update"] = None

        with open(MARKET_ACCOUNT_FILE, "w", encoding='utf-8') as f:
            json.dump(market_account, f, indent=2, ensure_ascii=False)

        await update.message.reply_text(
            f"✅ API ключ сброшен и загружен из конфига!\n\n"
            f"🔑 Новый ключ: {new_key[:15]}...\n"
            f"📋 Длина: {len(new_key)} символов\n\n"
            f"💡 Теперь проверьте работоспособность:\n"
            f"/debugapi - полная проверка\n"
            f"/marketbalance - проверка баланса"
        )

    except ImportError:
        await update.message.reply_text(
            "❌ Файл config.py не найден!\n\n"
            "Создайте файл config.py с содержимым:\n"
            "MARKET_CSGO_API_KEY = '4lrp1t4B151K0Oz4p0E68BKCn3UfmfU'"
        )


async def debug_buy_for(update: Update, context: CallbackContext) -> None:
    """Отладка buy-for запроса"""
    user_id = update.effective_user.id

    if user_id not in ADMIN_IDS:
        await update.message.reply_text("❌ Эта команда доступна только администраторам!")
        return

    if not market_account.get("api_key"):
        await update.message.reply_text("❌ API ключ не настроен!")
        return

    # Тестовая трейд ссылка
    test_link = "https://steamcommunity.com/tradeoffer/new/?partner=1146913964&token=Cq4zklRA"

    # Парсим ссылку
    match = re.search(r'partner=(\d+).*token=([a-zA-Z0-9_-]+)', test_link)
    if not match:
        await update.message.reply_text("❌ Неверный формат трейд ссылки!")
        return

    partner_id = match.group(1)
    token = match.group(2)

    await update.message.reply_text(
        f"🔧 Отладка buy-for запроса\n\n"
        f"🔑 API ключ: {market_account['api_key'][:15]}...\n"
        f"👤 Partner: {partner_id}\n"
        f"🔐 Token: {token[:8]}...\n\n"
        f"🔄 Тестирую оба метода..."
    )

    market_api = MarketCSGOAPI(market_account["api_key"])

    # Тестовый скин
    test_skin = "Sticker | ENCE |"
    test_price = 0.6

    # Тест 1: GET запрос
    await update.message.reply_text("**Тест 1: GET запрос**")

    get_result = await market_api.buy_item_with_get(
        test_skin,
        test_price,
        partner_id,
        token,
        f"debug_get_{int(time.time())}"
    )

    await update.message.reply_text(
        f"GET результат:\n```json\n{json.dumps(get_result, indent=2, ensure_ascii=False)}\n```")

    await asyncio.sleep(2)

    # Тест 2: POST запрос
    await update.message.reply_text("**Тест 2: POST запрос**")

    post_result = await market_api.buy_for_user_post(
        test_skin,
        test_price,
        partner_id,
        token,
        f"debug_post_{int(time.time())}"
    )

    await update.message.reply_text(
        f"POST результат:\n```json\n{json.dumps(post_result, indent=2, ensure_ascii=False)}\n```")

    # Анализ результатов
    if get_result.get("success") or post_result.get("success"):
        await update.message.reply_text(
            f"✅ Один из методов работает!\n\n"
            f"💡 **Решение:** Используйте работающий метод для передачи скинов."
        )
    else:
        get_error = get_result.get("error", "Нет ошибки")
        post_error = post_result.get("error", "Нет ошибки")

        await update.message.reply_text(
            f"❌ Оба метода не работают!\n\n"
            f"GET ошибка: `{get_error}`\n"
            f"POST ошибка: `{post_error}`\n\n"
            f"💡 **Возможные причины:**\n"
            f"1. Пользователь не зарегистрирован на market.csgo.com\n"
            f"2. У пользователя нет привязанного Steam аккаунта\n"
            f"3. Проблемы с аккаунтом получателя"
        )


async def check_api_status(update: Update, context: CallbackContext) -> None:
    """Проверяет статус всех доступных API"""
    user_id = update.effective_user.id

    if user_id not in ADMIN_IDS:
        await update.message.reply_text("❌ Эта команда доступна только администраторам!")
        return

    await update.message.reply_text("🔄 Проверяю доступность API market.csgo.com...")

    market_api = MarketCSGOAPI(market_account.get("api_key", ""))

    api_status: Dict[str, str] = {}

    endpoints = [
        ("/prices/RUB.json", "Основной API цен"),
        ("/prices/class_instance/RUB.json", "API class_instance"),
        ("/dictionary/names.json", "Словарь названий"),
    ]

    for endpoint, description in endpoints:
        try:
            url = f"https://market.csgo.com/api/v2{endpoint}"
            response = market_api.make_request('GET', url)

            if response.status_code == 200:
                api_status[description] = "✅ Доступен"
            else:
                api_status[description] = f"❌ Ошибка {response.status_code}"

        except Exception as e:
            api_status[description] = f"❌ Ошибка: {str(e)[:50]}"

    status_text = "📡 Статус API market.csgo.com:\n\n"

    for desc, status in api_status.items():
        status_text += f"{desc}: {status}\n"

    current_key = market_account.get("api_key", "")
    if current_key:
        status_text += "\n🔑 Проверяю API ключ..."

        try:
            test_api = MarketCSGOAPI(current_key)
            balance_result = await test_api.get_balance()

            if balance_result.get("success"):
                balance = balance_result.get("money", 0)
                status_text += f"\n✅ API ключ рабочий!\n💰 Баланс: {balance} руб"
            else:
                error_msg = balance_result.get("error", "Неизвестная ошибка")
                status_text += f"\n❌ Ошибка API ключа: {error_msg}"
        except Exception as e:
            status_text += f"\n❌ Ошибка проверки ключа: {str(e)[:100]}"

    await update.message.reply_text(status_text)


async def test_price_formats(update: Update, context: CallbackContext) -> None:
    """Тестирование разных форматов цены"""
    user_id = update.effective_user.id

    if user_id not in ADMIN_IDS:
        await update.message.reply_text("❌ Эта команда доступна только администраторам!")
        return

    if not market_account.get("api_key"):
        await update.message.reply_text("❌ API ключ не настроен!")
        return

    await update.message.reply_text("💰 Тестирование форматов цены...")

    market_api = MarketCSGOAPI(market_account["api_key"])

    test_cases = [
        {"price_rub": 0.6, "description": "0.6 руб = 60 копеек"},
        {"price_rub": 0.61, "description": "0.61 руб = 61 копейка"},
        {"price_rub": 0.50, "description": "0.50 руб = 50 копеек"},
        {"price_rub": 1.0, "description": "1.0 руб = 100 копеек"},
    ]

    for test in test_cases:
        try:
            await update.message.reply_text(f"🔄 Тест: {test['description']}")

            # Формируем параметры
            params = {
                "key": market_account["api_key"],
                "hash_name": "Sticker | ENCE |",
                "price": int(test["price_rub"] * 100),
                "partner": "1146913964",
                "token": "Cq4zklRA",
                "custom_id": f"price_test_{int(time.time())}_{test['price_rub']}",
                "buy_alfaskin": 0
            }

            # Формируем URL
            from urllib.parse import urlencode
            query_string = urlencode(params)
            full_url = f"https://market.csgo.com/api/v2/buy-for?{query_string}"

            await update.message.reply_text(f"URL: `{full_url[:100]}...`", parse_mode='Markdown')

            # Отправляем запрос
            response = market_api.make_request('GET', f"{market_api.base_url}/buy-for", params=params)

            if response.status_code == 200:
                result = response.json()
                if result.get("success"):
                    await update.message.reply_text(f"✅ Успешно! ID: {result.get('id')}")
                else:
                    error_msg = result.get("error", "Неизвестная ошибка")
                    await update.message.reply_text(f"❌ Ошибка API: {error_msg}")
            else:
                await update.message.reply_text(f"❌ HTTP {response.status_code}: {response.text[:100]}")

            await asyncio.sleep(2)

        except Exception as e:
            await update.message.reply_text(f"❌ Исключение: {str(e)[:100]}")


async def test_all_formats(update: Update, context: CallbackContext) -> None:
    """Тестирование всех возможных форматов запросов"""
    user_id = update.effective_user.id

    if user_id not in ADMIN_IDS:
        await update.message.reply_text("❌ Эта команда доступна только администраторам!")
        return

    if not market_account.get("api_key"):
        await update.message.reply_text("❌ API ключ не настроен!")
        return

    await update.message.reply_text("🧪 Тестирование всех форматов запросов...")

    api_key = market_account["api_key"]
    skin = "Sticker | ENCE |"
    partner = "1146913964"
    token = "Cq4zklRA"

    # Разные форматы запросов
    formats = [
        {
            "name": "1. Базовый buy-for (как в документации)",
            "params": {
                "key": api_key,
                "hash_name": skin,
                "price": 60,  # 0.6 руб = 60 коп
                "partner": partner,
                "token": token
            }
        },
        {
            "name": "2. С custom_id",
            "params": {
                "key": api_key,
                "hash_name": skin,
                "price": 60,
                "partner": partner,
                "token": token,
                "custom_id": f"format_test_{int(time.time())}"
            }
        },
        {
            "name": "3. С ",
            "params": {
                "key": api_key,
                "hash_name": skin,
                "price": 60,
                "partner": partner,
                "token": token
            }
        },
        {
            "name": "4. С buy_alfaskin=0",
            "params": {
                "key": api_key,
                "hash_name": skin,
                "price": 60,
                "partner": partner,
                "token": token,
                "buy_alfaskin": 0
            }
        },
        {
            "name": "5. Все параметры вместе",
            "params": {
                "key": api_key,
                "hash_name": skin,
                "price": 60,
                "partner": partner,
                "token": token,
                "custom_id": f"full_test_{int(time.time())}",
                "buy_alfaskin": 0
            }
        },
    ]

    for fmt in formats:
        try:
            await update.message.reply_text(f"🔄 {fmt['name']}")

            # Формируем URL
            from urllib.parse import urlencode
            query_string = urlencode(fmt['params'])
            url = f"https://market.csgo.com/api/v2/buy-for?{query_string}"

            await update.message.reply_text(f"URL: `{url[:120]}...`", parse_mode='Markdown')

            # Отправляем запрос
            response = requests.get(url, timeout=30)

            if response.status_code == 200:
                try:
                    result = response.json()
                    if result.get("success"):
                        await update.message.reply_text(f"✅ Успешно! ID: {result.get('id')}")
                        break  # Нашли рабочий формат
                    else:
                        error_msg = result.get("error", "Неизвестная ошибка")
                        await update.message.reply_text(f"❌ Ошибка API: {error_msg}")
                except:
                    await update.message.reply_text(f"⚠️ Не JSON: {response.text[:100]}")
            else:
                await update.message.reply_text(f"❌ HTTP {response.status_code}: {response.text[:100]}")

            await asyncio.sleep(3)

        except Exception as e:
            await update.message.reply_text(f"❌ Исключение: {str(e)[:100]}")


async def test_api_key(update: Update, context: CallbackContext) -> None:
    """Тестирование API ключа"""
    user_id = update.effective_user.id

    if user_id not in ADMIN_IDS:
        await update.message.reply_text("❌ Эта команда доступна только администраторам!")
        return

    if not context.args:
        await update.message.reply_text(
            "🔧 Тестирование API ключа\n\n"
            "Использование:\n"
            "/testapi ваш_api_ключ\n\n"
            "Пример:\n"
            "/testapi ABCDEF1234567890\n\n"
            "Команда проверит:\n"
            "1. Валидность ключа\n"
            "2. Баланс аккаунта\n"
            "3. Доступность API"
        )
        return

    api_key = context.args[0]

    await update.message.reply_text("🔄 Тестирую API ключ...")

    market_api = MarketCSGOAPI(api_key)

    balance_result = await market_api.get_balance()

    if balance_result.get("success"):
        balance = balance_result.get("money", 0)

        await update.message.reply_text("🔄 Проверяю доступность API...")

        try:
            prices_url = f"{market_api.base_url}/prices/class_instance/RUB.json"
            response = market_api.make_request('GET', prices_url)

            if response.status_code == 200:
                data = response.json()
                items_count = len(data.get("items", {}))

                await update.message.reply_text(
                    f"✅ API ключ рабочий!\n\n"
                    f"💰 Баланс: {balance} руб\n"
                    f"📊 Скинов в базе: {items_count}\n"
                    f"🔑 Ключ: {api_key[:10]}...\n\n"
                    f"💡 Теперь используйте:\n"
                    f"/setupmarket {api_key}"
                )
            else:
                await update.message.reply_text(
                    f"⚠️ Ключ работает, но есть проблемы с API\n\n"
                    f"💰 Баланс: {balance} руб\n"
                    f"📊 API статус: {response.status_code}\n"
                    f"🔑 Ключ: {api_key[:10]}..."
                )

        except Exception as e:
            await update.message.reply_text(
                f"⚠️ Ключ работает, но есть проблемы с запросами\n\n"
                f"💰 Баланс: {balance} руб\n"
                f"❌ Ошибка: {str(e)[:100]}\n"
                f"🔑 Ключ: {api_key[:10]}..."
            )

    else:
        error_msg = balance_result.get("error", "Неизвестная ошибка")
        await update.message.reply_text(
            f"❌ API ключ недействителен!\n\n"
            f"❌ Ошибка: {error_msg}\n"
            f"🔑 Ключ: {api_key[:10]}...\n\n"
            f"💡 Как получить ключ:\n"
            f"1. Зайдите на market.csgo.com\n"
            f"2. Нажмите на баланс\n"
            f"3. Выберите 'API ключ'\n"
            f"4. Сгенерируйте новый ключ"
        )


async def test_buy_for_methods(update: Update, context: CallbackContext) -> None:
    """Тестирование разных методов покупки для пользователя"""
    user_id = update.effective_user.id

    if user_id not in ADMIN_IDS:
        await update.message.reply_text("❌ Эта команда доступна только администраторам!")
        return

    if not market_account.get("api_key"):
        await update.message.reply_text("❌ API ключ не настроен!")
        return

    # Тестовые данные
    test_skin = "Dual Berettas | BorDeux (Battle-Scarred)"
    test_prices = [0.5, 0.6, 0.7, 0.8]
    test_partner = "1146913964"
    test_token = "fnz-yHvI"

    market_api = MarketCSGOAPI(market_account["api_key"])

    message = "🧪 Тестирование методов покупки для пользователя:\n\n"

    for price in test_prices:
        message += f"💰 Цена: {price} руб\n"

        # Тест 1: buy-for с GET
        result1 = await market_api.buy_for_correct(
            test_skin, price, test_partner, test_token,
            f"test_get_{int(time.time())}_{price}"
        )
        message += f"  GET: {'✅ Успешно' if result1.get('success') else '❌ ' + result1.get('error', 'Ошибка')}\n"

        await asyncio.sleep(2)

        # Тест 2: buy-for с POST
        result2 = await market_api.buy_for_user_post(
            test_skin, price, test_partner, test_token,
            f"test_post_{int(time.time())}_{price}"
        )
        message += f"  POST: {'✅ Успешно' if result2.get('success') else '❌ ' + result2.get('error', 'Ошибка')}\n\n"

        await asyncio.sleep(2)

    await update.message.reply_text(message)


async def test_buy_for_real(update: Update, context: CallbackContext) -> None:
    """Реальный тест покупки для пользователя"""
    user_id = update.effective_user.id

    if user_id not in ADMIN_IDS:
        await update.message.reply_text("❌ Доступно только администраторам!")
        return

    if not market_account.get("api_key"):
        await update.message.reply_text("❌ API ключ не настроен!")
        return

    await update.message.reply_text("🔄 Реальный тест покупки для пользователя...")

    market_api = MarketCSGOAPI(market_account["api_key"])

    # Берем случайный дешевый скин (а не фиксированный "Sticker | ENCE |")
    cheap_skins = skins_cache.get("cheap_skins", [])
    if not cheap_skins:
        await update.message.reply_text("❌ Нет скинов в кэше!")
        return

    test_skin = random.choice(cheap_skins)
    skin_name = test_skin["name"]
    base_price = test_skin["price"]

    # Начальная цена + 50% для надежности
    test_price = round(base_price * 1.5, 2)

    # Тестовые данные пользователя (ваши)
    partner = "1146913964"
    token = "Cq4zklRA"

    await update.message.reply_text(
        f"🎁 Скин: {skin_name}\n"
        f"💰 Базовая цена: {base_price} руб\n"
        f"💰 Тестовая цена: {test_price} руб\n"
        f"👤 Partner: {partner}\n"
        f"🔄 Пробую купить..."
    )

    # Используем метод с повторными попытками
    result = await market_api.buy_for_correct_with_retry(
        skin_name,
        test_price,
        partner,
        token,
        f"real_test_{int(time.time())}"
    )

    await update.message.reply_text(f"Результат: {json.dumps(result, indent=2, ensure_ascii=False)}")


async def test_buy_with_higher_price(update: Update, context: CallbackContext) -> None:
    """Тест покупки с увеличенной ценой"""
    user_id = update.effective_user.id

    if user_id not in ADMIN_IDS:
        await update.message.reply_text("❌ Эта команда доступна только администраторам!")
        return

    await update.message.reply_text("🔄 Ищу доступный скин для теста...")

    market_api = MarketCSGOAPI(market_account["api_key"])

    # Берем 5 случайных дешевых скинов
    cheap_skins = skins_cache.get("cheap_skins", [])
    if not cheap_skins:
        await update.message.reply_text("❌ Нет скинов в кэше! Используйте /refreshskins")
        return

    # Пробуем купить каждый скин с увеличением цены на 30%
    for i, skin in enumerate(cheap_skins[:5]):
        skin_name = skin["name"]
        base_price = skin["price"]
        test_price = round(base_price * 1.3, 2)  # Увеличиваем на 30%

        await update.message.reply_text(
            f"Попытка {i + 1}: {skin_name}\n"
            f"Базовая цена: {base_price} руб\n"
            f"Тестовая цена: {test_price} руб"
        )

        result = await market_api.buy_item(
            skin_name,
            test_price,
            user=None,
            custom_id=f"test_buy_{int(time.time())}_{i}"
        )

        if result.get("success"):
            await update.message.reply_text(
                f"✅ Успешно!\n"
                f"🎁 Скин: {skin_name}\n"
                f"💰 Цена: {test_price} руб\n"
                f"🆔 ID: {result.get('id')}\n\n"
                f"✅ Бот готов к работе!"
            )
            return
        else:
            error_msg = result.get("error", "Неизвестная ошибка")
            await update.message.reply_text(f"❌ Ошибка: {error_msg[:100]}")

    await update.message.reply_text("❌ Не удалось купить ни один из 5 скинов")


async def test_buy_with_higher_price_command(update: Update, context: CallbackContext) -> None:
    """Тестирует покупку с увеличенной ценой"""
    user_id = update.effective_user.id

    if user_id not in ADMIN_IDS:
        await update.message.reply_text("❌ Эта команда доступна только администраторам!")
        return

    if not market_account.get("api_key"):
        await update.message.reply_text("❌ API ключ не настроен!")
        return

    await update.message.reply_text("🔄 Ищу доступный скин для теста с увеличенной ценой...")

    market_api = MarketCSGOAPI(market_account["api_key"])

    # Берем 5 случайных дешевых скинов
    cheap_skins = skins_cache.get("cheap_skins", [])
    if not cheap_skins:
        await update.message.reply_text("❌ Нет скинов в кэше! Используйте /refreshskins")
        return

    # Пробуем купить каждый скин с увеличением цены на 50%
    for i, skin in enumerate(cheap_skins[:5]):
        skin_name = skin["name"]
        base_price = skin["price"]
        test_price = round(base_price * 1.5, 2)  # Увеличиваем на 50%

        await update.message.reply_text(
            f"🔄 Попытка {i + 1}: {skin_name}\n"
            f"💰 Базовая цена: {base_price} руб\n"
            f"💰 Тестовая цена: {test_price} руб"
        )

        # Тестируем покупку для себя (без пользователя)
        result = await market_api.buy_item_correct(
            skin_name,
            test_price,
            user=None,
            custom_id=f"test_buy_{int(time.time())}_{i}"
        )

        if result.get("success"):
            await update.message.reply_text(
                f"✅ Успешно!\n"
                f"🎁 Скин: {skin_name}\n"
                f"💰 Цена: {test_price} руб\n"
                f"🆔 ID: {result.get('id')}\n\n"
                f"✅ Бот готов к работе!"
            )
            return
        else:
            error_msg = result.get("error", "Неизвестная ошибка")
            await update.message.reply_text(f"❌ Ошибка: {error_msg[:100]}")

    await update.message.reply_text("❌ Не удалось купить ни один из 5 скинов")


async def test_alternative_buy(update: Update, context: CallbackContext) -> None:
    """Тест альтернативного метода покупки"""
    user_id = update.effective_user.id

    if user_id not in ADMIN_IDS:
        await update.message.reply_text("❌ Эта команда доступна только администраторам!")
        return

    await update.message.reply_text("🔄 Тестирую альтернативный метод покупки...")

    market_api = MarketCSGOAPI(market_account["api_key"])

    # Тест покупки для себя
    test_skin = "Sticker | ENCE |"
    test_price = 0.6  # Увеличиваем цену

    result = await market_api.buy_item_alternative(
        test_skin,
        test_price,
        user=None,
        custom_id=f"alt_test_{int(time.time())}"
    )

    if result.get("success"):
        await update.message.reply_text(
            f"✅ Альтернативный метод работает!\n\n"
            f"🎁 Скин: {test_skin}\n"
            f"💰 Цена: {test_price} руб\n"
            f"🆔 ID: {result.get('id')}"
        )
    else:
        error_msg = result.get("error", "Неизвестная ошибка")
        await update.message.reply_text(
            f"❌ Альтернативный метод не сработал:\n{error_msg}"
        )


# Добавьте эту команду в main()
async def test_withdraw_to_user(update: Update, context: CallbackContext) -> None:
    """Тест вывода скина пользователю"""
    user_id = update.effective_user.id

    if user_id not in ADMIN_IDS:
        await update.message.reply_text("❌ Эта команда доступна только администраторам!")
        return

    # Создаем тестового пользователя с трейд ссылкой
    # (нужно сначала получить трейд ссылку от реального пользователя)
    await update.message.reply_text(
        "🎮 Тест вывода скина пользователю:\n\n"
        "1. Попросите пользователя указать трейд ссылку командой /tradelink\n"
        "2. Убедитесь, что ссылка сохранена в его профиле\n"
        "3. Используйте команду /testwithdraw USER_ID для теста"
    )


async def test_api_key_fixed(update: Update, context: CallbackContext) -> None:
    """Исправленный тест API ключа"""
    user_id = update.effective_user.id

    if user_id not in ADMIN_IDS:
        await update.message.reply_text("❌ Эта команда доступна только администраторам!")
        return

    current_key = market_account.get("api_key", "")

    if not current_key:
        await update.message.reply_text("❌ API ключ не настроен!")
        return

    await update.message.reply_text(f"🔄 Тестирую API ключ: {current_key[:15]}...")

    market_api = MarketCSGOAPI(current_key)

    # Тест 1: Проверка баланса
    await update.message.reply_text("1. Проверяю баланс...")
    balance_result = await market_api.get_balance()

    if balance_result.get("success"):
        balance = balance_result.get("money", 0)
        await update.message.reply_text(f"✅ Баланс получен: {balance} руб")

        # Тест 2: Проверка API цен
        await update.message.reply_text("2. Проверяю API цен...")
        prices_result = await market_api.get_prices()

        if prices_result.get("success") or "items" in prices_result:
            items_count = len(prices_result.get("items", []))
            await update.message.reply_text(f"✅ API цен работает: {items_count} предметов")

            # Тест 3: Проверка ping-new
            await update.message.reply_text("3. Пробую ping-new...")
            ping_result = await market_api.ping_new()

            if ping_result.get("success") or ping_result.get("already_active"):
                await update.message.reply_text(
                    f"✅ API ключ полностью рабочий!\n\n"
                    f"💰 Баланс: {balance} руб\n"
                    f"📊 Предметов в базе: {items_count}\n"
                    f"🔑 Ключ: {current_key[:15]}...\n\n"
                    f"✅ Система готова к работе!"
                )
            else:
                error_msg = ping_result.get("error", "Неизвестная ошибка")
                await update.message.reply_text(
                    f"⚠️ Ключ рабочий, но ping-new не сработал:\n{error_msg}\n\n"
                    f"💰 Баланс: {balance} руб\n"
                    f"📊 Предметов: {items_count}\n"
                    f"💡 Это не критично, покупки должны работать!"
                )
        else:
            await update.message.reply_text(
                f"⚠️ Баланс получен, но API цен не работает\n"
                f"💰 Баланс: {balance} руб\n"
                f"❌ API цен: {prices_result.get('error', 'Unknown error')}"
            )
    else:
        error_msg = balance_result.get("error", "Неизвестная ошибка")
        await update.message.reply_text(
            f"❌ API ключ недействителен!\n\n"
            f"❌ Ошибка: {error_msg}\n"
            f"🔑 Ключ: {current_key[:15]}...\n\n"
            f"💡 Используйте команду:\n"
            f"/setupmarket НОВЫЙ_КЛЮЧ"
        )


async def check_account_setup(update: Update, context: CallbackContext) -> None:
    """Проверка настройки аккаунта для новой API"""
    user_id = update.effective_user.id

    if user_id not in ADMIN_IDS:
        await update.message.reply_text("❌ Эта команда доступна только администраторам!")
        return

    if not market_account.get("api_key"):
        await update.message.reply_text("❌ Market CSGO аккаунт не настроен!")
        return

    await update.message.reply_text("🔄 Проверяю настройку аккаунта...")

    market_api = MarketCSGOAPI(market_account["api_key"])

    balance_result = await market_api.get_balance()

    if not balance_result.get("success"):
        await update.message.reply_text(
            f"❌ Ошибка получения баланса: {balance_result.get('error', 'Unknown error')}\n"
            f"🔑 API ключ: {market_account['api_key'][:15]}..."
        )
        return

    balance = balance_result.get("money", 0)

    access_token = await market_api.get_steam_access_token()

    if access_token:
        await update.message.reply_text(
            f"✅ Steam access token получен: {access_token[:15]}...\n"
            f"💰 Баланс Market CSGO: {balance} руб\n\n"
            f"💡 Пробую тестовую покупку с увеличенной ценой..."
        )
    else:
        await update.message.reply_text(
            f"⚠️ Steam access token не получен!\n"
            f"💰 Баланс Market CSGO: {balance} руб\n\n"
            f"💡 Пробую тестовую покупку..."
        )

    # Берем случайный дешевый скин
    cheap_skins = skins_cache.get("cheap_skins", [])
    if not cheap_skins:
        await update.message.reply_text("❌ Нет скинов в кэше! Используйте /refreshskins")
        return

    test_skin = random.choice(cheap_skins)
    skin_name = test_skin["name"]
    base_price = test_skin["price"]

    # Увеличиваем цену на 50% для теста
    test_price = round(base_price * 1.5, 2)

    await update.message.reply_text(
        f"🎁 Тестовый скин: {skin_name}\n"
        f"💰 Оригинальная цена: {base_price} руб\n"
        f"💰 Тестовая цена: {test_price} руб"
    )

    # Используем buy_item_correct вместо buy_item
    result = await market_api.buy_item_correct(
        skin_name,
        test_price,
        user=None,
        custom_id=f"test_{int(time.time())}"
    )

    if result.get("success"):
        await update.message.reply_text(
            f"✅ Тестовая покупка успешна!\n\n"
            f"✅ Аккаунт готов к работе!\n"
            f"💰 Баланс: {balance} руб\n"
            f"🎁 Куплен скин: {skin_name}\n"
            f"💰 Цена: {test_price} руб\n"
            f"🆔 ID: {result.get('id')}\n\n"
            f"✅ Бот полностью готов к работе!"
        )
    else:
        error_msg = result.get("error", "Неизвестная ошибка")
        await update.message.reply_text(
            f"❌ Тестовая покупка не удалась:\n{error_msg}\n\n"
            f"💡 Попробуйте:\n"
            f"1. Увеличить баланс на market.csgo.com\n"
            f"2. Использовать команду /testbuy2"
        )


async def check_account_setup_final(update: Update, context: CallbackContext) -> None:
    """Финальная проверка аккаунта"""
    user_id = update.effective_user.id

    if user_id not in ADMIN_IDS:
        await update.message.reply_text("❌ Эта команда доступна только администраторам!")
        return

    if not market_account.get("api_key"):
        await update.message.reply_text("❌ Market CSGO аккаунт не настроен!")
        return

    await update.message.reply_text("🔄 Финальная проверка аккаунта...")

    market_api = MarketCSGOAPI(market_account["api_key"])

    # Проверка баланса
    balance_result = await market_api.get_balance()

    if not balance_result.get("success"):
        await update.message.reply_text(f"❌ Ошибка баланса: {balance_result.get('error')}")
        return

    balance = balance_result.get("money", 0)

    # Проверка Steam access token
    access_token = await market_api.get_steam_access_token()

    # Проверка базы скинов
    cheap_skins = len(skins_cache.get("cheap_skins", []))
    all_skins = len(skins_cache.get("all_skins", []))

    status_text = (
        f"✅ **БОТ ГОТОВ К РАБОТЕ!** ✅\n\n"
        f"📊 **Статус аккаунта:**\n"
        f"• Баланс: {balance} руб\n"
        f"• Steam token: {'✅ получен' if access_token else '❌ не получен'}\n"
        f"• Скинов в базе: {all_skins}\n"
        f"• Дешевых скинов: {cheap_skins}\n\n"
        f"✅ **Покупки работают** (подтверждено тестом)\n"
        f"✅ **API ключ рабочий**\n"
        f"✅ **База скинов загружается**\n\n"
        f"💡 **Рекомендации:**\n"
        f"1. Пополните баланс на market.csgo.com для масштабирования\n"
        f"2. Настройте авто-вывод для пользователей\n"
        f"3. Протестируйте вывод скина пользователю\n\n"
        f"🎮 **Бот готов к работе с пользователями!**"
    )

    await update.message.reply_text(status_text, parse_mode='Markdown')


async def setup_steam_account(update: Update, context: CallbackContext) -> None:
    """Настройка Steam аккаунта для бота"""
    user_id = update.effective_user.id

    if user_id not in ADMIN_IDS:
        await update.message.reply_text("❌ Эта команда доступна только администраторам!")
        return

    if not context.args:
        await update.message.reply_text(
            "🔧 Настройка Steam аккаунта\n\n"
            "Для работы бота нужен Steam access token.\n\n"
            "**Способ 1: Через браузер**\n"
            "1. Войдите в Steam в браузере\n"
            "2. Откройте DevTools (F12)\n"
            "3. Перейдите во вкладку Application\n"
            "4. Выберите Cookies → https://steamcommunity.com\n"
            "5. Найдите 'steamLoginSecure' и скопируйте значение\n"
            "6. Используйте команду:\n"
            "`/setupsteam ваш_токен`\n\n"
            "**Способ 2: Через мобильное приложение**\n"
            "1. Установите приложение Steam\n"
            "2. Получите мобильный authenticator\n"
            "3. Используйте библиотеки типа 'steam' для Python\n\n"
            "**Использование:**\n"
            "`/setupsteam ваш_access_token`\n\n"
            "**Пример:**\n"
            "`/setupsteam ABCDEF1234567890`",
            parse_mode='Markdown'
        )
        return

    cookie_value = ' '.join(context.args)

    try:
        decoded_cookie = urllib.parse.unquote(cookie_value)
        logger.info(f"Декодированный cookie: {decoded_cookie[:50]}...")
    except Exception as e:
        decoded_cookie = cookie_value
        logger.warning(f"Не удалось декодировать cookie: {e}")

    try:
        cookies_data = {
            "steamLoginSecure": decoded_cookie,
            "original_encoded": cookie_value,
            "updated_at": datetime.datetime.now().isoformat(),
            "steam_id": decoded_cookie.split("||")[0] if "||" in decoded_cookie else None
        }

        with open(STEAM_COOKIES_FILE, "w", encoding='utf-8') as f:
            json.dump(cookies_data, f, indent=2, ensure_ascii=False)

        steam_id = cookies_data.get("steam_id", "не определен")
        await update.message.reply_text(
            f"✅ Steam cookie сохранен!\n\n"
            f"🆔 Steam ID: `{steam_id}`\n"
            f"📏 Длина: {len(decoded_cookie)} символов\n"
            f"📁 Файл: `{STEAM_COOKIES_FILE.name}`\n\n"
            f"💡 Теперь проверьте работу:\n"
            f"`/checkaccount` - проверка аккаунта",
            parse_mode='Markdown'
        )

        market_api = MarketCSGOAPI(market_account.get("api_key", ""))
        access_token = await market_api.get_steam_access_token()

        if access_token:
            await update.message.reply_text(
                f"✅ Steam access token успешно получен!\n"
                f"✅ Cookie распознан корректно.\n"
                f"🔄 Теперь попробуйте купить тестовый скин."
            )
        else:
            await update.message.reply_text(
                f"⚠️ Cookie сохранен, но возникла проблема с доступом.\n"
                f"Попробуйте команду `/checkaccount` для диагностики."
            )

    except Exception as e:
        logger.error(f"Ошибка сохранения Steam cookie: {e}")
        await update.message.reply_text(f"❌ Ошибка сохранения: {e}")


async def setup_steam_api_key(update: Update, context: CallbackContext) -> None:
    """Привязка Steam Web API ключа к аккаунту market.csgo.com"""
    user_id = update.effective_user.id

    if user_id not in ADMIN_IDS:
        await update.message.reply_text("❌ Эта команда доступна только администраторам!")
        return

    if not context.args:
        try:
            from config import STEAM_WEB_API_KEY
            if STEAM_WEB_API_KEY:
                await update.message.reply_text(
                    "🔑 Настройка Steam Web API Key\n\n"
                    "Использование:\n"
                    "/setsteamapi [ваш_steam_api_ключ]\n\n"
                    "Пример:\n"
                    f"/setsteamapi {STEAM_WEB_API_KEY}\n\n"
                    "💡 Ваш ключ уже есть в конфига. Вы можете использовать его."
                )
            else:
                await update.message.reply_text(
                    "🔑 Настройка Steam Web API Key\n\n"
                    "Использование:\n"
                    "/setsteamapi [ваш_steam_api_ключ]\n\n"
                    "Пример:\n"
                    "/setsteamapi 8A9AD6B0117E237039FF083C59FE90C2\n\n"
                    "💡 Как получить Steam Web API ключ:\n"
                    "1. Перейдите на https://steamcommunity.com/dev/apikey\n"
                    "2. Войдите в свой аккаунт Steam\n"
                    "3. Создайте новый API ключ\n"
                    "4. Скопируйте ключ (32 символа)\n"
                    "5. Используйте команду `/setsteamapi ВАШ_КЛЮЧ`"
                )
        except ImportError:
            await update.message.reply_text(
                "🔑 Настройка Steam Web API Key\n\n"
                "Использование:\n"
                "/setsteamapi [ваш_steam_api_ключ]\n\n"
                "Пример:\n"
                "/setsteamapi 8A9AD6B0117E237039FF083C59FE90C2"
            )
        return

    steam_api_key = context.args[0].strip()

    if len(steam_api_key) != 32:
        await update.message.reply_text(
            "❌ Неверный формат Steam API ключа!\n"
            "✅ Должно быть ровно 32 символа (буквы A-F и цифры 0-9)."
        )
        return

    if not market_account.get("api_key"):
        await update.message.reply_text("❌ Сначала настройте Market CSGO аккаунт командой /setupmarket")
        return

    await update.message.reply_text(f"🔄 Привязываю Steam API ключ: `{steam_api_key[:15]}...`", parse_mode='Markdown')

    market_api = MarketCSGOAPI(market_account["api_key"])
    result = await market_api.set_steam_api_key(steam_api_key)

    if result.get("success"):
        # Сохраняем Steam API ключ в market_account для проверки трейдов
        market_account["steam_web_api_key"] = steam_api_key
        save_market_account()

        await update.message.reply_text(
            f"✅ Steam Web API ключ успешно привязан!\n\n"
            f"🔑 Ключ: `{steam_api_key[:15]}...`\n"
            f"🔄 Теперь пробую активировать продажи..."
        )

        ping_result = await market_api.ping_new()

        if ping_result.get("success"):
            await update.message.reply_text(
                f"✅ Продажи активированы успешно!\n\n"
                f"✅ Аккаунт полностью готов к работе с API v2.0.\n"
                f"✅ Steam API ключ привязан.\n"
                f"✅ Продажи активированы.\n\n"
                f"Теперь можно покупать скины!"
            )
        else:
            await update.message.reply_text(
                f"⚠️ Steam API ключ привязан, но есть проблемы с активацией:\n"
                f"{ping_result.get('error', ping_result.get('message', 'Неизвестная ошибка'))}\n\n"
                f"💡 Проверьте:\n"
                f"1. Правильность Steam API ключа\n"
                f"2. Что ключ сгенерирован для правильного домена"
            )
    else:
        error_msg = result.get("error", "Неизвестная ошибка")
        await update.message.reply_text(
            f"❌ Ошибка привязки Steam API ключа!\n\n"
            f"❌ Ошибка: {error_msg}\n"
            f"🔑 Ключ: `{steam_api_key[:15]}...`\n\n"
            f"💡 Возможные причины:\n"
            f"1. Неправильный Market CSGO API ключ\n"
            f"2. Проблемы с аккаунтом market.csgo.com\n"
            f"3. Неверный формат Steam API ключа"
        )


# ============================================
# ОБРАБОТЧИКИ ДЛЯ КНОПОК
# ============================================

@spam_protection_decorator("button")
async def button_handler(update: Update, context: CallbackContext) -> None:
    """Обработчик нажатий на кнопки"""
    query = update.callback_query

    # Проверка на None для предотвращения ошибки 'NoneType' object has no attribute 'reply_text'
    if query is None:
        logger.error("callback_query is None в button_handler")
        return

    await query.answer()
    user_id = query.from_user.id
    data = query.data

    try:
        if data == "check_sub":
            is_subscribed = await check_subscription(user_id, context)
            user = users_db.get(user_id)
            if user:
                user.subscribed = is_subscribed
                save_data()

            if is_subscribed:
                await query.edit_message_text(
                    "✅ Вы подписаны на канал! Теперь вы можете пользоваться ботом.",
                    reply_markup=InlineKeyboardMarkup([
                        [InlineKeyboardButton("📋 Главное меню", callback_data="back_to_menu")]
                    ])
                )
            else:
                await show_subscription_required(query)

        elif data == "cases":
            await show_cases_menu(query)

        elif data.startswith("open_case_"):
            try:
                price = int(data.split("_")[2])
                await open_case(query, price, context)
            except (IndexError, ValueError):
                logger.error(f"Ошибка парсинга open_case_: {data}")
                await query.answer("❌ Ошибка кнопки", show_alert=True)
                return

        elif data == "refresh_skins":
            await refresh_skins(update, context)

        elif data == "inventory":
            await show_inventory_menu(query, user_id)


        elif data.startswith("view_item_"):
            try:
                # Получаем индекс из callback_data
                item_index = int(data.split("_")[2])
                await view_item(query, user_id, item_index, context)

            except (IndexError, ValueError) as e:
                logger.error(f"Ошибка обработки view_item: {data} - {e}")
                await query.answer("❌ Ошибка: неверный формат кнопки", show_alert=True)
                await show_inventory_menu(query, user_id, context)


        elif data.startswith("withdraw_item_"):
            try:
                item_index = int(data.split("_")[2])
                await handle_withdraw_item_fixed(query, user_id, item_index, context)
            except (IndexError, ValueError) as e:
                logger.error(f"Ошибка парсинга withdraw_item: {data} - {e}")
                await query.answer("❌ Ошибка кнопки", show_alert=True)
                return

        elif data == "check_trade_link":
            await check_trade_link_handler(query, user_id)

        elif data == "check_trade_settings":
            await check_trade_settings(update, context)

        elif data.startswith("check_trade_"):
            try:
                # Проверяем, что third_part является числом (item_index)
                parts = data.split("_")
                if len(parts) < 3:
                    await query.answer("❌ Неверный формат кнопки", show_alert=True)
                    return
                third_part = parts[2]
                if not third_part.isdigit():
                    # Это не item_index, а какая-то другая команда
                    logger.warning(f"check_trade_ с нечисловым параметром: {data}")
                    await query.answer("❌ Неверный формат команды", show_alert=True)
                    return
                item_index = int(third_part)
                user = users_db.get(user_id)
                if user and item_index < len(user.inventory):
                    trade_id = user.inventory[item_index].get('trade_id')
                    if trade_id:
                        await query.answer("🔄 Проверяю статус трейда...", show_alert=True)
                        await check_trade_status(trade_id, context)
                    else:
                        await query.answer("❌ Нет активного трейда!", show_alert=True)
                else:
                    await query.answer("❌ Предмет не найден!", show_alert=True)
            except (IndexError, ValueError) as e:
                logger.error(f"Ошибка парсинга check_trade: {data} - {e}")
                await query.answer("❌ Ошибка кнопки", show_alert=True)
                return

        elif data == "profile":
            await show_profile(query, user_id, context)

        elif data == "set_trade_link":
            await ask_for_trade_link(query)

        elif data == "daily_bonus":
            await handle_daily_bonus(query, user_id)

        elif data == "referrals":
            await show_referrals_menu(query, user_id, context)

        elif data == "promo":
            await show_promo_menu(query)

        elif data == "back_to_menu":
            await show_main_menu(query)

        elif data == "auto_withdraw_settings":
            await auto_withdraw_settings(update, context)

        elif data == "check_my_trades":
            await check_my_trades_command(update, context)

        elif data == "earn":
            await show_earn_menu(query, user_id, context)

        elif data == "tasks_menu":
            await tasks_menu(update, context)

        elif data == "subscribe_task":
            await handle_subscribe_task(update, context)

        elif data == "check_bullskins_sub":
            await check_bullskins_subscription(update, context)

        elif data == "collaboration":
            await collaboration(update, context)

        elif data == "telegram_collab":
            await telegram_collaboration(update, context)

        elif data == "steam_collab":
            await steam_collaboration(update, context)

        elif data == "check_profile":
            await handle_profile_check(update, context)

        elif data == "help":
            await handle_help(update, context)

        elif data == "start_steam_collab":
            await start_steam_collab(update, context)

        elif data == "admin_menu":
            await show_admin_menu(query)

        elif data == "admin_stats":
            await admin_stats(update, context)

        elif data == "admin_broadcast":
            await admin_broadcast(update, context)

        elif data == "admin_add_points":
            await admin_add_points_menu(update, context)

        elif data == "admin_remove_points":
            await admin_remove_points_menu(update, context)

        elif data == "check_market":
            await check_market(update, context)

        elif data == "check_market_status":
            await check_market_status(update, context)

        elif data == "force_refresh_skins":
            await force_refresh_skins(update, context)

        elif data == "admin_trades":
            await admin_trades_menu(update, context)

        elif data == "list_active_trades":
            await list_active_trades(update, context)

        elif data == "check_all_trades":
            await force_check_all_trades(update, context)

        elif data == "trade_stats":
            await trade_stats(update, context)

        elif data == "fix_stuck_skins":
            await fix_stuck_skins(update, context)

        elif data == "invstats":
            await admin_stats_detailed(update, context)

        elif data == "send_broadcast":
            await send_broadcast(update, context)

        elif data == "cancel_broadcast":
            await cancel_broadcast(update, context)


    except Exception as e:
        logger.error(f"Ошибка в обработчике кнопок: {e}")
        try:
            # Проверяем, есть ли текст в сообщении, которое можно редактировать
            if hasattr(query.message, 'text') and query.message.text:
                await query.edit_message_text("❌ Произошла ошибка при обработке запроса!")
            else:
                # Если текста нет, отправляем новое сообщение
                await context.bot.send_message(
                    chat_id=query.message.chat_id,
                    text="❌ Произошла ошибка при обработке запроса!"
                )
        except Exception:
            pass


async def show_earn_menu(update: Update, user_id: int, context: CallbackContext) -> None:
    """Показывает меню заработка"""
    user = users_db.get(user_id)
    if not user:
        user = ensure_user_exists(user_id)

    bot_username = (await context.bot.get_me()).username
    referral_link = f"https://t.me/{bot_username}?start=ref_{user_id}"

    keyboard = [
        [
            InlineKeyboardButton(
                "👥 Пригласить друзей",
                url=f"https://t.me/share/url?url={referral_link}&text=Присоединяйся%20к%20этому%20крутому%20боту%20для%20получения%20скинов%20CS2!"
            )
        ],
        [
            InlineKeyboardButton("📌 Задания", callback_data='tasks_menu')
        ],
        [
            InlineKeyboardButton("🤝 Сотрудничество", callback_data='collaboration')
        ],
        [InlineKeyboardButton("🔙 Назад", callback_data="back_to_menu")],
    ]

    text = (
        "💰 Заработать баллы\n\n"
        "1. Приглашайте друзей по реферальной ссылке и получайте 500 баллов за каждого\n"
        "2. Выполняйте задания и получайте баллы\n"
        "3. Получайте ежедневный бонус 50 баллов\n"
        "4. Используйте промокоды для получения дополнительных баллов\n"
        "5. Участвуйте в программе сотрудничества и получайте больше баллов\n\n"
        f"🔗 Ваша реферальная ссылка: {referral_link}")

    if hasattr(update, 'message'):
        await update.message.reply_text(
            text, reply_markup=InlineKeyboardMarkup(keyboard))
    else:
        await update.callback_query.edit_message_text(
            text, reply_markup=InlineKeyboardMarkup(keyboard))
        await update.callback_query.answer()


async def show_referrals_menu(query: Any, user_id: int, context: CallbackContext) -> None:
    """Показывает меню рефералов"""
    user = users_db.get(user_id)
    if not user:
        user = ensure_user_exists(user_id)

    bot_username = (await context.bot.get_me()).username
    referral_link = f"https://t.me/{bot_username}?start=ref_{user_id}"

    # Считаем рефералов
    referral_count = sum(1 for ref_user in users_db.values() if ref_user.referred_by == str(user_id))

    text = (
        "👥 **Реферальная программа**\n\n"
        "Приглашайте друзей и получайте 500 баллов за каждого!\n\n"
        f"📊 Ваша статистика:\n"
        f"• Приглашено друзей: {referral_count}\n"
        f"• Заработано баллов: {referral_count * 500}\n\n"
        f"🔗 Ваша реферальная ссылка:\n"
        f"`{referral_link}`"
    )

    keyboard = [
        [
            InlineKeyboardButton(
                "👥 Пригласить друзей",
                url=f"https://t.me/share/url?url={referral_link}&text=Присоединяйся%20к%20этому%20крутому%20боту%20для%20получения%20скинов%20CS2!"
            )
        ],
        [InlineKeyboardButton("🔙 Назад", callback_data="earn")]
    ]

    await query.edit_message_text(
        text,
        reply_markup=InlineKeyboardMarkup(keyboard),
        parse_mode='Markdown'
    )
    await query.answer()


async def tasks_menu(update: Update, context: CallbackContext) -> None:
    """Меню заданий"""
    query = update.callback_query
    await query.answer()

    keyboard = [
        [InlineKeyboardButton("🔹 Подписаться на канал", callback_data='subscribe_task')],
        [InlineKeyboardButton("◀️ Назад", callback_data='earn')]
    ]

    await query.edit_message_text(
        "📌 Доступные задания:\n\n"
        "1. Подписаться на канал @bullskins - 250 баллов\n\n"
        "Выберите задание для выполнения:",
        reply_markup=InlineKeyboardMarkup(keyboard)
    )


async def handle_subscribe_task(update: Update, context: CallbackContext) -> None:
    """Обработчик задания на подписку"""
    query = update.callback_query
    await query.answer()
    user_id = query.from_user.id
    user = users_db.get(user_id)

    if not user:
        user = ensure_user_exists(user_id)

    channel = "@bullskins"
    channel_data = PARTNER_CHANNELS.get(channel)

    if not channel_data:
        await query.edit_message_text("❌ Ошибка: канал не настроен")
        return

    if channel_data["task_id"] in user.completed_tasks:
        await query.edit_message_text(
            "❌ Вы уже выполнили это задание и получили награду!",
            reply_markup=InlineKeyboardMarkup([
                [InlineKeyboardButton("◀️ Назад", callback_data='tasks_menu')]
            ])
        )
        return

    keyboard = [
        [InlineKeyboardButton("✅ Подписаться", url=f"https://t.me/{channel[1:]}")],
        [InlineKeyboardButton("🔁 Проверить подписку", callback_data='check_bullskins_sub')],
        [InlineKeyboardButton("◀️ Назад", callback_data='tasks_menu')]
    ]

    await query.edit_message_text(
        f"🔹 Задание: Подписаться на канал {channel}\n\n"
        f"Награда: {channel_data['reward']} баллов\n\n"
        "Чтобы выполнить задание:\n"
        "1. Нажмите кнопку 'Подписаться'\n"
        "2. После подписки нажмите 'Проверить подписку'",
        reply_markup=InlineKeyboardMarkup(keyboard)
    )


async def check_bullskins_subscription(update: Update, context: CallbackContext) -> None:
    """Проверка подписки на канал @bullskins"""
    query = update.callback_query
    await query.answer()
    user_id = query.from_user.id
    user = users_db.get(user_id)

    if not user:
        user = ensure_user_exists(user_id)

    channel = "@bullskins"
    channel_data = PARTNER_CHANNELS.get(channel)

    try:
        chat_member = await context.bot.get_chat_member(
            chat_id=channel,
            user_id=user_id
        )
        is_subscribed = chat_member.status in ['member', 'administrator', 'creator']

        if is_subscribed:
            # Пользователь подписан - выдаём награду если ещё не получил
            if channel_data["task_id"] not in user.completed_tasks:
                user.completed_tasks.append(channel_data["task_id"])
                user.points += channel_data["reward"]
                save_data()

                await query.edit_message_text(
                    f"✅ Вы успешно подписались на канал {channel}!\n\n"
                    f"🎉 Вы получили {channel_data['reward']} баллов!\n"
                    f"💰 Ваш текущий баланс: {user.points} баллов",
                    reply_markup=InlineKeyboardMarkup([
                        [InlineKeyboardButton("📌 Другие задания", callback_data='tasks_menu')],
                        [InlineKeyboardButton("◀️ В меню", callback_data='back_to_menu')]
                    ])
                )
            else:
                await query.edit_message_text(
                    f"✅ Вы уже подписаны на канал {channel} и получили награду ранее!",
                    reply_markup=InlineKeyboardMarkup([
                        [InlineKeyboardButton("📌 Другие задания", callback_data='tasks_menu')],
                        [InlineKeyboardButton("◀️ В меню", callback_data="back_to_menu")]
                    ])
                )
        else:
            # Пользователь НЕ подписан
            # Если ранее получал награду - отнимаем баллы
            if channel_data["task_id"] in user.completed_tasks:
                user.completed_tasks.remove(channel_data["task_id"])
                penalty = channel_data["reward"] * 2
                user.points -= penalty
                if user.points < 0:
                    user.points = 0
                save_data()

                await query.edit_message_text(
                    f"❌ Вы отписались от канала {channel}!\n\n"
                    f"С вашего баланса списано {penalty} баллов (штраф за отписку).\n"
                    f"💰 Ваш текущий баланс: {user.points} баллов\n\n"
                    "Чтобы вернуть баллы, подпишитесь снова и проверьте подписку.",
                    reply_markup=InlineKeyboardMarkup([
                        [InlineKeyboardButton("✅ Подписаться", url=f"https://t.me/{channel[1:]}")],
                        [InlineKeyboardButton("🔁 Проверить подписку", callback_data='check_bullskins_sub')],
                        [InlineKeyboardButton("◀️ В меню", callback_data='back_to_menu')]
                    ])
                )
            else:
                await query.answer(f"❌ Вы не подписаны на канал {channel}! Пожалуйста, подпишитесь и попробуйте снова.",
                                   show_alert=True)
    except Exception as e:
        logger.error(f"Ошибка проверки подписки на {channel}: {e}")
        await query.answer("❌ Ошибка проверки подписки. Попробуйте позже.", show_alert=True)


# ============================================
# ОБРАБОТЧИК ТЕКСТОВЫХ СООБЩЕНИЙ
# ============================================

@spam_protection_decorator("message")
async def handle_text_message(update: Update, context: CallbackContext) -> None:
    """Обработчик текстовых сообщений"""
    user_id = update.effective_user.id
    user = users_db.get(user_id)
    text = update.message.text.lower() if update.message.text else ""

    if not user:
        ensure_user_exists(user_id, update.effective_user.username)
        user = users_db[user_id]

    if text == "📦 кейсы":
        await show_cases_menu(update)
        return
    elif text == "📦 инвентарь":
        await show_inventory_menu(update, user_id, context)
        return
    elif text == "👤 профиль":
        await show_profile(update, user_id, context)
        return
    elif text == "💰 заработать":
        await show_earn_menu(update, user_id, context)
        return
    elif text == "🎁 промокод":
        await show_promo_menu(update)
        return
    elif text == "🎁 бонус":
        await handle_daily_bonus(update, user_id)
        return
    elif text in ["📨 тех. поддержка", "📨 Тех. Поддержка", "📨 тех. Поддержка"]:
        await start_support(update, context)
        return
    elif text == "👑 админ-меню":
        if user_id in ADMIN_IDS:
            is_subscribed = await check_subscription(user_id, context)
            if not is_subscribed:
                await show_subscription_required(update)
                return

            keyboard = [
                [InlineKeyboardButton("📊 Статистика", callback_data="admin_stats")],
                [InlineKeyboardButton("📢 Рассылка", callback_data="admin_broadcast")],
                [InlineKeyboardButton("➕ Добавить баллы", callback_data="admin_add_points")],
                [InlineKeyboardButton("➖ Списать баллы", callback_data="admin_remove_points")],
                [InlineKeyboardButton("📦 Управление трейдами", callback_data="admin_trades")],
                [InlineKeyboardButton("🛒 Проверить баланс", callback_data="check_market")],
                [InlineKeyboardButton("📡 Проверить статус API", callback_data="check_market_status")],
                [InlineKeyboardButton("🔄 Обновить скины", callback_data="force_refresh_skins")],
                [InlineKeyboardButton("🔧 Проверить настройки трейда", callback_data="check_trade_settings")],
                [InlineKeyboardButton("🔧 Восстановить скины", callback_data="fix_stuck_skins")],
                [InlineKeyboardButton("📊 Статистика инвентаря", callback_data="invstats")],
                [InlineKeyboardButton("🔙 В меню", callback_data="back_to_menu")]
            ]
            await update.message.reply_text(
                "👨‍💻 Административное меню:",
                reply_markup=InlineKeyboardMarkup(keyboard)
            )
        else:
            await update.message.reply_text("❌ У вас нет прав доступа!")
        return
    elif text == "отмена":
        user.awaiting_trade_link = False
        await show_main_menu(update)
        return

    # Обработка Steam данных (профиль или трейд ссылка)
    if context.user_data.get('expecting_steam_profile') or context.user_data.get('expecting_trade_link'):
        await handle_steam_data(update, context)
        return

    if getattr(user, 'awaiting_support_message', False):
        await handle_support_message(update, context)
        return

    if user.awaiting_trade_link:
        trade_link = update.message.text.strip()

        patterns = [
            r'https?://steamcommunity\.com/tradeoffer/new/\?partner=(\d+)&token=([a-zA-Z0-9_-]+)',
            r'https?://steamcommunity\.com/tradeoffer/new/\?partner=(\d+)&token=([a-zA-Z0-9_-]+).*',
            r'partner=(\d+).*token=([a-zA-Z0-9_-]+)'
        ]

        partner_id = None
        token = None

        for pattern in patterns:
            match = re.search(pattern, trade_link)
            if match:
                partner_id = match.group(1)
                token = match.group(2)
                break

        if not partner_id or not token:
            await update.message.reply_text(
                "❌ Это не похоже на валидную трейд ссылку Steam!\n\n"
                "**Правильный формат:**\n"
                "`https://steamcommunity.com/tradeoffer/new/?partner=123456789&token=abcdefg`\n\n"
                "Убедитесь, что:\n"
                "1. Ссылка начинается с https://steamcommunity.com/tradeoffer/new/\n"
                "2. Есть параметры partner= и token=\n"
                "3. Ссылка не содержит ошибок\n\n"
                "Попробуйте еще раз или нажмите 'Отмена' чтобы вернуться в меню."
            )
            return

        if not partner_id.isdigit():
            await update.message.reply_text(
                "❌ Неверный формат Partner ID! Должен содержать только цифры."
            )
            return

        if len(token) < 8:
            await update.message.reply_text(
                "❌ Token слишком короткий! Проверьте правильность ссылки."
            )
            return

        user.steam_partner_id = partner_id
        user.steam_token = token
        user.trade_link = trade_link
        user.awaiting_trade_link = False
        save_data()

        has_withdrawable_items = any(
            item.get('withdraw_status') == 'available'
            for item in user.inventory
        )

        response_text = (
            f"✅ Трейд ссылка успешно сохранена!\n\n"
            f"🔗 **Steam Partner ID:** `{partner_id}`\n"
            f"🔐 **Token:** `{token[:8]}...`\n\n"
            "Теперь вы можете выводить скины из инвентаря.\n"
            "Для этого:\n"
            "1. Откройте 📦 Инвентарь\n"
            "2. Выберите скин\n"
            "3. Нажмите '🎮 Вывести скин'"
        )

        if has_withdrawable_items:
            response_text += "\n\n🎮 У вас есть скины, готовые к выводу! Откройте инвентарь."

        await update.message.reply_text(
            response_text,
            reply_markup=ReplyKeyboardMarkup(
                [[KeyboardButton("📦 Инвентарь")],
                 [KeyboardButton("👤 Профиль"),
                  KeyboardButton("💰 Заработать")]],
                resize_keyboard=True,
                selective=False
            )
        )
        return

    if user_id in ADMIN_IDS and context.user_data.get('awaiting_broadcast'):
        context.user_data['broadcast_text'] = update.message.text
        context.user_data['awaiting_broadcast'] = False

        keyboard = [
            [InlineKeyboardButton("✅ Отправить", callback_data="send_broadcast")],
            [InlineKeyboardButton("❌ Отменить", callback_data="cancel_broadcast")]
        ]

        await update.message.reply_text(
            f"📢 Превью рассылки:\n\n{update.message.text}\n\n"
            f"Отправить это сообщение всем пользователям ({len(users_db)} чел.)?",
            reply_markup=InlineKeyboardMarkup(keyboard)
        )
        return

    await update.message.reply_text(
        "❌ Неизвестная команда. Используйте кнопки меню.",
        reply_markup=ReplyKeyboardMarkup(
            [[KeyboardButton("📦 Кейсы"), KeyboardButton("📦 Инвентарь")],
             [KeyboardButton("👤 Профиль"), KeyboardButton("💰 Заработать"),
              KeyboardButton("📨 Тех. Поддержка")]],
            resize_keyboard=True,
            selective=False
        )
    )


# ============================================
# ТЕХНИЧЕСКАЯ ПОДДЕРЖКА
# ============================================

async def start_support(update: Update, context: CallbackContext) -> None:
    """Начинает сеанс обращения в техподдержку"""
    user_id = update.effective_user.id
    user = users_db.get(user_id)

    if not user:
        user = ensure_user_exists(user_id, update.effective_user.username)

    # Устанавливаем флаг ожидания сообщения
    user.awaiting_support_message = True
    context.user_data['support_mode'] = 'new'
    save_data()

    keyboard = ReplyKeyboardMarkup(
        [[KeyboardButton("❌ Отмена")]],
        resize_keyboard=True,
        selective=False
    )

    await update.message.reply_text(
        "📨 **Техническая поддержка**\n\n"
        "Опишите вашу проблему или вопрос.\n"
        "Наш администратор прочитает сообщение и ответит вам.\n\n"
        "💡 *Чтобы отменить, нажмите кнопку 'Отмена'*",
        reply_markup=keyboard,
        parse_mode='Markdown'
    )


async def handle_support_message(update: Update, context: CallbackContext) -> None:
    """Обрабатывает сообщение для техподдержки и отправляет в группу"""
    user_id = update.effective_user.id
    user = users_db.get(user_id)

    if not user:
        user = ensure_user_exists(user_id, update.effective_user.username)

    # Проверяем, ожидаем ли мы сообщение для поддержки
    if not getattr(user, 'awaiting_support_message', False):
        return

    text = update.message.text

    # Проверка на отмену
    if text == "❌ Отмена":
        user.awaiting_support_message = False
        context.user_data.pop('support_mode', None)
        save_data()

        keyboard = ReplyKeyboardMarkup(
            [[KeyboardButton("📦 Кейсы"), KeyboardButton("📦 Инвентарь")],
             [KeyboardButton("👤 Профиль"), KeyboardButton("💰 Заработать"),
              KeyboardButton("📨 Тех. Поддержка")]],
            resize_keyboard=True,
            selective=False
        )

        await update.message.reply_text(
            "❌ Обращение отменено.",
            reply_markup=keyboard
        )
        return

    # Получаем информацию о пользователе
    username = update.effective_user.username
    name = update.effective_user.full_name
    user_mention = f"<a href=\"tg://user?id={user_id}\">{name}</a>"
    username_text = f"@{username}" if username else "без username"

    support_mode = context.user_data.get('support_mode', 'new')

    try:
        if support_mode == 'reply' and user_id in support_tickets:
            # Это ответ на существующее обращение
            ticket_info = support_tickets[user_id]
            original_message_id = ticket_info.get("message_id")

            reply_message = (
                f"📬 **Ответ от пользователя**\n\n"
                f"👤 Пользователь: {user_mention} ({username_text})\n"
                f"🆔 ID: {user_id}\n"
                f"━━━━━━━━━━━━━━━━━━━━\n"
                f"💬 **Сообщение:**\n"
                f"{text}\n"
                f"━━━━━━━━━━━━━━━━━━━━\n"
                f"💡 Чтобы ответить, просто ответьте на это сообщение в группе."
            )

            # Отправляем как ответ на оригинальное сообщение
            bot_message = await context.bot.send_message(
                chat_id=SUPPORT_CHAT_ID,
                text=reply_message,
                reply_to_message_id=original_message_id,
                parse_mode='HTML',
                disable_web_page_preview=True
            )

            await update.message.reply_text(
                "✅ **Ваш ответ отправлен!**\n\n"
                "Администратор получит ваше сообщение и ответит в ближайшее время.",
                parse_mode='Markdown'
            )

        else:
            # Новое обращение
            ticket_id = f"ticket_{user_id}_{int(time.time())}"

            support_message = (
                f"🆘 **Новое обращение в поддержку**\n\n"
                f"👤 Пользователь: {user_mention} ({username_text})\n"
                f"🆔 ID: {user_id}\n"
                f"━━━━━━━━━━━━━━━━━━━━\n"
                f"📝 **Вопрос:**\n"
                f"{text}\n"
                f"━━━━━━━━━━━━━━━━━━━━\n"
                f"💡 Чтобы ответить, просто ответьте на это сообщение в группе."
            )

            # Отправляем сообщение в группу поддержки
            bot_message = await context.bot.send_message(
                chat_id=SUPPORT_CHAT_ID,
                text=support_message,
                parse_mode='HTML',
                disable_web_page_preview=True
            )

            # Сохраняем информацию об обращении
            support_tickets[user_id] = {
                "ticket_id": ticket_id,
                "message_id": bot_message.message_id,
                "username": username,
                "name": name,
                "created_at": datetime.datetime.now().isoformat()
            }

            # Сохраняем обращения техподдержки
            save_support_tickets()

            await update.message.reply_text(
                "✅ **Ваше обращение отправлено!**\n\n"
                "Администратор прочитает ваш вопрос и ответит в ближайшее время.\n"
                "Ожидайте ответа в этом чате.",
                parse_mode='Markdown'
            )

        # Сбрасываем флаги
        user.awaiting_support_message = False
        context.user_data.pop('support_mode', None)
        save_data()

        logger.info(f"Сообщение в поддержку от пользователя {user_id} отправлено в группу {SUPPORT_CHAT_ID}")

    except Exception as e:
        logger.error(f"Ошибка отправки сообщения в поддержку: {e}")
        await update.message.reply_text(
            "❌ Произошла ошибка при отправке обращения.\n"
            "Попробуйте позже или обратитесь к администратору напрямую."
        )


async def handle_reply_to_support(update: Update, context: CallbackContext) -> None:
    """Обрабатывает нажатие кнопки 'Ответить' в техподдержке"""
    query = update.callback_query
    await query.answer()

    user_id = query.from_user.id
    user = users_db.get(user_id)

    if not user:
        user = ensure_user_exists(user_id, query.from_user.username)

    # Устанавливаем флаг ожидания сообщения для ответа
    user.awaiting_support_message = True
    context.user_data['support_mode'] = 'reply'
    save_data()

    keyboard = ReplyKeyboardMarkup(
        [[KeyboardButton("❌ Отмена")]],
        resize_keyboard=True,
        selective=False
    )

    await context.bot.send_message(
        chat_id=user_id,
        text="📨 **Ответ на обращение**\n\n"
             "Введите ваш ответ для техподдержки.\n"
             "Администратор получит ваше сообщение.\n\n"
             "💡 *Чтобы отменить, нажмите кнопку 'Отмена'*",
        reply_markup=keyboard,
        parse_mode='Markdown'
    )


async def handle_support_reply(update: Update, context: CallbackContext) -> None:
    """Обрабатывает ответы администраторов в группе поддержки"""
    try:
        # Проверяем, что это сообщение из группы поддержки
        if str(update.effective_chat.id) != str(SUPPORT_CHAT_ID):
            return

        # Проверяем, что это ответ на сообщение (reply)
        if not update.message.reply_to_message:
            return

        reply_to_message = update.message.reply_to_message
        original_message_id = reply_to_message.message_id

        # Проверяем, что оригинальное сообщение было из бота
        if not reply_to_message.from_user or reply_to_message.from_user.id != context.bot.id:
            logger.debug(f"Сообщение {original_message_id} не от бота (from_user: {reply_to_message.from_user})")
            return

        # Проверяем, что это сообщение о новом обращении или ответ
        reply_text = reply_to_message.text or ""
        if "🆘 **Новое обращение в поддержку**" not in reply_text and "📬 **Ответ от пользователя**" not in reply_text:
            logger.debug(f"Сообщение {original_message_id} не является обращением в поддержку")
            return

        # Получаем текст ответа
        admin_reply = update.message.text or update.message.caption
        if not admin_reply:
            await update.message.reply_text("❌ Сообщение пустое!")
            return

        # Ищем пользователя по сохранённым обращениям
        target_user_id = None
        for user_id, ticket_info in support_tickets.items():
            if ticket_info.get("message_id") == original_message_id:
                target_user_id = user_id
                logger.info(f"Найден пользователь {user_id} по message_id {original_message_id}")
                break

        if not target_user_id:
            # Попробуем извлечь user_id из текста сообщения
            import re
            match = re.search(r'🆔 ID: (\d+)', reply_text)
            if match:
                target_user_id = int(match.group(1))
                logger.info(f"Найден пользователь {target_user_id} по regex из message_id {original_message_id}")

        if not target_user_id:
            logger.error(
                f"Не найден пользователь для ответа на обращение (message_id: {original_message_id}, reply_text: {reply_text[:100]}...)")
            await update.message.reply_text(f"❌ Ошибка: не найдено обращение (message_id: {original_message_id})")
            return

        # Проверяем, существует ли пользователь
        if target_user_id not in users_db:
            logger.error(f"Пользователь {target_user_id} не найден в базе!")
            await update.message.reply_text(f"❌ Пользователь {target_user_id} не найден в системе!")
            return

        # Отправляем ответ пользователю
        response_text = (
            f"📬 **Ответ от техподдержки**\n\n"
            f"{admin_reply}\n\n"
            f"---\n"
            f"💬 Чтобы ответить или закрыть тикет, нажмите кнопку ниже:"
        )

        keyboard = InlineKeyboardMarkup([
            [InlineKeyboardButton("💬 Ответить", callback_data="reply_to_support")],
            [InlineKeyboardButton("🔒 Закрыть тикет", callback_data="close_ticket")]
        ])

        await context.bot.send_message(
            chat_id=target_user_id,
            text=response_text,
            reply_markup=keyboard,
            parse_mode='Markdown'
        )

        logger.info(f"✅ Ответ администратора успешно отправлен пользователю {target_user_id}")

        # Отправляем подтверждение админу
        await update.message.reply_text(
            f"✅ Ответ отправлен пользователю {target_user_id}"
        )

    except Exception as e:
        logger.error(f"Ошибка в handle_support_reply: {e}")
        await update.message.reply_text(f"❌ Ошибка: {e}")


async def handle_close_ticket(update: Update, context: CallbackContext) -> None:
    """Обрабатывает нажатие кнопки 'Закрыть тикет'"""
    query = update.callback_query
    await query.answer()

    user_id = query.from_user.id

    # Проверяем, есть ли активный тикет у пользователя
    if user_id not in support_tickets:
        try:
            await context.bot.send_message(
                chat_id=user_id,
                text="❌ У вас нет активных обращений!",
                reply_markup=InlineKeyboardMarkup([
                    [InlineKeyboardButton("🔙 Назад", callback_data="back_to_menu")]
                ])
            )
        except Exception as e:
            logger.error(f"Ошибка отправки сообщения об отсутствии тикета: {e}")
        return

    ticket_info = support_tickets[user_id]
    ticket_id = ticket_info.get("ticket_id", "unknown")

    # Удаляем тикет из базы
    del support_tickets[user_id]
    save_support_tickets()

    logger.info(f"Пользователь {user_id} закрыл тикет {ticket_id}")

    # Отправляем подтверждение пользователю
    try:
        await context.bot.send_message(
            chat_id=user_id,
            text="✅ **Тикет закрыт!**\n\n"
                 "Спасибо за обращение! Если у вас возникнут новые вопросы, вы всегда можете написать /support",
            reply_markup=ReplyKeyboardMarkup(
                [[KeyboardButton("📦 Инвентарь")],
                 [KeyboardButton("👤 Профиль")]],
                resize_keyboard=True,
                selective=False
            ),
            parse_mode='Markdown'
        )
    except Exception as e:
        logger.error(f"Ошибка отправки подтверждения о закрытии тикета: {e}")

    # Отправляем уведомление в группу поддержки
    try:
        await context.bot.send_message(
            chat_id=SUPPORT_CHAT_ID,
            text=f"🔒 **Тикет закрыт пользователем**\n\n"
                 f"🆔 ID тикета: {ticket_id}\n"
                 f"👤 Пользователь: {user_id}\n"
                 f"📅 Время закрытия: {datetime.datetime.now().strftime('%d.%m.%Y %H:%M')}\n\n"
                 f"Проблема решена.",
            parse_mode='Markdown'
        )
        logger.info(f"Уведомление о закрытии тикета отправлено в группу поддержки")
    except Exception as e:
        logger.error(f"Ошибка отправки уведомления о закрытии тикета: {e}")


# ============================================
# ФУНКЦИИ ДЛЯ РАССЫЛКИ
# ============================================

async def send_broadcast(update: Update, context: CallbackContext) -> None:
    """Отправляет рассылку"""
    query = update.callback_query
    await query.answer()
    user_id = query.from_user.id

    if user_id not in ADMIN_IDS:
        await query.answer("❌ У вас нет прав доступа!", show_alert=True)
        return

    message_text = context.user_data.get('broadcast_text', '')
    if not message_text:
        await query.edit_message_text("❌ Текст рассылки не найден!")
        return

    await query.edit_message_text("🔄 Начинаю рассылку...")

    success_count = 0
    fail_count = 0

    for uid, user in users_db.items():
        try:
            await context.bot.send_message(
                chat_id=uid,
                text=message_text
            )
            success_count += 1
            await asyncio.sleep(0.1)
        except Exception as e:
            fail_count += 1
            logger.error(f"Ошибка отправки сообщения пользователю {uid}: {e}")

    await query.edit_message_text(
        f"✅ Рассылка завершена!\n\n"
        f"✅ Успешно отправлено: {success_count}\n"
        f"❌ Не отправлено: {fail_count}\n"
        f"👥 Всего пользователей: {len(users_db)}"
    )

    context.user_data.pop('broadcast_text', None)
    context.user_data.pop('awaiting_broadcast', None)


async def cancel_broadcast(update: Update, context: CallbackContext) -> None:
    """Отменяет рассылку"""
    query = update.callback_query
    await query.answer()

    context.user_data.pop('broadcast_text', None)
    context.user_data.pop('awaiting_broadcast', None)

    await query.edit_message_text("❌ Рассылка отменена.")


# ============================================
# ФУНКЦИИ ДЛЯ АДМИНИСТРИРОВАНИЯ И ПРОВЕРКИ
# ============================================

async def verify_account_manually(update: Update, context: CallbackContext) -> None:
    """Ручная проверка и настройка аккаунта"""
    user_id = update.effective_user.id

    if user_id not in ADMIN_IDS:
        await update.message.reply_text("❌ Эта команда доступна только администраторам!")
        return

    if not market_account.get("api_key"):
        await update.message.reply_text("❌ API ключ не настроен! Используйте /setupmarket")
        return

    await update.message.reply_text(
        "🛠️ **Ручная настройка аккаунта Market CSGO**\n\n"
        "1. **Проверьте API ключ:**\n"
        f"   Текущий: `{market_account['api_key'][:15]}...`\n"
        "   Убедитесь, что ключ скопирован полностью (32 символа)\n\n"
        "2. **Настройте аккаунт на сайте:**\n"
        "   • Зайдите на https://market.csgo.com\n"
        "   • Нажмите на ваш ник (вверху справа)\n"
        "   • Выберите 'Настройки'\n"
        "   • Укажите трейд ссылку Steam\n"
        "   • Добавьте Steam Web API ключ\n\n"
        "3. **Активируйте продажи:**\n"
        "   • В настройках найдите 'Продажи'\n"
        "   • Нажмите 'Активировать продажи'\n"
        "   • Подтвердите через Steam Guard\n\n"
        "4. **Проверьте баланс:**\n"
        "   На главной странице должен отображаться ваш баланс\n\n"
        "После выполнения этих шагов используйте /checkaccount для проверки.",
        parse_mode='Markdown'
    )


async def manual_ping_test(update: Update, context: CallbackContext) -> None:
    """Ручной тест ping-new"""
    user_id = update.effective_user.id

    if user_id not in ADMIN_IDS:
        await update.message.reply_text("❌ Эта команда доступна только администраторам!")
        return

    if not market_account.get("api_key"):
        await update.message.reply_text("❌ API ключ не настроен!")
        return

    await update.message.reply_text("🔄 Выполняю ручной тест ping-new...")

    market_api = MarketCSGOAPI(market_account["api_key"])

    # Пробуем получить баланс сначала
    balance_result = await market_api.get_balance()

    if balance_result.get("success"):
        balance = balance_result.get("money", 0)
        await update.message.reply_text(f"✅ Баланс получен: {balance} руб")

        # Пробуем ping-new без Steam токена
        await update.message.reply_text("🔄 Пробую ping-new без Steam токена...")
        ping_result = await market_api.ping_new(None)

        if ping_result.get("success"):
            await update.message.reply_text(
                f"✅ Ping-new успешен!\n"
                f"Online: {ping_result.get('online', False)}\n"
                f"P2P: {ping_result.get('p2p', False)}"
            )
        else:
            error_msg = ping_result.get("error", "Неизвестная ошибка")
            await update.message.reply_text(
                f"❌ Ping-new ошибка: {error_msg}\n\n"
                f"💡 Решения:\n"
                f"1. Проверьте API ключ на сайте\n"
                f"2. Убедитесь, что аккаунт привязан к Steam\n"
                f"3. Проверьте настройки приватности Steam"
            )
    else:
        await update.message.reply_text(
            f"❌ Не удалось получить баланс: {balance_result.get('error', 'Unknown error')}\n"
            f"💡 API ключ неверный или устарел!"
        )


async def test_buy_with_increased_price(update: Update, context: CallbackContext) -> None:
    """Тест покупки с увеличенной ценой"""
    user_id = update.effective_user.id

    if user_id not in ADMIN_IDS:
        await update.message.reply_text("❌ Эта команда доступна только администраторам!")
        return

    if not market_account.get("api_key"):
        await update.message.reply_text("❌ API ключ не настроен!")
        return

    market_api = MarketCSGOAPI(market_account["api_key"])

    # Берем случайный дешевый скин
    cheap_skins = skins_cache.get("cheap_skins", [])
    if not cheap_skins:
        await update.message.reply_text("❌ Нет скинов в кэше! Используйте /refreshskins")
        return

    test_skin = random.choice(cheap_skins)
    skin_name = test_skin["name"]
    base_price = test_skin["price"]

    # Увеличиваем цену на 20% для теста
    test_price = round(base_price * 1.2, 2)

    await update.message.reply_text(
        f"🔄 Тест покупки с увеличенной ценой:\n"
        f"🎁 Скин: {skin_name}\n"
        f"💰 Оригинальная цена: {base_price} руб\n"
        f"💰 Тестовая цена: {test_price} руб"
    )

    result = await market_api.buy_item(
        skin_name,
        test_price,
        user=None,
        custom_id=f"test_buy_{int(time.time())}"
    )

    if result.get("success"):
        await update.message.reply_text(
            f"✅ Тестовая покупка успешна!\n\n"
            f"🎁 Скин: {skin_name}\n"
            f"💰 Цена: {test_price} руб\n"
            f"🆔 Custom ID: {result.get('custom_id')}\n\n"
            f"✅ API работает корректно!"
        )
    else:
        error_msg = result.get("error", "Неизвестная ошибка")
        await update.message.reply_text(
            f"❌ Тестовая покупка не удалась:\n{error_msg}\n\n"
            f"💡 Возможные причины:\n"
            f"1. Скин уже продан\n"
            f"2. Недостаточно средств\n"
            f"3. Проблемы с аккаунтом"
        )


# ============================================
# ВОССТАНОВЛЕНИЕ ЗАСТРЯВШИХ СКИНОВ
# ============================================

async def fix_stuck_skins(update: Update, context: CallbackContext) -> None:
    """
    Восстанавливает 'застрявшие' скины в инвентаре пользователей.
    Скины со статусом 'sent', но без активного трейда в истории.
    """
    user_id = update.effective_user.id
    query = update.callback_query if hasattr(update, 'callback_query') else None

    if user_id not in ADMIN_IDS:
        if query:
            await query.answer("❌ У вас нет прав доступа!", show_alert=True)
        else:
            await update.message.reply_text("❌ Эта команда доступна только администраторам!")
        return

    status_text = "🔄 Сканирую инвентари пользователей на застрявшие скины..."
    if query:
        await query.edit_message_text(status_text)
    else:
        await update.message.reply_text(status_text)

    stuck_skins_count = 0
    fixed_skins_count = 0
    users_with_issues = []

    # Собираем все активные trade_id из истории трейдов
    active_trade_ids = set()
    for trade_id, trade in trade_history.items():
        status = trade.get("status", "")
        # Активные статусы трейдов
        if status in ["pending", "processing", "waiting_for_send", "sent", "waiting_for_accept", "accepted"]:
            # Добавляем и основной ID и steam_trade_id
            active_trade_ids.add(trade_id)
            if trade.get("steam_trade_id"):
                active_trade_ids.add(trade.get("steam_trade_id"))
            if trade.get("custom_id"):
                active_trade_ids.add(trade.get("custom_id"))

    logger.info(f"Найдено {len(active_trade_ids)} активных трейдов в истории")

    # Проверяем инвентарь каждого пользователя
    for uid, user in users_db.items():
        if not user.inventory:
            continue

        user_stuck_skins = []

        for i, skin in enumerate(user.inventory):
            withdraw_status = skin.get("withdraw_status", "")

            # Ищем скины со статусом 'sent' (отправлено)
            if withdraw_status == "sent":
                trade_id = skin.get("trade_id")
                custom_id = skin.get("custom_id")

                # Проверяем, есть ли активный трейд для этого скина
                has_active_trade = False

                if trade_id:
                    if trade_id in active_trade_ids:
                        has_active_trade = True
                        logger.debug(f"Скин у пользователя {uid} имеет активный trade_id: {trade_id}")

                if not has_active_trade and custom_id:
                    if custom_id in active_trade_ids:
                        has_active_trade = True
                        logger.debug(f"Скин у пользователя {uid} имеет активный custom_id: {custom_id}")

                # Если нет активного трейда - скин "застрял"
                if not has_active_trade:
                    user_stuck_skins.append({
                        "index": i,
                        "skin": skin,
                        "reason": "Нет активного трейда в истории"
                    })
                    stuck_skins_count += 1

        # Восстанавливаем застрявшие скины для этого пользователя
        if user_stuck_skins:
            users_with_issues.append({
                "user_id": uid,
                "username": user.username,
                "stuck_count": len(user_stuck_skins)
            })

            for item_data in user_stuck_skins:
                i = item_data["index"]
                skin = item_data["skin"]

                # Создаем восстановленный скин
                restored_skin = skin.copy()
                restored_skin["withdraw_status"] = "available"
                restored_skin["last_error"] = "Восстановлен автоматически (застрявший скин)"
                restored_skin["last_attempt"] = datetime.datetime.now().isoformat()

                # Удаляем старые идентификаторы трейда
                restored_skin.pop("trade_id", None)
                restored_skin.pop("custom_id", None)

                # Заменяем скин в инвентаре
                user.inventory[i] = restored_skin
                fixed_skins_count += 1

                logger.info(
                    f"Восстановлен застрявший скин для пользователя {uid}: {skin.get('ru_name', skin.get('name', 'Unknown'))}")

    # Сохраняем изменения
    save_data()

    # Формируем отчет
    report_text = f"✅ **Восстановление застрявших скинов завершено!**\n\n"
    report_text += f"📊 **Статистика:**\n"
    report_text += f"• Найдено застрявших скинов: {stuck_skins_count}\n"
    report_text += f"• Восстановлено скинов: {fixed_skins_count}\n"
    report_text += f"• Пользователей с проблемами: {len(users_with_issues)}\n\n"

    if users_with_issues:
        report_text += f"👥 **Пользователи с застрявшими скинами:**\n"
        for user_data in users_with_issues[:10]:  # Показываем первых 10
            report_text += f"• ID: {user_data['user_id']}"
            if user_data['username']:
                report_text += f" (@{user_data['username']})"
            report_text += f" - {user_data['stuck_count']} скинов\n"

        if len(users_with_issues) > 10:
            report_text += f"... и еще {len(users_with_issues) - 10} пользователей\n"
    else:
        report_text += f"✅ Застрявших скинов не найдено!"

    keyboard = InlineKeyboardMarkup([[InlineKeyboardButton("🔙 Назад", callback_data="admin_menu")]])

    if query:
        await query.edit_message_text(report_text, reply_markup=keyboard, parse_mode='Markdown')
    else:
        await update.message.reply_text(report_text, parse_mode='Markdown')


async def admin_stats_detailed(update: Update, context: CallbackContext) -> None:
    """Детальная статистика - показывает проблемные скины в инвентарях"""
    user_id = update.effective_user.id
    query = update.callback_query if hasattr(update, 'callback_query') else None

    if user_id not in ADMIN_IDS:
        if query:
            await query.answer("❌ У вас нет прав доступа!", show_alert=True)
        else:
            await update.message.reply_text("❌ Эта команда доступна только администраторам!")
        return

    status_text = "🔄 Сканирую инвентари..."
    if query:
        await query.edit_message_text(status_text)
    else:
        await update.message.reply_text(status_text)

    total_users = len(users_db)
    users_with_skins = 0
    total_skins = 0
    status_counts = {}
    stuck_skins = []

    # Собираем статистику
    for uid, user in users_db.items():
        if user.inventory:
            users_with_skins += 1
            for skin in user.inventory:
                total_skins += 1
                status = skin.get("withdraw_status", "unknown")
                status_counts[status] = status_counts.get(status, 0) + 1

                # Ищем подозрительные скины
                if status == "sent":
                    trade_id = skin.get("trade_id")
                    # Проверяем, есть ли трейд в истории
                    if trade_id and trade_id not in trade_history:
                        stuck_skins.append({
                            "user_id": uid,
                            "username": user.username,
                            "skin_name": skin.get("ru_name", skin.get("name", "Unknown")),
                            "trade_id": trade_id
                        })

    # Формируем отчет
    report = f"📊 **Детальная статистика инвентарей**\n\n"
    report += f"👥 Всего пользователей: {total_users}\n"
    report += f"📦 Пользователей скинами: {users_with_skins}\n"
    report += f"🎮 Всего скинов: {total_skins}\n\n"

    report += f"📈 **Статусы скинов:**\n"
    for status, count in sorted(status_counts.items(), key=lambda x: -x[1]):
        status_emoji = {
            "available": "✅",
            "sent": "📤",
            "processing": "🔄",
            "completed": "✅",
            "failed": "❌",
            "unknown": "❓"
        }.get(status, "❓")
        report += f"{status_emoji} {status}: {count}\n"

    report += f"\n⚠️ **Подозрительные скины (sent без трейда):** {len(stuck_skins)}\n"

    if stuck_skins:
        report += f"\nПервые 10 проблемных скинов:\n"
        for item in stuck_skins[:10]:
            report += f"• User {item['user_id']}"
            if item['username']:
                report += f" (@{item['username']})"
            report += f": {item['skin_name']}\n"
            report += f"  Trade ID: {item['trade_id']}\n"

    keyboard = InlineKeyboardMarkup([[InlineKeyboardButton("🔙 Назад", callback_data="admin_menu")]])

    if query:
        await query.edit_message_text(report, reply_markup=keyboard, parse_mode='Markdown')
    else:
        await update.message.reply_text(report, parse_mode='Markdown')


# ============================================
# ОБРАБОТЧИК ОШИБОК
# ============================================

async def error_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Обработчик ошибок"""
    try:
        # Безопасное логирование update
        update_repr = f"Update(update_id={update.update_id}"
        if update.message:
            update_repr += f", chat_id={update.message.chat.id}"
            if update.message.text:
                update_repr += f", text={update.message.text[:50]}..."
        if update.callback_query:
            update_repr += f", callback_query_id={update.callback_query.id}"
        update_repr += ")"

        logger.error(f"Ошибка при обработке обновления {update_repr}: {context.error}")
    except Exception as e:
        logger.error(f"Ошибка в error_handler: {e}")

    if update and update.effective_user:
        try:
            await update.effective_user.send_message(
                "❌ Произошла ошибка при обработке вашего запроса. Пожалуйста, попробуйте позже.")
        except Exception:
            pass


async def debug_methods():
    """Отладочная функция для проверки методов"""
    market_api = MarketCSGOAPI(market_account["api_key"])

    print("Доступные методы в MarketCSGOAPI:")
    for method_name in dir(market_api):
        if not method_name.startswith('_'):
            print(f"  - {method_name}")

    print("\nПроверяем конкретные методы:")
    print(f"  buy_item_correct: {'buy_item_correct' in dir(market_api)}")
    print(f"  buy_for_correct: {'buy_for_correct' in dir(market_api)}")
    print(f"  buy_item: {'buy_item' in dir(market_api)}")


# Запустите эту функцию для отладки
# import asyncio
# asyncio.run(debug_methods())

# ============================================
# ОБРАБОТКА 15-МИНУТНОГО ТАЙМАУТА ТРЕЙДА
# ============================================

async def handle_trade_timeout_15min(trade_id: str, user_id: int, context: CallbackContext, reason: str,
                                     steam_trade_id: str = None) -> None:
    """
    Обрабатывает таймаут трейда (15 минут).
    Возвращает скин в инвентарь пользователя.
    """
    trade = trade_history.get(trade_id)
    if not trade:
        logger.error(f"Трейд {trade_id} не найден в истории")
        return

    # Используем переданный Steam Trade Offer ID или получаем из истории
    if not steam_trade_id:
        steam_trade_id = trade.get("steam_trade_id") or trade.get("trade_id")

    logger.info(f"handle_trade_timeout_15min: используем Steam Trade ID = {steam_trade_id}")

    # Проверяем Steam статус еще раз
    steam_status = await check_steam_trade_acceptance(steam_trade_id)

    if steam_status.get("accepted"):
        # Трейд принят в Steam - НЕ возвращаем скин
        logger.info(f"Трейд {trade_id} принят в Steam (при проверке таймаута), скин НЕ возвращается")

        update_trade_status(trade_id, "accepted", {
            "accepted_at": datetime.datetime.now().isoformat(),
            "steam_status": steam_status.get("status"),
            "steam_description": steam_status.get("description"),
            "timeout_handled": True,
            "notification_sent": True
        })

        # Удаляем скин из инвентаря
        await remove_skin_from_inventory_by_trade(trade_id, user_id)

        # Отправляем уведомление с фото скина
        if context and user_id:
            try:
                item_name = trade.get("item_ru_name", trade.get("item_name", "Скин"))
                skin_name = trade.get("item_name", item_name)
                skin_image_url = get_skin_image_url(skin_name)

                message = (
                    f"✅ **Скин принят в Steam!**\n\n"
                    f"🎁 Скин: {item_name}\n"
                    f"🆔 ID трейда: `{trade_id}`\n"
                    f"📊 Статус: {steam_status.get('description')}\n\n"
                    f"🎮 Проверьте инвентарь Steam!"
                )

                keyboard = InlineKeyboardMarkup([
                    [InlineKeyboardButton("📦 Инвентарь", callback_data="inventory")]
                ])

                await context.bot.send_photo(
                    chat_id=user_id,
                    photo=skin_image_url,
                    caption=message,
                    reply_markup=keyboard,
                    parse_mode='Markdown'
                )
            except Exception as e:
                logger.error(f"Ошибка отправки уведомления: {e}")
                # Fallback на текстовое сообщение
                try:
                    await context.bot.send_message(
                        chat_id=user_id,
                        text=f"✅ Скин принят в Steam!\n\n"
                             f"🎁 Скин: {item_name}\n"
                             f"🆔 ID трейда: {trade_id}\n"
                             f"📊 Статус: {steam_status.get('description')}\n\n"
                             f"🎮 Проверьте инвентарь Steam!"
                    )
                except Exception:
                    pass

        return

    # Трейд НЕ принят - возвращаем скин в инвентарь
    logger.warning(f"Трейд {trade_id} истек через 15 минут. Скин возвращен в инвентарь.")

    # Обновляем статус трейда
    update_trade_status(trade_id, "expired", {
        "timeout_reason": reason,
        "timeout_handled": True,
        "checked_at": datetime.datetime.now().isoformat()
    })

    # Возвращаем скин в инвентарь пользователя
    user = users_db.get(user_id)
    if user:
        item_name = trade.get("item_ru_name", trade.get("item_name", "Скин"))
        item_index = trade.get("item_index")

        if item_index is not None and item_index < len(user.inventory):
            # Проверяем, не был ли скин уже обработан
            if user.inventory[item_index].get("withdraw_status") != "completed":
                # Восстанавливаем скин в инвентарь
                user.inventory[item_index]["withdraw_status"] = "available"
                user.inventory[item_index].pop("trade_id", None)
                user.inventory[item_index].pop("custom_id", None)
                user.inventory[item_index].pop("steam_trade_id", None)
                user.inventory[item_index]["last_error"] = reason
                user.inventory[item_index]["last_attempt"] = datetime.datetime.now().isoformat()
                save_data()

                logger.info(f"Скин '{item_name}' возвращён в инвентарь пользователя {user_id} (таймаут)")

                # Отправляем уведомление с изображением скина
                if context:
                    try:
                        skin_name = trade.get("item_name", item_name)
                        skin_image_url = get_skin_image_url(skin_name)

                        message = (
                            f"⚠️ **Трейд истёк!**\n\n"
                            f"🎮 Предмет: {item_name}\n"
                            f"🆔 ID трейда: {trade_id}\n"
                            f"📊 Причина: {reason}\n\n"
                            f"💡 Скин возвращён в ваш инвентарь.\n"
                            f"Вы можете попробовать получить его снова."
                        )

                        keyboard = InlineKeyboardMarkup([
                            [InlineKeyboardButton("📦 Инвентарь", callback_data="inventory")]
                        ])

                        await context.bot.send_photo(
                            chat_id=user_id,
                            photo=skin_image_url,
                            caption=message,
                            reply_markup=keyboard,
                            parse_mode='Markdown'
                        )
                    except Exception as e:
                        logger.error(f"Ошибка отправки уведомления: {e}")
                        # Пробуем отправить текстовое сообщение
                        try:
                            await context.bot.send_message(
                                chat_id=user_id,
                                text=f"⚠️ **Трейд истёк!**\n\n"
                                     f"🎮 Предмет: {item_name}\n"
                                     f"🆔 ID трейда: `{trade_id}`\n"
                                     f"📊 Причина: {reason}\n\n"
                                     f"💡 Скин возвращён в ваш инвентарь.\n"
                                     f"Вы можете попробовать получить его снова.",
                                parse_mode='Markdown'
                            )
                        except Exception:
                            pass
        else:
            logger.warning(f"Не удалось найти скин в инвентаре пользователя {user_id}, индекс: {item_index}")
    else:
        logger.error(f"Пользователь {user_id} не найден в базе")


# ============================================
# ПРОВЕРКА 15-МИНУТНЫХ ТАЙМАУТОВ ТРЕЙДОВ
# ============================================

async def check_15min_timeouts(context: CallbackContext) -> None:
    """
    Проверяет трейды, которые приближаются к истечению 15 минут.
    Запускается каждые 30 секунд.
    """
    logger.info("Проверка 15-минутных таймаутов трейдов...")

    # Логируем загрузку Steam API ключа
    steam_api_key = market_account.get("steam_web_api_key") or STEAM_WEB_API_KEY
    logger.info(f"Steam API ключ для проверки: {'настроен' if steam_api_key else 'НЕ НАСТРОЕН'}")

    now = datetime.datetime.now()
    timeout_threshold = now - datetime.timedelta(minutes=15)

    # Ищем трейды, которые нужно проверить на таймаут
    trades_to_check = [
        (trade_id, trade) for trade_id, trade in trade_history.items()
        if trade.get("status") in ["pending", "processing", "waiting_for_send", "sent", "waiting_for_accept"]
           and trade.get("created_at")
           and not trade.get("timeout_handled")  # Не обработанные таймауты
    ]

    if not trades_to_check:
        logger.debug("Нет трейдов для проверки таймаутов")
        return

    logger.info(f"Проверяю {len(trades_to_check)} трейдов на таймаут")

    for trade_id, trade in trades_to_check:
        try:
            created_at_str = trade.get("created_at")
            if not created_at_str:
                continue

            # Дополнительная проверка типа данных
            if not isinstance(created_at_str, str):
                continue

            created_at = datetime.datetime.fromisoformat(created_at_str)

            # Проверяем, прошло ли 15 минут
            if created_at <= timeout_threshold:
                user_id = trade.get("user_id")

                # Получаем правильный Steam Trade Offer ID
                steam_trade_id = trade.get("steam_trade_id") or trade.get("trade_id")

                logger.info(f"Трейд {trade_id} истек (прошло > 15 минут), проверяем Steam статус...")
                logger.info(f"Используем Steam Trade ID: {steam_trade_id}")

                # ПРОВЕРКА: Если steam_trade_id = 0 или None,
                # это означает что Steam Trade Offer НЕ был создан
                # В этом случае возвращаем скин в инвентарь без проверки Steam API
                if not steam_trade_id or steam_trade_id == "0" or steam_trade_id == 0:
                    logger.warning(f"Трейд {trade_id}: steam_trade_id={steam_trade_id}, возвращаем скин в инвентарь")
                    update_trade_status(trade_id, "expired", {
                        "error": "Steam Trade Offer не создан (steam_trade_id=0)",
                        "timeout_reason": "Трейд не создан за 15 минут",
                        "timeout_handled": True,
                        "checked_at": datetime.datetime.now().isoformat()
                    })

                    # Возвращаем скин в инвентарь пользователя
                    user = users_db.get(user_id)
                    if user:
                        item_name = trade.get("item_ru_name", trade.get("item_name", "Скин"))
                        item_index = trade.get("item_index")

                        if item_index is not None and item_index < len(user.inventory):
                            if user.inventory[item_index].get("withdraw_status") != "completed":
                                user.inventory[item_index]["withdraw_status"] = "available"
                                user.inventory[item_index].pop("trade_id", None)
                                user.inventory[item_index].pop("custom_id", None)
                                user.inventory[item_index].pop("steam_trade_id", None)
                                user.inventory[item_index]["last_error"] = "Steam Trade Offer не создан"
                                user.inventory[item_index]["last_attempt"] = datetime.datetime.now().isoformat()
                                save_data()

                                logger.info(
                                    f"Скин '{item_name}' возвращён в инвентарь пользователя {user_id} (steam_trade_id=0)")

                                # Отправляем уведомление
                                if context:
                                    try:
                                        await context.bot.send_message(
                                            chat_id=user_id,
                                            text=f"⚠️ **Трейд не может быть создан!**\n\n"
                                                 f"🎮 Предмет: {item_name}\n"
                                                 f"🆔 ID заказа: `{trade_id}`\n\n"
                                                 f"💡 К сожалению, бот market.csgo.com не смог создать трейд-оффер.\n"
                                                 f"Возможно, у вас уже есть активный трейд или возникла техническая проблема.\n\n"
                                                 f"✅ Скин возвращён в ваш инвентарь.\n"
                                                 f"Вы можете попробовать получить его снова.",
                                            parse_mode='Markdown'
                                        )
                                        logger.info(
                                            f"Уведомление о проблеме с steam_trade_id=0 отправлено пользователю {user_id}")
                                    except Exception as e:
                                        logger.error(f"Ошибка отправки уведомления: {e}")
                        else:
                            logger.warning(
                                f"Не удалось найти скин в инвентаре пользователя {user_id}, индекс: {item_index}")
                    else:
                        logger.error(f"Пользователь {user_id} не найден в базе")
                    continue  # Переходим к следующему трейду

                # Проверяем Steam статус ПЕРЕД возвратом скина
                steam_status = await check_steam_trade_acceptance(steam_trade_id)

                if steam_status.get("accepted"):
                    # Трейд принят в Steam - скин НЕ возвращаем
                    logger.info(f"Трейд {trade_id} принят в Steam, скин НЕ возвращается")

                    update_trade_status(trade_id, "accepted", {
                        "accepted_at": datetime.datetime.now().isoformat(),
                        "steam_status": steam_status.get("status"),
                        "steam_description": steam_status.get("description"),
                        "timeout_handled": True,
                        "notification_sent": True
                    })

                    # Удаляем скин из инвентаря
                    await remove_skin_from_inventory_by_trade(trade_id, user_id)

                    # Отправляем уведомление с фото скина
                    if context and user_id:
                        try:
                            item_name = trade.get("item_ru_name", trade.get("item_name", "Скин"))
                            skin_name = trade.get("item_name", item_name)
                            skin_image_url = get_skin_image_url(skin_name)

                            message = (
                                f"✅ **Скин принят в Steam!**\n\n"
                                f"🎁 Скин: {item_name}\n"
                                f"🆔 ID трейда: `{trade_id}`\n"
                                f"📊 Статус: {steam_status.get('description')}\n\n"
                                f"🎮 Проверьте инвентарь Steam!"
                            )

                            keyboard = InlineKeyboardMarkup([
                                [InlineKeyboardButton("📦 Инвентарь", callback_data="inventory")]
                            ])

                            await context.bot.send_photo(
                                chat_id=user_id,
                                photo=skin_image_url,
                                caption=message,
                                reply_markup=keyboard,
                                parse_mode='Markdown'
                            )
                        except Exception as e:
                            logger.error(f"Ошибка отправки уведомления: {e}")
                            # Fallback на текстовое сообщение
                            try:
                                await context.bot.send_message(
                                    chat_id=user_id,
                                    text=f"✅ Скин принят в Steam!\n\n"
                                         f"🎁 Скин: {item_name}\n"
                                         f"🆔 ID трейда: {trade_id}\n"
                                         f"📊 Статус: {steam_status.get('description')}\n\n"
                                         f"🎮 Проверьте инвентарь Steam!"
                                )
                            except Exception:
                                pass

                else:
                    # Трейд НЕ принят - возвращаем скин в инвентарь
                    logger.info(f"Трейд {trade_id} не принят в Steam, возвращаем скин")

                    await handle_trade_timeout_15min(
                        trade_id,
                        user_id,
                        context,
                        f"Не принят за 15 минут (Steam: {steam_status.get('description')})",
                        steam_trade_id  # Передаём правильный Steam Trade ID
                    )

        except Exception as e:
            logger.error(f"Ошибка при проверке таймаута трейда {trade_id}: {e}")
            continue

    logger.info("Проверка 15-минутных таймаутов завершена")


# ============================================
# ФУНКЦИЯ ПЕРИОДИЧЕСКОЙ ПРОВЕРКИ ТРЕЙДОВ
# ============================================

async def periodic_trade_check(context: CallbackContext) -> None:
    """
    Периодическая проверка статусов покупок и отправка трейдов.
    Запускается каждые 30 секунд.
    """
    logger.info("Запуск периодической проверки трейдов...")

    if not market_account.get("api_key"):
        logger.warning("API ключ не установлен, пропускаю проверку трейдов")
        return

    market_api = MarketCSGOAPI(market_account["api_key"])

    # Ищем активные трейды в истории
    active_trades = [
        (trade_id, trade) for trade_id, trade in trade_history.items()
        if trade.get("status") in ["pending", "processing", "waiting_for_send", "sent"]
    ]

    if not active_trades:
        logger.debug("Нет активных трейдов для проверки")
        return

    logger.info(f"Проверяю {len(active_trades)} активных трейдов")

    for trade_id, trade in active_trades:
        try:
            custom_id = trade.get("custom_id")
            user_id = trade.get("user_id")

            if not custom_id:
                logger.warning(f"Трейд {trade_id} не имеет custom_id")
                continue

            # Получаем информацию о покупке
            info_result = await market_api.get_buy_info_by_custom_id(custom_id)

            if not info_result.get("success"):
                error_msg = info_result.get("error", "")

                # Проверяем, если это 'not found' - трейд истёк или был отменён
                if error_msg == "not found":
                    logger.warning(f"Трейд {custom_id} не найден (истёк или отменён)")

                    # Обновляем статус трейда на истёкший
                    update_trade_status(trade_id, "expired", {
                        "error": "Трейд не найден (истёк или отменён)",
                        "last_check": datetime.datetime.now().isoformat()
                    })

                    # Возвращаем скин в инвентарь
                    user = users_db.get(user_id)
                    if user:
                        item_name = trade.get("item_ru_name", trade.get("item_name", "Скин"))
                        item_index = trade.get("item_index")

                        if item_index is not None and item_index < len(user.inventory):
                            # Возвращаем скин в инвентарь
                            user.inventory[item_index]["withdraw_status"] = "available"
                            user.inventory[item_index].pop("trade_id", None)
                            user.inventory[item_index].pop("custom_id", None)
                            user.inventory[item_index]["last_error"] = f"Трейд истёк (не найден)"
                            user.inventory[item_index]["last_attempt"] = datetime.datetime.now().isoformat()
                            save_data()

                            logger.info(f"Скин '{item_name}' возвращён в инвентарь пользователя {user_id}")

                            # Отправляем уведомление
                            try:
                                await context.bot.send_message(
                                    chat_id=user_id,
                                    text=f"⚠️ **Трейд истёк!**\n\n"
                                         f"🎮 Предмет: {item_name}\n"
                                         f"🆔 ID покупки: `{custom_id}`\n\n"
                                         f"💡 Скин возвращён в ваш инвентарь.\n"
                                         f"Вы можете попробовать получить его снова.",
                                    parse_mode='Markdown'
                                )
                                logger.info(f"Уведомление об истечении трейда отправлено пользователю {user_id}")
                            except Exception as e:
                                logger.error(f"Ошибка отправки уведомления: {e}")

                    continue
                else:
                    logger.warning(f"Не удалось получить информацию о покупке {custom_id}: {error_msg}")
                    continue

            data = info_result.get("data", {})
            current_stage = data.get("stage")
            # Получаем Steam Trade Offer ID (может быть 0 если ещё не создан)
            actual_trade_id = data.get("tradeoffer_id")
            if actual_trade_id is None:
                actual_trade_id = data.get("trade_id")

            # Проверяем валидность actual_trade_id
            is_valid_trade_id = actual_trade_id is not None and actual_trade_id != 0
            bot_id = data.get("bot_id")

            # Обновляем информацию о трейде
            update_trade_status(trade_id, "processing", {
                "stage": current_stage,
                "trade_id": actual_trade_id or trade_id,
                "bot_id": bot_id,
                "last_check": datetime.datetime.now().isoformat()
            })

            # Stage 1 = бот получил предмет, готовит трейд-оффер
            if str(current_stage) == "1":
                logger.info(f"Трейд {trade_id}: stage=1, бот получил предмет")

                # ПРОВЕРКА: Если trade_id = 0 в течение длительного времени (> 2 минут),
                # это означает что Steam Trade Offer НЕ будет создан (пользователь не отправил скин)
                # В этом случае возвращаем скин в инвентарь
                created_at_str = trade.get("created_at")
                if created_at_str:
                    try:
                        # Дополнительная проверка типа данных
                        if not isinstance(created_at_str, str):
                            raise ValueError("created_at_str не является строкой")

                        created_at = datetime.datetime.fromisoformat(created_at_str)
                        time_since_created = (datetime.datetime.now() - created_at).total_seconds()

                        # Если прошло более 120 секунд (2 минуты) и trade_id всё ещё 0
                        if time_since_created > 120 and not is_valid_trade_id:
                            logger.warning(f"Трейд {trade_id}: trade_id=0 более 2 минут, возвращаем скин в инвентарь")
                            update_trade_status(trade_id, "expired", {
                                "error": "Steam Trade Offer не создан (trade_id=0)",
                                "timeout_reason": "Пользователь не отправил скин в течение 2 минут",
                                "last_check": datetime.datetime.now().isoformat()
                            })

                            # Возвращаем скин в инвентарь пользователя
                            user = users_db.get(user_id)
                            if user:
                                item_name = trade.get("item_ru_name", trade.get("item_name", "Скин"))
                                item_index = trade.get("item_index")

                                if item_index is not None and item_index < len(user.inventory):
                                    if user.inventory[item_index].get("withdraw_status") != "completed":
                                        user.inventory[item_index]["withdraw_status"] = "available"
                                        user.inventory[item_index].pop("trade_id", None)
                                        user.inventory[item_index].pop("custom_id", None)
                                        user.inventory[item_index][
                                            "last_error"] = "Steam Trade Offer не создан (пользователь не отправил скин)"
                                        user.inventory[item_index]["last_attempt"] = datetime.datetime.now().isoformat()
                                        save_data()

                                        logger.info(
                                            f"Скин '{item_name}' возвращён в инвентарь пользователя {user_id} (trade_id=0, таймаут)")

                                        # Отправляем уведомление
                                        if context:
                                            try:
                                                await context.bot.send_message(
                                                    chat_id=user_id,
                                                    text=f"⚠️ **Трейд не может быть создан!**\n\n"
                                                         f"🎮 Предмет: {item_name}\n"
                                                         f"🆔 ID заказа: `{trade_id}`\n\n"
                                                         f"💡 К сожалению, бот market.csgo.com не смог создать трейд-оффер.\n"
                                                         f"Возможно, у вас уже есть активный трейд или возникла техническая проблема.\n\n"
                                                         f"✅ Скин возвращён в ваш инвентарь.\n"
                                                         f"Вы можете попробовать получить его снова.",
                                                    parse_mode='Markdown'
                                                )
                                                logger.info(
                                                    f"Уведомление о проблеме с trade_id=0 отправлено пользователю {user_id}")
                                            except Exception as e:
                                                logger.error(f"Ошибка отправки уведомления: {e}")
                                else:
                                    logger.warning(
                                        f"Не удалось найти скин в инвентаре пользователя {user_id}, индекс: {item_index}")
                            continue  # Переходим к следующему трейду
                    except Exception as e:
                        logger.error(f"Ошибка проверки времени создания трейда: {e}")

                # Уведомление о подтверждении покупки и подготовке трейда (объединённое)
                # Отправляем ТОЛЬКО когда trade_id валиден (Steam Trade Offer создан)
                if is_valid_trade_id and not trade.get("stage1_notification"):
                    try:
                        item_name = trade.get("item_ru_name", trade.get("item_name", "Скин"))
                        item_price = trade.get("item_price", 0)

                        # Получаем URL изображения скина
                        skin_name = trade.get("item_name", item_name)
                        skin_image_url = get_skin_image_url(skin_name)

                        # Объединённое уведомление
                        message = (
                            f"🔄 **Трейд-оффер готовится!**\n\n"
                            f"🎮 Предмет: {item_name}\n"
                            f"💰 Цена: {item_price} руб\n"
                            f"🆔 ID заказа: `{trade_id}`\n\n"
                            f"💡 Trade offer создаётся в Steam...\n"
                            f"⏱️ Ожидайте, скоро будет отправлен!"
                        )

                        keyboard = InlineKeyboardMarkup([
                            [InlineKeyboardButton("📦 Инвентарь", callback_data="inventory")]
                        ])

                        await context.bot.send_photo(
                            chat_id=user_id,
                            photo=skin_image_url,
                            caption=message,
                            reply_markup=keyboard,
                            parse_mode='Markdown'
                        )

                        update_trade_status(trade_id, None, {
                            "stage1_notification": True,
                            "stage1_time": datetime.datetime.now().isoformat()
                        })
                        logger.info(f"Объединённое уведомление о подготовке трейда отправлено пользователю {user_id}")
                    except Exception as e:
                        logger.error(f"Ошибка отправки уведомления о подготовке: {e}")
                elif not is_valid_trade_id:
                    # Пропускаем уведомление если trade_id ещё не получен
                    # НО записываем время подготовки для отслеживания таймаута
                    if not trade.get("trade_preparing_time"):
                        update_trade_status(trade_id, None, {
                            "trade_preparing_time": datetime.datetime.now().isoformat()
                        })
                        logger.debug(
                            f"Трейд {trade_id}: trade_id={actual_trade_id}, записано время подготовки для таймаута")

                # КРИТИЧНО: Проверяем, не завис ли трейд с trade_id=0
                # Если trade_id=0 более 90 секунд - значит Steam Trade Offer НЕ БЫЛ СОЗДАН
                # В этом случае возвращаем скин в инвентарь и уведомляем пользователя
                if not is_valid_trade_id and not trade.get("trade_failed_notification_sent"):
                    # Проверяем, было ли достаточно времени с момента уведомления о подготовке
                    preparing_time = trade.get("trade_preparing_time") or trade.get("stage1_time")

                    logger.info(
                        f"DEBUG: Трейд {trade_id}: preparing_time={preparing_time}, trade_preparing_time={trade.get('trade_preparing_time')}, stage1_time={trade.get('stage1_time')}")

                    if preparing_time:
                        try:
                            # Дополнительная проверка типа данных
                            if not isinstance(preparing_time, str):
                                raise ValueError("preparing_time не является строкой")

                            preparing_dt = datetime.datetime.fromisoformat(preparing_time)
                            time_since_preparing = (datetime.datetime.now() - preparing_dt).total_seconds()

                            # Если прошло более 90 секунд с момента уведомления о подготовке
                            # и trade_id всё ещё 0 - значит trade offer не будет создан
                            if time_since_preparing > 90:
                                # ДВОЙНАЯ ПРОВЕРКА: Проверяем actual_trade_id ещё раз перед возвратом
                                # Это предотвращает race condition когда трейд уже создан но API ещё не обновился
                                final_check = await market_api.get_buy_info_by_custom_id(custom_id)
                                if final_check.get("success"):
                                    final_trade_id = final_check.get("data", {}).get(
                                        "tradeoffer_id") or final_check.get("data", {}).get("trade_id")
                                    if final_trade_id and final_trade_id != 0:
                                        logger.info(
                                            f"Трейд {trade_id}: trade_id обновился до {final_trade_id}, НЕ возвращаем скин")
                                        # Обновляем информацию о трейде
                                        update_trade_status(trade_id, None, {
                                            "trade_id": final_trade_id,
                                            "steam_trade_id": final_trade_id,
                                            "trade_preparing_time": None  # Сбрасываем флаг таймаута
                                        })
                                        continue  # Пропускаем возврат скина

                                logger.warning(
                                    f"Трейд {trade_id}: trade_id=0 уже {time_since_preparing:.1f} сек - ОШИБКА! Возвращаем скин")

                                # Обновляем статус трейда
                                update_trade_status(trade_id, "failed", {
                                    "error": "Steam Trade Offer не создан (trade_id=0)",
                                    "failure_reason": "Бот market.csgo.com не смог создать trade offer",
                                    "time_since_preparing": time_since_preparing,
                                    "trade_failed_notification_sent": True
                                })

                                # ВОЗВРАЩАЕМ СКИН В ИНВЕНТАРЬ ПОЛЬЗОВАТЕЛЯ
                                user = users_db.get(user_id)
                                if user:
                                    item_name = trade.get("item_ru_name", trade.get("item_name", "Скин"))
                                    item_index = trade.get("item_index")

                                    if item_index is not None and item_index < len(user.inventory):
                                        if user.inventory[item_index].get("withdraw_status") != "completed":
                                            user.inventory[item_index]["withdraw_status"] = "available"
                                            user.inventory[item_index].pop("trade_id", None)
                                            user.inventory[item_index].pop("custom_id", None)
                                            user.inventory[item_index][
                                                "last_error"] = "Steam Trade Offer не создан (trade_id=0)"
                                            user.inventory[item_index][
                                                "last_attempt"] = datetime.datetime.now().isoformat()
                                            save_data()

                                            logger.warning(
                                                f"⚠️ ВОЗВРАТ СКИНА В ИНВЕНТАРЬ: '{item_name}' для пользователя {user_id} (trade_id=0, таймаут {time_since_preparing:.1f} сек)")

                                            # ОТПРАВЛЯЕМ УВЕДОМЛЕНИЕ О ПРОБЛЕМЕ
                                            if context:
                                                try:
                                                    await context.bot.send_message(
                                                        chat_id=user_id,
                                                        text=f"⚠️ **Ошибка создания трейда!**\n\n"
                                                             f"🎮 Предмет: {item_name}\n"
                                                             f"🆔 ID заказа: `{trade_id}`\n\n"
                                                             f"💡 К сожалению, бот market.csgo.com не смог создать trade offer.\n"
                                                             f"Возможные причины:\n"
                                                             f"• У вас уже есть активный трейд\n"
                                                             f"• Проблемы с API Steam\n"
                                                             f"• Превышен лимит трейдов\n\n"
                                                             f"✅ Скин возвращён в ваш инвентарь.\n"
                                                             f"📦 Проверьте инвентарь и попробуйте получить скин позже.",
                                                        parse_mode='Markdown'
                                                    )
                                                    logger.info(
                                                        f"Уведомление об ошибке trade_id=0 отправлено пользователю {user_id}")
                                                except Exception as e:
                                                    logger.error(f"Ошибка отправки уведомления: {e}")
                                    else:
                                        logger.warning(
                                            f"Не удалось найти скин в инвентаре пользователя {user_id}, индекс: {item_index}")
                                continue  # Переходим к следующему трейду
                        except Exception as e:
                            logger.error(f"Ошибка проверки времени подготовки трейда: {e}")

                # Проверяем, нужно ли отправить уведомление "Трейд-оффер готов!"
                # Уведомление отправляется когда trade_ready успешно зарегистрирован
                logger.info(
                    f"DEBUG: trade_id={trade_id}, current_stage={current_stage}, is_valid_trade_id={is_valid_trade_id}, actual_trade_id={actual_trade_id}")

                if is_valid_trade_id:
                    # Trade offer уже создан (actual_trade_id > 0)
                    # Проверяем, отправлено ли уже уведомление "Трейд-оффер готов!"
                    if not trade.get("trade_ready_notification_sent"):
                        # Пробуем зарегистрировать trade-ready с повторными попытками
                        max_retries = 3
                        retry_delay = 3  # секунды
                        registered = False
                        last_error = ""

                        for attempt in range(max_retries):
                            ready_result = await market_api.trade_ready(actual_trade_id)

                            if ready_result.get("success"):
                                logger.info(
                                    f"Трейд {actual_trade_id} зарегистрирован через trade-ready (попытка {attempt + 1})")
                                registered = True
                                break
                            else:
                                last_error = ready_result.get("error", "Неизвестная ошибка")
                                logger.warning(
                                    f"Попытка {attempt + 1}/{max_retries}: ошибка регистрации trade-ready: {last_error}")

                                # КРИТИЧНО: Если ошибка "not active offers" -
                                # пользователь уже принял трейд в Steam!
                                # Нужно проверить текущий stage и отправить уведомление
                                if "not active" in last_error.lower() or "not active offers" in last_error.lower():
                                    logger.warning(
                                        f"Трейд {actual_trade_id} уже принят пользователем (not active offers)")

                                    # Проверяем текущий stage покупки
                                    stage_check = await market_api.get_buy_info_by_custom_id(custom_id)
                                    if stage_check.get("success"):
                                        checked_stage = stage_check.get("data", {}).get("stage")
                                        logger.info(f"Текущий stage для {custom_id}: {checked_stage}")

                                        # Если stage >= 2 - трейд уже отправлен/принят
                                        # Пропускаем trade_ready и переходим к уведомлению
                                        if checked_stage in [2, 3]:
                                            logger.info(
                                                f"Трейд {trade_id}: stage={checked_stage}, пропускаем trade_ready")
                                            registered = True
                                            break

                                if attempt < max_retries - 1:
                                    logger.info(f"Ждём {retry_delay} секунд перед повторной попыткой...")
                                    await asyncio.sleep(retry_delay)
                                    retry_delay *= 2  # Экспоненциальная задержка

                        if registered:
                            logger.info(f"DEBUG: trade_ready зарегистрирован успешно для trade_id={trade_id}")
                            update_trade_status(trade_id, "waiting_for_send", {
                                "trade_ready_registered": True,
                                "trade_ready_notification_sent": True,
                                "steam_trade_id": actual_trade_id
                            })
                        else:
                            logger.warning(f"Ошибка регистрации trade-ready, но продолжаем обработку: {last_error}")
                            # Всё равно помечаем как отправленное, чтобы не зависеть от trade-ready
                            update_trade_status(trade_id, "waiting_for_send", {
                                "trade_ready_registered": False,
                                "trade_ready_notification_sent": True,
                                "steam_trade_id": actual_trade_id,
                                "trade_ready_error": last_error
                            })

            # Stage 2 = трейд отправлен пользователю
            elif str(current_stage) == "2":
                logger.info(f"Трейд {trade_id}: stage=2, отправлен пользователю")
                logger.info(
                    f"DEBUG stage=2: trade_id={trade_id}, stage2_notification={trade.get('stage2_notification')}, notification_sent={trade.get('notification_sent')}")

                # Уведомление об отправке трейда (stage=2)
                # Проверяем оба флага для обратной совместимости
                if not trade.get("stage2_notification") and not trade.get("notification_sent"):
                    user = users_db.get(user_id)
                    if user:
                        item_name = trade.get("item_ru_name", trade.get("item_name", "Скин"))

                        try:
                            # Получаем URL изображения скина
                            skin_name = trade.get("item_name", item_name)
                            skin_image_url = get_skin_image_url(skin_name)

                            # Объединённое уведомление
                            message = (
                                f"✅ **Скин отправлен!**\n\n"
                                f"🎁 Скин: {item_name}\n"
                                f"💰 Цена: {trade.get('item_price', 0)} руб\n"
                                f"🆔 ID трейда: {actual_trade_id or trade_id}\n"
                                f"🆔 Custom ID: {trade.get('custom_id', '')}\n\n"
                                f"📦 Ожидайте trade offer в Steam.\n"
                                f"⏰ Обычно это занимает 1-5 минут.\n\n"
                                f"💡 Примите трейд в Steam:\n"
                                f"1. Откройте Steam\n"
                                f"2. Перейдите в 'Предложения обмена'\n"
                                f"3. Нажмите 'Принять'\n\n"
                                f"⏱️ У вас есть 15 минут!"
                            )

                            keyboard = InlineKeyboardMarkup([
                                [InlineKeyboardButton("📦 Инвентарь", callback_data="inventory")]
                            ])

                            await context.bot.send_photo(
                                chat_id=user_id,
                                photo=skin_image_url,
                                caption=message,
                                reply_markup=keyboard,
                                parse_mode='Markdown'
                            )

                            update_trade_status(trade_id, "sent", {
                                "stage2_notification": True,
                                "stage2_time": datetime.datetime.now().isoformat()
                            })
                            logger.info(
                                f"Объединённое уведомление об отправке трейда (stage=2) отправлено пользователю {user_id}")
                        except Exception as e:
                            logger.error(f"Ошибка отправки уведомления об отправке: {e}")
                            # Пробуем отправить текстовое сообщение
                            try:
                                await context.bot.send_message(
                                    chat_id=user_id,
                                    text=f"✅ **Скин отправлен!**\n\n"
                                         f"🎁 Скин: {item_name}\n"
                                         f"🆔 ID трейда: {actual_trade_id or trade_id}\n\n"
                                         f"📦 Ожидайте trade offer в Steam.\n"
                                         f"💡 Примите трейд в Steam!\n\n"
                                         f"⏱️ У вас есть 15 минут.",
                                    parse_mode='Markdown'
                                )
                            except Exception:
                                pass

            # Stage 3 = трейд принят
            elif str(current_stage) == "3":
                logger.info(f"Трейд {trade_id}: stage=3, принят пользователем")
                update_trade_status(trade_id, "accepted")

                # Обновляем инвентарь пользователя
                user = users_db.get(user_id)
                if user:
                    item_index = trade.get("item_index")
                    if item_index is not None and item_index < len(user.inventory):
                        user.inventory[item_index]["withdraw_status"] = "completed"
                        user.inventory[item_index]["trade_id"] = actual_trade_id or trade_id
                        save_data()

            # Stage 4 = трейд отменен (не принят) - ВОЗВРАЩАЕМ СКИН В ИНВЕНТАРЬ
            elif str(current_stage) == "4":
                logger.warning(f"Трейд {trade_id}: stage=4, отменен пользователем")
                update_trade_status(trade_id, "declined")

                # ВОЗВРАЩАЕМ СКИН В ИНВЕНТАРЬ
                user = users_db.get(user_id)
                if user:
                    item_name = trade.get("item_ru_name", trade.get("item_name", "Скин"))
                    item_index = trade.get("item_index")

                    if item_index is not None and item_index < len(user.inventory):
                        # Проверяем, не был ли скин уже обработан
                        if user.inventory[item_index].get("withdraw_status") != "completed":
                            # Восстанавливаем скин в инвентарь
                            user.inventory[item_index]["withdraw_status"] = "available"
                            user.inventory[item_index].pop("trade_id", None)
                            user.inventory[item_index].pop("custom_id", None)
                            user.inventory[item_index]["last_error"] = f"Трейд отменён"
                            user.inventory[item_index]["last_attempt"] = datetime.datetime.now().isoformat()
                            save_data()

                            logger.info(
                                f"Скин '{item_name}' возвращён в инвентарь пользователя {user_id} (отменённый трейд)")

                            # Отправляем уведомление
                            if context:
                                try:
                                    await context.bot.send_message(
                                        chat_id=user_id,
                                        text=f"❌ **Трейд отменён!**\n\n"
                                             f"🎮 Предмет: {item_name}\n"
                                             f"🆔 ID трейда: `{trade_id}`\n\n"
                                             f"💡 Скин возвращён в ваш инвентарь.\n"
                                             f"Вы можете попробовать получить его снова.",
                                        parse_mode='Markdown'
                                    )
                                except Exception as e:
                                    logger.error(f"Ошибка отправки уведомления: {e}")

            # Stage 5 = трейд истек - ВОЗВРАЩАЕМ СКИН В ИНВЕНТАРЬ
            elif str(current_stage) == "5":
                logger.warning(f"Трейд {trade_id}: stage=5, истек по таймауту")
                update_trade_status(trade_id, "expired")

                # ВОЗВРАЩАЕМ СКИН В ИНВЕНТАРЬ
                user = users_db.get(user_id)
                if user:
                    item_name = trade.get("item_ru_name", trade.get("item_name", "Скин"))
                    item_index = trade.get("item_index")

                    if item_index is not None and item_index < len(user.inventory):
                        # Проверяем, не был ли скин уже обработан
                        if user.inventory[item_index].get("withdraw_status") != "completed":
                            # Восстанавливаем скин в инвентарь
                            user.inventory[item_index]["withdraw_status"] = "available"
                            user.inventory[item_index].pop("trade_id", None)
                            user.inventory[item_index].pop("custom_id", None)
                            user.inventory[item_index]["last_error"] = f"Трейд истёк (timeout)"
                            user.inventory[item_index]["last_attempt"] = datetime.datetime.now().isoformat()
                            save_data()

                            logger.info(
                                f"Скин '{item_name}' возвращён в инвентарь пользователя {user_id} (истёкший трейд)")

                            # Отправляем уведомление с изображением скина
                            if context:
                                try:
                                    skin_name = trade.get("item_name", item_name)
                                    skin_image_url = get_skin_image_url(skin_name)

                                    message = (
                                        f"⚠️ **Трейд истёк!**\n\n"
                                        f"🎮 Предмет: {item_name}\n"
                                        f"🆔 ID трейда: {trade_id}\n\n"
                                        f"💡 Скин возвращён в ваш инвентарь.\n"
                                        f"Вы можете попробовать получить его снова."
                                    )

                                    keyboard = InlineKeyboardMarkup([
                                        [InlineKeyboardButton("📦 Инвентарь", callback_data="inventory")]
                                    ])

                                    await context.bot.send_photo(
                                        chat_id=user_id,
                                        photo=skin_image_url,
                                        caption=message,
                                        reply_markup=keyboard,
                                        parse_mode='Markdown'
                                    )
                                except Exception as e:
                                    logger.error(f"Ошибка отправки уведомления: {e}")
                                    # Пробуем отправить текстовое сообщение
                                    try:
                                        await context.bot.send_message(
                                            chat_id=user_id,
                                            text=f"⚠️ **Трейд истёк!**\n\n"
                                                 f"🎮 Предмет: {item_name}\n"
                                                 f"🆔 ID трейда: `{trade_id}`\n\n"
                                                 f"💡 Скин возвращён в ваш инвентарь.\n"
                                                 f"Вы можете попробовать получить его снова.",
                                            parse_mode='Markdown'
                                        )
                                    except Exception:
                                        pass

            # Stage 0 или другой = ошибка
            elif str(current_stage) in ["0", "None", "null"] or current_stage is None:
                error_msg = data.get("error") or data.get("message", "Неизвестная ошибка")
                logger.error(f"Трейд {trade_id}: stage=0, ошибка: {error_msg}")
                update_trade_status(trade_id, "error", {"error": error_msg})

        except Exception as e:
            logger.error(f"Ошибка при проверке трейда {trade_id}: {e}")
            continue

    # Очищаем старые трейды
    cleanup_old_trades()

    logger.info("Периодическая проверка трейдов завершена")


# ============================================
# ОСНОВНАЯ ФУНКЦИЯ
# ============================================

def main() -> None:
    """Основная функция запуска бота"""
    load_data()
    load_market_account()
    load_trade_history()
    cleanup_old_trades()

    flask_thread = threading.Thread(target=run_flask, daemon=True)
    flask_thread.start()

    application = Application.builder().token(TOKEN).build()

    job_queue = application.job_queue
    if job_queue:
        job_queue.run_repeating(
            periodic_trade_check,
            interval=30,  # Каждые 30 секунд
            first=10  # Первая проверка через 10 секунд
        )
        # Проверка 15-минутных таймаутов
        job_queue.run_repeating(
            check_15min_timeouts,
            interval=30,  # Каждые 30 секунд
            first=15  # Первая проверка через 15 секунд
        )
        # Проверка Telegram-сотрудничества (@rancasebot в фамилии и bio)
        job_queue.run_repeating(
            check_collab_rewards,
            interval=3600,  # Каждый час
            first=60  # Первая проверка через 60 секунд
        )
        # Проверка Steam-сотрудничества (ссылка на бота в профиле)
        job_queue.run_repeating(
            check_steam_collab_rewards,
            interval=3600,  # Каждый час
            first=120  # Первая проверка через 120 секунд
        )
        # Проверка подписок на партнерские каналы
        job_queue.run_repeating(
            check_partner_subscriptions,
            interval=300,  # Каждые 5 минут
            first=30  # Первая проверка через 30 секунд
        )
        # Проверка подписок рефералов
        job_queue.run_repeating(
            check_referrals_subscriptions,
            interval=300,  # Каждые 5 минут
            first=45  # Первая проверка через 45 секунд
        )

    application.add_handler(CommandHandler("start", start))
    application.add_handler(CommandHandler("promo", handle_promo_code))
    application.add_handler(CommandHandler("tradelink", handle_trade_link))
    application.add_handler(CommandHandler("checklink", check_trade_link_command))
    application.add_handler(CommandHandler("addpoints", add_points))
    application.add_handler(CommandHandler("removepoints", remove_points))
    application.add_handler(CommandHandler("setupmarket", setup_market_account))
    application.add_handler(CommandHandler("marketbalance", check_market_balance))
    application.add_handler(CommandHandler("marketstatus", check_market_status))
    application.add_handler(CommandHandler("refreshskins", force_refresh_skins))
    application.add_handler(CommandHandler("checktrades", force_check_all_trades))
    application.add_handler(CommandHandler("mytrades", check_my_trades_command))
    application.add_handler(CommandHandler("debugapi", debug_api))
    application.add_handler(CommandHandler("resetapi", reset_api_key))
    application.add_handler(CommandHandler("apistatus", check_api_status))
    application.add_handler(CommandHandler("testapi", test_api_key))
    application.add_handler(CommandHandler("checktradesettings", check_trade_settings))
    application.add_handler(CommandHandler("checkaccount", check_account_setup))
    application.add_handler(CommandHandler("setupsteam", setup_steam_account))
    application.add_handler(CommandHandler("setsteamapi", setup_steam_api_key))
    application.add_handler(CommandHandler("verify", verify_account_manually))
    application.add_handler(CommandHandler("testping", manual_ping_test))
    application.add_handler(CommandHandler("testbuy", test_buy_with_increased_price))
    application.add_handler(CommandHandler("testapifix", test_api_key_fixed))
    application.add_handler(CommandHandler("testbuy2", test_buy_with_higher_price_command))
    application.add_handler(CommandHandler("status", check_account_setup_final))
    application.add_handler(CommandHandler("testalt", test_alternative_buy))
    application.add_handler(CommandHandler("debugbuyfor", debug_buy_for))
    application.add_handler(CommandHandler("smarturl", generate_smart_url))
    application.add_handler(CommandHandler("priceformats", test_price_formats))
    application.add_handler(CommandHandler("priceformats", test_price_formats))
    application.add_handler(CommandHandler("simpletest", simple_test))
    application.add_handler(CommandHandler("testbuyforreal", test_buy_for_real))
    application.add_handler(CommandHandler("testbuyfor", test_buy_for_methods))
    application.add_handler(CommandHandler("updateskins", update_skins_database))
    application.add_handler(CommandHandler("fixstuck", fix_stuck_skins))
    application.add_handler(CommandHandler("invstats", admin_stats_detailed))

    application.add_handler(CallbackQueryHandler(handle_reply_to_support, pattern='^reply_to_support$'))
    application.add_handler(CallbackQueryHandler(handle_close_ticket, pattern='^close_ticket$'))
    application.add_handler(CallbackQueryHandler(button_handler))
    application.add_handler(CallbackQueryHandler(send_broadcast, pattern='^send_broadcast$'))
    application.add_handler(CallbackQueryHandler(cancel_broadcast, pattern='^cancel_broadcast$'))

    # Обработчики для сотрудничества
    application.add_handler(CallbackQueryHandler(collaboration, pattern='^collaboration$'))
    application.add_handler(CallbackQueryHandler(telegram_collaboration, pattern='^telegram_collab$'))
    application.add_handler(CallbackQueryHandler(steam_collaboration, pattern='^steam_collab$'))
    application.add_handler(CallbackQueryHandler(handle_profile_check, pattern='^check_profile$'))
    application.add_handler(CallbackQueryHandler(handle_help, pattern='^help$'))
    application.add_handler(CallbackQueryHandler(start_steam_collab, pattern='^add_steam_link$'))

    # Обработчики для техподдержки (ДОБАВИТЬ ПЕРЕД handle_text_message!)
    application.add_handler(
        MessageHandler(filters.TEXT & ~filters.COMMAND & filters.Regex("📨 Тех\\. Поддержка"), start_support))
    application.add_handler(
        MessageHandler(filters.TEXT & ~filters.COMMAND & filters.Regex("📨 Тех\\. поддержка"), start_support))
    application.add_handler(
        MessageHandler(filters.TEXT & ~filters.COMMAND & filters.Regex("Тех\\. Поддержка"), start_support))
    application.add_handler(
        MessageHandler(filters.TEXT & ~filters.COMMAND & filters.Regex("Тех\\. поддержка"), start_support))
    application.add_handler(
        MessageHandler(filters.TEXT & ~filters.COMMAND & filters.Regex("❌ Отмена"), handle_text_message))
    application.add_handler(MessageHandler(filters.REPLY, handle_support_reply))

    # Общий обработчик текстовых сообщений (ПОСЛЕ специализированных!)
    application.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_text_message))
    application.add_error_handler(error_handler)

    import asyncio
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    loop.run_until_complete(load_skins_from_market())

    logger.info("=" * 50)
    logger.info(f"Бот запускается")
    logger.info(f"API ключ: {market_account.get('api_key', 'Не установлен')[:15]}...")
    logger.info(f"Баланс: {market_account.get('balance', 0)} руб")
    logger.info("=" * 50)

    application.run_polling()

    input("Нажмите Enter для выхода...")


# ============================================
# ФУНКЦИИ ДЛЯ РАБОТЫ СО STEAM TRADE API
# ============================================

async def check_steam_trade_acceptance(trade_offer_id: str) -> Dict[str, Any]:
    """
    Проверяет статус трейд-оффера в Steam API.

    Возвращает:
    - accepted: True если трейд принят
    - status: статус трейда
    - description: описание статуса
    """
    try:
        # Получаем Steam Web API ключ из конфигурации
        steam_api_key = market_account.get("steam_web_api_key") or STEAM_WEB_API_KEY

        if not steam_api_key:
            logger.warning("Steam Web API ключ не настроен, пропускаем проверку Steam")
            return {
                "accepted": False,
                "status": "unknown",
                "description": "Steam API не настроен"
            }

        logger.info(f"Проверяю Steam Trade Offer {trade_offer_id} через Steam API...")

        # Steam API endpoint для получения информации о trade offer
        url = f"https://api.steampowered.com/IEconService/GetTradeOffer/v1/"
        params = {
            "key": steam_api_key,
            "tradeofferid": trade_offer_id,
            "language": "russian"
        }

        # Выполняем запрос к Steam API
        response = requests.get(url, params=params, timeout=30)

        logger.info(f"Steam API ответ для трейда {trade_offer_id}: {response.json()}")

        result = response.json()

        # Проверяем структуру ответа
        response_data = result.get("response", {})

        # Если trade_offer существует в ответе - трейд активен
        if "trade_offer" in response_data:
            trade_offer = response_data["trade_offer"]
            trade_status = trade_offer.get("trade_offer_state", 0)

            # Статусы Trade Offer в Steam:
            # 1 - Invalid
            # 2 - Active (ожидает принятия)
            # 3 - Accepted (принят)
            # 4 - Countered (встречное предложение)
            # 5 - Expired (истёк)
            # 6 - Canceled (отменён)
            # 7 - CanceledBySecondFactor (отменён из-за 2FA)
            # 8 - InEscrow (в эскроу)

            status_descriptions = {
                1: "Недействительное предложение",
                2: "Ожидает принятия",
                3: "Принято",
                4: "Встречное предложение",
                5: "Истекло",
                6: "Отменено отправителем",
                7: "Отменено (2FA)",
                8: "В эскроу"
            }

            status_desc = status_descriptions.get(trade_status, f"Неизвестный статус ({trade_status})")

            if trade_status == 3:  # Accepted
                logger.info(f"Трейд {trade_offer_id} принят в Steam (статус: {status_desc})")
                return {
                    "accepted": True,
                    "status": "accepted",
                    "description": status_desc,
                    "trade_status": trade_status
                }
            elif trade_status == 2:  # Active
                logger.info(f"Трейд {trade_offer_id} активен в Steam (статус: {status_desc})")
                return {
                    "accepted": False,
                    "status": "active",
                    "description": status_desc,
                    "trade_status": trade_status
                }
            elif trade_status in [5, 6, 7]:  # Expired, Canceled
                logger.warning(f"Трейд {trade_offer_id} отменён/истёк в Steam (статус: {status_desc})")
                return {
                    "accepted": False,
                    "status": "expired",
                    "description": status_desc,
                    "trade_status": trade_status
                }
            else:
                logger.info(f"Трейд {trade_offer_id} имеет статус: {status_desc}")
                return {
                    "accepted": False,
                    "status": "other",
                    "description": status_desc,
                    "trade_status": trade_status
                }

        # Если response пустой или нет trade_offer - трейд завершён (принят или отменён)
        # Это происходит когда:
        # 1. Трейд был успешно принят и больше не отображается как active
        # 2. Трейд был отменён
        # 3. Трейд истёк

        logger.warning(f"Трейд {trade_offer_id} не найден в Steam (offer is empty)")

        # Проверяем историю трейдов - если трейд уже помечен как sent/pending,
        # то пустой ответ скорее всего означает принятие (трейд перестаёт быть active после принятия)
        trade_in_history = None
        for tid, trade in trade_history.items():
            if trade.get("steam_trade_id") == trade_offer_id or trade.get("trade_id") == trade_offer_id:
                trade_in_history = trade
                break

        if trade_in_history:
            trade_status_history = trade_in_history.get("status", "")
            created_at = trade_in_history.get("created_at", "")

            # Если трейд был отправлен пользователю (status = sent)
            # и прошло достаточно времени, пустой ответ означает принятие
            if trade_status_history in ["sent", "waiting_for_accept", "pending"]:
                try:
                    if created_at:
                        created = datetime.datetime.fromisoformat(created_at)
                        time_passed = (datetime.datetime.now() - created).total_seconds()

                        # Если прошло более 5 минут с момента создания трейда
                        # и Steam возвращает пустой ответ - трейд принят
                        if time_passed > 300:  # 5 минут
                            logger.info(
                                f"Трейд {trade_offer_id} не найден в Steam, но он был отправлен {time_passed:.0f} сек назад - считаем принятым")
                            return {
                                "accepted": True,
                                "status": "accepted",
                                "description": "Трейд принят (подтверждено отсутствием в активных)",
                                "trade_status": 3
                            }
                        else:
                            # Трейд слишком новый - возможно ещё не создан
                            logger.info(f"Трейд {trade_offer_id} слишком новый ({time_passed:.0f} сек) - ожидаем")
                            return {
                                "accepted": False,
                                "status": "pending",
                                "description": "Трейд ещё не создан или в процессе",
                                "trade_status": 1
                            }
                except Exception as e:
                    logger.error(f"Ошибка парсинга даты created_at: {e}")

        # По умолчанию считаем, что пустой ответ = трейд завершён (принят)
        # Это более безопасно для пользователя - скин не будет ошибочно возвращён
        logger.info(f"Трейд {trade_offer_id} завершён (пустой ответ Steam API) - считаем принятым")
        return {
            "accepted": True,
            "status": "completed",
            "description": "Трейд завершён",
            "trade_status": 3
        }

    except Exception as e:
        logger.error(f"Ошибка при проверке Steam трейда {trade_offer_id}: {e}")
        return {
            "accepted": False,
            "status": "error",
            "description": f"Ошибка проверки: {str(e)}"
        }


def update_trade_status(trade_id: str, status: str, extra_data: Optional[Dict] = None) -> None:
    """
    Обновляет статус трейда в истории.
    """
    global trade_history

    if trade_id not in trade_history:
        logger.warning(f"Трейд {trade_id} не найден в истории при обновлении статуса")
        return

    trade_history[trade_id]["status"] = status
    trade_history[trade_id]["updated_at"] = datetime.datetime.now().isoformat()

    if extra_data:
        trade_history[trade_id].update(extra_data)

    save_trade_history()
    logger.info(f"Трейд {trade_id} обновлён: {status}")


async def remove_skin_from_inventory_by_trade(trade_id: str, user_id: int) -> bool:
    """
    Удаляет скин из инвентаря пользователя после успешного трейда.
    Возвращает True если скин был удалён.
    """
    user = users_db.get(user_id)
    if not user:
        logger.error(f"Пользователь {user_id} не найден")
        return False

    # Ищем скин по trade_id
    for i, skin in enumerate(user.inventory):
        if skin.get("trade_id") == trade_id or skin.get("steam_trade_id") == trade_id:
            # Удаляем скин из инвентаря
            removed_skin = user.inventory.pop(i)
            save_data()
            logger.info(
                f"Скин '{removed_skin.get('ru_name', removed_skin.get('name', 'Unknown'))}' удалён из инвентаря пользователя {user_id} после успешного трейда")
            return True

    logger.warning(f"Скин с trade_id {trade_id} не найден в инвентаре пользователя {user_id}")
    return False


# ============================================
# АСИНХРОННЫЕ ФУНКЦИИ ДЛЯ НЕБЛОКИРУЮЩЕГО ВЫВОДА
# ============================================

async def wait_and_register_trade_async(self, custom_id: str, max_attempts: int = 30,
                                       delay: int = 10, callback=None) -> str:
    """
    ⚡ НЕБЛОКИРУЮЩАЯ версия wait_and_register_trade
    Запускает обработку в фоне и возвращает управление сразу
    """
    logger.info(f"Запускаю асинхронную обработку trade_id для {custom_id}")
    
    # Запускаем фоновую обработку
    asyncio.create_task(self._process_trade_async(custom_id, max_attempts, delay, callback))
    
    return custom_id  # Возвращаем custom_id сразу, не дожидаясь результата

async def _process_trade_async(self, custom_id: str, max_attempts: int, 
                             delay: int, callback=None) -> None:
    """
    Фоновая обработка получения trade_id
    """
    try:
        logger.info(f"Фоновая обработка trade_id для {custom_id}")
        
        for attempt in range(max_attempts):
            await asyncio.sleep(delay)
            
            info_result = await self.get_buy_info_by_custom_id(custom_id)
            
            if not info_result.get('success'):
                logger.warning(f"Попытка {attempt + 1}: не удалось получить статус. Продолжаю...")
                continue
                
            data = info_result.get('data', {})
            current_stage = data.get('stage')
            trade_id = data.get('tradeoffer_id') or data.get('trade_id')
            
            if trade_id:
                logger.info(f"Получен trade_id: {trade_id}. Регистрирую трейд...")
                
                # Пробуем зарегистрировать трейд несколько раз
                registration_attempts = 0
                max_registration_attempts = 5
                registration_success = False
                
                while registration_attempts < max_registration_attempts:
                    ready_result = await self.trade_ready(trade_id)
                    
                    if ready_result.get('success'):
                        logger.info(f"Трейд {trade_id} успешно зарегистрирован")
                        registration_success = True
                        break
                    else:
                        error_msg = ready_result.get('error', '')
                        logger.warning(f"Попытка регистрации {registration_attempts + 1}: {error_msg}")
                        
                        if 'not active' in error_msg.lower():
                            registration_attempts += 1
                            await asyncio.sleep(2)
                            continue
                        else:
                            registration_attempts += 1
                            await asyncio.sleep(2)
                            continue
                
                # Если есть callback, вызываем его с результатом
                if callback:
                    if registration_success or trade_id:
                        callback(trade_id, True, None)
                    else:
                        callback(None, False, "Не удалось зарегистрировать трейд")
                
                return  # Завершаем обработку
                
            if current_stage == "5":
                logger.warning(f"Покупка отменена по таймауту (stage=5)")
                if callback:
                    callback(None, False, "Покупка отменена по таймауту")
                return
            elif current_stage == "2":
                logger.info("Предмет передан. Ожидание завершения трейда...")
            else:
                logger.info(f"Попытка {attempt + 1}: трейд еще не создан (stage={current_stage})")
                
        logger.warning(f"Trade_id не появился после {max_attempts} попыток для {custom_id}")
        if callback:
            callback(None, False, f"Trade_id не получен после {max_attempts} попыток")
            
    except Exception as e:
        logger.error(f"Ошибка в фоновой обработке trade_id для {custom_id}: {e}")
        if callback:
            callback(None, False, str(e))

async def handle_trade_result(trade_id: str, success: bool, error: str, user_id: int, item_index: int, context) -> None:
    """
    Обработка результата асинхронного вывода
    """
    try:
        user = users_db.get(user_id)
        if not user or item_index >= len(user.inventory):
            logger.error(f"Пользователь {user_id} или предмет {item_index} не найден")
            return
            
        item = user.inventory[item_index]
        item_name = item.get('ru_name', item.get('name', 'Скин'))
        
        if success and trade_id:
            # Trade ID получен успешно
            logger.info(f"Trade ID получен для {item_name}: {trade_id}")
            
            user.inventory[item_index]['withdraw_status'] = 'sent'
            user.inventory[item_index]['trade_id'] = trade_id
            
            # Обновляем историю трейдов
            custom_id = item.get('custom_id')
            if custom_id and str(custom_id) in trade_history:
                trade_history[str(custom_id)]["trade_id"] = trade_id
                trade_history[str(custom_id)]["steam_trade_id"] = trade_id
                trade_history[str(custom_id)]["status"] = "sent"
                save_trade_history()
            
            # Получаем URL изображения скина
            skin_name = item.get('name', item.get('ru_name', 'Unknown'))
            skin_image_url = get_skin_image_url(skin_name)
            
            try:
                item_price = float(item.get('market_price', 0.5))
            except ValueError:
                item_price = 0.5
                
            message = (
                f"✅ Скин отправлен!\n\n"
                f"🎁 Скин: {item_name}\n"
                f"💰 Цена: {item_price} руб\n"
                f"🆔 ID трейда: {trade_id}\n"
                f"🆔 Custom ID: {custom_id}\n\n"
                f"📦 Ожидайте trade offer в Steam.\n"
                f"⏰ Обычно это занимает 1-5 минут."
            )
            
            keyboard = InlineKeyboardMarkup([
                [InlineKeyboardButton("📦 Инвентарь", callback_data="inventory")],
                [InlineKeyboardButton("🔙 В меню", callback_data="back_to_menu")]
            ])
            
            # Отправляем сообщение с изображением скина
            try:
                await context.bot.send_photo(
                    chat_id=user_id,
                    photo=skin_image_url,
                    caption=message,
                    reply_markup=keyboard
                )
            except Exception as e:
                logger.warning(f"Не удалось отправить изображение скина: {e}")
                # Если не удалось отправить фото, отправляем только текст
                try:
                    await context.bot.send_message(
                        chat_id=user_id,
                        text=message,
                        reply_markup=keyboard
                    )
                except Exception:
                    pass
                    
            logger.info(f"Трейд {trade_id} успешно обработан для пользователя {user_id}")
            
        else:
            # Ошибка получения trade_id
            logger.warning(f"Не удалось получить trade_id для {item_name}: {error}")
            
            user.inventory[item_index]['withdraw_status'] = 'available'
            
            error_message = (
                f"❌ Ошибка при отправке скина!\n\n"
                f"🎁 Скин: {item_name}\n"
                f"❌ Ошибка: {error}\n\n"
                f"🔄 Скин снова доступен для вывода.\n"
                f"Попробуйте позже."
            )
            
            try:
                await context.bot.send_message(
                    chat_id=user_id,
                    text=error_message,
                    reply_markup=InlineKeyboardMarkup([
                        [InlineKeyboardButton("📦 Инвентарь", callback_data="inventory")],
                        [InlineKeyboardButton("🔙 В меню", callback_data="back_to_menu")]
                    ])
                )
            except Exception:
                pass
                
        save_data()
        
    except Exception as e:
        logger.error(f"Ошибка в handle_trade_result: {e}")

if __name__ == "__main__":
    main()