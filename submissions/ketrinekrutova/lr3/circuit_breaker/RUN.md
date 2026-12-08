# Размыкатель проверки исходного отправления

[Оглавление](../README.md)

Из каталога `lr3` выполните команду. Нужен Python 3.11+ и его стандартная библиотека.

```text
python -B circuit_breaker/demo.py
```

Размыкатель ставится вокруг синхронной по отношению к клиентскому запросу проверки исходного РПО в реестре при создании возврата. Эта проверка нужна до регистрации заявки. Когда реестр перестаёт отвечать, отключение повторных вызовов защищает его от нагрузки и освобождает обработчики API. Размыкатель действует на один экземпляр адаптера реестра в одном цикле `asyncio`. Адаптер поддерживает отмену через `asyncio` и ограничивает ожидание тем же транспортным таймаутом. Адаптер преобразует HTTP 5xx и прочие сбои транспорта в `UpstreamUnavailable`, а штатное отсутствие РПО в доступной области — в `RequestRejected`. Размыкатель также учитывает `ConnectionError` и `TimeoutError`, которые вышли из адаптера напрямую.

## Скользящее окно и пробный вызов

| Параметр конструктора | Учебное значение по умолчанию | Назначение |
|---|---|---|
| `window` | 30 секунд | Длительность окна по монотонным часам |
| `failure_threshold` | `0.5` (50%) | Доля отказов, при достижении которой цепь открывается |
| `min_calls` | 3 | Минимальное число учитываемых вызовов в окне |

В состоянии `CLOSED` окно сдвигается по времени завершения каждого учитываемого вызова. Записи, которым исполнилось `window` секунд, выходят из выборки. Доля отказов равна числу отказов, делённому на сумму успешных вызовов и отказов в окне. Отказы включают транспортные сбои, 5xx и таймауты. `RequestRejected` пропускается целиком. Цепь открывается, когда одновременно достигнуты `min_calls` и `failure_threshold`. Вызов, доведший выборку до порога, получает свой исходный ответ.

При открытии выборка очищается. Начальная пауза составляет 5 секунд. По её истечении один вызов проходит в `HALF_OPEN`. Сбой пробы удваивает паузу до предела в 30 секунд. Успешная проба или штатный ответ об отсутствии РПО возвращают `CLOSED` и начальную паузу. Время вызова, включая пробу, ограничено 2 секундами. Значения пауз и таймаута являются учебными допущениями.

| Событие | Ответ API |
|---|---|
| Цепь открыта либо выполняется проба | `503 SHIPMENT_CIRCUIT_OPEN`, `Retry-After` — остаток паузы либо времени пробы, округлённый вверх, минимум секунда |
| Вызванный реестр вернул 5xx либо произошёл транспортный сбой или таймаут | `502 SHIPMENT_LOOKUP_UNAVAILABLE` также возвращается при отказе, после которого размыкатель перешёл в `OPEN`. Последующие запросы при открытой цепи получают 503 |
| Реестр штатно сообщает, что РПО отсутствует в области доступа | `404 NOT_FOUND`. Ответ исключается из расчёта доли отказов. В `HALF_OPEN` он подтверждает доступность реестра и закрывает цепь |
| Некорректный запрос клиента | `400 INVALID_REQUEST` до вызова адаптера |

## Результат прогона

Тесты используют фиктивный реестр и управляемые часы. Они проверяют истечение результатов из окна, долю непоследовательных отказов, минимальную выборку и исключение ошибок запроса. Отдельные сценарии покрывают переходы между тремя состояниями, одиночную пробу, таймаут, предел растущей паузы и запоздалый результат вызова из предыдущего цикла.

Фактический вывод на Python 3.12.14.

```text
test_business_rejection_can_close_half_open_probe (__main__.CircuitScenarios.test_business_rejection_can_close_half_open_probe) ... ok
test_business_rejections_are_excluded_from_the_sample (__main__.CircuitScenarios.test_business_rejections_are_excluded_from_the_sample) ... ok
test_connection_reset_counts_as_upstream_failure (__main__.CircuitScenarios.test_connection_reset_counts_as_upstream_failure) ... ok
test_failed_probe_backoff_is_capped (__main__.CircuitScenarios.test_failed_probe_backoff_is_capped) ... ok
test_failed_probe_doubles_pause_then_recovers (__main__.CircuitScenarios.test_failed_probe_doubles_pause_then_recovers) ... ok
test_failure_rate_counts_nonconsecutive_failures (__main__.CircuitScenarios.test_failure_rate_counts_nonconsecutive_failures) ... ok
test_invalid_window_configuration (__main__.CircuitScenarios.test_invalid_window_configuration) ... ok
test_old_in_flight_failure_is_ignored_after_recovery (__main__.CircuitScenarios.test_old_in_flight_failure_is_ignored_after_recovery) ... ok
test_opens_and_skips_upstream (__main__.CircuitScenarios.test_opens_and_skips_upstream) ... ok
test_probe_timeout (__main__.CircuitScenarios.test_probe_timeout) ... ok
test_sliding_window_also_expires_successes (__main__.CircuitScenarios.test_sliding_window_also_expires_successes) ... ok
test_sliding_window_expires_only_the_oldest_failure (__main__.CircuitScenarios.test_sliding_window_expires_only_the_oldest_failure) ... ok
test_waits_for_minimum_sample_even_if_every_call_fails (__main__.CircuitScenarios.test_waits_for_minimum_sample_even_if_every_call_fails) ... ok

----------------------------------------------------------------------
Ran 13 tests in 0.069s

OK
```
