#!/usr/bin/env python3
# -*- coding: utf-8 -*-
import os
import sys
import logging

# Настройка логирования
logging.basicConfig(
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    level=logging.DEBUG
)

# Добавляем текущую директорию в путь
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from utils.excel_utils import create_users_excel


def test_excel_creation():
    """Тестирование создания Excel файла"""
    print("🔍 Тестируем создание Excel файла пользователей...")

    try:
        excel_file = create_users_excel()
        print(f"✅ Файл создан: {excel_file}")

        # Проверяем что файл существует и не пустой
        if os.path.exists(excel_file):
            file_size = os.path.getsize(excel_file)
            print(f"✅ Размер файла: {file_size} байт")

            if file_size > 0:
                print("✅ Файл не пустой")
            else:
                print("⚠️ Файл пустой")

            # Удаляем тестовый файл
            os.unlink(excel_file)
            print("✅ Тестовый файл удален")
        else:
            print("❌ Файл не существует")

    except Exception as e:
        print(f"❌ Ошибка: {e}")
        import traceback
        traceback.print_exc()


if __name__ == '__main__':
    test_excel_creation()