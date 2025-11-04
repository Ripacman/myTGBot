#!/usr/bin/env python3
# -*- coding: utf-8 -*-
import os
import sys

# Добавляем текущую директорию в путь
sys.path.append(os.path.dirname(os.path.abspath(__file__)))


def test_basic_imports():
    """Проверка основных импортов"""
    print("🔍 Тестируем основные импорты...")

    modules_to_test = [
        'config',
        'database.connection',
        'database.repositories',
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
    test_basic_imports()