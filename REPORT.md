# Отчёт о локальном развёртывании сервиса рекомендаций книг

По материалам практики «Protocol Buffers и gRPC на практике» к лекции 2 по программированию на Python.

**Результат.** Оба сервиса запущены локально в отдельных процессах Python, затем в контейнерах. В виртуальном окружении прошли 23 теста. После остановки Recommendations клиент получил HTTP 503, а Marketplace продолжил отдавать схему OpenAPI.

[Запуск из чистого клона](README.md) · [Вывод частей 1–5](docs/demo.txt) · [Локальные тесты](docs/local.txt) · [Контейнеры](docs/compose.txt)

```mermaid
flowchart LR
    A["Браузер или curl"] -->|"GET / или /api/v1/recommendations"| B["Marketplace · FastAPI"]
    B -->|"Recommend · gRPC / HTTP 2"| C["Recommendations · Python"]
    C -->|"Protobuf · список книг"| B
    B -->|"HTML или JSON"| A
```

## 1. Подготовка локальной среды

Проверка выполнена в терминале Linux на одной машине без Colab и Jupyter. Использованы Python 3.12.14, grpcio 1.78.0, protobuf 6.33.6, libprotoc 31.1 и FastAPI 0.135.1. Версии прямых зависимостей зафиксированы в [requirements.txt](requirements.txt) и файлах двух сервисов.

| Действие в ноутбуке | Локальный эквивалент |
|---|---|
| `%pip install` | `python -m pip install -r requirements.txt` в активированном окружении |
| `%%writefile`, создание каталогов и смена рабочего пути | Готовые файлы в Git. Все команды начинаются в корне проекта |
| `!{sys.executable} -m grpc_tools.protoc` | [generate.py](generate.py) вызывает тот же модуль текущим интерпретатором |
| `await` в ячейке | `asyncio.run()` в отдельном клиенте |
| Перезапуск ядра после изменения схемы | Повторная генерация и перезапуск процессов сервера и клиента |

```bash
git clone https://github.com/sadiqshixiyev/grpc-practice.git
cd grpc-practice
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
python -m pip check
python generate.py
python demo.py
python run_local.py --port 8766 --check
```

Проверка зависимостей вернула `No broken requirements found.` Компилятор создал классы сообщений `*_pb2.py`, аннотации `*_pb2.pyi` и код gRPC `*_pb2_grpc.py`. Путь модуля задаётся расположением схемы относительно каталога импорта. Например, из `protos/library/v1/library.proto` получился модуль `library.v1.library_pb2`. Для двух микросервисов один и тот же [контракт](microservices/protos/recommendations.proto) скомпилирован в каждый каталог отдельно.

## 2. Сериализация и эволюция схем

В [первых двух частях](protobuf_demo.py) книга *Solaris* содержит автора, жанр, атрибуты, время публикации и ISBN. После преобразования в байты и обратно объект равен исходному. В JSON поле `id` представлено строкой, время — в формате RFC 3339.

| Объект | Protobuf | JSON |
|---|---:|---:|
| Одна книга | 100 байт | 243 байта |
| 1 000 книг | 49 566 байт | 152 597 байт |
| Сериализация каталога, среднее за 200 повторов | 0,050 мс | 0,697 мс |
| Разбор каталога, среднее за 200 повторов | 0,067 мс | 0,690 мс |

В этом наборе JSON занял в 3,1 раза больше места. Для каталога измерялись `json.dumps` готового словаря и `json.loads`, а для Protobuf — операции над типизированным сообщением. Время зависит от машины и данных.

- Пустая книга заняла 0 байт. У `optional birth_year` метод `HasField` отличает отсутствие значения от явно заданного нуля. Запись `ebook_url` очищает `isbn` в группе `oneof`.
- При ручном разборе поле 3 содержит вложенное сообщение автора, а поле 5 встречается дважды для двух записей словаря. Отрицательная единица в `int32` занимает 10 байт без ключа, в `sint32` после ZigZag — один байт.
- **Расчёт для `Demo(a=300)`.** У поля 1 с типом VARINT ключ равен `(1 << 3) | 0 = 0x08`. Число 300 равно `2 × 128 + 44`. Младшие семь бит дают `0x2c`, с флагом продолжения получается `0xac`. Следующий байт равен `0x02`. Итого **3 байта** — `08 ac 02`. Результат проверен сравнением с `SerializeToString()`.
- При пересылке сообщения из [v2](protos/evolution/v2/user.proto) через [v1](protos/evolution/v1/user.proto) сохранилось неизвестное поле `email`. В обратном направлении новый клиент получил пустой `email`. Номер 3 и имя удалённого поля `nickname` зарезервированы. В отдельном эксперименте замена `string name` на `int32` привела к молчаливой потере значения при чтении — вместо `Eve` получилось `0`.

## 3. Сервисы Greeter, Stats и LibraryService

Сценарий `python demo.py` запускает сервер, дожидается готовности канала, вызывает клиент и останавливает процесс. Для ручной проверки каждую пару можно запустить в двух терминалах с активированным окружением.

| Сервер | Клиент | Наблюдение |
|---|---|---|
| `python greeter_server.py` · 50051 | `python greeter_client.py` | Сначала проверены `SayHello` и `SayHelloAgain`. После обновления схемы и перезапуска работают также `SayMyName` и `SayGoodbye`. Последний вернул `Goodbye, you!` |
| `python stats_server.py` · 50053 | `python stats_client.py` | `Countdown` вернул 5, 4, 3, 2, 1, 0. `Sum` получил четыре числа и вернул 16,5. `RunningAverage` вернул 10, 15, 20, 25. Отмена на 17 дала `CANCELLED`, отрицательный старт — `INVALID_ARGUMENT` |
| `python library_server.py` · 50052 | `python library_client.py` | Клиент получил *Solaris*, метаданные `x-request-id=req-42` и `x-served-by=library-1`. Фильтр по жанру вернул *Solaris* и *Roadside Picnic* до добавления книг |

[Клиент с намеренной ошибкой типа](wrong_type_client.py) передал в `SayMyName` сообщение ответа. Сервер всё равно прочитал имя, поскольку у обоих сообщений первое поле имеет одинаковый номер и тип. В основном клиенте использован правильный тип `MyNameRequest`.

### Статусы и дедлайн

| Вызов LibraryService | Результат |
|---|---|
| `GetBook` с ID 999 и 0 | `NOT_FOUND` и `INVALID_ARGUMENT` соответственно |
| `BuildReport` без токена | `UNAUTHENTICATED` |
| Работа 2 с при дедлайне 0,5 с | `DEADLINE_EXCEEDED` через 0,5 с. Сервер прекратил обработку |
| Работа 1 с при дедлайне 5 с с токеном | Отчёт по 4 книгам |
| `AddBooks` с потоком из *Dune* и *Cosmos* | В каталоге 6 книг, из них 3 художественные, 2 научные и 1 историческая |
| Пять параллельных вызовов через `grpc.aio` | Книги для ID 1–4 получены, для ID 42 вернулся `NOT_FOUND` |

В [LibraryService](library_server.py) поток `AddBooks` проверяется целиком до обновления каталога. Повторный ID отклоняется без частичного добавления. Данные живут в памяти процесса, поэтому для повтора демонстрации следует перезапустить сервер. Токен для демонстрации можно задать переменной `LIBRARY_TOKEN` одинаково у клиента и сервера.

С помощью `grpcurl` 1.9.3 проверены reflection и получение данных без передачи файла схемы. Эти команды выполняются при работающем LibraryService.

```bash
grpcurl -plaintext 127.0.0.1:50052 list
grpcurl -plaintext 127.0.0.1:50052 describe library.v1.LibraryService
grpcurl -plaintext -d '{"id":1}' 127.0.0.1:50052 library.v1.LibraryService/GetBook
grpcurl -plaintext -d '{"genre":"GENRE_FICTION"}' 127.0.0.1:50052 library.v1.LibraryService/ListBooks
```

## 4. Marketplace и Recommendations

Для ручной проверки выполните `python run_local.py --port 8766`. Процессы работают на одной машине и слушают только loopback. У Marketplace один асинхронный канал на всё время жизни приложения. На каждый вызов `Recommend` установлен дедлайн 2 с.

| Адрес | Что проверить |
|---|---|
| [Главная страница](http://127.0.0.1:8766/) | По умолчанию показаны три детектива |
| [Фантастика](http://127.0.0.1:8766/?category=science_fiction) | При выборе категории меняются активная вкладка и подборка |
| [Swagger UI](http://127.0.0.1:8766/docs) | В `GET /api/v1/recommendations` можно задать параметры и выполнить запрос |
| [OpenAPI](http://127.0.0.1:8766/openapi.json) | Схема параметров, моделей и HTTP-ответов |

![Подборка фантастики на главной странице](docs/marketplace.png)

В Swagger UI выбран метод `GET /api/v1/recommendations`. После нажатия **Try it out** введены `user_id=1`, `category=science_fiction`, `max_results=2`. Кнопка **Execute** отправила запрос. На снимке показан ответ контейнерной версии на порте 8765. [Скриншот формы с параметрами](docs/swagger.png).

![Результат выполнения запроса из Swagger UI, HTTP 200 и две книги](docs/response.png)

### Как исключить прочитанные книги

В сообщение `RecommendationRequest` добавлено поле `repeated int32 exclude_ids = 4`. Сервер отбрасывает исключённые ID до случайного выбора. Если все книги прочитаны, возвращается пустой массив.

```bash
curl "http://127.0.0.1:8766/api/v1/recommendations?user_id=1&category=science_fiction&max_results=2&exclude_ids=5&exclude_ids=6"
```

В категории четыре книги с ID от 5 до 8. После фильтрации остаются только две.

```json
[
  {"id": 8, "title": "Solaris"},
  {"id": 7, "title": "Dune"}
]
```

**Совместимость.** До изменения контракта для старой версии Marketplace из ноутбука сгенерированы модули без поля 4. Затем обновлён только сервер Recommendations. Старый клиент на порте 8812 получил HTTP 200, *Ender's Game* и *Dune*. [Оба исходных интеграционных теста прошли](docs/compatibility.txt). Для нового сервера отсутствующее поле равно пустому списку.

### Что произойдёт при ошибке

| Запрос или действие | Предсказание | Фактический результат |
|---|---|---|
| `user_id=1&category=science_fiction&max_results=2` | Две разные книги | 200, *Dune* и *Ender's Game* в локальном прогоне |
| `user_id=1&max_results=50` | FastAPI отклонит превышение лимита до вызова gRPC | 422, `Input should be less than or equal to 10` |
| `user_id=0` | Проверка на стороне Recommendations вернёт `INVALID_ARGUMENT` | 400, `user_id must be positive` |
| Остановить Recommendations и запросить книги | Marketplace обработает недоступность gRPC | 503, `Recommendations service is unavailable` |
| Запросить `/openapi.json` в момент отказа | Схема остаётся доступной | 200 |

Чтобы различить ошибки HTTP и gRPC, проверка положительного `user_id` выполняется внутри Recommendations. В Marketplace проверяется диапазон типа `int32`. Это позволяет проверить преобразование `INVALID_ARGUMENT` в 400 через реальный сервер.

## 5. Контейнеризация

Использованы Docker Engine 29.9.2, Compose 2.40.3 и образ `python:3.12-slim`. Контекст обеих сборок — каталог [microservices](microservices). Каждый Dockerfile сначала устанавливает зависимости и затем компилирует общий контракт. [Файл исключений](microservices/.dockerignore) не пропускает в образы локальные модули Protobuf и кэш.

### Два контейнера в одной сети

Проверка из корня проекта после остановки предыдущего запуска.

```bash
cd microservices
docker build -f recommendations/Dockerfile -t grpc-practice-recommendations .
docker build -f marketplace/Dockerfile -t grpc-practice-marketplace .
docker network create grpc-practice-net
docker run -d --rm --network grpc-practice-net --name recommendations grpc-practice-recommendations
docker run -d --rm --network grpc-practice-net --name marketplace \
  -e RECOMMENDATIONS_HOST=recommendations \
  -p 127.0.0.1:8765:8000 grpc-practice-marketplace
curl -fsS --retry 5 --retry-all-errors --retry-delay 1 "http://127.0.0.1:8765/api/v1/recommendations?user_id=1"
docker stop marketplace recommendations
docker network rm grpc-practice-net
```

После старта серверов ответ содержал *The Maltese Falcon*, *Murder on the Orient Express* и *The Name of the Rose*. На хост опубликован только HTTP-порт. Адрес `localhost` внутри Marketplace указывает на сам контейнер, поэтому канал обращается к `recommendations:50051` по имени в сети Docker.

### Docker Compose

Команды выполняются в том же каталоге `microservices`. При стандартном запуске внешний порт равен 8000. При проверке использован 8765, чтобы отделить его от локального процесса на 8766.

```bash
export HTTP_PORT=8765
docker compose config -q
docker compose up --build -d --wait
docker compose ps
docker compose exec -T recommendations python -m pytest -q
docker compose exec -T marketplace python -m pytest -q test_marketplace_integration.py
docker compose logs --tail 8 marketplace
```

[Compose](microservices/compose.yaml) ждёт готовности канала Recommendations, затем запускает Marketplace и проверяет его реальным HTTP-запросом к API. Оба контейнера получили статус `healthy`.

```text
SERVICE           STATUS                    PORTS
marketplace       Up 59 seconds (healthy)   127.0.0.1:8765->8000/tcp
recommendations   Up 2 minutes (healthy)    50051/tcp
```

Для проверки восстановления остановлен только контейнер Recommendations. Параметр повтора в последнем запросе даёт каналу время переподключиться.

```bash
docker compose stop recommendations
curl -i "http://127.0.0.1:8765/api/v1/recommendations?user_id=1"
curl -sS -o /dev/null -w "%{http_code}\\n" http://127.0.0.1:8765/openapi.json
docker compose start recommendations
curl -fsS --retry 8 --retry-delay 1 "http://127.0.0.1:8765/api/v1/recommendations?user_id=1"
docker compose down
```

После запуска Recommendations запрос снова вернул **HTTP 200**. Marketplace не перезапускался. В конце контейнеры и сеть удалены. [Журнал Compose с кодами ответов](docs/compose.txt).

### Особенности проверочной среды

- Сборка за HTTPS-прокси сначала остановилась на проверке сертификата PyPI. На этой машине системный набор доверенных сертификатов передан во временную конфигурацию сборки как секрет BuildKit на шаге `pip install`. Проверка TLS оставалась включённой. Сертификаты не входят в репозиторий и образы. Выше приведены команды для обычной локальной сети.
- Из-за прокси первый запрос между контейнерами вернул 503. В образе Marketplace имя внутреннего сервиса добавлено в `no_grpc_proxy`. Повторный запуск в общей сети прошёл успешно.
- Браузер не смог загрузить внешние ресурсы Swagger UI. Пакет `fastapi-offline` позволяет отдавать их с того же локального адреса. В Chromium проверены форма и выполнение запроса, а на главной странице — три категории при семи размерах окна от 320 до 1440 пикселей.

## 6. Итоги проверок

| Набор | Локально | В контейнерах |
|---|---:|---:|
| [LibraryService](tests/test_library.py) | 5 | — |
| [Recommendations](microservices/recommendations/test_recommendations.py) | 7 | 7 |
| [Marketplace](microservices/marketplace/test_marketplace_integration.py) | 11 | 11 |
| **Прошло** | **23 из 23** | **18 из 18** |

В контейнерах повторены тесты двух микросервисов. LibraryService — отдельный пример частей 1–5. Все пять упражнений для самопроверки выполнены, включая новый RPC `SayGoodbye`, ручной расчёт varint, совместимое расширение запроса, клиентский поток `AddBooks` и выбор категории с проверкой HTTP 400.

Стенд рассчитан на локальную практику. Каталог статический, персональная история не сохраняется. Параметр `exclude_ids` передаётся при каждом запросе.
