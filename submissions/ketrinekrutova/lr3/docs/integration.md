# Интеграция с API возвратов

[Оглавление](../README.md) · [OpenAPI](../openapi.yaml)

## Подключение

Администратор клиента в кабинете запрашивает доступ к API возвратов по договору, создаёт отдельную сервисную учётную запись, выбирает субаккаунты и разрешения `returns:create`, `returns:read`, `returns:cancel`. Шлюз привязывает ключ к конкретной учётной записи, клиенту и субаккаунтам. Администратор передаёт интегратору идентификатор ключа и однократно выдаваемый секрет HMAC через хранилище секретов. Публичные маршруты возвратов используют подписанные запросы. Секрет остаётся у интегратора и на шлюзе, по сети передаётся подпись. При ротации администратор выдаёт новый ключ для той же сервисной записи, переключает интеграцию и отзывает старый ключ.

Вход доступен серверу интегратора через публичный HTTPS-шлюз с TLS 1.2+ и с зарегистрированного статического IP. Адрес `https://returns.example.com` условный. При подключении администратор получает фактический адрес и регистрирует IP. Все сетевые параметры и пороги здесь и далее — учебные допущения. Лимит — 60 запросов в минуту суммарно на клиента. Нет прямого сетевого доступа к реестру отправлений, балансу и очереди. Клиенту нужны разрешение чтения для опроса и разрешение создания или отмены для соответствующего POST.

## Подпись и отправка

Соберите шесть строк в порядке, показанном в примере. Разделитель — LF без завершающего перевода строки. Хэшируйте фактически отправляемые байты тела (для GET — пустые), используйте путь с префиксом `/v1` без домена, query и завершающего слеша. Секрет выдан как текст, кодируйте в UTF-8. Подпись — HMAC-SHA256 в lowercase hex. Время шлюза и клиента должно расходиться не более чем на 300 секунд. Шлюз атомарно регистрирует nonce в пределах ключа и хранит его до истечения окна для указанного timestamp. При каждом повторе создавайте новый nonce и подпись.

Пример на Python 3.11+. Установите `RETURNS_BASE_URL`, `RETURNS_KEY_ID` и `RETURNS_SIGNING_SECRET` параметрами окружения из настроек подключения. В базовом URL укажите схему и хост без префикса версии. Подставьте идентификатор своего исходного РПО. В рабочей интеграции перед первой отправкой POST сохраните путь, `idem` и точные байты `payload`, чтобы повторить ту же команду после сбоя процесса.

```python
import hashlib
import hmac
import json
import os
import time
import urllib.error
import urllib.request
import uuid


def call(method, path, payload=b"", idem=""):
    timestamp = str(int(time.time()))
    nonce = str(uuid.uuid4())
    body_hash = hashlib.sha256(payload).hexdigest()
    signed = "\n".join((method, path, timestamp, nonce, idem, body_hash))
    signature = hmac.new(
        os.environ["RETURNS_SIGNING_SECRET"].encode("utf-8"),
        signed.encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()
    headers = {
        "X-Key-Id": os.environ["RETURNS_KEY_ID"],
        "X-Timestamp": timestamp,
        "X-Nonce": nonce,
        "X-Signature": signature,
        "Accept": "application/json",
    }
    if method == "POST":
        headers.update({"Idempotency-Key": idem, "Content-Type": "application/json"})
    request = urllib.request.Request(
        os.environ["RETURNS_BASE_URL"].rstrip("/") + path,
        data=payload if method == "POST" else None,
        headers=headers,
        method=method,
    )
    try:
        response = urllib.request.urlopen(request, timeout=10)
    except urllib.error.HTTPError as error:
        response = error
    with response:
        return response.status, response.headers, json.load(response)


idem = str(uuid.uuid4())
payload = json.dumps({
    "source_rpo_id": "rpo_demo",
    "reason_code": "buyer_request",
}, separators=(",", ":")).encode("utf-8")
status, headers, result = call("POST", "/v1/returns", payload, idem)
print(status, headers.get("Location"), result)
```

Ответ при первом принятии — `202 Accepted`, заголовок `Location: /v1/returns/ret_demo`.

```json
{"return_id":"ret_demo","source_rpo_id":"rpo_demo","state":"Verify","cancellation_status":"none"}
```

Читайте состояние вызовом `call("GET", "/v1/returns/ret_demo")`. Используйте `return_id` из ответа создания или путь из `Location`. GET возвращает `200` и последний зафиксированный снимок. Пример после выпуска встречного РПО.

```json
{"return_id":"ret_demo","source_rpo_id":"rpo_demo","state":"AwaitAccept","cancellation_status":"none","reverse_rpo_id":"rpo_reverse_demo"}
```

Для запроса отмены в `AwaitAccept` создайте отдельный ключ `cancel_idem` и вызовите `call("POST", "/v1/returns/ret_demo/cancellation", b"{}", cancel_idem)`. При первом принятии команда возвращает `202` и `Location` исходного ресурса возврата.

```json
{"return_id":"ret_demo","source_rpo_id":"rpo_demo","state":"AwaitAccept","cancellation_status":"requested","reverse_rpo_id":"rpo_reverse_demo"}
```

Продолжайте опрашивать возврат. `refused` означает подтверждённый приём и отказ в отмене. `confirmed` означает подтверждённую отмену встречного РПО, а `Cancelled` дополнительно подтверждает снятие удержания. При `ManualReview` передайте идентификатор в поддержку. `Completed` означает подтверждённое списание платы за пересылку с применимой корректировкой по весу. `Expired` означает истечение срока и снятие удержания. При `Rejected` проверьте `rejection_code`. Для `RETURN_NOT_ELIGIBLE` проверьте срок и условия возврата, для `INSUFFICIENT_FUNDS` проверьте остаток.

## Повторы и обработка ошибок

Область ключа включает клиента, сервисную запись, метод и полный путь. После смены ключа подписи для той же записи область сохраняется. Хэш тела и связь с принятой командой сохраняются на весь срок хранения заявки. Повтор принятой команды после проверки текущего доступа возвращает `200` и актуальный снимок. Повтор с изменёнными байтами даёт `KEY_REUSED`. После принятия намерения отмены POST с новым ключом тоже возвращает `200` и связывает ключ с тем же намерением. Отказы до регистрации ключ команды не занимают. Параллельные запросы с одним ключом сериализуются на уникальном индексе.

При транспортном таймауте или `500` повторяйте POST на том же пути с прежним ключом и прежними байтами. Для временного сбоя без `Retry-After` начните с 2 секунд и удваивайте паузу до 30 секунд. Для опроса начинайте с 5 секунд. Интервалы и таймаут примера являются учебными допущениями.

Функция `call` возвращает код HTTP, заголовки и тело JSON. При `429` или `503` читайте паузу из `headers["Retry-After"]`. Когда сервер присылает ошибку по контракту, тело содержит `code`, `message` и `action`. Ошибки соединения и ответ шлюза без JSON приводят к исключению. Если результат POST при этом неизвестен, повторите прежнюю команду. Для `OPERATION_PENDING` и `RETURN_ALREADY_COMPLETED` тело также содержит доступный вызывающему `return_id`. Ниже пример ответа HTTP `503` с заголовком `Retry-After: 5`.

```json
{"code":"SHIPMENT_CIRCUIT_OPEN","message":"Реестр отправлений временно не вызывается.","action":"Повторите после Retry-After с тем же ключом."}
```

| HTTP и код | Что делать |
|---|---|
| 400 `INVALID_REQUEST` | Исправить схему JSON, путь или формат обязательного заголовка; для исправленного запроса сформировать подпись заново. |
| 401 `AUTH_INVALID` | Сверить идентификатор и секрет, каноническую строку и часы. Создать новый nonce. Для отозванного ключа получить действующий. |
| 403 `ACCESS_DENIED` | Проверить исходящий IP, договор и разрешение операции. Попросить администратора исправить настройки. |
| 404 `NOT_FOUND` | Проверить ID объекта и доступ к его субаккаунту. Отсутствие и недоступность имеют одинаковый ответ. |
| 409 `KEY_REUSED` | Для повтора послать исходное тело. Для новой команды использовать новый ключ. |
| 409 `OPERATION_PENDING` | Читать возврат по `return_id` из ответа. |
| 409 `RETURN_ALREADY_COMPLETED` | Читать итог по `return_id` из ответа. |
| 409 `INVALID_STATE` | Прочитать состояние. Запросить отмену можно при `AwaitAccept`. |
| 409 `TOO_LATE_TO_CANCEL` | Приём подтверждён. Для урегулирования обратиться в поддержку. |
| 429 `RATE_LIMITED` | Снизить частоту и выдержать `Retry-After`. |
| 500 `INTERNAL_ERROR` | Повторить GET либо POST с прежним ключом. Если ошибка сохраняется, обратиться в поддержку. |
| 502 `SHIPMENT_LOOKUP_UNAVAILABLE` | Вызов реестра завершился сбоем. Повторить создание с тем же ключом после паузы. |
| 503 `SHIPMENT_CIRCUIT_OPEN` | Шлюз API доступен, проверка РПО временно остановлена. Повторить создание с тем же ключом после `Retry-After`. |
