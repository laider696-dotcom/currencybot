import re
import json
import time
import ssl
from http.client import HTTPSConnection
from urllib.parse import urlencode

TOKEN = "8417336138:AAH3tqUy4_KocmItrYKcTImfuZk-ID9aRSE"
NBRB_API_URL = "www.nbrb.by"
NBRB_API_PATH = "/api/exrates/rates?periodicity=0"
TELEGRAM_API_URL = "api.telegram.org"

# Создаем кастомный SSL-контекст
ssl_context = ssl.create_default_context()
ssl_context.check_hostname = False
ssl_context.verify_mode = ssl.CERT_NONE

# Кэш для хранения курсов валют
exchange_rates = {}
base_currency = "BYN"

# Словарь для соответствия русских названий и кодов валют
CURRENCY_NAMES = {
    "USD": ["доллар", "доллары", "долларов", "доллар сша", "американский доллар"],
    "EUR": ["евро"],
    "RUB": ["рубль", "рубли", "рублей", "российских рублей"],
    "BYN": ["белорусские рубли", "белорусских рублей", "бунов", "рубль белорусский"],
    "PLN": ["злотый", "злотые", "злотых", "польский злотый"],
    "UAH": ["гривна", "гривны", "гривен", "украинская гривна"],
    "CNY": ["юань", "юани", "юаней", "китайский юань"],
    "GBP": ["фунт", "фунты", "фунтов", "фунт стерлингов"],
    "JPY": ["иена", "иены", "иен", "японская иена"],
    "CAD": ["канадский доллар", "кан доллар"],
    "CHF": ["швейцарский франк", "шв франк"],
    "AUD": ["австралийский доллар", "австр доллар"],
    "AED": ["дирхам", "дирхамы", "оаэ дирхам"],
    "BGN": ["лев", "левы", "болгарский лев"],
    "CZK": ["крона", "кроны", "крон", "чешская крона"],
    "NOK": ["норвежская крона", "норв крона"],
    "SEK": ["шведская крона", "швед крона"],
    "TRY": ["лира", "лиры", "турецкая лира"],
    "KZT": ["тенге", "казахстанский тенге"],
    "INR": ["рупия", "рупии", "индийская рупия"],
}


def get_currency_code(name):
    """Получение кода валюты по русскому названию"""
    name = name.lower().strip()

    # Сначала проверяем точные совпадения
    for code, names in CURRENCY_NAMES.items():
        if name in names:
            return code

    # Затем проверяем частичные совпадения
    for code, names in CURRENCY_NAMES.items():
        for n in names:
            if name in n:
                return code

    # Если не нашли, возвращаем введенное значение (может быть кодом)
    return name.upper()


def get_currency_display_name(currency):
    """Получение отображаемого названия валюты"""
    currency = currency.upper()

    # Если валюта есть в нашем словаре, возвращаем первое название
    if currency in CURRENCY_NAMES:
        return CURRENCY_NAMES[currency][0]

    # Иначе возвращаем введенное значение
    return currency


def send_telegram_request(method, params=None):
    """Отправка запроса к Telegram API"""
    try:
        conn = HTTPSConnection(TELEGRAM_API_URL, context=ssl_context)
        url = f"/bot{TOKEN}/{method}"
        if params:
            url += "?" + urlencode(params)
        conn.request("GET", url)
        response = conn.getresponse()
        data = json.loads(response.read().decode('utf-8'))
        conn.close()
        return data
    except Exception as e:
        print(f"Ошибка при запросе к Telegram API: {e}")
        return {'ok': False}


def get_currencies():
    """Получение и кэширование курсов валют с API НБ РБ"""
    global exchange_rates
    try:
        conn = HTTPSConnection(NBRB_API_URL, context=ssl_context)
        conn.request("GET", NBRB_API_PATH)
        response = conn.getresponse()

        if response.status != 200:
            print(f"Ошибка API НБ РБ: HTTP {response.status}")
            return False

        data = json.loads(response.read().decode('utf-8'))
        conn.close()

        # Добавляем базовую валюту (BYN)
        exchange_rates = {base_currency: {"rate": 1.0, "scale": 1}}

        for currency in data:
            code = currency['Cur_Abbreviation'].upper()
            exchange_rates[code] = {
                "rate": currency['Cur_OfficialRate'],
                "scale": currency['Cur_Scale']
            }
        print("Курсы валют успешно обновлены")
        return True
    except Exception as e:
        print(f"Ошибка при получении курсов: {e}")
        return False


def convert_amount(amount: float, from_curr: str, to_curr: str) -> float:
    """Конвертация суммы между валютами"""
    # Преобразуем названия в коды валют
    from_curr = get_currency_code(from_curr)
    to_curr = get_currency_code(to_curr)

    if from_curr == to_curr:
        return amount

    # Проверка наличия валют в кэше
    if not exchange_rates:
        raise ValueError("Курсы валют не загружены. Попробуйте позже.")

    # Конвертация через BYN
    if from_curr == base_currency:
        from_rate = 1.0
    else:
        from_data = exchange_rates.get(from_curr)
        if not from_data:
            raise ValueError(f"Валюта {from_curr} не найдена")
        from_rate = from_data["rate"] / from_data["scale"]

    if to_curr == base_currency:
        to_rate = 1.0
    else:
        to_data = exchange_rates.get(to_curr)
        if not to_data:
            raise ValueError(f"Валюта {to_curr} не найдена")
        to_rate = to_data["rate"] / to_data["scale"]

    return amount * from_rate / to_rate


def send_message(chat_id, text):
    """Отправка сообщения пользователю"""
    params = {
        'chat_id': chat_id,
        'text': text
    }
    send_telegram_request("sendMessage", params)


def process_message(message):
    """Обработка входящего сообщения"""
    chat_id = message['chat']['id']
    text = message.get('text', '').strip()

    if not text:
        return

    # Обработка команд
    if text.startswith('/'):
        command = text.split()[0].lower()

        if command == '/start':
            send_message(chat_id,
                         "Привет ! Я бот для конвертации валют.\n"
                         "Использую курсы Национального банка РБ .\n\n"
                         "Примеры запросов:\n"
                         "100 долларов в белорусские рубли\n"
                         "500 белорусских рублей в евро\n"
                         "75.5 российских рублей в доллары\n\n"
                         "Список доступных валют: /currencies\n"
                         "Обновить курсы: /update")
            return

        if command == '/currencies':
            if not exchange_rates:
                send_message(chat_id, "Курсы валют загружаются...")
                if not get_currencies():
                    send_message(chat_id, "Ошибка загрузки курсов. Попробуйте позже.")
                    return

            # Форматируем список валют с русскими названиями
            currencies_list = []
            for code, names in CURRENCY_NAMES.items():
                if code in exchange_rates:
                    currencies_list.append(f"{names[0]} ({code})")

            send_message(chat_id,
                         "Доступные валюты:\n" +
                         "\n".join(currencies_list) +
                         "\n\nОбновление курсов: /update")
            return

        if command == '/update':
            if get_currencies():
                send_message(chat_id, "Курсы валют успешно обновлены!")
            else:
                send_message(chat_id, "Ошибка при обновлении курсов. Попробуйте позже.")
            return

        # Неизвестная команда
        send_message(chat_id, "Неизвестная команда. Доступные команды: /start, /currencies, /update")
        return

    # Обработка конвертации
    pattern = r"(\d+\.?\d*)\s+([а-яa-z\s]+?)\s+(?:в|to|->)\s+([а-яa-z\s]+)"
    match = re.search(pattern, text, re.IGNORECASE)
    if not match:
        send_message(chat_id,
                     "Неправильный формат запроса. Примеры:\n"
                     "100 долларов в белорусские рубли\n"
                     "500 евро в российские рубли\n"
                     "75.5 белорусских рублей в доллары")
        return

    try:
        amount = float(match.group(1))
        from_curr = match.group(2).strip()
        to_curr = match.group(3).strip()

        # Проверка наличия курсов
        if not exchange_rates:
            send_message(chat_id, "Загружаю курсы валют...")
            if not get_currencies():
                send_message(chat_id, "Ошибка загрузки курсов. Попробуйте позже.")
                return

        result = convert_amount(amount, from_curr, to_curr)

        # Получаем отображаемые названия валют
        from_display = get_currency_display_name(from_curr)
        to_display = get_currency_display_name(to_curr)

        send_message(chat_id,
                     f"{amount:.2f} {from_display} = {result:.4f} {to_display}\n"
                     f"Курс Национального банка РБ")
    except ValueError as e:
        send_message(chat_id, f"Ошибка: {str(e)}")
    except Exception as e:
        send_message(chat_id, f"Произошла ошибка: {str(e)}")
        print(f"Ошибка при конвертации: {e}")


def main():
    """Основной цикл бота"""
    print("Запуск бота конвертера валют...")

    # Инициализация курсов валют
    if not get_currencies():
        print("Предупреждение: не удалось загрузить начальные курсы валют")

    last_update_id = 0
    error_count = 0
    max_errors = 5

    while error_count < max_errors:
        try:
            # Получаем обновления
            params = {'offset': last_update_id + 1, 'timeout': 30}
            updates = send_telegram_request("getUpdates", params)

            if not updates.get('ok') or not updates.get('result'):
                time.sleep(2)
                continue

            for update in updates['result']:
                last_update_id = update['update_id']
                message = update.get('message')
                if message:
                    process_message(message)

            # Сброс счетчика ошибок при успешном выполнении
            error_count = 0

        except KeyboardInterrupt:
            print("\nБот остановлен")
            break
        except Exception as e:
            error_count += 1
            print(f"Ошибка ({error_count}/{max_errors}): {e}")
            time.sleep(min(10 * error_count, 60))  # Экспоненциальная задержка

    if error_count >= max_errors:
        print("Достигнуто максимальное количество ошибок. Бот остановлен.")


if __name__ == '__main__':
    main()