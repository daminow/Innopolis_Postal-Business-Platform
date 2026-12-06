# Расхождения комплекта

[К оглавлению](README.md)

Ссылки ведут на строки **в том состоянии, где расхождение было**: ЛР-2 — на коммит `1ce2aa4` основного репозитория, ЛР-3 — на коммит `334095f` ветки `lr3`. Исправления — отдельными коммитами в `lr2/` и `lr3/` этого запроса.

Сводка: 12 расхождений; 6 исправлены в файлах ЛР-2/ЛР-3, 1 — в портфолио ЛР-4, 5 оставлены с объяснением.

## Исправленные

### 1. Область ключа идемпотентности шире области видимости

- Ключ «организация + тип операции»: [lr2/a-architecture.md#L52](https://github.com/okhovrin/Innopolis_Postal-Business-Platform/blob/1ce2aa489f61e74d65710f8bd9b50efd37780094/submissions/Melisov01/lr2/a-architecture.md#L52), [lr3/a-openapi.yaml#L74](https://github.com/Melisov01/Innopolis_Postal-Business-Platform/blob/334095fecee23b2827f623cefb8554ee4d52066d/submissions/Melisov01/lr3/a-openapi.yaml#L74), [lr3/a-openapi.yaml#L375](https://github.com/Melisov01/Innopolis_Postal-Business-Platform/blob/334095fecee23b2827f623cefb8554ee4d52066d/submissions/Melisov01/lr3/a-openapi.yaml#L375).
- Область видимости субаккаунта: [lr3/g-access.md#L31](https://github.com/Melisov01/Innopolis_Postal-Business-Platform/blob/334095fecee23b2827f623cefb8554ee4d52066d/submissions/Melisov01/lr3/g-access.md#L31).
- **Причина.** Ключ проектировался в ЛР-2, когда субаккаунтов в модели ещё не было; в ЛР-3 субаккаунт добавлен в матрицу прав, а ключ не пересмотрен. Следствие — уязвимость У-1 ([а](portfolio/a-security.md)).
- **Исправлено:** [71aff6e](https://github.com/Melisov01/Innopolis_Postal-Business-Platform/commit/71aff6e8cd3802c223fee242eeb754ed3d40731e) — «клиент + субаккаунт + субъект + операция».

### 2. Лимит субаккаунта проверяется там, где цены ещё нет

- Отказ `403` при приёме: [lr3/a-openapi.yaml#L413](https://github.com/Melisov01/Innopolis_Postal-Business-Platform/blob/334095fecee23b2827f623cefb8554ee4d52066d/submissions/Melisov01/lr3/a-openapi.yaml#L413), [lr3/g-access.md#L77](https://github.com/Melisov01/Innopolis_Postal-Business-Platform/blob/334095fecee23b2827f623cefb8554ee4d52066d/submissions/Melisov01/lr3/g-access.md#L77).
- Цену получает фоновый обработчик: [lr2/a-architecture.md#L11](https://github.com/okhovrin/Innopolis_Postal-Business-Platform/blob/1ce2aa489f61e74d65710f8bd9b50efd37780094/submissions/Melisov01/lr2/a-architecture.md#L11).
- **Причина.** Лимит в матрице ЛР-3 записан как атрибутное правило «при вызове операции», без учёта того, что по ЛР-2 сумма появляется только в воркере. Следствие — У-2.
- **Исправлено:** [7f6168e](https://github.com/Melisov01/Innopolis_Postal-Business-Platform/commit/7f6168ec97c4a16fabf7c71951ee81884072fe48) — проверка в шаге удержания, `rejected` с `SUBACCOUNT_LIMIT_EXCEEDED`; при приёме — только ранний отказ, если лимит уже исчерпан.

### 3. Нет отмены заявки до регистрации

- Закрытие только из «Ожидает приёма»: [lr2/b-states.md#L29](https://github.com/okhovrin/Innopolis_Postal-Business-Platform/blob/1ce2aa489f61e74d65710f8bd9b50efd37780094/submissions/Melisov01/lr2/b-states.md#L29), [lr3/a-openapi.yaml#L279](https://github.com/Melisov01/Innopolis_Postal-Business-Platform/blob/334095fecee23b2827f623cefb8554ee4d52066d/submissions/Melisov01/lr3/a-openapi.yaml#L279), [lr3/g-access.md#L33](https://github.com/Melisov01/Innopolis_Postal-Business-Platform/blob/334095fecee23b2827f623cefb8554ee4d52066d/submissions/Melisov01/lr3/g-access.md#L33).
- **Причина.** В ЛР-2 моделировался путь успеха и гонка «закрытие против приёма»; путь отказа клиента в начале оформления не рассмотрен (класс 2 каталога занятия 19). В ЛР-3 записано как расхождение 1, исправление отложено.
- **Исправлено:** [57563be](https://github.com/Melisov01/Innopolis_Postal-Business-Platform/commit/57563be1f2f0a9bc4fedb19e9c922665f29095a3) — переходы `queued → closed_without_acceptance`, `holding → releasing` / `closed_without_acceptance`; из `registering` по-прежнему `409`, потому что команда регистрации уже ушла. Поле `closeRequested`, версия контракта 1.1.0.

### 4. В документации нет плановых работ

- Раздел условий доступа без плановых работ: [lr3/b-docs.md#L51-L64](https://github.com/Melisov01/Innopolis_Postal-Business-Platform/blob/334095fecee23b2827f623cefb8554ee4d52066d/submissions/Melisov01/lr3/b-docs.md#L51-L64).
- **Причина.** Показатель доступности ([в](portfolio/v-availability.md#плановое-обслуживание)) исключает окно, только если о нём предупредили за 3 рабочих дня. Без раздела в документации интегратор не узнаёт об окне, и исключать окна было бы нельзя никогда.
- **Исправлено:** [54de3c1](https://github.com/Melisov01/Innopolis_Postal-Business-Platform/commit/54de3c12cbe0d7d4658d024e5fef42750e981a4b).

### 5. `X-Request-Id` не доходит до смежных систем

- Описан только как идентификатор для поддержки: [lr3/a-openapi.yaml#L384](https://github.com/Melisov01/Innopolis_Postal-Business-Platform/blob/334095fecee23b2827f623cefb8554ee4d52066d/submissions/Melisov01/lr3/a-openapi.yaml#L384).
- **Причина.** В ЛР-3 идентификатор нужен был для ответа об ошибке; что обработка продолжается в воркере и там его уже нет, не учтено. Без него сценарий из ([б](portfolio/b-metrics.md#5-сквозной-идентификатор)) не разбирается.
- **Исправлено:** [54de3c1](https://github.com/Melisov01/Innopolis_Postal-Business-Platform/commit/54de3c12cbe0d7d4658d024e5fef42750e981a4b) — сохраняется в задаче воркера и передаётся во все исходящие вызовы.

### 6. `404` за чужое отправление обещан всегда, а проверку можно выключить

- [lr3/a-openapi.yaml#L67](https://github.com/Melisov01/Innopolis_Postal-Business-Platform/blob/334095fecee23b2827f623cefb8554ee4d52066d/submissions/Melisov01/lr3/a-openapi.yaml#L67) — «ответ `404 SOURCE_SHIPMENT_NOT_FOUND`».
- **Причина.** Флаг `returns.sync_source_check` появился в ЛР-4 как первое действие по А-2 ([б](portfolio/b-metrics.md#4-флаг-и-сигнал-его-выключения)). При выключенном флаге та же ошибка приходит как `rejected`. Без записи в документации интегратор этот случай не обработает (класс 9: не сказано, в каком режиме описано поведение).
- **Исправлено:** [54de3c1](https://github.com/Melisov01/Innopolis_Postal-Business-Platform/commit/54de3c12cbe0d7d4658d024e5fef42750e981a4b) — оба режима описаны в спецификации и в `b-docs.md`.

### 7. Застревание в `closing` не видно ни одному оповещению

- Гарантия доставки почтовых операций — «нет данных»: [lr3/README.md#L66](https://github.com/Melisov01/Innopolis_Postal-Business-Platform/blob/334095fecee23b2827f623cefb8554ee4d52066d/submissions/Melisov01/lr3/README.md#L66). Исход закрытия зависит от этой связи.
- **Причина.** В практикуме З-15 оповещение о застрявших заявках охватывало только оформление. Если событие о приёме потеряно, возврат висит в `closing`, удержание не освобождается, и никто об этом не узнаёт.
- **Исправлено в портфолио:** А-3 дополнено условием «`closing` / `releasing` старше 24 часов» ([б](portfolio/b-metrics.md#2-оповещения)).

## Оставленные с объяснением

### 8. Пакетного оформления нет в спецификации

- Есть в ЛР-2 и в матрице: [lr3/g-access.md#L47](https://github.com/Melisov01/Innopolis_Postal-Business-Platform/blob/334095fecee23b2827f623cefb8554ee4d52066d/submissions/Melisov01/lr3/g-access.md#L47); в путях спецификации — нет ([lr3/a-openapi.yaml#L52](https://github.com/Melisov01/Innopolis_Postal-Business-Platform/blob/334095fecee23b2827f623cefb8554ee4d52066d/submissions/Melisov01/lr3/a-openapi.yaml#L52)).
- **Почему не исправлено.** ЛР-3 требовала три операции. Добавление `POST /v1/return-jobs` — новая операция, совместимое изменение (минорная версия), но без неё комплект не противоречив: в матрице строка помечена «в спецификации нет». Следствие: проверку трёх множеств результата (З-16) пока написать нельзя.

### 9. Прежнего раздела возвратов нет на схеме ЛР-2

- На схеме только микрофронтенд на React: [lr2/0-decomposition.md#L22](https://github.com/okhovrin/Innopolis_Postal-Business-Platform/blob/1ce2aa489f61e74d65710f8bd9b50efd37780094/submissions/Melisov01/lr2/0-decomposition.md#L22).
- **Почему не исправлено.** Схема ЛР-2 описывает **целевое** состояние, а план ([д](portfolio/d-replacement-plan.md)) — **переходное**. Это не ошибка, а разные моменты времени; в плане это явно сказано, и у требований плана есть пометка времени. Добавлять старый раздел на целевую схему неверно: после шага 6 его не будет.

### 10. Свои статусы приёма и доставки дублируют чужой контур

- [lr3/a-openapi.yaml#L511](https://github.com/Melisov01/Innopolis_Postal-Business-Platform/blob/334095fecee23b2827f623cefb8554ee4d52066d/submissions/Melisov01/lr3/a-openapi.yaml#L511) — `accepted_settlement_open`, `completed`.
- **Причина.** Найдено при сверке с эталоном (З-19): приём продвигает логистика, а не кабинет, и копия чужого состояния может молча разойтись с оригиналом.
- **Почему не исправлено.** В моей модели эти состояния означают не «посылка принята», а «расчёт открыт / закрыт» — это процесс кабинета (деньги). Расхождение — в названии `accepted_…`. Переименование — ломающее изменение, допустимо только в `/v2`.

### 11. Остаток лимита субаккаунта не возвращает ни одна операция

- Лимит есть в матрице как правило ([lr3/g-access.md#L77](https://github.com/Melisov01/Innopolis_Postal-Business-Platform/blob/334095fecee23b2827f623cefb8554ee4d52066d/submissions/Melisov01/lr3/g-access.md#L77)), но ни в одном ответе API его нет.
- **Почему не исправлено.** Оператор субаккаунта узнаёт о лимите только по отказу. Для экрана (З-18) остаток нужен, но это отдельная операция чтения лимитов субаккаунта, вне трёх операций фичи. Записано как долг.

### 12. Возвратный ярлык не предусмотрен

- В ЛР-2 и ЛР-3 у возврата есть `returnBarcode`, но о печатном ярлыке ничего нет (найдено при сверке с эталоном, З-19).
- **Почему не исправлено.** Ярлык — документ по ШПИ, в публичной спецификации он в группе документов, а не возвратов. Делать его в фиче не нужно; достаточно строки в документации, что ярлык получается методом группы документов по `returnBarcode`. Строка не добавлена: этот метод в работе не проверялся, и ссылаться на непроверенное поведение в документации для интегратора нельзя. Для сценария ЛР-2 (отказ получателя, отправление уже в отделении) ярлык печатает отделение.
