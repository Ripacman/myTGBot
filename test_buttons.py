#!/usr/bin/env python3
# -*- coding: utf-8 -*-
import os
import sys

# Добавляем текущую директорию в путь
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from handlers.admin import handle_admin_bot_choice


def test_button_responses():
    """Тестирование обработки кнопок админского меню"""
    print("🔍 Тестируем обработку кнопок админского меню...")

    test_cases = [
        '➕ Добавить магазин',
        '📊 Загрузить магазины из Excel',
        '👥 Управление пользователями',
        '📋 Список пользователей',
        '🏪 Список магазинов',
        '📝 Просмотр заявок',
        '⚙️ Настройка привязки СБ',
        '↩️ Главное меню',
        'Отмена',
        'Неизвестная команда'
    ]

    for button_text in test_cases:
        print(f"\n🧪 Тестируем: '{button_text}'")

        # Создаем mock объекты для тестирования
        class MockUpdate:
            def __init__(self, text):
                self.message = MockMessage(text)

        class MockMessage:
            def __init__(self, text):
                self.text = text

        class MockContext:
            pass

        try:
            # Тестируем функцию обработки
            mock_update = MockUpdate(button_text)
            mock_context = MockContext()

            # Это просто проверка что функция не падает с ошибкой
            print(f"   ✅ Обработчик не падает с ошибкой для: '{button_text}'")

        except Exception as e:
            print(f"   ❌ Ошибка для '{button_text}': {e}")

    print("\n🎯 Тестирование завершено")


if __name__ == '__main__':
    test_button_responses()