# Архитектура на FortuneBite

```mermaid
flowchart LR
 Browser[Браузър] --> Gateway[Vercel Services]
 Gateway -->|Страници| Web[React + Vite]
 Gateway -->|/api/v1| API[FastAPI]
 API --> Mail[Потвърждение на адрес и възстановяване]
 API <--> DB[(PostgreSQL 17 / Neon)]
 API --> Worker[Python worker във Vercel]
 Cron[Vercel Cron] --> API
 Actions[GitHub Actions] -->|audio-tick| API
 DB <--> Worker
 Worker --> TTS[GlasLab FastAPI]
 TTS -->|MP3| Worker
 Worker -->|Проверен MP3| Storage[Частни файлове / S3]
 Storage -->|Range| API
```

[Решенията за архитектурата](03-ARCHITECTURE.md) и [транзакциите](04-DATA.md) описват потоците. В apps/api входът е main.py, връзките и зависимостите са в core.py. auth.py използва SQLAlchemy модели за акаунти и сесии. groups.py, events.py, draws.py и audio.py използват параметризирани SQL заявки през SQLAlchemy Session. COMMIT е преди изпращане на резултата. Всяка заявка получава отделна Session. Независимото приключване на сесиите освобождава заключванията дори при запълнени работни нишки.

Базовата [миграция](../apps/api/migrations/versions/initial.sql) съдържа 17 таблици. Към описаните в 04-DATA е добавена rate_limits за споделени лимити. Редовете в events сериализират редакции, отваряне и теглене. Миграция 0003 добавя UUID на тегленето и уникална заявка за участник и празник. Запазва уникалността на раздадения късмет за празника. stock.py определя готовите свободни късмети за всички екрани. Началният момент е включен, крайният е изключен. Изтичането се проверява при достъп, без зависимост от часовника на браузъра. Фоновият процес държи краткосрочен токен за опита и не пази транзакция по време на синтез.

Пълният договор е в [генерирания OpenAPI](../packages/api-client/openapi.json). Допълненията към [описанието на API](05-API.md) включват GET /history за личната история и GET /groups/{g}/invitations за изпратените покани. Само провереният участник получава връзка към личен запис. Клиентът не получава ключ за S3 или списък на получателите. В режим на одобрение гостите предлагат свои текстове или избират готови късмети от каталога. Собственикът решава за всеки поотделно.

## Таблици

`users`, `otp_challenges`, `sessions`, `voices`, `groups`, `memberships`, `invites`, `personal_invites`, `events`, `builtin_fortunes`, `fortunes`, `draws`, `audio_assets`, `jobs`, `audit_log`, `rate_limits`, `fortune_proposals`, `archived_occasions`, `personal_fortunes`, `maintenance_runs`, `worker_leases`, `retired_objects`. Служебната alembic_version следи версията на схемата.

В [схема 0023](TABLE-REVIEW.md) съставните външни ключове свързват автора на предложението с членство в същата трапеза и личния късмет с парче в същата баница. При запис се проверява членството. Имената се извличат по ID. Хешът на нормализирания текст служи за откриване на повторения. Съдържанието за четене остава в оригинал.

[Създаването на трапезата](05-API.md#създаване-на-трапеза-с-баница) връща два идентификатора. `id` определя членството и поканите. `event_id` определя късметите, записите и тегленията. Всяка нова трапеза започва с една празна баница със същото име. След създаване клиентът изпраща собствен текст чрез `POST /events/{e}/fortunes` или избрани UUID от каталога чрез `POST /events/{e}/fill-builtin`. Първото прието парче отваря баницата в същата транзакция. При включен звук всяко парче става достъпно след приключване на собствената му задача. [Миграцията](04-DATA.md#една-трапеза-за-един-повод) запазва старите допълнителни поводи поотделно.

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
| `/me/email/start` | POST |
| `/me/email/verify` | POST |
| `/auth/email-release/start` | POST |
| `/auth/email-release/verify` | POST |
| `/auth/register/start` | POST |
| `/auth/register` | POST |
| `/feedback` | POST |
| `/auth/login` | POST |
| `/me/profile` | PATCH |
| `/me/recovery-key` | POST |
| `/auth/recover` | POST |
| `/auth/activity` | POST |
| `/me` | GET, DELETE |
| `/me/avatar` | PATCH |
| `/auth/logout` | POST |
| `/auth/logout-all` | POST |
| `/groups` | GET, POST |
| `/groups/archived` | GET |
| `/groups/{g}` | GET, PATCH, DELETE |
| `/groups/{g}/counts` | GET |
| `/groups/{g}/codes` | POST, GET |
| `/groups/{g}/codes/{i}` | DELETE |
| `/groups/join` | POST |
| `/groups/{g}/members` | GET |
| `/groups/{g}/membership` | DELETE |
| `/groups/{g}/members/{u}` | PATCH |
| `/groups/{g}/invitations` | POST, GET |
| `/invitations` | GET |
| `/invitations/stream` | GET |
| `/groups/{g}/invitations/{i}` | DELETE |
| `/invitations/{i}/accept` | POST |
| `/invitations/{i}/decline` | POST |
| `/groups/{g}/audio-status` | GET |
| `/groups/{g}/events` | GET |
| `/events/{e}/manage` | GET |
| `/events/{e}/writers` | PUT |
| `/events/{e}` | PATCH |
| `/events/{e}/collect` | POST |
| `/events/{e}/contributions/me` | GET |
| `/events/{e}/fortunes` | POST |
| `/events/{e}/proposals/{p}/approve` | POST |
| `/events/{e}/proposals/{p}/reject` | POST |
| `/events/{e}/proposals/{p}` | DELETE |
| `/events/{e}/fortunes/{f}` | PATCH, DELETE |
| `/events/{e}/catalog` | GET |
| `/events/{e}/fill-builtin` | POST |
| `/events/{e}/prepare` | POST |
| `/events/{e}/text-only` | POST |
| `/events/{e}/publish` | POST |
| `/events/{e}/close` | POST |
| `/events/{e}/draft` | DELETE |
| `/events/{e}/archive` | GET |
| `/history` | GET |
| `/events/{e}/me` | GET |
| `/events/{e}/draw` | POST |
| `/voices` | GET |
| `/voices/{v}/sample` | GET |
| `/events/{e}/preparation` | GET |
| `/events/{e}/fortunes/{f}/retry` | POST |
| `/events/{e}/fortunes/{f}/preview` | GET |
| `/events/{e}/me/audio` | GET |

След внедряване на 0023 GitHub Actions извиква GET /maintenance/audio-tick със самостоятелен ключ. Vercel Cron извиква защитените GET /maintenance, /maintenance/audio-summer и /maintenance/audio-winter. При приключване спираме достъпа до аудиото и поставяме личните файлове в опашка за изтриване. [Общите записи на каталога](AUDIO.md) остават. При теглене тригер записва препратка към късмета в същата транзакция. Полето `draws.hidden_at` се зачита за стари скрити записи. Личната история е само за четене. При почистване на повода след 90 дни тригер запазва личния текст и общо заглавие за повода.

## Аватари и имена

Миграция 0004 добавя users.avatar_id със стойност 1–20. Старите профили получават начална стойност според UUID. Идентификаторите сочат постоянни позиции в локалния набор от PNG портрети в apps/web/src/avatars, подредени в Avatar.tsx. За нов профил се изисква изричен избор при регистрация. GroupIdentity включва собствено име, фамилия, @име и аватар. Личните данни за контакт и бащиното име са достъпни само през собствения профил. Данните от движението на мишката и наклона остават в браузъра.

## Трапези и статистика

За брояча клиентът подава трапеза и конкретна баница. Сървърът проверява членството и двойката идентификатори. Броим по user_id от draws, независимо дали човекът е премахнал спомена си. Активните членове без парче имат нула. Напусналите не се показват и техните парчета не се връщат. След напускане профилът запазва личния текст, без да получава актуалното име на трапезата.

Ролята зависи от членството на конкретната трапеза. Според пола в профила собственикът е Чорбаджия или Чорбаджийка, а останалите са Гост или Гостенка. Всеки може да кани гости и да генерира код. Само собственикът променя настройките, вижда и отменя активните кодове, премахва гости, решава за предложенията, приключва баницата или изтрива трапезата. При напускане или закриване на профила му случаен активен гост поема трапезата. Ако е сам на активната трапеза, собственикът първо трябва да покани гост или да изтрие трапезата. При напускане отменяме чакащите предложения и покани на госта. Личната история остава. Споделеният архив показва текст и автор без получател.

При окончателно [изтриване на трапеза](04-DATA.md#2-членство-и-покани) собственикът прекратява достъпа на всички, включително до предишните поводи. Личните текстове остават достъпни. Изтриването на файловете продължава през опашката. `GET /groups/archived` позволява на собственика да намери стари трапези за изтриване. Липсват действия за архивиране и възстановяване.

При промяна на покана PostgreSQL изпраща UUID на получателя след COMMIT. Един LISTEN на цикъл за асинхронно изпълнение обслужва абонатите. Защитеният SSE поток подава само сигнал за обновяване. Браузърът зарежда поканите през сесията. Връзката се подновява след 50 секунди. При прекъсване има резервна проверка на 20 секунди.

Компонентът PageAnalytics използва Vercel Web Analytics само на публичния адрес. Приема само посещения на познати пътища, обобщава динамичните сегменти и премахва параметрите и фрагментите. Пропуска посещения с подробен външен адрес на препращащата страница. Не извикваме identify, group или track. При смяна на домейна прегледай разрешения адрес в PageAnalytics и тестовете.
