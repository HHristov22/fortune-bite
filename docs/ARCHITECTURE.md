# Архитектура на FortuneBite

```mermaid
flowchart LR
 Browser[Браузър] --> Gateway[Vercel Services]
 Gateway -->|Страници| Web[React + Vite]
 Gateway -->|/api/v1| API[FastAPI]
 API --> Mail[Mailpit или Resend]
 API <--> DB[(PostgreSQL 17 / Neon)]
 DB <--> Worker[Python worker]
 Worker --> TTS[bgmtts3 + ONNX CPU]
 TTS -->|WAV| Worker
 Worker -->|FFmpeg MP3| Storage[Частни файлове / S3]
 Storage -->|Range| API
```

[Решенията за архитектурата](03-ARCHITECTURE.md) и [транзакциите](04-DATA.md) описват потоците. В apps/api входът е main.py, връзките и зависимостите са в core.py. auth.py използва SQLAlchemy модели за акаунти и сесии. groups.py, events.py, draws.py и audio.py използват параметризирани SQL заявки през SQLAlchemy Session. COMMIT е преди изпращане на резултата. Всяка заявка получава отделна Session. Независимото приключване на сесиите освобождава заключванията дори при запълнени работни нишки.

Базовата [миграция](../apps/api/migrations/versions/initial.sql) съдържа 17 таблици. Към описаните в 04-DATA е добавена rate_limits за споделени лимити. Редовете в events сериализират редакции, публикуване и теглене. Миграция 0003 добавя UUID на тегленето и уникална заявка за участник и празник. Запазва уникалността на раздадения късмет за празника. stock.py определя готовите свободни късмети за всички екрани. Началният момент е включен, крайният е изключен. Изтичането се проверява при достъп, без зависимост от часовника на браузъра. Фоновият процес държи краткосрочен токен за опита и не пази транзакция по време на синтез.

Пълният договор е в [генерирания OpenAPI](../packages/api-client/openapi.json). Допълненията към [описанието на API](05-API.md) включват GET /history за личната история и GET /groups/{g}/invitations за изпратените покани. Само провереният участник получава връзка към личен запис. Клиентът не получава ключ за S3, целия каталог или списък на получателите.

## Таблици

`users`, `otp_challenges`, `sessions`, `voices`, `groups`, `memberships`, `invites`, `personal_invites`, `events`, `event_participants`, `builtin_fortunes`, `fortunes`, `draws`, `audio_assets`, `jobs`, `audit_log`, `rate_limits`. Служебната alembic_version следи версията на схемата.

## HTTP операции

Всички пътища са под `/api/v1`.

| Път | Методи |
|---|---|
| `/health` | GET |
| `/ready` | GET |
| `/auth/register/start` | POST |
| `/auth/activity` | POST |
| `/auth/login/start` | POST |
| `/auth/register/verify` | POST |
| `/auth/login/verify` | POST |
| `/me` | GET |
| `/auth/logout` | POST |
| `/groups` | GET, POST |
| `/groups/{g}` | GET, PATCH |
| `/groups/{g}/codes` | POST, GET |
| `/groups/{g}/codes/{i}` | DELETE |
| `/groups/join` | POST |
| `/groups/{g}/members` | GET |
| `/groups/{g}/members/{u}` | PATCH |
| `/groups/{g}/invitations` | POST, GET |
| `/invitations` | GET |
| `/groups/{g}/invitations/{i}` | DELETE |
| `/invitations/{i}/accept` | POST |
| `/invitations/{i}/decline` | POST |
| `/groups/{g}/events` | GET, POST |
| `/events/{e}/manage` | GET |
| `/events/{e}` | PATCH |
| `/events/{e}/collect` | POST |
| `/events/{e}/contributions/me` | GET |
| `/events/{e}/fortunes` | POST |
| `/events/{e}/fortunes/{f}` | PATCH, DELETE |
| `/events/{e}/fill-builtin` | POST |
| `/events/{e}/prepare` | POST |
| `/events/{e}/publish` | POST |
| `/events/{e}/close` | POST |
| `/history` | GET |
| `/events/{e}/me` | GET |
| `/events/{e}/draw` | POST |
| `/voices` | GET |
| `/voices/{v}/sample` | GET |
| `/events/{e}/preparation` | GET |
| `/events/{e}/fortunes/{f}/retry` | POST |
| `/events/{e}/fortunes/{f}/preview` | GET |
| `/events/{e}/me/audio` | GET |

## Аватари и имена

Миграция 0004 добавя users.avatar_id със стойност 1–20. Старите профили получават начална стойност според UUID. Идентификаторите сочат постоянни позиции в локалния набор от PNG портрети в apps/web/src/avatars, подредени в Avatar.tsx. За нов профил се изисква изричен избор и при двете заявки за регистрация. GroupIdentity включва собствено име, фамилия, @име и аватар. Личните данни за контакт и бащиното име са достъпни само през собствения профил. Данните от движението на мишката и наклона остават в браузъра.
