#!/usr/bin/env python3
import sqlite3
import os
import sys

# Добавляем путь для импортов (как в вашем боте)
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from config import config


def fix_user(telegram_id):
    """Удалить пользователя из всех таблиц"""
    try:
        # Подключаемся к базе данных
        conn = sqlite3.connect(config.DB_PATH)
        cursor = conn.cursor()

        print(f"🔍 Ищем пользователя {telegram_id} в базе данных...")

        # Проверяем наличие в таблицах
        cursor.execute('SELECT * FROM administrators WHERE telegram_id = ?', (telegram_id,))
        admin = cursor.fetchone()
        if admin:
            print(f"📋 Найден в администраторах: {admin}")
            cursor.execute('DELETE FROM administrators WHERE telegram_id = ?', (telegram_id,))
            print("✅ Удален из администраторов")

        cursor.execute('SELECT * FROM new_users WHERE telegram_id = ?', (telegram_id,))
        new_user = cursor.fetchone()
        if new_user:
            print(f"📝 Найден в заявках: {new_user}")
            cursor.execute('DELETE FROM new_users WHERE telegram_id = ?', (telegram_id,))
            print("✅ Удален из заявок")

        cursor.execute('SELECT * FROM security_staff WHERE telegram_id = ?', (telegram_id,))
        security = cursor.fetchone()
        if security:
            print(f"🛡️ Найден в сотрудниках СБ: {security}")
            cursor.execute('DELETE FROM security_staff WHERE telegram_id = ?', (telegram_id,))
            print("✅ Удален из сотрудников СБ")

        # Сохраняем изменения
        conn.commit()
        print("🎉 Пользователь полностью удален из системы!")
        print("💡 Теперь пользователь может зарегистрироваться заново.")

    except Exception as e:
        print(f"❌ Ошибка: {e}")
        conn.rollback()
    finally:
        conn.close()


def list_all_users():
    """Показать всех пользователей в системе"""
    try:
        conn = sqlite3.connect(config.DB_PATH)
        cursor = conn.cursor()

        print("\n👥 ВСЕ ПОЛЬЗОВАТЕЛИ В СИСТЕМЕ:")
        print("=" * 50)

        # Администраторы
        cursor.execute('SELECT telegram_id, full_name, access FROM administrators')
        admins = cursor.fetchall()
        print(f"👨‍💼 Администраторы ({len(admins)}):")
        for admin in admins:
            print(f"  ID: {admin[0]}, Имя: {admin[1]}, Доступ: {admin[2]}")

        # Сотрудники СБ
        cursor.execute('SELECT telegram_id, full_name, access FROM security_staff')
        security = cursor.fetchall()
        print(f"\n🛡️ Сотрудники СБ ({len(security)}):")
        for sec in security:
            print(f"  ID: {sec[0]}, Имя: {sec[1]}, Доступ: {sec[2]}")

        # Заявки
        cursor.execute('SELECT telegram_id, full_name, status FROM new_users')
        requests = cursor.fetchall()
        print(f"\n📝 Заявки ({len(requests)}):")
        for req in requests:
            print(f"  ID: {req[0]}, Имя: {req[1]}, Статус: {req[2]}")

        conn.close()

    except Exception as e:
        print(f"❌ Ошибка при получении списка пользователей: {e}")


if __name__ == "__main__":
    print("🛠️ Утилита для исправления базы данных бота")
    print("=" * 40)

    if len(sys.argv) == 2:
        # Если передан ID пользователя как аргумент
        telegram_id = int(sys.argv[1])
        fix_user(telegram_id)
    else:
        # Интерактивный режим
        while True:
            print("\nВыберите действие:")
            print("1 - Показать всех пользователей")
            print("2 - Удалить пользователя по ID")
            print("3 - Выйти")

            choice = input("Ваш выбор (1-3): ").strip()

            if choice == '1':
                list_all_users()
            elif choice == '2':
                try:
                    user_id = int(input("Введите Telegram ID пользователя: "))
                    fix_user(user_id)
                except ValueError:
                    print("❌ Ошибка: введите корректный числовой ID")
            elif choice == '3':
                print("👋 Выход из программы")
                break
            else:
                print("❌ Неверный выбор")