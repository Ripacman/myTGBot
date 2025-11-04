# debug_schedule.py
from database.repositories import LRCalculationRepository


def debug_schedule_methods():
    """Проверить все методы работы с расписаниями"""
    test_cases = [
        "2025-11",
        "2025-11-01",
        "2025-11-",
        "2025",
        ""
    ]

    for year_month in test_cases:
        print(f"Тестируем: '{year_month}'")
        try:
            year, month = LRCalculationRepository.parse_year_month(year_month)
            print(f"  УСПЕХ: year='{year}', month='{month}'")
            print(f"  Стандартный формат: '{year}-{month}'")
        except Exception as e:
            print(f"  ОШИБКА: {e}")


if __name__ == "__main__":
    debug_schedule_methods()