# exteraGram PC 13.2.2 (Native Telegram Desktop Fork)

Нативный Windows-форк официального [telegramdesktop/tdesktop](https://github.com/telegramdesktop/tdesktop) (`v7.5.4`, C++/Qt6, MTProto TCP) без Electron и Chromium.

## Архитектура

- **База клиента:** `telegramdesktop/tdesktop` `v7.5.4` (родной `Telegram.exe`, переименованный в релизе в `exteraGramPC.exe`).
- **Модуль exteraGram 13.2.2 (`Telegram/SourceFiles/extera/`):**
  - `extera_config.{h,cpp}` — постоянное хранилище настроек `tdata/extera_config.json`, локальная база Anti-Recall `tdata/extera_deleted.json`, фильтр Zalgo, оценка даты регистрации и DC.
  - `extera_theme.{h,cpp}` — генератор палитр `.tdesktop-palette` (Graphite `#141415` + `#E83030` и AMOLED `#000000` + `#E83030`), применяемых напрямую через `Window::Theme`.
  - `extera_plugin_engine.{h,cpp}` — нативный мост к Python-движку через `QProcess` NDJSON stdio (без HTTP-портов и веб-серверов).
  - `settings_extera.{h,cpp}` — раздел настроек exteraGram (Ghost Mode, Anti-Recall, AdBlock, скрытие телефона, палитры, ID/DC/дата регистрации, Zalgo, бэкап/импорт/сброс).
  - `settings_extera_plugins.{h,cpp}` — менеджер плагинов (движок, Safe Mode, Dev Mode, установка `.plugin` через AST-анализ безопасности, редактор кода, консоль логов, активные хуки, динамические `create_settings()`).
- **Движок плагинов (`extera_runtime/`):** чистый Python 3.13 stdlib (ноль обязательных pip-зависимостей), совместимый с `plugins-pysdk 1.4.6.5`.
  - `bridge_stdio.py` — NDJSON stdio IPC сервер с hot-reload по `mtime`.
  - `default_plugins/` — 5 встроенных плагинов: `ghost_mode.plugin`, `anti_recall.plugin`, `text_tools.plugin`, `quick_translator.plugin`, `calc_assistant.plugin`.
- **Дизайн (`/unslop`):** нейтральный графит (`#0f0f10` / `#141415` / `#19191b` / `#232325`), три роли текста (`#ededed` / `#a1a1a6` / `#85858b`), один акцент `#E83030`, сетка 4px, без градиентов, свечений, блюра, эмодзи и пилюль `999px`.

## Точки интеграции в `tdesktop v7.5.4`

- `core/application.cpp` — загрузка `Extera::Config` и старт/остановка `Extera::PluginEngine`.
- `core/version.h` — `AppName = "exteraGram PC"`.
- `settings/sections/settings_main.cpp` — переходы в `exteraGram 13.2.2` и `Плагины Python`.
- `window/window_main_menu.cpp` — пункты в боковом меню, быстрый переключатель `Ghost Mode` и действия плагинов `drawer_menu`.
- `apiwrap.cpp` — фильтр Zalgo и `on_send_message_hook` в `ApiWrap::sendMessage`.
- `data/data_histories.cpp` — блокировка `readHistory` в `Ghost Mode` и через `pre_request_hook`.
- `api/api_send_progress.cpp` — блокировка `setTyping` в `Ghost Mode` и через `pre_request_hook`.
- `api/api_updates.cpp` — удержание офлайн-статуса и Anti-Recall (`updateDeleteMessages`, `updateDeleteChannelMessages`).
- `data/components/sponsored_messages.cpp` — отключение рекламы в каналах и ботах.
- `info/profile/info_profile_values.cpp` и `info/profile/info_profile_actions.cpp` — скрытие номера телефона, отображение ID (Telegram API / Bot API), DC и даты регистрации.
- `history/view/history_view_context_menu.cpp` — пункты плагинов `message_context_menu`.

## Облачная сборка Windows x64 (GitHub Actions)

Workflow `.github/workflows/build-exteragram-pc.yml` запускает:
1. `test-runtime` — прогон `python -m pytest tests -v` (включая сквозной subprocess-тест stdio IPC).
2. `build-windows-x64` — полная сборка `exteraGramPC.exe` (MSVC `14.44`, Windows SDK `10.0.26100.0`) с кешированием `ThirdParty` и `Libraries\win64`, упаковка встроенного Python 3.13.3 embeddable, `extera_runtime/`, 5 плагинов и темы `exteraGram-Graphite.tdesktop-palette` в `exteraGram-PC-13.2.2-win64.zip`.

Артефакт доступен на вкладке **Actions** репозитория `playjymer/exteraGram-Desktop` (удерживается 30 дней; при пуше тега `v*` также прикрепляется к GitHub Release).

## Локальная проверка Python SDK

```powershell
python -m pytest tests -v
```

## Локальная сборка C++ (при наличии ~60 ГБ свободного места)

Следуйте `docs/building-win.md` из `v7.5.4` (MSVC `14.44`, Windows SDK `10.0.26100.0`).
