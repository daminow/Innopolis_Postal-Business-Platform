# Расхождения и решения по сверке

> В ссылках ниже используется относительный формат с номерами строк. После переноса в репозиторий нужно заменить `../lr3/` на постоянный GitHub URL форка, сохранив `#L...`.

| Источник | Расхождение | Решение |
|---|---|---|
| `З-10` и [/lr3/a-openapi.yaml](https://github.com/slickip/Innopolis_Postal-Business-Platform/blob/lr-3/submissions/Poltorakova/lr3/a-openapi.yaml) | З-10 описывает только создание и при недоступности зависимости говорит, что возврат не создан; ЛР-3 допускает отложенную проверку отправления. | Основным считается финальный контракт ЛР-3; `validation_pending` остаётся внутренним состоянием. |
| [/lr3/a-openapi.yaml](https://github.com/slickip/Innopolis_Postal-Business-Platform/blob/lr-3/submissions/Poltorakova/lr3/a-openapi.yaml) и [/lr3/g-access.md](https://github.com/slickip/Innopolis_Postal-Business-Platform/blob/lr-3/submissions/Poltorakova/lr3/g-access.md) | API отмены проверяет принадлежность клиента, а экранная матрица дополнительно требует авторство оператора. | Ограничение оператора реализуется в BFF/policy; API-интегратор действует от имени клиента целиком. |
| [/lr3/README.md](https://github.com/slickip/Innopolis_Postal-Business-Platform/blob/lr-3/submissions/Poltorakova/lr3/README.md) и [/lr3/a-openapi.yaml](https://github.com/slickip/Innopolis_Postal-Business-Platform/blob/lr-3/submissions/Poltorakova/lr3/a-openapi.yaml) | В матрице есть экранные О3/О6/О7/О8, а в API только создание, чтение и отмена. | Это не ошибка: экранные операции не включаются в публичный контракт интегратора. |
| [/lr3/README.md](https://github.com/slickip/Innopolis_Postal-Business-Platform/blob/lr-3/submissions/Poltorakova/lr3/README.md) и [/lr3/b-docs.md](https://github.com/slickip/Innopolis_Postal-Business-Platform/blob/lr-3/submissions/Poltorakova/lr3/b-docs.md) | Для тарификатора предусмотрен `estimated_cost: null`, а для проверки отправления - отложенная проверка с возможным `EXPIRED`. | Два деградированных пути считаются раздельно в метриках и тестах. |
| [/lr3/README.md](https://github.com/slickip/Innopolis_Postal-Business-Platform/blob/lr-3/submissions/Poltorakova/lr3/README.md) и [/lr3/b-docs.md](https://github.com/slickip/Innopolis_Postal-Business-Platform/blob/lr-3/submissions/Poltorakova/lr3/b-docs.md) | Статусы приходят асинхронно; гарантия доставки событий не зафиксирована. | API не обещает мгновенный статус; используется GET с интервалом до 15 минут и оповещение о старых промежуточных состояниях. |

## Статус исправлений

В текущем комплекте расхождения не скрываются и объяснены. При переносе в репозиторий их следует оформить отдельными коммитами в `lr2/` или `lr3/` и обновить ссылки на постоянные строки GitHub.
