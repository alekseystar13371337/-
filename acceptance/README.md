# Приёмочные испытания «Спорт-Админ.РФ»

Каталог содержит сценарии, исходные измерения и журналы, на которые опирается раздел 3.4 и приложение Г курсовой работы. Все данные вымышлены. Пароль демонстрационных учётных записей: Acceptance2026!Pass.

## Состав

| Каталог | Содержимое |
| --- | --- |
| harness | сценарии проверок, запуск стенда, макет Яндекса, замеры нагрузки и покрытия |
| harness/ui | замеры страниц в браузерах Playwright и функциональные проверки интерфейса |
| harness/data | идентификаторы клубов, групп, спортсменов и пользователей после seed.py |
| results | файлы результатов в JSON, исходные замеры api_requests.csv, покрытие |
| logs | журналы Django, Waitress, Next.js, ClamAV, замеров и покрытия |
| shots | снимки экрана, использованные в работе |

## 1. Стенд

Нужны Docker, Python 3.14 и Node.js 20 или новее. Контейнеры запускаются один раз.

```
docker run -d --name sa-pg -e POSTGRES_PASSWORD=testpass -e POSTGRES_USER=sportadmin -e POSTGRES_DB=sportadmin -p 5432:5432 postgres:16-alpine
docker run -d --name sa-clam -p 3310:3310 clamav/clamav:1.4
```

После первого запуска ClamAV загружает базу сигнатур. Готовность проверяется командой `docker exec sa-clam clamdscan --version`. В работе указана база daily.cld с 355 842 подписями.

Отдельная база испытаний создаётся один раз:

```
cd C:\Users\PS-WORK\Desktop\чатгпт\SportAdmin\Сайт
.venv\Scripts\python.exe acceptance\harness\mkdb.py
.venv\Scripts\python.exe acceptance\harness\manage.py migrate
```

`stand.py` задаёт переменные окружения стенда: POSTGRES_DB=sportadmin_acc, CLAMAV_HOST=127.0.0.1, CLAMAV_PORT=3310, DJANGO_DEBUG=0 и другие. Ключ шифрования документов хранится в `stand.env`.

## 2. Данные

```
.venv\Scripts\python.exe acceptance\harness\seed.py
```

Скрипт очищает базу и создаёт три организации, пользователей platform, admin_a, coach_a, parent_a, client_a, admin_b, спортсменов 1–7 и тренировки. Идентификаторы записываются в `harness/data/ids.json`.

## 3. Серверы

```
.venv\Scripts\python.exe acceptance\harness\serve.py 8013
.venv\Scripts\python.exe acceptance\harness\serve.py 8026
.venv\Scripts\python.exe acceptance\harness\yandex_stand.py
```

Первый процесс обслуживает API на 127.0.0.1:8013. Второй нужен производственной сборке Next.js: её обратный прокси направляет запросы на 8026. Третий поднимает макет Яндекса на 8021 и Django с подменёнными адресами на 8014; проверки серии Y обращаются к 8014. Реальные счётчики и токены не используются.

Интерфейс:

```
cd frontend
npm ci
npm run build
npm run start
```

Сборка открывается на http://127.0.0.1:3000.

## 4. Автотесты

```
cd C:\Users\PS-WORK\Desktop\чатгпт\SportAdmin\Сайт
.venv\Scripts\python.exe acceptance\harness\manage.py test
```

Ожидаемый итог: обнаружено 39 тестов, пройдено 38, пропущен test_lock_scope_cost с пометкой необязательного замера, ошибок нет, длительность около 6,5 с. На SQLite и без ClamAV часть тестов пропускается по условиям skipUnless.

## 5. Приёмочные проверки

```
.venv\Scripts\python.exe acceptance\harness\scenarios.py
.venv\Scripts\python.exe acceptance\harness\files_check.py
.venv\Scripts\python.exe acceptance\harness\concurrency.py
.venv\Scripts\python.exe acceptance\harness\yandex_check.py
.venv\Scripts\python.exe acceptance\harness\api_load.py
```

Проверка отказа сканера выполняется при остановленном ClamAV:

```
docker stop sa-clam
.venv\Scripts\python.exe acceptance\harness\scanner_down.py
docker start sa-clam
```

Файлы результатов: scenarios.json (29 проверок), files.json (8), scanner_down.json (код 503), concurrency.json (24 парных опыта), yandex.json (11), api_load.json и api_requests.csv (исходные времена).

## 6. Покрытие

```
cd backend
..\.venv\Scripts\python.exe -m coverage run --branch --rcfile=..\acceptance\harness\.coveragerc ..\acceptance\harness\manage.py test
..\.venv\Scripts\python.exe -m coverage json -o ..\acceptance\results\coverage_final.json
..\.venv\Scripts\python.exe -m coverage report > ..\acceptance\logs\coverage_report.txt
..\.venv\Scripts\python.exe ..\acceptance\harness\cov_summary.py
```

Итог: 1504 исполняемых строки, покрыто 1233 (81,98 %), ветвей 462, покрыто 288 (62,34 %), совместная оценка 77,37 %. Разбивка по областям записывается в `results/coverage_summary.json`. Вариант из текста работы `coverage run --branch --rcfile=.coveragerc -m django test` даёт те же числа, если переменные окружения стенда экспортированы заранее.

## 7. Страницы и браузеры

```
cd acceptance\harness\ui
npm init -y
npm i playwright@1.56.0
npx playwright install chromium webkit
node measure.mjs
node ui_checks.mjs
```

Скрипты обращаются к http://127.0.0.1:3000 и пишут `results/pages.json`, `results/ui.json`, снимки в `shots`. Для проверки нужны производственная сборка Next.js и запущенный Django на 8026. Firefox 142.0.1 в этой среде не открыл страницу: соединение отладки закрывалось до создания вкладки, поэтому его строк в таблице 3.4 нет. Safari и Яндекс.Браузер не запускались.

## 8. Связь файлов с таблицами работы

| Таблица | Файл |
| --- | --- |
| 3.2, Г.3 | results/scenarios.json, results/files.json, results/scanner_down.json, results/concurrency.json, results/yandex.json |
| 3.3 | results/api_load.json, results/api_requests.csv |
| 3.4 | results/pages.json, results/ui.json, results/ui_desktop.json, results/ui_tablet.json |
| 3.5 | results/coverage_summary.json, results/coverage_final.json, logs/coverage_report.txt |
| Г.2 | results/files.json, logs/pytest_pg.log |

Журналы `logs/pytest_pg.log`, `logs/api_load.log`, `logs/measure3.log`, `logs/ui3.log`–`logs/ui5.log` содержат строки, которые цитируются в приложении Г.

## 9. Ограничения

Стенд локальный, база и сеть не промышленные. Ответы Яндекса получены от макета, фактические квоты и OAuth в боевом контуре не проверены. Firefox, Safari и Яндекс.Браузер не проверены. Покрытие Python не описывает интерфейс Next.js: отдельный замер для него не выполнялся.