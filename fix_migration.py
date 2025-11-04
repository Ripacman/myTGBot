# fix_migration.py
import sys
import os
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from database.migration import safe_migration, create_store_lr_schedules_table
from database.connection import init_db

if __name__ == "__main__":
    print("Запуск миграции базы данных...")
    init_db()
    safe_migration()
    create_store_lr_schedules_table()
    print("Миграция завершена успешно!")