# -*- coding: utf-8 -*-
import os
import pytz
from dataclasses import dataclass
from dotenv import load_dotenv

# Загружаем .env файл ПЕРВЫМ делом
load_dotenv()


@dataclass
class Config:
    BOT_TOKEN: str = None
    MAIN_ADMIN_ID: int = None
    TIMEZONE: pytz.timezone = pytz.timezone('Europe/Moscow')
    DB_PATH: str = 'bot_database.db'

    def __post_init__(self):
        """Инициализация после создания объекта"""
        self.BOT_TOKEN = os.getenv('BOT_TOKEN')
        MAIN_ADMIN_ID_str = os.getenv('MAIN_ADMIN_ID', '0')
        self.MAIN_ADMIN_ID = int(MAIN_ADMIN_ID_str) if MAIN_ADMIN_ID_str.isdigit() else 0
        self.DB_PATH = os.getenv('DB_PATH', 'bot_database.db')

    def validate(self):
        """Проверка обязательных параметров"""
        if not self.BOT_TOKEN or self.BOT_TOKEN == 'your_bot_token_here':
            raise ValueError("BOT_TOKEN не указан в .env файле")
        if not self.MAIN_ADMIN_ID or self.MAIN_ADMIN_ID == 0:
            raise ValueError("MAIN_ADMIN_ID не указан в .env файле")

        # Дополнительная проверка формата токена
        if ':' not in self.BOT_TOKEN:
            raise ValueError("Неверный формат BOT_TOKEN")

        return self


# Создаем и валидируем конфиг
try:
    config = Config().validate()
    print("✅ Конфигурация загружена успешно")
except ValueError as e:
    print(f"❌ Ошибка конфигурации: {e}")
    exit(1)
except Exception as e:
    print(f"❌ Неожиданная ошибка: {e}")
    exit(1)