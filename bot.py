# -*- coding: utf-8 -*-
import os
import logging
import pandas as pd
from datetime import datetime, time
import pytz
from telegram import Update, ReplyKeyboardMarkup, ReplyKeyboardRemove
from telegram.ext import Application, CommandHandler, MessageHandler, ContextTypes, ConversationHandler, filters
import sqlite3
from openpyxl import Workbook
import tempfile
import io
from dotenv import load_dotenv
import asyncio
from telegram import error as telegram_error

# Загрузка переменных окружения
load_dotenv()

# Конфигурация
BOT_TOKEN = '7023342642:AAGWtk_mQ45qjV1H-SwZQnEZUu3BlSJpoJg'
MAIN_ADMIN_ID = 6657610544

# Проверка переменных окружения
if not BOT_TOKEN or not MAIN_ADMIN_ID:
    raise ValueError("BOT_TOKEN или MAIN_ADMIN_ID не указаны в .env файле")

MAIN_ADMIN_ID = int(MAIN_ADMIN_ID)
TIMEZONE = pytz.timezone('Europe/Moscow')

# Настройка логирования
logging.basicConfig(
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    level=logging.INFO
)
logger = logging.getLogger(__name__)

# Состояния для ConversationHandler
CHOOSING_STATUS, CHOOSING_STORE, MAIN_MENU, UPLOAD_PHOTO, ADMIN_MENU, ADD_STORE_MANUAL, ADD_STORE_EXCEL, PROCESS_EXCEL, VIEW_REQUESTS, CHOOSING_SECURITY = range(
    10)


# Декоратор для ограничения доступа к функциям главного администратора
def restrict_to_main_admin(func):
    async def wrapper(update: Update, context: ContextTypes.DEFAULT_TYPE, *args, **kwargs):
        if update.effective_user.id != MAIN_ADMIN_ID:
            await update.message.reply_text("Доступ запрещен.")
            logger.warning(
                f"Несанкционированный доступ: {update.effective_user.id} попытался выполнить {func.__name__}")
            return
        return await func(update, context, *args, **kwargs)

    return wrapper


# Инициализация базы данных
def init_db():
    """Инициализация базы данных SQLite"""
    with sqlite3.connect('bot_database.db') as conn:
        cursor = conn.cursor()

        # Таблица новых пользователей
        cursor.execute('''
        CREATE TABLE IF NOT EXISTS new_users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            telegram_id INTEGER UNIQUE,
            full_name TEXT,
            status TEXT,
            store_info TEXT,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP
        )
        ''')

        # Таблица магазинов
        cursor.execute('''
        CREATE TABLE IF NOT EXISTS stores (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            store_number TEXT,
            address TEXT,
            security_id INTEGER
        )
        ''')

        # Таблица сотрудников СБ
        cursor.execute('''
        CREATE TABLE IF NOT EXISTS security_staff (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            telegram_id INTEGER UNIQUE,
            full_name TEXT,
            access TEXT
        )
        ''')

        # Таблица администраторов
        cursor.execute('''
        CREATE TABLE IF NOT EXISTS administrators (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            telegram_id INTEGER UNIQUE,
            full_name TEXT,
            store_id INTEGER,
            access TEXT
        )
        ''')

        # Таблица отчетов
        cursor.execute('''
        CREATE TABLE IF NOT EXISTS reports (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            store_id INTEGER,
            date TEXT,
            morning_report TEXT DEFAULT 'Нет',
            remote_report TEXT DEFAULT 'Нет',
            lr_report TEXT DEFAULT 'Нет',
            dds_report TEXT DEFAULT 'Нет',
            morning_photo BLOB,
            remote_photo BLOB,
            lr_photo BLOB,
            dds_photo BLOB
        )
        ''')

        # Таблица графиков ЛР
        cursor.execute('''
        CREATE TABLE IF NOT EXISTS lr_schedules (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            store_id INTEGER UNIQUE,
            schedule BLOB,
            updated_at TEXT
        )
        ''')

        # Создание индексов
        cursor.execute('CREATE INDEX IF NOT EXISTS idx_new_users_telegram_id ON new_users (telegram_id)')
        cursor.execute('CREATE INDEX IF NOT EXISTS idx_stores_id ON stores (id)')
        cursor.execute('CREATE INDEX IF NOT EXISTS idx_administrators_telegram_id ON administrators (telegram_id)')
        cursor.execute('CREATE INDEX IF NOT EXISTS idx_security_staff_telegram_id ON security_staff (telegram_id)')
        cursor.execute('CREATE INDEX IF NOT EXISTS idx_reports_store_id ON reports (store_id)')

        conn.commit()
    logger.info("База данных инициализирована")


# Функции для работы с базой данных
def get_db_connection():
    """Возвращает соединение с базой данных"""
    return sqlite3.connect('bot_database.db')


def get_pending_requests():
    """Получить все pending заявки"""
    try:
        with get_db_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(
                'SELECT id, telegram_id, full_name, status, store_info, created_at FROM new_users ORDER BY created_at DESC')
            requests = cursor.fetchall()
        return requests
    except Exception as e:
        logger.error(f"Ошибка при получении заявок: {e}")
        return []


def get_user_status(telegram_id):
    """Получить статус пользователя"""
    try:
        with get_db_connection() as conn:
            cursor = conn.cursor()
            cursor.execute('''
                SELECT 'admin' as status FROM administrators WHERE telegram_id = ? AND access = 'Да'
                UNION
                SELECT 'security' as status FROM security_staff WHERE telegram_id = ? AND access = 'Да'
                UNION
                SELECT status FROM new_users WHERE telegram_id = ?
            ''', (telegram_id, telegram_id, telegram_id))
            result = cursor.fetchone()
            return result[0] if result else None
    except Exception as e:
        logger.error(f"Ошибка при получении статуса пользователя {telegram_id}: {e}")
        return None


def add_new_user(telegram_id, full_name, status, store_info=None):
    """Добавить или обновить нового пользователя"""
    if not full_name or len(full_name) > 255:
        raise ValueError("Некорректное ФИО")
    if status not in ['администратор', 'сотрудник сб']:
        raise ValueError("Некорректный статус")

    try:
        with get_db_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(
                'INSERT OR REPLACE INTO new_users (telegram_id, full_name, status, store_info) VALUES (?, ?, ?, ?)',
                (telegram_id, full_name, status, store_info))
            conn.commit()
            logger.info(f"Добавлен/обновлен пользователь: {telegram_id}, {full_name}, {status}")
    except Exception as e:
        logger.error(f"Ошибка при добавлении пользователя {telegram_id}: {e}")
        raise


def get_all_stores(context: ContextTypes.DEFAULT_TYPE):
    """Получить все магазины с кэшированием"""
    try:
        if 'stores' not in context.bot_data:
            with get_db_connection() as conn:
                cursor = conn.cursor()
                cursor.execute('SELECT id, store_number, address FROM stores')
                context.bot_data['stores'] = cursor.fetchall()
        return context.bot_data['stores']
    except Exception as e:
        logger.error(f"Ошибка при получении списка магазинов: {e}")
        return []


def get_store_by_id(store_id):
    """Получить информацию о магазине по ID"""
    try:
        with get_db_connection() as conn:
            cursor = conn.cursor()
            cursor.execute('SELECT * FROM stores WHERE id = ?', (store_id,))
            return cursor.fetchone()
    except Exception as e:
        logger.error(f"Ошибка при получении магазина {store_id}: {e}")
        return None


def get_security_by_store(store_id):
    """Получить ID сотрудника СБ для магазина"""
    try:
        with get_db_connection() as conn:
            cursor = conn.cursor()
            cursor.execute('SELECT security_id FROM stores WHERE id = ?', (store_id,))
            security_id = cursor.fetchone()
            if security_id:
                cursor.execute('SELECT telegram_id FROM security_staff WHERE id = ? AND access = "Да"',
                               (security_id[0],))
                telegram_id = cursor.fetchone()
                return telegram_id[0] if telegram_id else None
        return None
    except Exception as e:
        logger.error(f"Ошибка при получении сотрудника СБ для магазина {store_id}: {e}")
        return None


def update_report(store_id, report_type, photo_data=None):
    """Обновить отчет для магазина"""
    try:
        with get_db_connection() as conn:
            cursor = conn.cursor()
            today = datetime.now(TIMEZONE).strftime('%Y-%m-%d')

            cursor.execute('SELECT id FROM reports WHERE store_id = ? AND date = ?', (store_id, today))
            existing_report = cursor.fetchone()

            if existing_report:
                if report_type == 'morning':
                    cursor.execute('UPDATE reports SET morning_report = ?, morning_photo = ? WHERE id = ?',
                                   ('Да', photo_data, existing_report[0]))
                elif report_type == 'remote':
                    cursor.execute('UPDATE reports SET remote_report = ?, remote_photo = ? WHERE id = ?',
                                   ('Да', photo_data, existing_report[0]))
                elif report_type == 'lr':
                    cursor.execute('UPDATE reports SET lr_report = ?, lr_photo = ? WHERE id = ?',
                                   ('Да', photo_data, existing_report[0]))
                elif report_type == 'dds':
                    cursor.execute('UPDATE reports SET dds_report = ?, dds_photo = ? WHERE id = ?',
                                   ('Да', photo_data, existing_report[0]))
            else:
                if report_type == 'morning':
                    cursor.execute(
                        'INSERT INTO reports (store_id, date, morning_report, morning_photo) VALUES (?, ?, ?, ?)',
                        (store_id, today, 'Да', photo_data))
                elif report_type == 'remote':
                    cursor.execute(
                        'INSERT INTO reports (store_id, date, remote_report, remote_photo) VALUES (?, ?, ?, ?)',
                        (store_id, today, 'Да', photo_data))
                elif report_type == 'lr':
                    cursor.execute('INSERT INTO reports (store_id, date, lr_report, lr_photo) VALUES (?, ?, ?, ?)',
                                   (store_id, today, 'Да', photo_data))
                elif report_type == 'dds':
                    cursor.execute('INSERT INTO reports (store_id, date, dds_report, dds_photo) VALUES (?, ?, ?, ?)',
                                   (store_id, today, 'Да', photo_data))

            conn.commit()
            logger.info(f"Обновлен отчет {report_type} для магазина {store_id}")
    except Exception as e:
        logger.error(f"Ошибка при обновлении отчета {report_type} для магазина {store_id}: {e}")
        raise


def update_lr_schedule(store_id, schedule_data):
    """Обновить график ЛР для магазина"""
    try:
        with get_db_connection() as conn:
            cursor = conn.cursor()
            now = datetime.now(TIMEZONE).strftime('%Y-%m-%d %H:%M:%S')

            cursor.execute('SELECT id FROM lr_schedules WHERE store_id = ?', (store_id,))
            existing = cursor.fetchone()

            if existing:
                cursor.execute('UPDATE lr_schedules SET schedule = ?, updated_at = ? WHERE store_id = ?',
                               (schedule_data, now, store_id))
            else:
                cursor.execute('INSERT INTO lr_schedules (store_id, schedule, updated_at) VALUES (?, ?, ?)',
                               (store_id, schedule_data, now))

            conn.commit()
            logger.info(f"Обновлен график ЛР для магазина {store_id}")
    except Exception as e:
        logger.error(f"Ошибка при обновлении графика ЛР для магазина {store_id}: {e}")
        raise


def get_lr_schedule(store_id):
    """Получить график ЛР для магазина"""
    try:
        with get_db_connection() as conn:
            cursor = conn.cursor()
            cursor.execute('SELECT schedule FROM lr_schedules WHERE store_id = ?', (store_id,))
            schedule = cursor.fetchone()
            return schedule[0] if schedule else None
    except Exception as e:
        logger.error(f"Ошибка при получении графика ЛР для магазина {store_id}: {e}")
        return None


def get_all_lr_schedules():
    """Получить все графики ЛР"""
    try:
        with get_db_connection() as conn:
            cursor = conn.cursor()
            cursor.execute('''
                SELECT s.store_number, s.address, l.schedule
                FROM lr_schedules l
                JOIN stores s ON l.store_id = s.id
            ''')
            return cursor.fetchall()
    except Exception as e:
        logger.error(f"Ошибка при получении всех графиков ЛР: {e}")
        return []


def get_today_reports():
    """Получить отчеты за текущий день"""
    try:
        with get_db_connection() as conn:
            cursor = conn.cursor()
            today = datetime.now(TIMEZONE).strftime('%Y-%m-%d')

            cursor.execute('''
                SELECT s.address, r.morning_report, r.remote_report, r.lr_report, r.dds_report
                FROM stores s
                LEFT JOIN reports r ON s.id = r.store_id AND r.date = ?
            ''', (today,))

            return cursor.fetchall()
    except Exception as e:
        logger.error(f"Ошибка при получении отчетов за сегодня: {e}")
        return []


def get_missing_reports(report_type):
    """Получить магазины, не предоставившие отчет"""
    try:
        with get_db_connection() as conn:
            cursor = conn.cursor()
            today = datetime.now(TIMEZONE).strftime('%Y-%m-%d')

            query = f'''
                SELECT s.address 
                FROM stores s
                LEFT JOIN reports r ON s.id = r.store_id AND r.date = ?
                WHERE r.{report_type}_report IS NULL OR r.{report_type}_report = 'Нет'
            '''
            cursor.execute(query, (today,))
            return [store[0] for store in cursor.fetchall()]
    except Exception as e:
        logger.error(f"Ошибка при получении непредоставленных отчетов {report_type}: {e}")
        return []


def reset_daily_reports():
    """Сброс отчетов за текущий день"""
    try:
        today = datetime.now(TIMEZONE).strftime('%Y-%m-%d')
        with get_db_connection() as conn:
            cursor = conn.cursor()
            cursor.execute('DELETE FROM reports WHERE date = ?', (today,))
            conn.commit()
            logger.info(f"Отчеты за {today} сброшены")
    except Exception as e:
        logger.error(f"Ошибка при сбросе отчетов: {e}")


def get_all_security_staff():
    """Получить всех сотрудников СБ"""
    try:
        with get_db_connection() as conn:
            cursor = conn.cursor()
            cursor.execute('SELECT telegram_id FROM security_staff WHERE access = "Да"')
            return cursor.fetchall()
    except Exception as e:
        logger.error(f"Ошибка при получении сотрудников СБ: {e}")
        return []


def get_admin_by_store_address(store_address):
    """Получить ID администратора по адресу магазина"""
    try:
        with get_db_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(
                'SELECT a.telegram_id FROM administrators a JOIN stores s ON a.store_id = s.id WHERE s.address = ? AND a.access = "Да"',
                (store_address,))
            admin = cursor.fetchone()
            return admin[0] if admin else None
    except Exception as e:
        logger.error(f"Ошибка при получении администратора по адресу {store_address}: {e}")
        return None


# Функции для работы с Excel
def create_reports_excel():
    """Создать Excel-файл с отчетами"""
    try:
        reports = get_today_reports()

        wb = Workbook()
        ws = wb.active
        ws.title = "Отчеты за сегодня"

        headers = ["Адрес магазина", "Утренний отчет", "Удаленка", "ЛР", "ДДС"]
        for col, header in enumerate(headers, 1):
            ws.cell(row=1, column=col, value=header)

        for row, report in enumerate(reports, 2):
            ws.cell(row=row, column=1, value=report[0])
            ws.cell(row=row, column=2, value=report[1] or 'Нет')
            ws.cell(row=row, column=3, value=report[2] or 'Нет')
            ws.cell(row=row, column=4, value=report[3] or 'Нет')
            ws.cell(row=row, column=5, value=report[4] or 'Нет')

        temp_file = tempfile.NamedTemporaryFile(delete=False, suffix='.xlsx')
        wb.save(temp_file.name)
        temp_file.close()

        if not os.path.exists(temp_file.name):
            raise RuntimeError("Не удалось создать Excel-файл")

        return temp_file.name
    except Exception as e:
        logger.error(f"Ошибка при создании Excel-файла: {e}")
        raise


# Функции для администратора бота
@restrict_to_main_admin
async def admin_bot_menu(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Меню администратора бота"""
    try:
        keyboard = [
            ['➕ Добавить магазин вручную', '📊 Загрузить магазины из Excel'],
            ['👥 Управление пользователями', '📋 Список всех пользователей'],
            ['🏪 Список магазинов', '📝 Просмотр заявок'],
            ['⚙️ Настройка привязки СБ', '↩️ Главное меню']
        ]
        reply_markup = ReplyKeyboardMarkup(keyboard, resize_keyboard=True)
        await update.message.reply_text("Меню администратора бота:", reply_markup=reply_markup)
        logger.info(f"Администратор {update.effective_user.id} вошел в меню администратора")
        return ADMIN_MENU
    except Exception as e:
        logger.error(f"Ошибка в admin_bot_menu: {e}")
        await update.message.reply_text(f"Ошибка: {e}")
        return ConversationHandler.END


async def handle_admin_bot_choice(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Обработка выбора в меню администратора бота"""
    try:
        choice = update.message.text
        user = update.effective_user
        logger.info(f"Администратор {user.id} выбрал: {choice}")

        if user.id != MAIN_ADMIN_ID:
            await update.message.reply_text("Доступ запрещен.")
            logger.warning(f"Несанкционированный доступ к меню администратора: {user.id}")
            return ConversationHandler.END

        if choice == '➕ Добавить магазин вручную':
            keyboard = [['Отмена']]
            reply_markup = ReplyKeyboardMarkup(keyboard, resize_keyboard=True)
            await update.message.reply_text(
                "Введите данные магазина в формате:\n"
                "Номер магазина;Адрес магазина\n\n"
                "Например: 123;ул. Ленина, д. 1",
                reply_markup=reply_markup
            )
            return ADD_STORE_MANUAL

        elif choice == '📊 Загрузить магазины из Excel':
            keyboard = [['Отмена']]
            reply_markup = ReplyKeyboardMarkup(keyboard, resize_keyboard=True)
            await update.message.reply_text(
                "Пожалуйста, отправьте Excel файл с двумя колонками:\n"
                "1. Номер магазина\n"
                "2. Адрес магазина",
                reply_markup=reply_markup
            )
            return ADD_STORE_EXCEL

        elif choice == '👥 Управление пользователями':
            await manage_users(update, context)
            await admin_bot_menu(update, context)
            return ADMIN_MENU

        elif choice == '📋 Список всех пользователей':
            await send_users_excel(update, context)
            await admin_bot_menu(update, context)
            return ADMIN_MENU

        elif choice == '🏪 Список магазинов':
            await send_stores_list(update, context)
            await admin_bot_menu(update, context)
            return ADMIN_MENU

        elif choice == '📝 Просмотр заявок':
            await view_pending_requests(update, context)
            return VIEW_REQUESTS

        elif choice == '⚙️ Настройка привязки СБ':
            await setup_security_binding(update, context)
            await admin_bot_menu(update, context)
            return ADMIN_MENU

        elif choice == '↩️ Главное меню':
            await start(update, context)
            return ConversationHandler.END

        elif choice == 'Отмена':
            await cancel(update, context)
            return ConversationHandler.END

        else:
            await update.message.reply_text("Пожалуйста, выберите опцию из меню.")
            await admin_bot_menu(update, context)
            return ADMIN_MENU
    except Exception as e:
        logger.error(f"Ошибка в handle_admin_bot_choice: {e}")
        await update.message.reply_text(f"Ошибка: {e}")
        await admin_bot_menu(update, context)
        return ADMIN_MENU


async def view_pending_requests(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Просмотр pending заявок"""
    try:
        if update.effective_user.id != MAIN_ADMIN_ID:
            await update.message.reply_text("Доступ запрещен.")
            return ConversationHandler.END

        requests = get_pending_requests()

        if not requests:
            await update.message.reply_text("Нет pending заявок.")
            await admin_bot_menu(update, context)
            return ADMIN_MENU

        context.user_data['pending_requests'] = requests
        context.user_data['current_request_index'] = 0

        await show_request(update, context, 0)
        return VIEW_REQUESTS
    except Exception as e:
        logger.error(f"Ошибка в view_pending_requests: {e}")
        await update.message.reply_text(f"Ошибка: {e}")
        await admin_bot_menu(update, context)
        return ADMIN_MENU


async def show_request(update: Update, context: ContextTypes.DEFAULT_TYPE, index: int):
    """Показать конкретную заявку"""
    try:
        requests = context.user_data.get('pending_requests', [])

        if not requests or index >= len(requests):
            await update.message.reply_text("Заявки не найдены.")
            await admin_bot_menu(update, context)
            return ADMIN_MENU

        request_id, telegram_id, full_name, status, store_info, created_at = requests[index]

        message = f"📋 Заявка #{index + 1} из {len(requests)}\n\n"
        message += f"👤 Пользователь: {full_name}\n"
        message += f"🆔 ID: {telegram_id}\n"
        message += f"📊 Статус: {status}\n"

        if store_info:
            message += f"🏪 Магазин: {store_info}\n"

        message += f"📅 Дата подачи: {created_at}\n\n"
        message += "Используйте кнопки для управления заявкой:"

        keyboard = [
            ['✅ Одобрить', '❌ Отклонить'],
            ['⬅️ Предыдущая', '➡️ Следующая'],
            ['📋 Все заявки', '↩️ В меню']
        ]

        reply_markup = ReplyKeyboardMarkup(keyboard, resize_keyboard=True)
        await update.message.reply_text(message, reply_markup=reply_markup)
        return VIEW_REQUESTS
    except Exception as e:
        logger.error(f"Ошибка в show_request: {e}")
        await update.message.reply_text(f"Ошибка: {e}")
        await admin_bot_menu(update, context)
        return ADMIN_MENU


async def handle_request_action(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Обработка действий с заявками"""
    try:
        if update.effective_user.id != MAIN_ADMIN_ID:
            await update.message.reply_text("Доступ запрещен.")
            return ConversationHandler.END

        choice = update.message.text
        requests = context.user_data.get('pending_requests', [])
        current_index = context.user_data.get('current_request_index', 0)

        if not requests:
            await update.message.reply_text("Нет заявки для обработки.")
            await admin_bot_menu(update, context)
            return ADMIN_MENU

        if choice == '✅ Одобрить':
            await approve_specific_request(update, context, requests[current_index])
            requests = get_pending_requests()
            context.user_data['pending_requests'] = requests

            if not requests:
                await update.message.reply_text("Все заявки обработаны!")
                await admin_bot_menu(update, context)
                return ADMIN_MENU

            new_index = min(current_index, len(requests) - 1)
            context.user_data['current_request_index'] = new_index
            await show_request(update, context, new_index)

        elif choice == '❌ Отклонить':
            await reject_specific_request(update, context, requests[current_index])
            requests = get_pending_requests()
            context.user_data['pending_requests'] = requests

            if not requests:
                await update.message.reply_text("Все заявки обработаны!")
                await admin_bot_menu(update, context)
                return ADMIN_MENU

            new_index = min(current_index, len(requests) - 1)
            context.user_data['current_request_index'] = new_index
            await show_request(update, context, new_index)

        elif choice == '⬅️ Предыдущая':
            new_index = max(0, current_index - 1)
            context.user_data['current_request_index'] = new_index
            await show_request(update, context, new_index)

        elif choice == '➡️ Следующая':
            new_index = min(len(requests) - 1, current_index + 1)
            context.user_data['current_request_index'] = new_index
            await show_request(update, context, new_index)

        elif choice == '📋 Все заявки':
            await view_all_requests(update, context)
            await admin_bot_menu(update, context)
            return ADMIN_MENU

        elif choice == '↩️ В меню':
            await admin_bot_menu(update, context)
            return ADMIN_MENU

        else:
            await update.message.reply_text("Пожалуйста, выберите опцию из меню.")
            await admin_bot_menu(update, context)
            return VIEW_REQUESTS
    except Exception as e:
        logger.error(f"Ошибка в handle_request_action: {e}")
        await update.message.reply_text(f"Ошибка: {e}")
        await admin_bot_menu(update, context)
        return ADMIN_MENU


async def approve_specific_request(update: Update, context: ContextTypes.DEFAULT_TYPE, request):
    """Одобрить конкретную заявку"""
    try:
        request_id, telegram_id, full_name, status, store_info, created_at = request

        with get_db_connection() as conn:
            cursor = conn.cursor()

            # Проверяем, существует ли уже пользователь с таким статусом
            if status == 'администратор':
                cursor.execute('SELECT id FROM administrators WHERE telegram_id = ?', (telegram_id,))
                if cursor.fetchone():
                    await update.message.reply_text(f"Пользователь {full_name} уже является администратором.")
                    return

            elif status == 'сотрудник сб':
                cursor.execute('SELECT id FROM security_staff WHERE telegram_id = ?', (telegram_id,))
                if cursor.fetchone():
                    await update.message.reply_text(f"Пользователь {full_name} уже является сотрудником СБ.")
                    return

            cursor.execute('BEGIN TRANSACTION')
            try:
                if status == 'администратор':
                    store_number = store_info.split(' - ')[0] if store_info else None
                    store_id = None

                    if store_number:
                        cursor.execute('SELECT id FROM stores WHERE store_number = ?', (store_number,))
                        store_result = cursor.fetchone()
                        if store_result:
                            store_id = store_result[0]

                    cursor.execute(
                        'INSERT INTO administrators (telegram_id, full_name, store_id, access) VALUES (?, ?, ?, "Да")',
                        (telegram_id, full_name, store_id))

                elif status == 'сотрудник сб':
                    cursor.execute('INSERT INTO security_staff (telegram_id, full_name, access) VALUES (?, ?, "Да")',
                                   (telegram_id, full_name))

                cursor.execute('DELETE FROM new_users WHERE id = ?', (request_id,))
                conn.commit()

                try:
                    await context.bot.send_message(
                        chat_id=telegram_id,
                        text="✅ Ваша заявка одобрена! Теперь у вас есть доступ к боту."
                    )
                except telegram_error.Forbidden:
                    logger.warning(f"Не удалось уведомить {telegram_id}: бот заблокирован")

                await update.message.reply_text(f"✅ Заявка от {full_name} одобрена!")
                logger.info(f"Одобрена заявка: {telegram_id}, {full_name}, {status}")

            except sqlite3.IntegrityError:
                conn.rollback()
                await update.message.reply_text(f"❌ Пользователь {full_name} уже существует в системе.")

            except Exception as e:
                conn.rollback()
                logger.error(f"Ошибка при одобрении заявки {telegram_id}: {e}")
                await update.message.reply_text(f"❌ Ошибка при одобрении заявки: {e}")

    except Exception as e:
        logger.error(f"Ошибка в approve_specific_request: {e}")
        await update.message.reply_text(f"❌ Ошибка: {e}")


async def reject_specific_request(update: Update, context: ContextTypes.DEFAULT_TYPE, request):
    """Отклонить конкретную заявку"""
    try:
        request_id, telegram_id, full_name, status, store_info, created_at = request

        with get_db_connection() as conn:
            cursor = conn.cursor()
            cursor.execute('DELETE FROM new_users WHERE id = ?', (request_id,))
            conn.commit()

            try:
                await context.bot.send_message(
                    chat_id=telegram_id,
                    text="❌ Ваша заявка отклонена администратором."
                )
            except telegram_error.Forbidden:
                logger.warning(f"Не удалось уведомить {telegram_id}: бот заблокирован")

            await update.message.reply_text(f"❌ Заявка от {full_name} отклонена.")
            logger.info(f"Отклонена заявка: {telegram_id}, {full_name}")
    except Exception as e:
        logger.error(f"Ошибка в reject_specific_request: {e}")
        await update.message.reply_text(f"❌ Ошибка: {e}")
        await admin_bot_menu(update, context)


async def view_all_requests(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Показать список всех заявок"""
    try:
        if update.effective_user.id != MAIN_ADMIN_ID:
            await update.message.reply_text("Доступ запрещен.")
            return

        requests = get_pending_requests()

        if not requests:
            await update.message.reply_text("Нет pending заявок.")
            return

        message = "📋 Все pending заявки:\n\n"

        for i, (request_id, telegram_id, full_name, status, store_info, created_at) in enumerate(requests, 1):
            message += f"{i}. {full_name} ({status})"
            if store_info:
                message += f" - {store_info}"
            message += f" - ID: {telegram_id}\n"

        message += "\nИспользуйте команды:\n"
        message += "/approve_user [ID] - одобрить заявку\n"
        message += "/reject_user [ID] - отклонить заявку\n"
        message += "Или используйте меню просмотра заявок для пошаговой обработки."

        await update.message.reply_text(message)
    except Exception as e:
        logger.error(f"Ошибка в view_all_requests: {e}")
        await update.message.reply_text(f"Ошибка: {e}")
        await admin_bot_menu(update, context)


async def add_store_manual(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Добавление магазина вручную"""
    try:
        if update.effective_user.id != MAIN_ADMIN_ID:
            await update.message.reply_text("Доступ запрещен.")
            return ConversationHandler.END

        if update.message.text == 'Отмена':
            await cancel(update, context)
            return ConversationHandler.END

        data = update.message.text.split(';')
        if len(data) != 2:
            await update.message.reply_text("Неверный формат. Используйте: Номер;Адрес")
            return ADD_STORE_MANUAL

        store_number = data[0].strip()
        store_address = data[1].strip()

        if not store_number or not store_address:
            await update.message.reply_text("Номер и адрес магазина не могут быть пустыми.")
            return ADD_STORE_MANUAL

        with get_db_connection() as conn:
            cursor = conn.cursor()
            cursor.execute('INSERT INTO stores (store_number, address) VALUES (?, ?)',
                           (store_number, store_address))
            conn.commit()

        context.bot_data.pop('stores', None)  # Сброс кэша магазинов
        await update.message.reply_text(f"Магазин '{store_number}' успешно добавлен!")
        logger.info(f"Добавлен магазин: {store_number} - {store_address}")
        await admin_bot_menu(update, context)
        return ADMIN_MENU
    except Exception as e:
        logger.error(f"Ошибка в add_store_manual: {e}")
        await update.message.reply_text(f"Ошибка при добавлении магазина: {e}")
        await admin_bot_menu(update, context)
        return ADMIN_MENU


async def add_store_excel(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Обработка загрузки Excel файла с магазинами"""
    try:
        if update.effective_user.id != MAIN_ADMIN_ID:
            await update.message.reply_text("Доступ запрещен.")
            return ConversationHandler.END

        if update.message.text == 'Отмена':
            await cancel(update, context)
            return ConversationHandler.END

        if not update.message.document:
            await update.message.reply_text("Пожалуйста, отправьте Excel файл")
            return ADD_STORE_EXCEL

        document = update.message.document
        if not document.file_name.endswith(('.xlsx', '.xls', '.xlsm')):
            await update.message.reply_text("Пожалуйста, отправьте файл в формате Excel (.xlsx, .xls или .xlsm)")
            return ADD_STORE_EXCEL

        if document.file_size > 10 * 1024 * 1024:  # 10 MB
            await update.message.reply_text("Файл слишком большой. Максимальный размер: 10 МБ.")
            return ADD_STORE_EXCEL

        file = await document.get_file()
        file_bytes = await file.download_as_bytearray()

        df = pd.read_excel(io.BytesIO(file_bytes))

        if len(df.columns) < 2:
            await update.message.reply_text("Файл должен содержать минимум 2 колонки: номер магазина и адрес")
            return ADD_STORE_EXCEL

        stores_data = []
        for _, row in df.iterrows():
            store_number = str(row.iloc[0]).strip()
            store_address = str(row.iloc[1]).strip()
            if store_number and store_address:
                stores_data.append((store_number, store_address))

        context.user_data['stores_to_add'] = stores_data

        preview = "Найдены магазины для добавления:\n\n"
        for i, (number, address) in enumerate(stores_data[:10], 1):
            preview += f"{i}. {number} - {address}\n"

        if len(stores_data) > 10:
            preview += f"\n... и еще {len(stores_data) - 10} магазинов"

        keyboard = [['✅ Подтвердить добавление', '❌ Отменить']]
        reply_markup = ReplyKeyboardMarkup(keyboard, resize_keyboard=True)

        await update.message.reply_text(preview, reply_markup=reply_markup)
        return PROCESS_EXCEL
    except Exception as e:
        logger.error(f"Ошибка в add_store_excel: {e}")
        await update.message.reply_text(f"Ошибка при обработке файла: {e}")
        await admin_bot_menu(update, context)
        return ADMIN_MENU


async def process_excel_confirmation(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Обработка подтверждения добавления магазинов из Excel"""
    try:
        if update.effective_user.id != MAIN_ADMIN_ID:
            await update.message.reply_text("Доступ запрещен.")
            return ConversationHandler.END

        choice = update.message.text
        stores_data = context.user_data.get('stores_to_add', [])

        if choice == '✅ Подтвердить добавление' and stores_data:
            with get_db_connection() as conn:
                cursor = conn.cursor()
                added_count = 0

                for store_number, store_address in stores_data:
                    try:
                        cursor.execute('INSERT INTO stores (store_number, address) VALUES (?, ?)',
                                       (store_number, store_address))
                        added_count += 1
                    except sqlite3.IntegrityError:
                        continue

                conn.commit()
                logger.info(f"Добавлено {added_count} магазинов из Excel")

            context.bot_data.pop('stores', None)  # Сброс кэша магазинов
            await update.message.reply_text(
                f"Успешно добавлено {added_count} магазинов из {len(stores_data)}!",
                reply_markup=ReplyKeyboardRemove()
            )
        else:
            await update.message.reply_text("Добавление отменено.", reply_markup=ReplyKeyboardRemove())

        await admin_bot_menu(update, context)
        return ADMIN_MENU
    except Exception as e:
        logger.error(f"Ошибка в process_excel_confirmation: {e}")
        await update.message.reply_text(f"Ошибка: {e}")
        await admin_bot_menu(update, context)
        return ADMIN_MENU


async def manage_users(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Управление пользователями"""
    try:
        if update.effective_user.id != MAIN_ADMIN_ID:
            await update.message.reply_text("Доступ запрещен.")
            return

        # Получаем все типы пользователей
        with get_db_connection() as conn:
            cursor = conn.cursor()

            # Новые пользователи (заявки)
            cursor.execute('SELECT telegram_id, full_name, status, store_info FROM new_users')
            new_users = cursor.fetchall()

            # Администраторы
            cursor.execute('''
                SELECT a.telegram_id, a.full_name, s.store_number, a.access 
                FROM administrators a 
                LEFT JOIN stores s ON a.store_id = s.id
            ''')
            admins = cursor.fetchall()

            # Сотрудники СБ
            cursor.execute('SELECT telegram_id, full_name, access FROM security_staff')
            security = cursor.fetchall()

        message = "👥 Управление пользователями:\n\n"

        if new_users:
            message += "📝 Заявки на рассмотрение:\n"
            for user_id, full_name, status, store_info in new_users:
                message += f"• {full_name} ({status})"
                if store_info:
                    message += f" - {store_info}"
                message += f" - ID: {user_id}\n"
            message += "\n"

        if admins:
            message += "👨‍💼 Администраторы:\n"
            for user_id, full_name, store_number, access in admins:
                message += f"• {full_name}"
                if store_number:
                    message += f" - магазин {store_number}"
                message += f" - доступ: {access} - ID: {user_id}\n"
            message += "\n"

        if security:
            message += "🛡️ Сотрудники СБ:\n"
            for user_id, full_name, access in security:
                message += f"• {full_name} - доступ: {access} - ID: {user_id}\n"

        message += "\nКоманды для управления:\n"
        message += "/approve_user [ID] - одобрить заявку\n"
        message += "/reject_user [ID] - отклонить заявку\n"
        message += "/admin_menu - меню администратора\n"
        message += "/view_requests - просмотр заявок\n"

        await update.message.reply_text(message)

    except Exception as e:
        logger.error(f"Ошибка в manage_users: {e}")
        await update.message.reply_text(f"Ошибка: {e}")


async def approve_user(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Одобрение пользователя по команде"""
    try:
        if update.effective_user.id != MAIN_ADMIN_ID:
            await update.message.reply_text("Доступ запрещен.")
            return

        if not context.args:
            await update.message.reply_text("Использование: /approve_user [ID_пользователя]")
            return

        user_id = int(context.args[0])
        with get_db_connection() as conn:
            cursor = conn.cursor()
            cursor.execute('SELECT full_name, status, store_info FROM new_users WHERE telegram_id = ?', (user_id,))
            user_info = cursor.fetchone()

            if not user_info:
                await update.message.reply_text("Пользователь не найден.")
                return

            full_name, status, store_info = user_info

            cursor.execute('BEGIN TRANSACTION')
            try:
                if status == 'администратор':
                    store_number = store_info.split(' - ')[0] if store_info else None
                    store_id = None
                    if store_number:
                        cursor.execute('SELECT id FROM stores WHERE store_number = ?', (store_number,))
                        store_result = cursor.fetchone()
                        if store_result:
                            store_id = store_result[0]

                    cursor.execute(
                        'INSERT OR IGNORE INTO administrators (telegram_id, full_name, store_id, access) VALUES (?, ?, ?, "Да")',
                        (user_id, full_name, store_id))
                elif status == 'сотрудник сб':
                    cursor.execute(
                        'INSERT OR IGNORE INTO security_staff (telegram_id, full_name, access) VALUES (?, ?, "Да")',
                        (user_id, full_name))

                cursor.execute('DELETE FROM new_users WHERE telegram_id = ?', (user_id,))
                conn.commit()

                try:
                    await context.bot.send_message(
                        chat_id=user_id,
                        text="✅ Ваша заявка одобрена! Теперь у вас есть доступ к боту."
                    )
                except telegram_error.Forbidden:
                    logger.warning(f"Не удалось уведомить {user_id}: бот заблокирован")

                await update.message.reply_text(f"Пользователь {full_name} одобрен.")
                logger.info(f"Одобрен пользователь: {user_id}, {full_name}, {status}")

            except Exception as e:
                conn.rollback()
                logger.error(f"Ошибка при одобрении пользователя {user_id}: {e}")
                await update.message.reply_text(f"Ошибка: {e}")
                raise
        await admin_bot_menu(update, context)
    except Exception as e:
        logger.error(f"Ошибка в approve_user: {e}")
        await update.message.reply_text(f"Ошибка: {e}")
        await admin_bot_menu(update, context)


async def reject_user(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Отклонение пользователя по команде"""
    try:
        if update.effective_user.id != MAIN_ADMIN_ID:
            await update.message.reply_text("Доступ запрещен.")
            return

        if not context.args:
            await update.message.reply_text("Использование: /reject_user [ID_пользователя]")
            return

        user_id = int(context.args[0])
        with get_db_connection() as conn:
            cursor = conn.cursor()
            cursor.execute('SELECT full_name FROM new_users WHERE telegram_id = ?', (user_id,))
            user_info = cursor.fetchone()

            if not user_info:
                await update.message.reply_text("Пользователь не найден.")
                return

            cursor.execute('DELETE FROM new_users WHERE telegram_id = ?', (user_id,))
            conn.commit()

            try:
                await context.bot.send_message(
                    chat_id=user_id,
                    text="❌ Ваша заявка отклонена администратором."
                )
            except telegram_error.Forbidden:
                logger.warning(f"Не удалось уведомить {user_id}: бот заблокирован")

            await update.message.reply_text(f"Заявка пользователя {user_info[0]} отклонена.")
            logger.info(f"Отклонена заявка: {user_id}, {user_info[0]}")
        await admin_bot_menu(update, context)
    except Exception as e:
        logger.error(f"Ошибка в reject_user: {e}")
        await update.message.reply_text(f"Ошибка: {e}")
        await admin_bot_menu(update, context)


async def send_users_excel(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Отправка Excel со всеми пользователями"""
    try:
        if update.effective_user.id != MAIN_ADMIN_ID:
            await update.message.reply_text("Доступ запрещен.")
            return

        with get_db_connection() as conn:
            users_data = []

            cursor = conn.cursor()
            cursor.execute('SELECT telegram_id, full_name, status FROM new_users')
            for row in cursor.fetchall():
                users_data.append([row[0], row[1], row[2], 'Ожидание', ''])

            cursor.execute(
                'SELECT a.telegram_id, a.full_name, s.store_number, a.access FROM administrators a LEFT JOIN stores s ON a.store_id = s.id')
            for row in cursor.fetchall():
                users_data.append([row[0], row[1], 'Администратор', row[3], row[2] or 'Не назначен'])

            cursor.execute('SELECT telegram_id, full_name, access FROM security_staff')
            for row in cursor.fetchall():
                users_data.append([row[0], row[1], 'СБ', row[2], ''])

        wb = Workbook()
        ws = wb.active
        ws.title = "Пользователи"

        headers = ["ID Telegram", "ФИО", "Статус", "Доступ", "Магазин"]
        for col, header in enumerate(headers, 1):
            ws.cell(row=1, column=col, value=header)

        for row, user in enumerate(users_data, 2):
            for col, value in enumerate(user, 1):
                ws.cell(row=row, column=col, value=value)

        temp_file = tempfile.NamedTemporaryFile(delete=False, suffix='.xlsx')
        wb.save(temp_file.name)
        temp_file.close()

        if not os.path.exists(temp_file.name):
            await update.message.reply_text("Ошибка: не удалось создать Excel-файл")
            return

        await update.message.reply_document(
            document=open(temp_file.name, 'rb'),
            caption="Список всех пользователей"
        )
        os.unlink(temp_file.name)
        logger.info(f"Отправлен список пользователей администратору {update.effective_user.id}")
    except Exception as e:
        logger.error(f"Ошибка в send_users_excel: {e}")
        await update.message.reply_text(f"Ошибка: {e}")
        await admin_bot_menu(update, context)


async def send_stores_list(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Отправка списка магазинов"""
    try:
        if update.effective_user.id != MAIN_ADMIN_ID:
            await update.message.reply_text("Доступ запрещен.")
            return

        stores = get_all_stores(context)

        if not stores:
            await update.message.reply_text("Магазины не добавлены.")
            return

        message = "Список магазинов:\n\n"
        for store in stores:
            message += f"🏪 {store[1]} - {store[2]}\n"

        await update.message.reply_text(message)
        logger.info(f"Отправлен список магазинов администратору {update.effective_user.id}")
    except Exception as e:
        logger.error(f"Ошибка в send_stores_list: {e}")
        await update.message.reply_text(f"Ошибка: {e}")
        await admin_bot_menu(update, context)


async def setup_security_binding(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Настройка привязки магазинов к сотрудникам СБ"""
    try:
        if update.effective_user.id != MAIN_ADMIN_ID:
            await update.message.reply_text("Доступ запрещен.")
            return

        stores = get_all_stores(context)
        if not stores:
            await update.message.reply_text("Магазины не найдены.")
            return

        keyboard = [[f"{store[1]} - {store[2]}"] for store in stores]
        keyboard.append(['Отмена'])
        reply_markup = ReplyKeyboardMarkup(keyboard, resize_keyboard=True)

        await update.message.reply_text("Выберите магазин для привязки сотрудника СБ:", reply_markup=reply_markup)
        return CHOOSING_STORE
    except Exception as e:
        logger.error(f"Ошибка в setup_security_binding: {e}")
        await update.message.reply_text(f"Ошибка: {e}")
        await admin_bot_menu(update, context)


async def choose_security_store(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Обработка выбора магазина для привязки СБ"""
    try:
        if update.effective_user.id != MAIN_ADMIN_ID:
            await update.message.reply_text("Доступ запрещен.")
            return ConversationHandler.END

        if update.message.text == 'Отмена':
            await cancel(update, context)
            return ConversationHandler.END

        store_info = update.message.text
        with get_db_connection() as conn:
            cursor = conn.cursor()
            cursor.execute('SELECT id FROM stores WHERE store_number || " - " || address = ?', (store_info,))
            store = cursor.fetchone()

            if not store:
                await update.message.reply_text("Магазин не найден. Попробуйте снова.")
                return CHOOSING_STORE

            context.user_data['selected_store_id'] = store[0]

        await update.message.reply_text(
            "Введите Telegram ID сотрудника СБ для привязки:",
            reply_markup=ReplyKeyboardRemove()
        )
        return CHOOSING_SECURITY
    except Exception as e:
        logger.error(f"Ошибка в choose_security_store: {e}")
        await update.message.reply_text(f"Ошибка: {e}")
        await admin_bot_menu(update, context)
        return ADMIN_MENU


async def bind_security_to_store(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Привязка сотрудника СБ к магазину"""
    try:
        if update.effective_user.id != MAIN_ADMIN_ID:
            await update.message.reply_text("Доступ запрещен.")
            return ConversationHandler.END

        security_id = int(update.message.text)
        store_id = context.user_data.get('selected_store_id')

        with get_db_connection() as conn:
            cursor = conn.cursor()
            cursor.execute('SELECT id FROM security_staff WHERE telegram_id = ? AND access = "Да"', (security_id,))
            security = cursor.fetchone()

            if not security:
                await update.message.reply_text("Сотрудник СБ не найден или не имеет доступа.")
                return CHOOSING_SECURITY

            cursor.execute('UPDATE stores SET security_id = ? WHERE id = ?', (security[0], store_id))
            conn.commit()

        store = get_store_by_id(store_id)
        await update.message.reply_text(f"Сотрудник СБ {security_id} привязан к магазину {store[1]} - {store[2]}")
        logger.info(f"Привязан сотрудник СБ {security_id} к магазину {store_id}")
        await admin_bot_menu(update, context)
        return ADMIN_MENU
    except ValueError:
        await update.message.reply_text("Неверный формат Telegram ID. Введите число.")
        return CHOOSING_SECURITY
    except Exception as e:
        logger.error(f"Ошибка в bind_security_to_store: {e}")
        await update.message.reply_text(f"Ошибка: {e}")
        await admin_bot_menu(update, context)
        return ADMIN_MENU


# Обработчики команд
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Обработка команды /start"""
    try:
        user = update.effective_user
        logger.info(f"Получена команда /start от {user.id}")

        if user.id == MAIN_ADMIN_ID:
            # Сразу показываем меню администратора
            keyboard = [
                ['📝 Просмотр заявок', '👥 Управление пользователями'],
                ['🏪 Список магазинов', '📋 Список всех пользователей'],
                ['➕ Добавить магазин', '⚙️ Настройки']
            ]
            reply_markup = ReplyKeyboardMarkup(keyboard, resize_keyboard=True)
            await update.message.reply_text(
                f"Добро пожаловать, главный администратор {user.full_name}!",
                reply_markup=reply_markup
            )
            return ADMIN_MENU

        user_status = get_user_status(user.id)

        if user_status is None:
            keyboard = [['Администратор', 'Сотрудник СБ'], ['Отмена']]
            reply_markup = ReplyKeyboardMarkup(keyboard, one_time_keyboard=True, resize_keyboard=True)
            await update.message.reply_text(
                f"Добро пожаловать, {user.full_name}!\n"
                "Пожалуйста, выберите ваш статус:",
                reply_markup=reply_markup
            )
            return CHOOSING_STATUS
        elif user_status == 'admin':
            await show_admin_menu(update, context)
            return MAIN_MENU
        elif user_status == 'security':
            await show_security_menu(update, context)
            return MAIN_MENU
        else:
            await update.message.reply_text(
                "Ваша заявка находится на рассмотрении. Ожидайте подтверждения."
            )
            return ConversationHandler.END
    except Exception as e:
        logger.error(f"Ошибка в start: {e}")
        await update.message.reply_text(f"Ошибка: {e}")
        return ConversationHandler.END


# Добавьте эти функции
async def quick_approve(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Быстрое одобрение последней заявки"""
    if update.effective_user.id != MAIN_ADMIN_ID:
        await update.message.reply_text("Доступ запрещен.")
        return

    requests = get_pending_requests()
    if not requests:
        await update.message.reply_text("Нет заявок на рассмотрение.")
        return

    # Берем последнюю заявку
    latest_request = requests[0]
    await approve_specific_request(update, context, latest_request)


async def quick_reject(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Быстрое отклонение последней заявки"""
    if update.effective_user.id != MAIN_ADMIN_ID:
        await update.message.reply_text("Доступ запрещен.")
        return

    requests = get_pending_requests()
    if not requests:
        await update.message.reply_text("Нет заявок на рассмотрение.")
        return

    # Берем последнюю заявку
    latest_request = requests[0]
    await reject_specific_request(update, context, latest_request)


async def choose_status(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Обработка выбора статуса пользователя"""
    try:
        status = update.message.text
        user = update.effective_user
        logger.info(f"Пользователь {user.id} выбрал статус: {status}")

        if status == 'Отмена':
            await cancel(update, context)
            return ConversationHandler.END

        if status in ['Администратор', 'Сотрудник СБ']:
            if status == 'Администратор':
                stores = get_all_stores(context)
                if not stores:
                    await update.message.reply_text("Магазины не найдены. Обратитесь к администратору.")
                    return ConversationHandler.END

                keyboard = [[f"{store[1]} - {store[2]}"] for store in stores]
                keyboard.append(['Отмена'])
                reply_markup = ReplyKeyboardMarkup(keyboard, one_time_keyboard=True, resize_keyboard=True)
                await update.message.reply_text(
                    "Выберите магазин, к которому вы относитесь:",
                    reply_markup=reply_markup
                )
                return CHOOSING_STORE
            else:
                add_new_user(user.id, user.full_name, 'сотрудник сб')
                await update.message.reply_text(
                    "Ваша заявка отправлена на рассмотрение. Ожидайте подтверждения.",
                    reply_markup=ReplyKeyboardRemove()
                )
                await notify_main_admin(context, f"Новая заявка от {user.full_name} на статус Сотрудника СБ")
                return ConversationHandler.END
        else:
            await update.message.reply_text("Пожалуйста, выберите один из предложенных вариантов.")
            return CHOOSING_STATUS
    except Exception as e:
        logger.error(f"Ошибка в choose_status: {e}")
        await update.message.reply_text(f"Ошибка: {e}")
        return ConversationHandler.END


async def choose_store(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Обработка выбора магазина"""
    try:
        store_info = update.message.text
        user = update.effective_user

        if store_info == 'Отмена':
            await cancel(update, context)
            return ConversationHandler.END

        add_new_user(user.id, user.full_name, 'администратор', store_info)
        await update.message.reply_text(
            f"Вы выбрали магазин: {store_info}\n"
            "Заявка отправлена на рассмотрение. Ожидайте подтверждения.",
            reply_markup=ReplyKeyboardRemove()
        )
        await notify_main_admin(context,
                                f"Новая заявка от {user.full_name} на статус Администратора магазина {store_info}")
        logger.info(f"Заявка на администратора отправлена: {user.id}, магазин: {store_info}")
        return ConversationHandler.END
    except Exception as e:
        logger.error(f"Ошибка в choose_store: {e}")
        await update.message.reply_text(f"Ошибка: {e}")
        return ConversationHandler.END


async def show_admin_menu(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Показать меню администратора магазина"""
    try:
        keyboard = [
            ['📊 Утренний отчет', '🔄 Заменить утренний отчет'],
            ['💻 Удаленка', '🔄 Заменить удаленку'],
            ['📋 ЛР', '🔄 Заменить ЛР'],
            ['📅 График ЛР', '🔄 Заменить график ЛР'],
            ['💰 ДДС', '🔄 Заменить ДДС']
        ]
        reply_markup = ReplyKeyboardMarkup(keyboard, resize_keyboard=True)

        await update.message.reply_text("Главное меню:", reply_markup=reply_markup)
        logger.info(f"Показан меню администратора для {update.effective_user.id}")
    except Exception as e:
        logger.error(f"Ошибка в show_admin_menu: {e}")
        await update.message.reply_text(f"Ошибка: {e}")


async def show_security_menu(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Показать меню сотрудника СБ"""
    try:
        keyboard = [
            ['📋 Список непредоставивших отчет'],
            ['📊 Текущая таблица отчетов'],
            ['📅 Актуальный график ЛР']
        ]
        reply_markup = ReplyKeyboardMarkup(keyboard, resize_keyboard=True)
        await update.message.reply_text("Меню СБ:", reply_markup=reply_markup)
        logger.info(f"Показан меню СБ для {update.effective_user.id}")
    except Exception as e:
        logger.error(f"Ошибка в show_security_menu: {e}")
        await update.message.reply_text(f"Ошибка: {e}")


async def handle_admin_choice(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Обработка выбора в меню администратора"""
    try:
        choice = update.message.text
        user = update.effective_user
        logger.info(f"Администратор {user.id} выбрал: {choice}")

        with get_db_connection() as conn:
            cursor = conn.cursor()
            cursor.execute('SELECT store_id FROM administrators WHERE telegram_id = ?', (user.id,))
            admin_info = cursor.fetchone()

        if not admin_info:
            await update.message.reply_text("Ошибка: не найдена информация о вашем магазине.")
            return MAIN_MENU

        store_id = admin_info[0]
        context.user_data['current_store'] = store_id

        if 'Утренний' in choice or 'Заменить утренний' in choice:
            context.user_data['current_report'] = 'morning'
            await update.message.reply_text("Пожалуйста, отправьте фото утреннего отчета:")
            return UPLOAD_PHOTO

        elif 'Удаленка' in choice or 'Заменить удаленку' in choice:
            context.user_data['current_report'] = 'remote'
            await update.message.reply_text("Пожалуйста, отправьте фото отчета по удаленке:")
            return UPLOAD_PHOTO

        elif 'ЛР' in choice and 'График' not in choice:
            context.user_data['current_report'] = 'lr'
            await update.message.reply_text("Пожалуйста, отправьте фото отчета ЛР:")
            return UPLOAD_PHOTO

        elif 'График ЛР' in choice or 'Заменить график ЛР' in choice:
            context.user_data['current_report'] = 'lr_schedule'
            await update.message.reply_text("Пожалуйста, отправьте фото графика ЛР:")
            return UPLOAD_PHOTO

        elif 'ДДС' in choice or 'Заменить ДДС' in choice:
            context.user_data['current_report'] = 'dds'
            await update.message.reply_text("Пожалуйста, отправьте фото отчета ДДС:")
            return UPLOAD_PHOTO

        else:
            await update.message.reply_text("Пожалуйста, выберите опцию из меню.")
            return MAIN_MENU
    except Exception as e:
        logger.error(f"Ошибка в handle_admin_choice: {e}")
        await update.message.reply_text(f"Ошибка: {e}")
        return MAIN_MENU


async def handle_photo_upload(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Обработка загрузки фотографии"""
    try:
        user = update.effective_user
        photo = update.message.photo[-1]

        if photo.file_size > 5 * 1024 * 1024:  # 5 MB
            await update.message.reply_text("Фото слишком большое. Максимальный размер: 5 МБ.")
            return MAIN_MENU

        photo_file = await photo.get_file()
        photo_data = await photo_file.download_as_bytearray()

        report_type = context.user_data.get('current_report')
        store_id = context.user_data.get('current_store')

        if not report_type or not store_id:
            await update.message.reply_text("Ошибка: не выбраны тип отчета или магазин.")
            return MAIN_MENU

        if report_type == 'lr_schedule':
            update_lr_schedule(store_id, bytes(photo_data))
            await update.message.reply_text("График ЛР успешно сохранен!")

            security_id = get_security_by_store(store_id)
            if security_id:
                store = get_store_by_id(store_id)
                try:
                    await context.bot.send_photo(
                        chat_id=security_id,
                        photo=photo_file.file_id,
                        caption=f"Обновлен график ЛР для магазина {store[1]} - {store[2]}"
                    )
                except telegram_error.Forbidden:
                    logger.warning(f"Не удалось уведомить СБ {security_id}: бот заблокирован")

        else:
            update_report(store_id, report_type, bytes(photo_data))
            await update.message.reply_text("Отчет успешно отправлен!")

            security_id = get_security_by_store(store_id)
            if security_id:
                store = get_store_by_id(store_id)
                report_names = {
                    'morning': 'Утренний отчет',
                    'remote': 'Отчет по удаленке',
                    'lr': 'Отчет ЛР',
                    'dds': 'Отчет ДДС'
                }

                try:
                    await context.bot.send_photo(
                        chat_id=security_id,
                        photo=photo_file.file_id,
                        caption=f"{report_names[report_type]} от магазина {store[1]} - {store[2]}"
                    )
                except telegram_error.Forbidden:
                    logger.warning(f"Не удалось уведомить СБ {security_id}: бот заблокирован")

        await show_admin_menu(update, context)
        return MAIN_MENU
    except Exception as e:
        logger.error(f"Ошибка в handle_photo_upload: {e}")
        await update.message.reply_text(f"Ошибка: {e}")
        await show_admin_menu(update, context)
        return MAIN_MENU


async def handle_security_choice(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Обработка выбора в меню СБ"""
    try:
        choice = update.message.text
        user = update.effective_user
        logger.info(f"Сотрудник СБ {user.id} выбрал: {choice}")

        if 'Список непредоставивших' in choice:
            morning_missing = get_missing_reports('morning')
            remote_missing = get_missing_reports('remote')
            lr_missing = get_missing_reports('lr')
            dds_missing = get_missing_reports('dds')

            response = "Магазины, не предоставившие отчеты:\n\n"

            response += "Утренний отчет:\n"
            response += "\n".join(morning_missing) if morning_missing else "Все сдали\n"

            response += "\n\nУдаленка:\n"
            response += "\n".join(remote_missing) if remote_missing else "Все сдали\n"

            response += "\n\nЛР:\n"
            response += "\n".join(lr_missing) if lr_missing else "Все сдали\n"

            response += "\n\nДДС:\n"
            response += "\n".join(dds_missing) if dds_missing else "Все сдали"

            await update.message.reply_text(response)

        elif 'Текущая таблица' in choice:
            excel_file = create_reports_excel()
            await update.message.reply_document(
                document=open(excel_file, 'rb'),
                caption="Текущая таблица отчетов"
            )
            os.unlink(excel_file)
            logger.info(f"Отправлена таблица отчетов сотруднику СБ {user.id}")

        elif 'Актуальный график ЛР' in choice:
            schedules = get_all_lr_schedules()
            if not schedules:
                await update.message.reply_text("Графики ЛР не найдены.")
                return

            for store_number, store_address, schedule in schedules:
                try:
                    await context.bot.send_photo(
                        chat_id=user.id,
                        photo=schedule,
                        caption=f"График ЛР для магазина {store_number} - {store_address}"
                    )
                except telegram_error.Forbidden:
                    logger.warning(f"Не удалось отправить график ЛР сотруднику СБ {user.id}: бот заблокирован")
                except Exception as e:
                    logger.error(f"Ошибка при отправке графика ЛР: {e}")

        await show_security_menu(update, context)
        return MAIN_MENU
    except Exception as e:
        logger.error(f"Ошибка в handle_security_choice: {e}")
        await update.message.reply_text(f"Ошибка: {e}")
        await show_security_menu(update, context)
        return MAIN_MENU


async def notify_main_admin(context: ContextTypes.DEFAULT_TYPE, message: str):
    """Уведомление главного администратора"""
    try:
        await context.bot.send_message(chat_id=MAIN_ADMIN_ID, text=message)
        logger.info(f"Отправлено уведомление главному администратору: {message}")
    except telegram_error.Forbidden:
        logger.warning(f"Не удалось уведомить главного администратора {MAIN_ADMIN_ID}: бот заблокирован")
    except Exception as e:
        logger.error(f"Ошибка отправки уведомления главному администратору: {e}")


async def send_reports_notification(context: ContextTypes.DEFAULT_TYPE, report_type: str, missing_stores: list):
    """Отправка уведомлений о непредоставленных отчетах"""
    try:
        tasks = []
        security_staff = get_all_security_staff()

        for security in security_staff:
            message = f"Магазины, не предоставившие {report_type} отчет:\n" + "\n".join(
                missing_stores) if missing_stores else f"Все магазины предоставили {report_type} отчет"
            tasks.append(context.bot.send_message(chat_id=security[0], text=message))

            excel_file = create_reports_excel()
            tasks.append(context.bot.send_document(
                chat_id=security[0],
                document=open(excel_file, 'rb'),
                caption=f"Таблица отчетов - {report_type}"
            ))
            os.unlink(excel_file)

        for store_address in missing_stores:
            admin_id = get_admin_by_store_address(store_address)
            if admin_id:
                tasks.append(context.bot.send_message(
                    chat_id=admin_id,
                    text=f"Внимание! Вы не предоставили {report_type} отчет для вашего магазина."
                ))

        await asyncio.gather(*tasks, return_exceptions=True)
        logger.info(f"Отправлены уведомления о непредоставленных отчетах {report_type}")
    except Exception as e:
        logger.error(f"Ошибка в send_reports_notification: {e}")


async def scheduled_reports_check(context: ContextTypes.DEFAULT_TYPE):
    """Проверка отчетов по расписанию"""
    try:
        now = datetime.now(TIMEZONE).time()

        if now.hour == 9 and now.minute == 14:
            missing = get_missing_reports('morning')
            await send_reports_notification(context, 'утренний', missing)

        elif now.hour == 16 and now.minute == 25:
            missing_remote = get_missing_reports('remote')
            missing_lr = get_missing_reports('lr')
            await send_reports_notification(context, 'удаленку', missing_remote)
            await send_reports_notification(context, 'ЛР', missing_lr)

        elif now.hour == 22 and now.minute == 29:
            missing = get_missing_reports('dds')
            await send_reports_notification(context, 'ДДС', missing)

        elif now.hour == 23 and now.minute == 0:
            reset_daily_reports()
    except Exception as e:
        logger.error(f"Ошибка в scheduled_reports_check: {e}")


async def cancel(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Отмена операции"""
    try:
        await update.message.reply_text("Операция отменена.", reply_markup=ReplyKeyboardRemove())
        logger.info(f"Операция отменена пользователем {update.effective_user.id}")
        return ConversationHandler.END
    except Exception as e:
        logger.error(f"Ошибка в cancel: {e}")
        await update.message.reply_text(f"Ошибка: {e}")
        return ConversationHandler.END


def main():
    """Запуск бота"""
    try:
        init_db()

        if not BOT_TOKEN:
            logger.error("BOT_TOKEN не указан в переменных окружения")
            return

        application = Application.builder().token(BOT_TOKEN).build()

        application.add_handler(CommandHandler("admin_menu", admin_bot_menu))
        application.add_handler(CommandHandler("view_requests", view_pending_requests))
        application.add_handler(CommandHandler("list_stores", send_stores_list))
        application.add_handler(CommandHandler("list_users", send_users_excel))
        # Добавьте обработчики в main()
        application.add_handler(CommandHandler("quick_approve", quick_approve))
        application.add_handler(CommandHandler("quick_reject", quick_reject))

        user_conv_handler = ConversationHandler(
            entry_points=[CommandHandler('start', start)],
            states={
                CHOOSING_STATUS: [
                    MessageHandler(filters.TEXT & ~filters.COMMAND, choose_status)
                ],
                CHOOSING_STORE: [
                    MessageHandler(filters.TEXT & ~filters.COMMAND, choose_store)
                ],
                MAIN_MENU: [
                    MessageHandler(filters.TEXT & ~filters.COMMAND, handle_admin_choice),
                    MessageHandler(filters.Regex('^(📋 Список|📊 Текущая|📅 Актуальный)'), handle_security_choice)
                ],
                UPLOAD_PHOTO: [
                    MessageHandler(filters.PHOTO, handle_photo_upload)
                ]
            },
            fallbacks=[CommandHandler('cancel', cancel)]
        )

        admin_conv_handler = ConversationHandler(
            entry_points=[CommandHandler('admin', admin_bot_menu)],
            states={
                ADMIN_MENU: [
                    MessageHandler(filters.TEXT & ~filters.COMMAND, handle_admin_bot_choice)
                ],
                ADD_STORE_MANUAL: [
                    MessageHandler(filters.TEXT & ~filters.COMMAND, add_store_manual)
                ],
                ADD_STORE_EXCEL: [
                    MessageHandler(filters.Document.ALL, add_store_excel),
                    MessageHandler(filters.TEXT & ~filters.COMMAND, handle_admin_bot_choice)
                ],
                PROCESS_EXCEL: [
                    MessageHandler(filters.TEXT & ~filters.COMMAND, process_excel_confirmation)
                ],
                VIEW_REQUESTS: [
                    MessageHandler(filters.TEXT & ~filters.COMMAND, handle_request_action)
                ],
                CHOOSING_STORE: [
                    MessageHandler(filters.TEXT & ~filters.COMMAND, choose_security_store)
                ],
                CHOOSING_SECURITY: [
                    MessageHandler(filters.TEXT & ~filters.COMMAND, bind_security_to_store)
                ]
            },
            fallbacks=[CommandHandler('cancel', cancel)]
        )

        application.add_handler(user_conv_handler)
        application.add_handler(admin_conv_handler)

        application.add_handler(CommandHandler("approve_user", approve_user))
        application.add_handler(CommandHandler("reject_user", reject_user))

        job_queue = application.job_queue
        if job_queue:
            job_queue.run_repeating(scheduled_reports_check, interval=60, first=10)
        else:
            logger.error("Job queue не инициализирована")

        logger.info("Бот запущен")
        application.run_polling()
    except Exception as e:
        logger.error(f"Ошибка в main: {e}")


if __name__ == '__main__':
    main()