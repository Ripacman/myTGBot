# init_schedules.py
import sys
import os
import logging

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from database.repositories import LRCalculationRepository
from datetime import datetime

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


def initialize_schedules():
    """Инициализировать графики для всех магазинов"""
    print("🚀 Инициализация графиков ЛР...")

    # Получаем текущий месяц
    today = datetime.now()
    year = today.year
    month = today.month

    print(f"📅 Создание графиков на {year}-{month:02d}")

    # Генерируем графики для всех магазинов
    success = LRCalculationRepository.generate_schedules_for_all_stores(year, month)

    if success:
        print("✅ Графики успешно созданы!")
    else:
        print("❌ Не удалось создать некоторые графики")

    return success


if __name__ == "__main__":
    initialize_schedules()