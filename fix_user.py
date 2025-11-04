#!/usr/bin/env python3
import sqlite3
import sys
import os

# Путь к вашей базе данных
DB_PATH = "bot_database.db"  # Замените на актуальный путь


def fix_user(telegram_id):
    """Исправить пользователя в базе данных"""
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()

    try:
        print(f"Поиск пользователя {telegram_id} в базе...")

        # Проверяем наличие в разных таблицах
        cursor.execute('SELECT * FROM administrators WHERE telegram_id = ?', (telegram_id,))
        admin = cursor.fetchone()
        if admin:
            print(f"Найден в администраторах: {admin}")
            cursor.execute('DELETE FROM administrators WHERE telegram_id = ?', (telegram_id,))
            print("Удален из администраторов")

        cursor.execute('SELECT * FROM new_users WHERE telegram_id = ?', (telegram_id,))
        new_user = cursor.fetchone()
        if new_user:
            print(f"Найден в заявках: {new_user}")
            cursor.execute('DELETE FROM new_users WHERE telegram_id = ?', (telegram_id,))
            print("Удален из заявок")

        cursor.execute('SELECT * FROM security_staff WHERE telegram_id = ?', (telegram_id,))
        security = cursor.fetchone()
        if security:
            print(f"Найден в сотрудниках СБ: {security}")
            cursor.execute('DELETE FROM security_staff WHERE telegram_id = ?', (telegram_id,))
            print("Удален из сотрудников СБ")

        conn.commit()
        print("✅ Пользователь полностью удален из системы")

    except Exception as e:
        print(f"❌ Ошибка: {e}")
        conn.rollback()
    finally:
        conn.close()


if __name__ == "__main__":
    if len(sys.argv) != 2:
        print("Использование: python fix_user.py TELEGRAM_ID")
        sys.exit(1)

    telegram_id = int(sys.argv[1])
    fix_user(telegram_id)