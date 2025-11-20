import logging
from typing import Dict, Any
from mistralai import Mistral
import json
import requests

client = Mistral(api_key="wzfwERiaqATWBJRSRAjB9hZTYoOrtPqV")

logging.basicConfig(level=logging.WARNING)

INTENT_PROMPT = """
Ты - классификатор намерений. Проанализируй запрос пользователя и определи, какая функция должна быть вызвана.
Доступные функции:
1. currency - запросы о курсах валют (содержат слова: курс, валюта, доллар, евро, рубль, usd, eur, rub)
2. stocks - запросы о ценах акций Московской биржи (содержат слова: акция, акции, котировки, сбер, газпром, яндекс, втб, лукойл)
3. general - общие вопросы и все остальное

Извлеки соответствующие параметры для вызова функции:
для валют: base_currency: базовая валюта (код в формате ISO: USD, EUR, CNY, JPY и т.д.), target_currency: целевая валюта (код в формате ISO). Если не указана, используй RUB
для акций: stock_ticker: тикер акции (например, SBER, GAZP, YNDX, VTBR и т.д.)

Примеры:
Запрос: "Курс доллара" → intent: currency, base_currency: "USD", target_currency: "RUB"
Запрос: "Курс доллара к евро" → intent: currency, base_currency: "USD", target_currency: "EUR"
Запрос: "Цена акций Сбербанка" → intent: stocks, stock_ticker: "SBER"
Запрос: "Акции Газпрома" → intent: stocks, stock_ticker: "GAZP"
Запрос: "Сбер" → intent: stocks, stock_ticker: "SBER"
Запрос: "YNDX" → intent: stocks, stock_ticker: "YNDX"

ВЕРНИ ОТВЕТ В ФОРМАТЕ JSON С ТАКИМИ ПОЛЯМИ:
{
    "intent": "general|currency|stocks",
    "base_currency": "код валюты или null",
    "target_currency": "код валюты или null", 
    "stock_ticker": "тикер акции или null"
}

Всегда возвращай валидный JSON!
"""


def get_stock_price(ticker):
    """Получение цены акции с Московской биржи"""
    try:
        # Используем API Московской биржи
        url = f"https://iss.moex.com/iss/engines/stock/markets/shares/boards/TQBR/securities/{ticker}.json"
        response = requests.get(url)

        if response.status_code == 200:
            data = response.json()

            # Получаем колонки для marketdata и securities
            marketdata_columns = data['marketdata']['columns']
            securities_columns = data['securities']['columns']

            # Получаем данные о цене из секции marketdata
            marketdata = data.get('marketdata', {})
            if marketdata.get('data'):
                stock_data = marketdata['data'][0]

                # Создаем словарь для удобного доступа к данным
                market_dict = dict(zip(marketdata_columns, stock_data))

                # Получаем текущую цену и другие данные
                current_price = market_dict.get('LAST')
                open_price = market_dict.get('OPEN')
                change = market_dict.get('CHANGE')
                change_percent = market_dict.get('LASTTOPREVPRICE')

                # Если LASTTOPREVPRICE нет, вычисляем вручную
                if change_percent is None and current_price is not None and open_price is not None and open_price != 0:
                    change_percent = ((current_price - open_price) / open_price) * 100

                # Получаем информацию о бумаге из секции securities
                securities = data.get('securities', {})
                if securities.get('data'):
                    sec_data = securities['data'][0]
                    sec_dict = dict(zip(securities_columns, sec_data))
                    sec_name = sec_dict.get('SECNAME', ticker)

                    return {
                        'ticker': ticker,
                        'name': sec_name,
                        'price': current_price,
                        'open_price': open_price,
                        'change': change,
                        'change_percent': change_percent,
                    }

            return {"error": f"Акция с тикером '{ticker}' не найдена или нет данных"}
        else:
            return {"error": f"Ошибка при запросе к API Мосбиржи: {response.status_code}"}

    except Exception as e:
        return {"error": f"Ошибка при получении данных об акции: {str(e)}"}


def handle_stock(stock_ticker):
    """Обработка запроса цены акции"""
    try:
        stock_info = get_stock_price(stock_ticker.upper())

        if "error" in stock_info:
            return f"Не удалось получить данные об акции: {stock_info['error']}"

        # Форматируем вывод
        price = stock_info['price']
        change = stock_info['change']
        change_percent = stock_info['change_percent']
        open_price = stock_info['open_price']

        # Проверяем на наличие None значений
        if price is None:
            return f"По акции {stock_info['name']} ({stock_info['ticker']}) нет данных о текущей цене"

        # Форматируем числа
        price_str = f"{price:.2f}" if price else "нет данных"
        change_str = f"{change:.2f}" if change else "нет данных"
        change_percent_str = f"{change_percent:.2f}" if change_percent else "нет данных"
        open_price_str = f"{open_price:.2f}" if open_price else "нет данных"

        # Определяем направление изменения
        if change and change > 0:
            change_direction = "↑"
        elif change and change < 0:
            change_direction = "↓"
        else:
            change_direction = "→"

        response = f"""
Акция: {stock_info['name']} ({stock_info['ticker']})

Текущая цена: {price_str} руб.
Изменение: {change_direction} {change_str} руб. ({change_percent_str}%)
Цена открытия: {open_price_str} руб.
"""
        return response

    except Exception as e:
        return "Извините, не удалось получить информацию об акции. Попробуйте еще раз."


def get_currency_rate(base_currency, target_currency):
    """Получение курса валюты"""
    try:
        # Используем API Центробанка России
        url = "https://www.cbr-xml-daily.ru/daily_json.js"
        response = requests.get(url)

        if response.status_code == 200:
            data = response.json()

            # Функция для поиска валюты
            def find_currency(currency_code):
                currency_code = currency_code.upper()
                # Если запрашивают рубль
                if currency_code == "RUB":
                    return {
                        'currency': 'Российский рубль',
                        'code': 'RUB',
                        'rate': 1.0,
                        'previous': 1.0,
                        'change': 0.0,
                        'change_percent': 0.0,
                        'nominal': 1
                    }
                # Ищем валюту по коду
                if currency_code in data['Valute']:
                    val = data['Valute'][currency_code]
                    rate = val['Value']
                    previous = val['Previous']
                    change = round(rate - previous, 4)
                    change_percent = round((change / previous) * 100, 2)

                    return {
                        'currency': val['Name'],
                        'code': val['CharCode'],
                        'rate': rate,
                        'previous': previous,
                        'change': change,
                        'change_percent': change_percent,
                        'nominal': val['Nominal']
                    }
                else:
                    # Если валюта не найдена по коду, ищем по названию
                    for key, val in data['Valute'].items():
                        if currency_code.lower() in val['Name'].lower() or currency_code.upper() == val['CharCode']:
                            rate = val['Value']
                            previous = val['Previous']
                            change = round(rate - previous, 4)
                            change_percent = round((change / previous) * 100, 2)

                            return {
                                'currency': val['Name'],
                                'code': val['CharCode'],
                                'rate': rate,
                                'previous': previous,
                                'change': change,
                                'change_percent': change_percent,
                                'nominal': val['Nominal']
                            }
                    return None

            # Получаем данные по обеим валютам
            base_info = find_currency(base_currency)
            target_info = find_currency(target_currency)
            if not base_info:
                return {"error": f"Базовая валюта '{base_currency}' не найдена"}
            if not target_info:
                return {"error": f"Целевая валюта '{target_currency}' не найдена"}

            # Вычисляем кросс-курс
            # Все курсы в API ЦБ даны относительно рубля
            base_rate = base_info['rate'] / base_info['nominal']
            target_rate = target_info['rate'] / target_info['nominal']

            cross_rate = base_rate / target_rate

            # Для вычисления изменения используем предыдущие значения
            base_previous = base_info['previous'] / base_info['nominal']
            target_previous = target_info['previous'] / target_info['nominal']
            previous_cross_rate = base_previous / target_previous

            change = cross_rate - previous_cross_rate
            change_percent = (change / previous_cross_rate) * 100

            return {
                'base_currency': base_info['currency'],
                'base_code': base_info['code'],
                'target_currency': target_info['currency'],
                'target_code': target_info['code'],
                'rate': cross_rate,
                'previous': previous_cross_rate,
                'change': change,
                'change_percent': change_percent,
                'date': data['Date']
            }
        else:
            return {"error": f"Не удалось получить данные о курсах валют: {response.status_code}"}

    except Exception as e:
        return {"error": f"Ошибка при получении курса валют: {str(e)}"}


def handle_currency(base_currency, target_currency):
    """Обработка запроса курса валют"""
    try:
        currency_info = get_currency_rate(base_currency, target_currency)

        if "error" in currency_info:
            # Попробуем получить список доступных валют
            try:
                url = "https://www.cbr-xml-daily.ru/daily_json.js"
                response = requests.get(url)
                if response.status_code == 200:
                    data = response.json()
                    available_currencies = [val['CharCode'] for val in data['Valute'].values()]
                    available_currencies.append("RUB")
                    return f"{currency_info['error']}\n\nДоступные валюты: {', '.join(sorted(available_currencies))}"
            except:
                pass

            return f"{currency_info['error']}"

        # Определяем направление изменения
        change_direction = "↑" if currency_info['change'] > 0 else "↓"

        response = f"""
{currency_info['base_currency']} ({currency_info['base_code']}) → {currency_info['target_currency']} ({currency_info['target_code']})

Курс: 1 {currency_info['base_code']} = {currency_info['rate']:.4f} {currency_info['target_code']}
{change_direction} 
Изменение: {abs(currency_info['change']):.4f} ({abs(currency_info['change_percent']):.2f}%)
Предыдущее значение: {currency_info['previous']:.4f}
"""
        return response

    except Exception as e:
        return "Извините, не удалось получить информацию о курсе валют. Попробуйте еще раз."

def handle_general(user_input):
    """Обработка общих вопросов"""
    try:
        chat_response = client.chat.complete(
            model="mistral-small-latest",
            messages=[
                {
                    "role": "system",
                    "content": "Ты полезный помощник. Ответь на вопрос пользователя кратко и понятно на русском языке. Будь дружелюбным и информативным."
                },
                {
                    "role": "user",
                    "content": user_input
                }
            ]
        )
        return chat_response.choices[0].message.content
    except Exception as e:
        return "Извините, произошла ошибка при обработке запроса. Попробуйте еще раз."

def process_message(message_text):
    """Основная функция обработки сообщений"""
    try:
        response = client.chat.complete(
            model="mistral-small-latest",
            messages=[
                {"role": "system", "content": INTENT_PROMPT},
                {"role": "user", "content": message_text}
            ],
            temperature=0,
            response_format={"type": "json_object"}
        )

        # Получаем ответ и напрямую парсим JSON
        response_content = response.choices[0].message.content
        data = json.loads(response_content)

        # Обработка в зависимости от интента
        intent = data.get("intent", "general")

        if intent == "currency" and data.get("base_currency"):
            target = data.get("target_currency", "RUB")
            return handle_currency(data["base_currency"], target)
        elif intent == "stocks" and data.get("stock_ticker"):
            return handle_stock(data["stock_ticker"])
        else:
            return handle_general(message_text)

    except Exception as e:
        return "Извините, произошла ошибка при обработке запроса. Попробуйте еще раз."

def show_help():
    """Показать справку"""
    help_text = """
=== Я ИИ Агент ===

Я могу помочь с:
- Конвертацией любых валют (доллар, евро, юань, иена, фунт и многие другие)
- Информацией о ценах акций Московской биржи
- Ответами на общие вопросы

Просто спросите естественным языком:
- "Курс доллара" (к рублю)
- "Курс доллара к евро"
- "Цена акций Сбербанка"
- "Акции Газпрома"
- "Сбер"
- "YNDX"

Команды:
- помощь / help / ? - показать эту справку
- выход / exit / quit - завершить работу
"""
    print(help_text)

def show_welcome():
    """Показать приветственное сообщение"""
    welcome_text = """
Добро пожаловать в ИИ Агента!

Я ваш помощник, который может:
- Конвертировать любые валюты
- Показывать цены акций Московской биржи
- Отвечать на простые вопросы

Начните с ввода запроса или введите 'помощь' / 'help' / '?' для подробной информации.
"""
    print(welcome_text)

def main():
    """Основная функция приложения"""
    show_welcome()

    while True:
        try:
            user_input = input("\nВаш вопрос: ").strip()

            # Обработка команд
            if user_input.lower() in ['выход', 'exit', 'quit']:
                print("\nСпасибо за использование! До свидания!")
                break
            elif user_input.lower() in ['помощь', 'help', '?']:
                show_help()
                continue
            elif not user_input:
                print("Пожалуйста, введите ваш вопрос.")
                continue

            # Обработка пользовательского запроса
            print("Анализирую запрос...")
            response = process_message(user_input)

            # Вывод ответа
            print(f"\nАгент: {response}")
            print("―" * 60)

        except KeyboardInterrupt:
            print("\n\nСпасибо за использование! До свидания!")
            break
        except Exception as e:
            print(f"\nПроизошла непредвиденная ошибка: {e}")
            print("Попробуйте еще раз или введите 'выход' для завершения.\n")

if __name__ == "__main__":
    main()