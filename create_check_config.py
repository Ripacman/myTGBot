#!/usr/bin/env python3
# -*- coding: utf-8 -*-
import os
import sys
from dotenv import load_dotenv


def check_config():
    """Проверка конфигурации"""
    print("🔍 Проверка конфигурации...")

    # Проверяем существование .env файла
    if not os.path.exists('.env'):
        print("❌ Файл .env не найден!")
        print("📝 Создайте файл .env со следующим содержимым:")
        print("BOT_TOKEN=your_bot_token_here")
        print("MAIN_ADMIN_ID=6657610544")
        print("DB_PATH=bot_database.db")
        return False

    # Загружаем .env
    load_dotenv()

    # Проверяем переменные
    bot_token = os.getenv('BOT_TOKEN')
    admin_id = os.getenv('MAIN_ADMIN_ID')

    if not bot_token:
        print("❌ BOT_TOKEN не найден в .env файле")
        return False

    if not admin_id:
        print("❌ MAIN_ADMIN_ID не найден в .env файле")
        return False

    # Проверяем формат токена
    if ':' not in bot_token:
        print("❌ Неверный формат BOT_TOKEN")
        print("💡 Токен должен быть в формате: 1234567890:ABCDEFGHIJKLMNOPQRSTUVWXYZ")
        return False

    try:
        admin_id_int = int(admin_id)
        if admin_id_int <= 0:
            print("❌ MAIN_ADMIN_ID должен быть положительным числом")
            return False
    except ValueError:
        print("❌ MAIN_ADMIN_ID должен быть числом")
        return False

    print("✅ Конфигурация в порядке!")
    print(f"   Токен: {bot_token[:10]}...")
    print(f"   Admin ID: {admin_id}")

    return True


if __name__ == '__main__':
    if check_config():
        print("\n🎉 Можно запускать бота: python main.py")
    else:
        print("\n❌ Исправьте ошибки и попробуйте снова")
        sys.exit(1)