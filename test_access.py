#!/usr/bin/env python3
# -*- coding: utf-8 -*-
import os
import sys

sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from handlers.common import start
from telegram import Update
from telegram.ext import ContextTypes


class MockUpdate:
    def __init__(self, user_id, full_name="Test User"):
        self.effective_user = MockUser(user_id, full_name)


class MockUser:
    def __init__(self, user_id, full_name):
        self.id = user_id
        self.full_name = full_name


class MockContext:
    pass


def test_access_control():
    print("🔍 Тестируем контроль доступа...")

    test_cases = [
        (6657610544, "Главный администратор"),
        (123456789, "Администратор с доступом"),
        (987654321, "Администратор без доступа"),
        (111111111, "СБ с доступом"),
        (222222222, "СБ без доступа"),
        (333333333, "Новый пользователь")
    ]

    for user_id, description in test_cases:
        print(f"\n🧪 Тестируем: {description} (ID: {user_id})")
        try:
            update = MockUpdate(user_id)
            context = MockContext()
            result = start(update, context)
            print(f"   ✅ Результат: {result}")
        except Exception as e:
            print(f"   ❌ Ошибка: {e}")


if __name__ == '__main__':
    test_access_control()