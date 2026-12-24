# Рекомендации книг на FastAPI и gRPC

Marketplace показывает три книги выбранной категории и предоставляет REST API. Список приходит от отдельного сервиса Recommendations по gRPC. В каталоге 11 книг, выбор случайный, без повторов. Прочитанные книги можно исключить из запроса по ID.

**[Отчёт о развёртывании и проверках →](REPORT.md)** · [Контракт сервисов](microservices/protos/recommendations.proto) · [Docker Compose](microservices/compose.yaml)

![Главная страница Marketplace с подборкой фантастики](docs/marketplace.png)

## Локальный запуск

Проверено на Linux с Python 3.12. Для запуска нужны Git и Python с модулем `venv`. Команды для Bash выполняются последовательно.

```bash
git clone https://github.com/sadiqshixiyev/grpc-practice.git
cd grpc-practice
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
python generate.py
python run_local.py
```

В Windows PowerShell для создания окружения используйте `py -3.12 -m venv .venv`, для активации — `.\.venv\Scripts\Activate.ps1`. Дальше команды с `python` те же.

Откройте [подборку книг](http://127.0.0.1:8000/) или [Swagger UI](http://127.0.0.1:8000/docs). Стили и скрипты Swagger UI поставляются с приложением. Для остановки обоих процессов нажмите **Ctrl+C**. Если порты заняты, можно запустить `python run_local.py --port 8765 --grpc-port 50061`.

В другом терминале запросите две книги из раздела фантастики, исключив книги 5 и 6.

```bash
curl "http://127.0.0.1:8000/api/v1/recommendations?user_id=1&category=science_fiction&max_results=2&exclude_ids=5&exclude_ids=6"
```

В ответ придут *Dune* и *Solaris*. Порядок может измениться.

| Параметр API | Правило |
|---|---|
| `user_id` | Обязательное положительное число в пределах `int32`. История чтения на сервере не хранится. |
| `category` | `mystery` по умолчанию, также `science_fiction` и `self_help`. Работает и на главной странице. |
| `max_results` | От 1 до 10, по умолчанию 3. Результат ограничен числом оставшихся книг. |
| `exclude_ids` | Необязательный список. Для каждого ID повторите ключ в строке запроса. |

## Все шаги практики

После установки пакетов и генерации кода остановите ранее запущенные сервисы. Обе команды ниже самостоятельно запускают нужные процессы и освобождают порты при выходе.

```bash
python demo.py
python run_local.py --check
```

- [demo.py](demo.py) выполняет части 1–5. В них входят сериализация и эволюция схем, Greeter, потоки Stats и LibraryService. Понадобятся порты 50051–50053. При наличии `grpcurl` сценарий также проверит reflection.
- [run_local.py](run_local.py) с ключом `--check` выполняет часть 6. Он отправляет запросы, запускает 23 теста, останавливает Recommendations и проверяет HTTP 503 и доступность OpenAPI.
- `python -m pytest -q` запускает 12 тестов без внешних процессов. Команда `python -m pytest -q microservices/marketplace` проверяет уже работающую пару сервисов. Для другого адреса задайте `MARKETPLACE_URL`.

После правки `.proto` выполните `python generate.py` и перезапустите процессы. Сгенерированные файлы исключены из Git.

## Запуск в Docker Compose

Для двух микросервисов достаточно Docker с Compose v2 и поддержкой `--wait`. Образы сами устанавливают зависимости и генерируют Python-код из общего контракта. Выполните из корня клонированного проекта при свободном порте 8000.

```bash
cd microservices
docker compose up --build -d --wait
docker compose ps
curl "http://127.0.0.1:8000/api/v1/recommendations?user_id=1"
docker compose exec -T recommendations python -m pytest -q
docker compose exec -T marketplace python -m pytest -q test_marketplace_integration.py
docker compose logs --tail 10 marketplace
docker compose down
```

Для другого порта используйте `HTTP_PORT=8765 docker compose up --build -d --wait` и замените порт в адресах. Внутренний порт Recommendations не публикуется. Сервисы используют локальные данные в памяти и незашифрованный gRPC в пределах учебного стенда.

По материалам практики «Protocol Buffers и gRPC на практике» к лекции «Микросервисы. Проектирование веб-сервисов».
