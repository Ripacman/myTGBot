# emergency_fix.py
# Этот скрипт можно запустить один раз для исправления структуры

import sqlite3
import os
from config import config


def emergency_fix_security_visits():
    """Экстренное исправление структуры таблицы security_visits"""
    try:
        conn = sqlite3.connect(config.DB_PATH)
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()

        # Проверяем текущую структуру
        cursor.execute("PRAGMA table_info(security_visits)")
        columns = cursor.fetchall()
        print("Текущая структура security_visits:")
        for col in columns:
            print(f"  {col[1]} ({col[2]})")

        # Если есть security_id, исправляем
        column_names = [col[1] for col in columns]
        if 'security_id' in column_names and 'telegram_id' not in column_names:
            print("Исправление структуры таблицы...")

            # Создаем новую таблицу
            cursor.execute('''
                CREATE TABLE security_visits_new (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    telegram_id INTEGER NOT NULL,
                    store_id INTEGER NOT NULL,
                    visit_date DATE NOT NULL,
                    visit_time TEXT NOT NULL,
                    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                    FOREIGN KEY (store_id) REFERENCES stores(id)
                )
            ''')

            # Копируем данные
            cursor.execute('''
                INSERT INTO security_visits_new 
                (id, telegram_id, store_id, visit_date, visit_time, created_at)
                SELECT id, security_id, store_id, visit_date, visit_time, created_at
                FROM security_visits
            ''')

            # Заменяем таблицу
            cursor.execute('DROP TABLE security_visits')
            cursor.execute('ALTER TABLE security_visits_new RENAME TO security_visits')

            # Создаем индекс
            cursor.execute('''
                CREATE INDEX idx_security_visits_telegram 
                ON security_visits(telegram_id, visit_date DESC)
            ''')

            conn.commit()
            print("✅ Структура таблицы исправлена!")

        elif 'telegram_id' in column_names:
            print("✅ Структура таблицы уже правильная")
        else:
            print("❌ Неизвестная структура таблицы")

        conn.close()

    except Exception as e:
        print(f"❌ Ошибка: {e}")


if __name__ == "__main__":
    emergency_fix_security_visits()