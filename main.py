# -*- coding: utf-8 -*-
import os
import sys
import logging
import asyncio
import psutil
import shutil
from datetime import datetime, timedelta
from telegram.ext import Application, CommandHandler, MessageHandler, filters, ConversationHandler
from telegram import Update
from config import config
from database.connection import init_db, get_db_connection
from handlers.common import start, cancel, check_my_status, force_admin_menu, reset_admin_state
from handlers.security_visits_history import register_handlers as register_visits_history_handlers
from utils.backup import create_backup, cleanup_old_backups, restore_backup
from handlers.user import (
    choose_status, handle_main_menu_choice, handle_admin_correction_suggestion,
    handle_enter_ops_date, handle_ops_actions, handle_checklist_actions,
    handle_admin_choice, handle_dds_amount, handle_safe_plus_choice, handle_admin_correction_input,
    handle_safe_plus_amount, handle_admin_schedule_review, handle_admin_schedule_actions, handle_admin_contact_message,
    handle_lr_no_groups, handle_lr_group_choice, handle_lr_amount, handle_lr_action_choice, handle_raspred_choice,
    handle_raspred_confirmation
)
from handlers.security import (
    show_security_menu, handle_security_choice, security_start,
    handle_lr_schedule_choice, handle_security_category_choice, security_set_store_category,
    security_select_store_for_category, security_select_store_for_safe_plus,
    security_safe_plus_actions, handle_category_selection, enter_category_counts,
    preview_category_schedule, send_category_schedule_to_security, approve_and_distribute_schedule,
    handle_detailed_category_view, handle_view_category_schedules, handle_category_schedule_details,
    handle_review_corrected_schedule, handle_corrections_input, handle_manual_correction_menu,
    handle_security_schedule_management, handle_security_correction_review,
    handle_security_correction_action, handle_edit_date_schedule, handle_select_store_for_edit,
    handle_select_date_for_edit, confirm_schedule_edit, handle_security_reject_reason, handle_store_assignment_choice,
    input_store_numbers, confirm_store_assignment, handle_store_selection_for_schedule,
    handle_current_schedule_edit_choice,
    handle_store_selection_for_current_edit, handle_date_selection_for_edit, handle_date_selection_for_action,
    confirm_schedule_edit_action, handle_replacement_group_selection, handle_move_group_selection,
    confirm_replacement_group,
    select_move_destination, input_new_move_date, handle_month_selection, handle_custom_month_input,
    handle_generation_type_selection,
    handle_no_schedules_action, handle_store_selection_for_creation
)
from handlers.security_visits import handle_visit_choice, input_visit
from handlers.admin_handlers import register_admin_handlers
from handlers.admin import (
    admin_bot_menu, handle_admin_bot_choice, add_store_manual,
    add_store_excel, process_excel_confirmation, view_pending_requests,
    handle_request_action, enter_store_number, choose_security, confirm_binding,
    show_request, manage_users, handle_manage_users_choice, view_administrators,
    view_security_staff, edit_user, handle_user_action, confirm_delete,
    force_check_requests, force_reset_user, assign_store, confirm_assignment,
    handle_category_management, select_store_for_category, set_store_category,
    manage_admin_access, select_store_for_deletion, confirm_store_deletion,
    select_store_for_edit, edit_store_number
)

# Добавляем текущую директорию в путь для импортов
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

# Настройка логирования
logging.basicConfig(
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    level=logging.INFO
)
logger = logging.getLogger(__name__)


async def debug_state(update: Update, context):
    """Отладочный обработчик для проверки состояния"""
    print(f"🔍 DEBUG STATE: user_data = {context.user_data}")
    print(f"🔍 DEBUG STATE: chat_data = {context.chat_data}")
    await update.message.reply_text(f"Текущее состояние: {context.user_data}")


# В main.py добавьте:
async def check_security_status(update: Update, context):
    """Проверить статус сотрудника СБ"""
    try:
        user = update.effective_user
        from database.repositories import SecurityRepository

        security_user = SecurityRepository.get_security_by_telegram_id(user.id)

        if security_user:
            message = f"🔐 Вы сотрудник СБ:\n"
            message += f"👤 Имя: {security_user['full_name']}\n"
            message += f"🆔 ID: {security_user['telegram_id']}\n"
            message += f"📋 ID в базе: {security_user['id']}"
        else:
            message = "❌ Вы не являетесь сотрудником СБ или у вас нет доступа"

        await update.message.reply_text(message)

    except Exception as e:
        logger.error(f"Ошибка проверки статуса СБ: {e}")
        await update.message.reply_text(f"❌ Ошибка: {e}")


async def check_db(update: Update, context):
    """Проверить структуру базы данных"""
    try:
        from database.repositories import ReportRepository

        # Проверяем структуру таблицы
        columns = ReportRepository.check_table_structure()

        # Проверяем текущие отчеты
        today = datetime.now(config.TIMEZONE).strftime('%Y-%m-%d')
        with get_db_connection() as conn:
            cursor = conn.cursor()
            cursor.execute('SELECT COUNT(*) as count FROM reports WHERE date = ?', (today,))
            result = cursor.fetchone()

        message = f"📊 Статистика БД:\n"
        message += f"• Отчетов сегодня: {result['count'] if result else 0}\n"
        message += f"• Колонок в reports: {len(columns) if columns else 'N/A'}\n"

        await update.message.reply_text(message)

    except Exception as e:
        await update.message.reply_text(f"❌ Ошибка проверки БД: {e}")


# Добавьте в main.py
async def force_security_menu(update: Update, context):
    """Принудительно активировать меню СБ"""
    try:
        user = update.effective_user
        print(f"🔧 FORCE_SECURITY: Принудительная активация для {user.id}")

        # Очищаем все ConversationHandler
        for handler in context.application.handlers[0]:
            if hasattr(handler, 'conversations'):
                conv_key = (update.effective_chat.id, update.effective_user.id)
                if conv_key in handler.conversations:
                    print(f"🔧 FORCE_SECURITY: Удаляем состояние из {getattr(handler, 'name', 'unknown')}")
                    del handler.conversations[conv_key]

        # Очищаем user_data
        context.user_data.clear()

        # Запускаем security_start
        from handlers.security import security_start
        return await security_start(update, context)

    except Exception as e:
        logger.error(f"Ошибка в force_security_menu: {e}")
        await update.message.reply_text(f"❌ Ошибка: {e}")


# Добавьте этот обработчик ПОСЛЕ всех ConversationHandler
async def debug_all_messages(update: Update, context):
    """Отладочный обработчик всех сообщений"""
    user = update.effective_user
    text = update.message.text if update.message else "No text"

    print(f"🔍 DEBUG_ALL: Сообщение от {user.id}: '{text}'")
    print(f"🔍 DEBUG_ALL: user_data = {context.user_data}")

    # Проверяем, в каком ConversationHandler находится пользователь
    found_handler = False
    current_state = None

    for handler in context.application.handlers[0]:
        if hasattr(handler, 'conversations'):
            conv_key = (update.effective_chat.id, update.effective_user.id)
            conv_state = handler.conversations.get(conv_key)
            if conv_state:
                handler_name = getattr(handler, 'name', 'unknown')
                print(f"🔍 DEBUG_ALL: ConversationHandler '{handler_name}': состояние = {conv_state}")
                found_handler = True
                current_state = conv_state

    if not found_handler:
        print(f"🔍 DEBUG_ALL: Пользователь не в ConversationHandler")

        # АВТОМАТИЧЕСКОЕ ВОССТАНОВЛЕНИЕ для администраторов
        from database.repositories import AdminRepository
        if AdminRepository.get_admin_store_id(user.id):
            print(f"🔍 DEBUG_ALL: Автоматическое восстановление для администратора {user.id}")
            from handlers.user import show_admin_menu
            try:
                result = await show_admin_menu(update, context)
                print(f"🔍 DEBUG_ALL: Автовосстановление вернуло: {result}")
                return result
            except Exception as e:
                print(f"🔍 DEBUG_ALL: Ошибка автовосстановления: {e}")

    return None


# Добавьте этот обработчик в main.py ПЕРВЫМ (перед всеми другими)
async def universal_handler(update: Update, context):
    """Универсальный обработчик для диагностики"""
    user = update.effective_user
    text = update.message.text if update.message else "No text"

    print(f"🔍 UNIVERSAL: {user.id} -> '{text}'")
    print(f"🔍 user_data: {context.user_data}")

    # Если это главный администратор и он в админском меню
    if user.id == config.MAIN_ADMIN_ID and context.user_data.get('in_admin_menu'):
        print("🔍 UNIVERSAL: Перенаправляем в админский обработчик")
        try:
            from handlers.admin import handle_admin_bot_choice
            result = await handle_admin_bot_choice(update, context)
            print(f"🔍 UNIVERSAL: Результат обработки: {result}")
            return result
        except Exception as e:
            print(f"🔍 UNIVERSAL: Ошибка в админском обработчике: {e}")

    print("🔍 UNIVERSAL: Не обработано, пропускаем дальше")
    # Возвращаем None, чтобы передать обработку другим обработчикам
    return None


# Добавьте этот обработчик ПОСЛЕ ConversationHandler

async def debug_message(update: Update, context):
    """Отладочный обработчик всех сообщений"""
    user = update.effective_user
    text = update.message.text
    print(f"🔍 DEBUG: Сообщение от {user.id} ({user.full_name}): '{text}'")
    print(f"🔍 DEBUG: user_data: {context.user_data}")

    # Если это главный администратор и он в админском меню
    if user.id == config.MAIN_ADMIN_ID and context.user_data.get('in_admin_menu'):
        print("🔍 DEBUG: Перенаправляем в админский обработчик")
        return await handle_admin_bot_choice(update, context)

    # Иначе игнорируем (для теста)
    await update.message.reply_text("Используйте /start для начала")


async def debug_reset(update: Update, context):
    """Полный сброс и отладка состояния"""
    try:
        user = update.effective_user
        print(f"🛠️ DEBUG_RESET: Полный сброс для {user.id}")

        # Очищаем ВСЕ состояния во ВСЕХ обработчиках
        for handler in context.application.handlers[0]:
            if hasattr(handler, 'conversations'):
                conv_key = (update.effective_chat.id, update.effective_user.id)
                if conv_key in handler.conversations:
                    handler_name = getattr(handler, 'name', 'unknown')
                    old_state = handler.conversations[conv_key]
                    del handler.conversations[conv_key]
                    print(f"🛠️ DEBUG_RESET: Удалено состояние из '{handler_name}': {old_state}")

        # Очищаем user_data
        context.user_data.clear()
        print(f"🛠️ DEBUG_RESET: user_data очищен")

        # Показываем текущий статус пользователя
        from database.repositories import AdminRepository, SecurityRepository
        store_id = AdminRepository.get_admin_store_id(user.id)
        is_security = SecurityRepository.is_security_staff(user.id)

        print(f"🛠️ DEBUG_RESET: Статус - Админ: {store_id}, СБ: {is_security}")

        # Принудительно запускаем start
        result = await start(update, context)
        print(f"🛠️ DEBUG_RESET: start вернул: {result}")

        await update.message.reply_text(f"✅ Сброс выполнен. Статус: Админ({store_id}), СБ({is_security})")
        return result

    except Exception as e:
        logger.error(f"Ошибка в debug_reset: {e}")
        await update.message.reply_text(f"❌ Ошибка сброса: {e}")


async def error_handler(update: Update, context):
    """Обработчик ошибок"""
    logger.error(f"Ошибка: {context.error}", exc_info=context.error)


async def admin_command(update: Update, context):
    """Обработка команды /admin и /start для главного администратора"""
    try:
        if update.effective_user.id == config.MAIN_ADMIN_ID:
            print(f"🎯 DEBUG: Активация админского меню для {update.effective_user.id}")
            # Устанавливаем флаг, что пользователь в админском меню
            context.user_data['in_admin_menu'] = True
            context.user_data.clear()  # Очищаем старые данные

            from handlers.admin import admin_handler
            return await admin_bot_menu(update, context)
        else:
            await update.message.reply_text("❌ Доступ запрещен. Только главный администратор.")
            return ConversationHandler.END
    except Exception as e:
        logger.error(f"Ошибка в admin_command: {e}")
        await update.message.reply_text("⚠️ Произошла ошибка.")
        return ConversationHandler.END


async def memory_monitor(context):
    """Мониторинг использования памяти"""
    try:
        process = psutil.Process()
        memory_info = process.memory_info()
        memory_mb = memory_info.rss / 1024 / 1024

        # Логируем использование памяти
        logger.info(f"📊 Использование памяти: {memory_mb:.2f} MB")

        # Предупреждение при высоком использовании памяти
        if memory_mb > 500:  # 500 MB threshold
            logger.warning(f"🚨 Высокое использование памяти: {memory_mb:.2f} MB")

    except Exception as e:
        logger.error(f"Ошибка в memory_monitor: {e}")


async def cleanup_old_sessions(context):
    """Очистка старых сессий ConversationHandler"""
    try:
        if not hasattr(context.application, 'conversation_handler'):
            return

        current_time = datetime.now()
        cleanup_threshold = timedelta(hours=24)  # Очистка сессий старше 24 часов

        handlers = [
            context.application.handlers.get(0, []),  # Обычные обработчики
        ]

        cleaned_count = 0
        for handler_group in handlers:
            for handler in handler_group:
                if isinstance(handler, ConversationHandler):
                    # Получаем все текущие сессии
                    conversations = handler.conversations
                    users_to_remove = []

                    for key, state_time in list(conversations.items()):
                        if isinstance(state_time, tuple):
                            state, timestamp = state_time
                            if current_time - timestamp > cleanup_threshold:
                                users_to_remove.append(key)
                        elif isinstance(state_time, datetime):
                            if current_time - state_time > cleanup_threshold:
                                users_to_remove.append(key)

                    # Удаляем старые сессии
                    for user_key in users_to_remove:
                        del conversations[user_key]
                        cleaned_count += 1

        if cleaned_count > 0:
            logger.info(f"🧹 Очищено {cleaned_count} старых сессий")

    except Exception as e:
        logger.error(f"Ошибка при очистке сессий: {e}")


async def system_health_check(context):
    """Комплексная проверка здоровья системы"""
    try:
        # Мониторинг памяти
        await memory_monitor(context)

        # Очистка сессий
        await cleanup_old_sessions(context)

        # Дополнительные метрики
        process = psutil.Process()
        cpu_percent = process.cpu_percent()
        thread_count = process.num_threads()

        logger.info(f"🔧 Health Check - CPU: {cpu_percent}%, Threads: {thread_count}")

    except Exception as e:
        logger.error(f"Ошибка в health check: {e}")


async def backup_database(context):
    """Создание резервной копии базы данных"""
    try:
        backup_path = create_backup()
        if backup_path:
            logger.info(f"✅ Резервная копия создана: {backup_path}")

            # Отправка уведомления главному администратору
            if config.MAIN_ADMIN_ID:
                await context.bot.send_message(
                    chat_id=config.MAIN_ADMIN_ID,
                    text=f"✅ Автоматическая резервная копия БД создана\n"
                         f"📁 Файл: {os.path.basename(backup_path)}\n"
                         f"📅 {datetime.now().strftime('%d.%m.%Y %H:%M')}"
                )
        else:
            logger.error("❌ Не удалось создать резервную копию")

    except Exception as e:
        logger.error(f"❌ Ошибка создания резервной копии: {e}")


async def cleanup_old_backups_job(context):
    """Очистка старых резервных копий"""
    try:
        deleted_count = cleanup_old_backups()
        if deleted_count > 0:
            logger.info(f"🧹 Удалено {deleted_count} старых резервных копий")
    except Exception as e:
        logger.error(f"❌ Ошибка очистки резервных копий: {e}")


async def backup_command(update: Update, context):
    """Ручное создание резервной копии"""
    try:
        if update.effective_user.id != config.MAIN_ADMIN_ID:
            await update.message.reply_text("❌ Недостаточно прав.")
            return

        await update.message.reply_text("🔄 Создание резервной копии...")

        backup_path = create_backup()
        if backup_path:
            # Отправляем файл резервной копии
            with open(backup_path, 'rb') as backup_file:
                await update.message.reply_document(
                    document=backup_file,
                    filename=os.path.basename(backup_path),
                    caption=f"✅ Резервная копия создана\n{datetime.now().strftime('%d.%m.%Y %H:%M')}"
                )
            logger.info(f"✅ Ручная резервная копия создана: {backup_path}")
        else:
            await update.message.reply_text("❌ Не удалось создать резервную копию")

    except Exception as e:
        logger.error(f"❌ Ошибка команды backup: {e}")
        await update.message.reply_text(f"❌ Ошибка: {e}")


async def list_backups_command(update: Update, context):
    """Показать список доступных резервных копий"""
    try:
        if update.effective_user.id != config.MAIN_ADMIN_ID:
            await update.message.reply_text("❌ Недостаточно прав.")
            return

        backup_dir = os.path.join(os.path.dirname(__file__), 'backups')
        if not os.path.exists(backup_dir):
            await update.message.reply_text("📂 Папка с резервными копиями не найдена")
            return

        backups = []
        for filename in os.listdir(backup_dir):
            if filename.endswith('.db'):
                file_path = os.path.join(backup_dir, filename)
                file_time = os.path.getmtime(file_path)
                file_date = datetime.fromtimestamp(file_time).strftime('%d.%m.%Y %H:%M')
                file_size = os.path.getsize(file_path) / 1024 / 1024  # MB
                backups.append((filename, file_date, file_size))

        if not backups:
            await update.message.reply_text("📂 Резервные копии не найдены")
            return

        backups.sort(key=lambda x: x[1], reverse=True)

        message = "📂 Доступные резервные копии:\n\n"
        for filename, date, size in backups[:10]:  # Показываем последние 10
            message += f"📁 {filename}\n"
            message += f"📅 {date} | 📊 {size:.1f} MB\n\n"

        await update.message.reply_text(message)

    except Exception as e:
        logger.error(f"❌ Ошибка команды list_backups: {e}")
        await update.message.reply_text(f"❌ Ошибка: {e}")


async def restore_command(update: Update, context):
    """Восстановление из резервной копии"""
    try:
        if update.effective_user.id != config.MAIN_ADMIN_ID:
            await update.message.reply_text("❌ Недостаточно прав.")
            return

        if not context.args:
            await update.message.reply_text(
                "❌ Укажите имя файла для восстановления.\n"
                "Пример: /restore backup_20241225_120000.db\n"
                "Используйте /list_backups чтобы посмотреть доступные копии"
            )
            return

        backup_filename = context.args[0]
        backup_path = os.path.join(os.path.dirname(__file__), 'backups', backup_filename)

        if not os.path.exists(backup_path):
            await update.message.reply_text("❌ Файл резервной копии не найден")
            return

        # Создаем резервную копию перед восстановлением
        current_backup = create_backup()

        await update.message.reply_text(
            f"⚠️ ВНИМАНИЕ: Вы собираетесь восстановить БД из резервной копии.\n"
            f"📁 Файл: {backup_filename}\n"
            f"📅 Текущая БД сохранена как: {os.path.basename(current_backup)}\n\n"
            f"Для подтверждения введите: ДА, ВОССТАНОВИТЬ"
        )

        context.user_data['pending_restore'] = backup_path
        context.user_data['pending_restore_file'] = backup_filename

    except Exception as e:
        logger.error(f"❌ Ошибка команды restore: {e}")
        await update.message.reply_text(f"❌ Ошибка: {e}")


async def confirm_restore(update: Update, context):
    """Подтверждение восстановления БД"""
    try:
        if update.effective_user.id != config.MAIN_ADMIN_ID:
            await update.message.reply_text("❌ Недостаточно прав.")
            return

        if not context.user_data.get('pending_restore'):
            await update.message.reply_text("❌ Нет ожидающих операций восстановления")
            return

        user_response = update.message.text.upper()
        if user_response == "ДА, ВОССТАНОВИТЬ":
            backup_path = context.user_data['pending_restore']
            backup_filename = context.user_data['pending_restore_file']

            await update.message.reply_text("🔄 Восстановление базы данных...")

            success = restore_backup(backup_path)

            if success:
                await update.message.reply_text(
                    f"✅ База данных успешно восстановлена из резервной копии\n"
                    f"📁 Файл: {backup_filename}\n"
                    f"📅 {datetime.now().strftime('%d.%m.%Y %H:%M')}\n\n"
                    f"⚠️ Перезапустите бота для применения изменений"
                )
                logger.info(f"✅ БД восстановлена из {backup_filename}")
            else:
                await update.message.reply_text("❌ Ошибка при восстановлении БД")

            # Очищаем данные о восстановлении
            context.user_data.pop('pending_restore', None)
            context.user_data.pop('pending_restore_file', None)
        else:
            await update.message.reply_text("❌ Восстановление отменено")
            context.user_data.pop('pending_restore', None)
            context.user_data.pop('pending_restore_file', None)

    except Exception as e:
        logger.error(f"❌ Ошибка подтверждения восстановления: {e}")
        await update.message.reply_text(f"❌ Ошибка: {e}")


def create_universal_conversation_handler():
    """Универсальный ConversationHandler для всех пользователей"""
    return ConversationHandler(
        entry_points=[
            CommandHandler('start', start),
        ],
        states={
            # Состояния для всех пользователей
            'CHOOSING_STATUS': [
                MessageHandler(filters.TEXT & ~filters.COMMAND, choose_status)
            ],
            'MAIN_MENU': [
                MessageHandler(filters.TEXT & ~filters.COMMAND, handle_main_menu_choice)
            ],

            # Состояния для администраторов магазина
            'ADMIN_MAIN_MENU': [
                MessageHandler(filters.TEXT & ~filters.COMMAND, handle_admin_choice)
            ],
            'ENTER_DDS_AMOUNT': [
                MessageHandler(filters.TEXT & ~filters.COMMAND, handle_dds_amount)
            ],
            'SAFE_PLUS_MENU': [
                MessageHandler(filters.TEXT & ~filters.COMMAND, handle_safe_plus_choice)
            ],
            'ENTER_SAFE_PLUS_AMOUNT': [
                MessageHandler(filters.TEXT & ~filters.COMMAND, handle_safe_plus_amount)
            ],
            'ENTER_OPS_DATE': [
                MessageHandler(filters.TEXT & ~filters.COMMAND, handle_enter_ops_date)
            ],
            'OPS_ACTIONS': [
                MessageHandler(filters.TEXT & ~filters.COMMAND, handle_ops_actions)
            ],
            'CHECKLIST_ACTIONS': [
                MessageHandler(filters.TEXT & ~filters.COMMAND, handle_checklist_actions)
            ],

            # НОВЫЕ СОСТОЯНИЯ ДЛЯ ЛР ОТЧЕТОВ И РАСПРЕДОВ
            'CHOOSE_LR_GROUP': [
                MessageHandler(filters.TEXT & ~filters.COMMAND, handle_lr_group_choice)
            ],
            'ENTER_LR_AMOUNT': [
                MessageHandler(filters.TEXT & ~filters.COMMAND, handle_lr_amount)
            ],
            'CHOOSE_LR_ACTION': [
                MessageHandler(filters.TEXT & ~filters.COMMAND, handle_lr_action_choice)
            ],
            'RASPRED_MENU': [
                MessageHandler(filters.TEXT & ~filters.COMMAND, handle_raspred_choice)
            ],
            'CONFIRM_RASPRED_COMPLETION': [
                MessageHandler(filters.TEXT & ~filters.COMMAND, handle_raspred_confirmation)
            ],
            'LR_REPORT_NO_GROUPS': [
                MessageHandler(filters.TEXT & ~filters.COMMAND, handle_lr_no_groups)
            ],

            # Состояния для сотрудников СБ
            'SECURITY_MENU': [
                MessageHandler(filters.TEXT & ~filters.COMMAND, handle_security_choice)
            ],
            'LR_SCHEDULE_MENU': [
                MessageHandler(filters.TEXT & ~filters.COMMAND, handle_lr_schedule_choice)
            ],
            'SECURITY_CATEGORY_MENU': [
                MessageHandler(filters.TEXT & ~filters.COMMAND, handle_security_category_choice)
            ],
            'SECURITY_SELECT_STORE_FOR_CATEGORY': [
                MessageHandler(filters.TEXT & ~filters.COMMAND, security_select_store_for_category)
            ],
            'SECURITY_SET_CATEGORY': [
                MessageHandler(filters.TEXT & ~filters.COMMAND, security_set_store_category)
            ],
            'SECURITY_EDIT_CURRENT_SCHEDULE': [
                MessageHandler(filters.TEXT & ~filters.COMMAND, handle_current_schedule_edit_choice)
            ],
            'NO_SCHEDULES_ACTION': [
                MessageHandler(filters.TEXT & ~filters.COMMAND, handle_no_schedules_action)
            ],
            'SELECT_STORE_FOR_CURRENT_EDIT': [
                MessageHandler(filters.TEXT & ~filters.COMMAND, handle_store_selection_for_current_edit)
            ],
            'SELECT_STORE_FOR_CREATION': [
                MessageHandler(filters.TEXT & ~filters.COMMAND, handle_store_selection_for_creation)
            ],
            'SELECT_DATE_FOR_CURRENT_EDIT': [
                MessageHandler(filters.TEXT & ~filters.COMMAND, handle_date_selection_for_edit)
            ],
            'EDIT_CURRENT_SCHEDULE_DATE': [
                MessageHandler(filters.TEXT & ~filters.COMMAND, handle_date_selection_for_action)
            ],
            'CONFIRM_CURRENT_SCHEDULE_EDIT': [
                MessageHandler(filters.TEXT & ~filters.COMMAND, confirm_schedule_edit_action)
            ],
            'SELECT_REPLACEMENT_GROUP': [
                MessageHandler(filters.TEXT & ~filters.COMMAND, handle_replacement_group_selection)
            ],
            'SELECT_MOVE_GROUP': [
                MessageHandler(filters.TEXT & ~filters.COMMAND, handle_move_group_selection)
            ],
            'CONFIRM_REPLACEMENT_GROUP': [
                MessageHandler(filters.TEXT & ~filters.COMMAND, confirm_replacement_group)
            ],
            'SELECT_MOVE_DESTINATION': [
                MessageHandler(filters.TEXT & ~filters.COMMAND, select_move_destination)
            ],
            'INPUT_NEW_MOVE_DATE': [
                MessageHandler(filters.TEXT & ~filters.COMMAND, input_new_move_date)
            ],
            'SELECT_SCHEDULE_MONTH': [
                MessageHandler(filters.TEXT & ~filters.COMMAND, handle_month_selection)
            ],
            'INPUT_CUSTOM_MONTH': [
                MessageHandler(filters.TEXT & ~filters.COMMAND, handle_custom_month_input)
            ],
            'SELECT_GENERATION_TYPE': [
                MessageHandler(filters.TEXT & ~filters.COMMAND, handle_generation_type_selection)
            ],
            'SECURITY_VISIT_MENU': [
                MessageHandler(filters.TEXT & ~filters.COMMAND, handle_visit_choice)
            ],
            'INPUT_VISIT': [
                MessageHandler(filters.TEXT & ~filters.COMMAND, input_visit)
            ],
            'SECURITY_SELECT_STORE_FOR_SAFE_PLUS': [
                MessageHandler(filters.TEXT & ~filters.COMMAND, security_select_store_for_safe_plus)
            ],
            'SECURITY_SAFE_PLUS_ACTIONS': [
                MessageHandler(filters.TEXT & ~filters.COMMAND, security_safe_plus_actions)
            ],
            'SELECT_CATEGORY_FOR_SCHEDULE': [
                MessageHandler(filters.TEXT & ~filters.COMMAND, handle_category_selection)
            ],
            'ENTER_CATEGORY_COUNTS': [
                MessageHandler(filters.TEXT & ~filters.COMMAND, enter_category_counts)
            ],
            'SELECT_CATEGORY_FIRST_DAY': [
                MessageHandler(filters.TEXT & ~filters.COMMAND, preview_category_schedule)
            ],
            'CONFIRM_CATEGORY_SCHEDULE': [
                MessageHandler(filters.TEXT & ~filters.COMMAND, send_category_schedule_to_security)
            ],
            'APPROVE_CATEGORY_SCHEDULE': [
                MessageHandler(filters.TEXT & ~filters.COMMAND, approve_and_distribute_schedule)
            ],
            'MANUAL_CORRECTION_MENU': [
                MessageHandler(filters.TEXT & ~filters.COMMAND, handle_manual_correction_menu)
            ],
            'INPUT_CORRECTIONS': [
                MessageHandler(filters.TEXT & ~filters.COMMAND, handle_corrections_input)
            ],
            'REVIEW_CORRECTED_SCHEDULE': [
                MessageHandler(filters.TEXT & ~filters.COMMAND, handle_review_corrected_schedule)
            ],
            'SECURITY_SCHEDULE_MANAGEMENT': [
                MessageHandler(filters.TEXT & ~filters.COMMAND, handle_security_schedule_management)
            ],
            'SECURITY_REVIEW_CORRECTION': [
                MessageHandler(filters.TEXT & ~filters.COMMAND, handle_security_correction_review)
            ],
            'SECURITY_CORRECTION_ACTION': [
                MessageHandler(filters.TEXT & ~filters.COMMAND, handle_security_correction_action)
            ],
            'SELECT_STORE_FOR_EDIT': [
                MessageHandler(filters.TEXT & ~filters.COMMAND, handle_select_store_for_edit)
            ],
            'SELECT_DATE_FOR_EDIT': [
                MessageHandler(filters.TEXT & ~filters.COMMAND, handle_select_date_for_edit)
            ],
            'EDIT_DATE_SCHEDULE': [
                MessageHandler(filters.TEXT & ~filters.COMMAND, handle_edit_date_schedule)
            ],
            'CONFIRM_SCHEDULE_EDIT': [
                MessageHandler(filters.TEXT & ~filters.COMMAND, confirm_schedule_edit)
            ],
            'VIEW_CATEGORY_SCHEDULES_MENU': [
                MessageHandler(filters.TEXT & ~filters.COMMAND, handle_view_category_schedules)
            ],
            'DETAILED_CATEGORY_VIEW': [
                MessageHandler(filters.TEXT & ~filters.COMMAND, handle_detailed_category_view)
            ],
            'SECURITY_REJECT_REASON': [
                MessageHandler(filters.TEXT & ~filters.COMMAND, handle_security_reject_reason)
            ],
            'CATEGORY_SCHEDULE_DETAILS': [
                MessageHandler(filters.TEXT & ~filters.COMMAND, handle_category_schedule_details)
            ],
            'SECURITY_STORE_ASSIGNMENT': [
                MessageHandler(filters.TEXT & ~filters.COMMAND, handle_store_assignment_choice)
            ],
            'INPUT_STORE_NUMBERS': [
                MessageHandler(filters.TEXT & ~filters.COMMAND, input_store_numbers)
            ],
            'CONFIRM_STORE_ASSIGNMENT': [
                MessageHandler(filters.TEXT & ~filters.COMMAND, confirm_store_assignment)
            ],
            'WAITING_ADMIN_APPROVAL': [
                MessageHandler(filters.TEXT & ~filters.COMMAND, handle_store_assignment_choice)
            ],
            'SELECT_STORE_FOR_SCHEDULE': [
                MessageHandler(filters.TEXT & ~filters.COMMAND, handle_store_selection_for_schedule)
            ],
            # Состояние для подтверждения восстановления БД
            'CONFIRM_RESTORE': [
                MessageHandler(filters.TEXT & ~filters.COMMAND, confirm_restore)
            ]

        },
        fallbacks=[
            CommandHandler('cancel', cancel),
            CommandHandler('start', start),
            CommandHandler('debug_reset', debug_reset),
            CommandHandler('debug_state', debug_state),
            CommandHandler('check_security_status', check_security_status),
            CommandHandler('check_db', check_db),
            CommandHandler('force_security_menu', force_security_menu),
            CommandHandler('force_admin_menu', force_admin_menu),
            CommandHandler('backup', backup_command),
            CommandHandler('list_backups', list_backups_command),
            CommandHandler('restore', restore_command),
            MessageHandler(filters.TEXT & ~filters.COMMAND, universal_handler)
        ],
        name="universal_conversation",
        allow_reentry=True
    )


def main():
    """Основная функция запуска бота"""
    try:
        # Инициализация базы данных
        init_db()
        print("✅ База данных инициализирована")

        # Создание приложения
        application = Application.builder().token(config.BOT_TOKEN).build()
        print("✅ Приложение создано")

        # Регистрация ConversationHandler
        universal_handler = create_universal_conversation_handler()
        application.add_handler(universal_handler)
        print("✅ ConversationHandler зарегистрирован")

        # Регистрация обработчиков безопасности
        register_visits_history_handlers(application)
        print("✅ Обработчики истории визитов зарегистрированы")

        # Регистрация административных обработчиков
        register_admin_handlers(application)
        print("✅ Административные обработчики зарегистрированы")

        # Обработчик ошибок
        application.add_error_handler(error_handler)
        print("✅ Обработчик ошибок зарегистрирован")

        # Настройка планировщика задач
        job_queue = application.job_queue

        # Ежедневная резервная копия в 2:00
        job_queue.run_daily(
            backup_database,
            time=datetime.strptime("02:00", "%H:%M").time(),
            days=(0, 1, 2, 3, 4, 5, 6),
            name="daily_backup"
        )

        # Очистка старых резервных копий каждую неделю
        job_queue.run_repeating(
            cleanup_old_backups_job,
            interval=timedelta(days=7),
            first=datetime.now() + timedelta(minutes=1),
            name="cleanup_backups"
        )

        # Проверка здоровья системы каждые 30 минут
        job_queue.run_repeating(
            system_health_check,
            interval=timedelta(minutes=30),
            first=datetime.now() + timedelta(minutes=1),
            name="system_health_check"
        )

        print("✅ Планировщик задач настроен")

        # Запуск бота
        print("🚀 Бот запускается...")
        application.run_polling(
            allowed_updates=Update.ALL_TYPES,
            drop_pending_updates=True
        )

    except Exception as e:
        logger.error(f"❌ Критическая ошибка при запуске: {e}")
        sys.exit(1)


if __name__ == '__main__':
    main()
