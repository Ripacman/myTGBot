#!/usr/bin/env python3
# -*- coding: utf-8 -*-
import os
import sys

sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from handlers.admin import setup_security_binding, choose_security_store, bind_security_to_store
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
    def __init__(self):
        self.user_data = {}


def test_security_binding():
    print("🔍 Тестируем привязку СБ...")

    # Тест 1: setup_security_binding
    print("\n1. Тестируем setup_security_binding...")
    try:
        update = MockUpdate("⚙️ Настройка привязки СБ")
        context = MockContext()
        result = setup_security_binding(update, context)
        print(f"   ✅ setup_security_binding вернул: {result}")
    except Exception as e:
        print(f"   ❌ Ошибка в setup_security_binding: {e}")

    # Тест 2: choose_security_store
    print("\n2. Тестируем choose_security_store...")
    try:
        update = MockUpdate("123 - ул. Тестовая, д. 1")
        context = MockContext()
        result = choose_security_store(update, context)
        print(f"   ✅ choose_security_store вернул: {result}")
    except Exception as e:
        print(f"   ❌ Ошибка в choose_security_store: {e}")

    # Тест 3: bind_security_to_store
    print("\n3. Тестируем bind_security_to_store...")
    try:
        update = MockUpdate("123456789")
        context = MockContext()
        context.user_data['selected_store'] = 1  # Тестовый ID магазина
        result = bind_security_to_store(update, context)
        print(f"   ✅ bind_security_to_store вернул: {result}")
    except Exception as e:
        print(f"   ❌ Ошибка в bind_security_to_store: {e}")


if __name__ == '__main__':
    test_security_binding()