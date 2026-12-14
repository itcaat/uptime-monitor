# Контракт

Установите зависимости по README.md и запустите python monitor.py. Конфигурация config.yaml, состояние data/state.json, снимок history/history.json, страница public/index.html. Флаг --demo формирует только синтетический отчёт. Коды определены в FR-010–011. Подробный формат в README.md.

Опциональные TELEGRAM_BOT_TOKEN, TELEGRAM_CHAT_ID и WEBHOOK_URL читаются только при включённом канале. Webhook принимает POST с JSON {"text":"…"} и подтверждает приём HTTP 2xx. В тексте только ID, событие, время UTC и классификация результата. Не передавать секреты в именах целей.
