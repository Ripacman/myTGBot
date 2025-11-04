# check_schedules.py
import sys
import os
import logging

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from database.repositories import LRCalculationRepository, StoreRepository
from database.connection import get_db_connection

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


def check_all_schedules():
    """Проверить все графики в базе данных"""
    print("🔍 Проверка графиков в базе данных...")

    with get_db_connection() as conn:
        cursor = conn.cursor()

        # Проверяем таблицу lr_calculation_schedules
        cursor.execute("SELECT COUNT(*) as count FROM lr_calculation_schedules")
        result = cursor.fetchone()
        print(f"📊 Записей в lr_calculation_schedules: {result['count']}")

        if result['count'] > 0:
            cursor.execute('''
                SELECT store_id, year_month, length(schedule_data) as data_length 
                FROM lr_calculation_schedules 
                LIMIT 5
            ''')
            schedules = cursor.fetchall()
            for schedule in schedules:
                print(
                    f"  - store_id: {schedule['store_id']}, year_month: {schedule['year_month']}, data_length: {schedule['data_length']}")

        # Проверяем таблицу store_lr_schedules
        cursor.execute("SELECT COUNT(*) as count FROM store_lr_schedules")
        result = cursor.fetchone()
        print(f"📊 Записей в store_lr_schedules: {result['count']}")

        # Проверяем таблицу category_lr_schedules
        cursor.execute("SELECT COUNT(*) as count FROM category_lr_schedules")
        result = cursor.fetchone()
        print(f"📊 Записей в category_lr_schedules: {result['count']}")

        # Проверяем магазины
        cursor.execute("SELECT COUNT(*) as count FROM stores")
        result = cursor.fetchone()
        print(f"📊 Всего магазинов: {result['count']}")

        cursor.execute("SELECT id, store_number FROM stores LIMIT 5")
        stores = cursor.fetchall()
        print("🏪 Примеры магазинов:")
        for store in stores:
            print(f"  - id: {store['id']}, номер: {store['store_number']}")


if __name__ == "__main__":
    check_all_schedules()