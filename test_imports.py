#!/usr/bin/env python3
# -*- coding: utf-8 -*-
import os
import sys


def test_imports():
    """Проверка всех импортов"""
    print("🔍 Тестируем импорты...")

    # Добавляем текущую директорию в путь
    sys.path.append(os.path.dirname(os.path.abspath(__file__)))

    modules_to_test = [
        'config',
        'database.connection',
        'database.repositories',
        'handlers.common',
        'handlers.user',
        'handlers.security',
        'handlers.admin',
        'utils.validators',
        'utils.excel_utils',
        'utils.notifications'
    ]

    for module in modules_to_test:
        try:
            __import__(module)
            print(f"✅ {module}")
        except ImportError as e:
            print(f"❌ {module}: {e}")
        except Exception as e:
            print(f"⚠️  {module}: {e}")

    print("\n🎯 Тестирование завершено")


if __name__ == '__main__':
    test_imports()