# Tasks — Uptime Monitor

## 1. Setup
- [x] T001 Инициализировать requirements.txt и .gitignore.
## 2. Основа
- [x] T002 Проверить разбор config.yaml в config.py и test_monitor.py по data-model.md (Check.id, Check.type, Check.url, Check.host, Check.port, Check.expected_status, Check.public, Rules.timeout, Rules.failure_threshold, Rules.recovery_threshold).
## 3. Проверка сервиса
- [x] T003 [US1] В test_monitor.py и checks.py проверить FR-004 на локальных HTTP и TCP.
## 4. Инциденты
- [x] T004 [US2] Проверить в test_monitor.py и реализовать в monitor.py переходы data-model.md (State.Count, State.Since, State.Key, State.Policy), запись в scripts/save.sh. SC-002/004.
## 5. Статус запуска
- [x] T005 [US4] Проверить коды в test_monitor.py, связать monitor.py с .github/workflows/monitor.yml. SC-006.
## 6. Отчёт
- [x] T006 [US5] Проверить приватность и доли в test_monitor.py, реализовать Point по data-model.md в report.py, report.html и scripts/history.sh. SC-007.
## 7. Доставка
- [x] T007 [US3] Проверить повторы в test_monitor.py и реализовать независимые каналы в checks.py. SC-003/005.
## 8. Проверки
- [x] T008 Проверить README.md, quickstart.md и локальную демонстрацию.
- [ ] T009 Проверить удалённые сценарии FR-006, FR-012 в .github/workflows/monitor.yml с разрешения владельца.

T001 → T002 → T003 → T004. После T004 можно независимо проверять логику T005–T007. T008 и T009 завершают MVP.
