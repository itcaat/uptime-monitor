# Uptime Monitor

Python 3.12+ для Linux и macOS. Запуск из корня проекта. На Windows используйте WSL. Единственная зависимость — PyYAML. Внешний сервер для мониторинга не нужен.

[Страница состояния](https://itcaat.github.io/uptime-monitor/) · [Статья о проекте](https://devopsbrain.ru/posts/2026-12-14-sdd-uptime-monitor/)

## Быстрый старт

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --only-binary=:all: -r requirements.txt
python -m unittest -v
python monitor.py --demo
```

Откройте public/index.html. Демонстрация использует вымышленные данные. Она не читает ваши цели и не трогает состояние. Для реальной проверки отредактируйте config.yaml и запустите `python monitor.py`. В этом репозитории config.yaml проверяет опубликованную статью и порт 443. Для локального примера из статьи используйте `python monitor.py --config config.local.yaml`. Этот вариант проверяет только порт 8080. В другом терминале можно поднять `python3 -m http.server 8080 --bind 127.0.0.1 --directory public`. Локальное состояние хранится в data/state.json, отчёт и данные для графиков — в public/ и history/.

## Параметры

```yaml
settings:
  timeout: 5s
  failure_threshold: 3
  recovery_threshold: 1
  fail_on: incident
notifications:
  telegram:
    enabled: false
  webhook:
    enabled: false
report:
  enabled: true
  title: "Мой магазин"
  history_days: 90
checks:
  - id: website
    type: http
    name: Витрина
    url: https://example.com
    expected_status: 200
    public: true
  - id: orders
    type: tcp
    host: example.com
    port: 8443
    timeout: 2s
    failure_threshold: 1
```

Замените примеры на свои разрешённые сервисы. Таймаут и оба порога наследуются по полям. Для HTTP до пяти переходов на том же хосте без смены явно заданного порта, возможен переход с HTTP на HTTPS. Понижение до HTTP запрещено. Время общее для цепочки. Проверки выполняются последовательно.

- 0 — нет причин завершать запуск с ошибкой.
- 1 — новый инцидент при incident либо любой открытый при unhealthy. При never состояние цели не вызывает код 1.
- 2 — ошибка монитора или конфигурации.
- 3 — хотя бы одно уведомление осталось без подтверждения. Код 2 имеет приоритет над 3, а 3 над 1.

## GitHub Actions

1. Размещайте workflow для своих проектов с учётом [условий Actions](https://docs.github.com/en/site-policy/github-terms/github-terms-for-additional-products-and-features#actions). Для мониторинга сторонних по отношению к проекту ресурсов используйте собственный runner с доступом только к разрешённым целям. Сначала настройте config.yaml. При первом попадании файла .github/workflows/monitor.yml в основную ветку начинает действовать расписание. Проверьте стоимость и лимиты минут GitHub Actions.
2. Следите за правами доступа к репозиторию. В публичном репозитории видны конфигурация, история Git и журналы. Не помещайте секреты в URL целей. Для Telegram задайте TELEGRAM_BOT_TOKEN и TELEGRAM_CHAT_ID, для webhook — WEBHOOK_URL (HTTPS) в Settings → Secrets and variables → Actions. Включите нужные каналы в notifications. Временный отказ допускает до трёх попыток, после потери ответа возможен дубль.
3. Для отчёта включите Settings → Pages → GitHub Actions. Укажите report.enabled и public у выбранных целей. По умолчанию оба выключены. Публичное имя берётся из name или id. Публикация раскрывает также тип проверки, результаты и время. Изменение public применяется при следующей публикации. Выключение report.enabled само по себе не снимает ранее опубликованную страницу. При необходимости снимите её в настройках Pages.
4. Запустите Actions → Uptime Monitor → Run workflow на основной ветке. Нужны разрешения на запись ветки state и, если включён отчёт, публикацию Pages. Только доверенные пользователи могут изменять код и настройки. Если ветки нет, создаётся новая история. Не удаляйте её без резервной копии. При повреждении файла монитор останавливается.
5. Смотрите сводку запуска и статус задания result. Публикация не зависит от кода инцидента. Ручной запуск учитывается в общих счётчиках. Интервал в monitor.yml — пять минут, возможны задержки и пропуски.

Отчёт показывает долю успешных измерений, а не процент времени доступности. Хранятся до 90 дней измерений в UTC. Каждый артефакт monitor-history содержит полный скользящий снимок. Копия хранится два дня. При исчезновении всех снимков ряд начинается заново. Без нового запуска страница показывает предупреждение через 15 минут. Графики требуют JavaScript.

[Спецификация](specs/001-monitor-uptime/spec.md) · [План](specs/001-monitor-uptime/plan.md) · [Задачи](specs/001-monitor-uptime/tasks.md)
