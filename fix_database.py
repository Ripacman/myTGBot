# -*- coding: utf-8 -*-
import sqlite3
import logging
from config import config

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


def recreate_database_with_cascade():
    """Полностью пересоздать базу данных с правильными внешними ключами"""

    # Создаем резервную копию
    import shutil
    import os
    backup_path = config.DB_PATH + '.backup'
    if os.path.exists(config.DB_PATH):
        shutil.copy2(config.DB_PATH, backup_path)
        logger.info(f"Создана резервная копия: {backup_path}")

    try:
        # Удаляем старую базу данных
        if os.path.exists(config.DB_PATH):
            os.remove(config.DB_PATH)
            logger.info("Старая база данных удалена")

        # Создаем новую базу с правильной структурой
        from database.connection import init_db
        init_db()
        logger.info("Новая база данных создана")

        print("✅ База данных успешно пересоздана с каскадным удалением")
        print("⚠️  Все данные были удалены! Восстановите из резервной копии если нужно.")

    except Exception as e:
        logger.error(f"Ошибка пересоздания базы: {e}")
        # Восстанавливаем из резервной копии
        if os.path.exists(backup_path):
            shutil.copy2(backup_path, config.DB_PATH)
            logger.info("Восстановлено из резервной копии")


def fix_foreign_keys():
    """Исправить проблемы с внешними ключами"""
    try:
        conn = sqlite3.connect(config.DB_PATH)
        cursor = conn.cursor()

        # Включаем внешние ключи
        cursor.execute('PRAGMA foreign_keys = ON')

        # Проверяем поддержку внешних ключей
        cursor.execute('PRAGMA foreign_keys')
        foreign_keys_enabled = cursor.fetchone()[0]
        print(f"Внешние ключи включены: {foreign_keys_enabled}")

        # Проверяем целостность базы данных
        cursor.execute('PRAGMA integrity_check')
        integrity = cursor.fetchone()[0]
        print(f"Проверка целостности: {integrity}")

        # Проверяем конкретные внешние ключи
        cursor.execute("PRAGMA foreign_key_check(stores)")
        foreign_key_errors = cursor.fetchall()

        if foreign_key_errors:
            print("Найдены ошибки внешних ключей:")
            for error in foreign_key_errors:
                print(f"  Таблица: {error[0]}, строка: {error[1]}, ссылка: {error[2]}, ошибка: {error[3]}")
        else:
            print("Ошибок внешних ключей не найдено")

        conn.close()

    except Exception as e:
        print(f"Ошибка проверки внешних ключей: {e}")


if __name__ == "__main__":
    print("Выберите действие:")
    print("1 - Проверить внешние ключи")
    print("2 - Пересоздать базу данных (ВСЕ ДАННЫЕ БУДУТ УДАЛЕНЫ!)")

    choice = input("Введите номер: ").strip()

    if choice == "1":
        fix_foreign_keys()
    elif choice == "2":
        confirm = input("Вы уверены? Все данные будут потеряны! (y/N): ")
        if confirm.lower() == 'y':
            recreate_database_with_cascade()
        else:
            print("Отменено")
    else:
        print("Неверный выбор")