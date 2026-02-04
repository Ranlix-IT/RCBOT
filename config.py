# config.py
TOKEN = "7836761722:AAGzXQjiYuX_MOM9ZpMvrVtBx3175giOprQ"
REQUIRED_CHANNEL = "@ranworkcs"
MARKET_CSGO_API_KEY = "isaOmiPW96qKb5G8A69Gsu8tfIhhBqA"
ADMIN_IDS = [1003215844]
PARTNER_CHANNELS = {'@bullskins': {'reward': 250, 'task_id': 'subscribe_bullskins'}}
# config.py
STEAM_WEB_API_KEY = "8A9AD6B0117E237039FF083C59FE90C2"  # Получить на https://steamcommunity.com/dev/apikey
STEAM_API_KEY = "8A9AD6B0117E237039FF083C59FE90C2"
DAILY_BONUS = 50
RATE_LIMIT_REQUESTS = 2
RATE_LIMIT_WINDOW = 1.5
RATE_LIMIT_BACKOFF = 1.0
REQUEST_TIMEOUT = 120  # Увеличьте таймаут до 120 секунд
MAX_RETRIES = 5
RETRY_DELAY = 3
MAX_TRADE_WAIT_TIME = 15 * 60  # 15 минут в секундах
TRADE_CHECK_INTERVAL = 30  # Проверка каждые 30 секунд
STEAM_TRADE_EXPIRY = 15  # Время жизни трейда Steam в минутах
