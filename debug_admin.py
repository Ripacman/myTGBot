#!/usr/bin/env python3
# -*- coding: utf-8 -*-
import os
import sys

sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from handlers.admin import handle_admin_bot_choice
from telegram import Update
from telegram.ext import ContextTypes


class MockUpdate:
    def __init__(self, text):
        self.message = MockMessage(text)
        self.effective_user = MockUser()


class MockMessage:
    def __init__(self, text):
        self.text = text


class MockUser:
    def __init__(self):
        self.id = 6657610544


class MockContext:
    pass


def test_admin_buttons():
    print("🔍 Тестируем обработку кнопок админского меню...")

    buttons = [
        '➕ Добавить магазин',
        '📊 Загрузить магазины из Excel',
        '👥 Управление пользователями',
        '📋 Список пользователей',
        '🏪 Список магазинов',
        '📝 Просмотр заявок',
        '⚙️ Настройка привязки СБ',
        '↩️ Главное меню',
        'Отмена'
    ]

    for button in buttons:
        print(f"\n🧪 Тестируем: '{button}'")
        try:
            update = MockUpdate(button)
            context = MockContext()
            result = handle_admin_bot_choice(update, context)
            print(f"   ✅ Успешно: возвращает {result}")
        except Exception as e:
            print(f"   ❌ Ошибка: {e}")


if __name__ == '__main__':
    test_admin_buttons()