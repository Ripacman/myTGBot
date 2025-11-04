@echo off
echo Установка зависимостей...
pip install -r requirements.txt
echo ✅ Зависимости установлены
echo.
echo Проверка конфигурации...
python -c "
import os
from dotenv import load_dotenv
load_dotenv()
token = os.getenv('BOT_TOKEN')
admin_id = os.getenv('MAIN_ADMIN_ID')
if token and token != 'your_bot_token_here':
    print('✅ BOT_TOKEN: OK')
else:
    print('❌ BOT_TOKEN: не настроен')
if admin_id and admin_id != 'your_telegram_id_here':
    print('✅ MAIN_ADMIN_ID: OK')
else:
    print('❌ MAIN_ADMIN_ID: не настроен')
"
pause