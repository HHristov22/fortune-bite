# Архитектура на FortuneBite

```mermaid
flowchart LR
 Browser[Браузър] --> Gateway[Vercel Services]
 Gateway -->|Страници| Web[React + Vite]
 Gateway -->|/api/v1| API[FastAPI]
 API --> Mail[Възстановяване по имейл за стари профили]
 API <--> DB[(PostgreSQL 17 / Neon)]
 API --> Worker[Python worker във Vercel]
 Cron[Vercel Cron] --> API
 DB <--> Worker
 Worker --> TTS[GlasLab FastAPI]
 TTS -->|MP3| Worker
 Worker -->|Проверен MP3| Storage[Частни файлове / S3]
 Storage -->|Range| API
```

[Решенията за архитектурата](03-ARCHITECTURE.md) и [транзакциите](04-DATA.md) описват потоците. В apps/api входът е main.py, връзките и зависимостите са в core.py. auth.py използва SQLAlchemy модели за акаунти и сесии. groups.py, events.py, draws.py и audio.py използват параметризирани SQL заявки през SQLAlchemy Session. COMMIT е преди изпращане на резултата. Всяка заявка получава отделна Session. Независимото приключване на сесиите освобождава заключванията дори при запълнени работни нишки.

Базовата [миграция](../apps/api/migrations/versions/initial.sql) съдържа 17 таблици. Към описаните в 04-DATA е добавена rate_limits за споделени лимити. Редовете в events сериализират редакции, публикуване и теглене. Миграция 0003 добавя UUID на тегленето и уникална заявка за участник и празник. Запазва уникалността на раздадения късмет за празника. stock.py определя готовите свободни късмети за всички екрани. Началният момент е включен, крайният е изключен. Изтичането се проверява при достъп, без зависимост от часовника на браузъра. Фоновият процес държи краткосрочен токен за опита и не пази транзакция по време на синтез.

Пълният договор е в [генерирания OpenAPI](../packages/api-client/openapi.json). Допълненията към [описанието на API](05-API.md) включват GET /history за личната история и GET /groups/{g}/invitations за изпратените покани. Само провереният участник получава връзка към личен запис. Клиентът не получава ключ за S3, целия каталог или списък на получателите.

## Таблици

`users`, `otp_challenges`, `sessions`, `voices`, `groups`, `memberships`, `invites`, `personal_invites`, `events`, `builtin_fortunes`, `fortunes`, `draws`, `audio_assets`, `jobs`, `audit_log`, `rate_limits`, `event_writers`, `personal_fortunes`, `maintenance_runs`, `worker_leases`, `retired_objects`. Служебната alembic_version следи версията на схемата.

В [схема 0015](TABLE-REVIEW.md) всеки draw свързва повод и членство чрез една и съща група. При запис се проверява актуалното членство. Само избраните автори се пазят в event_writers.

## HTTP операции

Всички пътища са под `/api/v1`.

| Път | Методи |
|---|---|
| `/health` | GET |
| `/ready` | GET |
| `/status` | GET |
| `/events/{e}/process` | POST |
| `/auth/reset/start` | POST |
| `/auth/reset/verify` | POST |
| `/auth/register` | POST |
| `/auth/login` | POST |
| `/me/recovery-key` | POST |
| `/auth/recover` | POST |
| `/auth/activity` | POST |
| `/me` | GET, DELETE |
| `/me/avatar` | PATCH |
| `/auth/logout` | POST |
| `/auth/logout-all` | POST |
| `/groups` | GET, POST |
| `/groups/archived` | GET |
| `/groups/{g}/archive` | POST |
| `/groups/{g}/restore` | POST |
| `/groups/{g}` | GET, PATCH |
| `/groups/{g}/counts` | GET |
| `/groups/{g}/codes` | POST, GET |
| `/groups/{g}/codes/{i}` | DELETE |
| `/groups/join` | POST |
| `/groups/{g}/members` | GET |
| `/groups/{g}/membership` | DELETE |
| `/groups/{g}/members/{u}` | PATCH |
| `/groups/{g}/invitations` | POST, GET |
| `/invitations` | GET |
| `/groups/{g}/invitations/{i}` | DELETE |
| `/invitations/{i}/accept` | POST |
| `/invitations/{i}/decline` | POST |
| `/groups/{g}/audio-status` | GET |
| `/groups/{g}/events` | GET, POST |
| `/events/{e}/manage` | GET |
| `/events/{e}/writers` | PUT |
| `/events/{e}` | PATCH |
| `/events/{e}/collect` | POST |
| `/events/{e}/contributions/me` | GET |
| `/events/{e}/fortunes` | POST |
| `/events/{e}/fortunes/{f}` | PATCH, DELETE |
| `/events/{e}/fill-builtin` | POST |
| `/events/{e}/prepare` | POST |
| `/events/{e}/text-only` | POST |
| `/events/{e}/publish` | POST |
| `/events/{e}/close` | POST |
| `/events/{e}/archive` | GET |
| `/history` | GET |
| `/history/{draw_id}` | DELETE |
| `/events/{e}/me` | GET |
| `/events/{e}/draw` | POST |
| `/voices` | GET |
| `/voices/{v}/sample` | GET |
| `/events/{e}/preparation` | GET |
| `/events/{e}/fortunes/{f}/retry` | POST |
| `/events/{e}/fortunes/{f}/preview` | GET |
| `/events/{e}/archive/{f}/audio` | GET |
| `/events/{e}/me/audio` | GET |

Защитен GET /maintenance се извиква от Vercel Cron. Новите тегления записват личното копие чрез тригер в същата транзакция. При изтриване от историята draws.hidden_at запазва разпределението. След 90 дни се почиства приключилият повод с аудиото. Личният текст остава до изтриване.

## Аватари и имена

Миграция 0004 добавя users.avatar_id със стойност 1–20. Старите профили получават начална стойност според UUID. Идентификаторите сочат постоянни позиции в локалния набор от PNG портрети в apps/web/src/avatars, подредени в Avatar.tsx. За нов профил се изисква изричен избор при регистрация. GroupIdentity включва собствено име, фамилия, @име и аватар. Личните данни за контакт и бащиното име са достъпни само през собствения профил. Данните от движението на мишката и наклона остават в браузъра.

## Трапези и статистика

За потребителите групата е трапеза, а всеки повод има своя баница. Само създателят управлява трапезата. Всеки активен член може да кани. При напускане заключваме трапезата, проверяваме ролята и прекратяваме членството, правата за добавяне и поканите в една транзакция. Пазим историята. От схема 0013 споделеният архив е достъпен само след края на публикувания повод и не разкрива получатели.

Компонентът PageAnalytics използва Vercel Web Analytics само на публичния адрес. Приема само посещения на познати пътища, обобщава динамичните сегменти и премахва параметрите и фрагментите. Пропуска посещения с подробен външен адрес на препращащата страница. Не извикваме identify, group или track. При смяна на домейна прегледай разрешения адрес в PageAnalytics и тестовете.
