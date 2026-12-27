# Действия на собственика

Проектът [fortune-bite](https://vercel.com/hristo-hristovs-projects/fortune-bite) и Production базата съществуват. Не изпращай ключове, кодове или адреси за връзка в чат.

## GitHub

[Настройките на проекта](https://vercel.com/hristo-hristovs-projects/fortune-bite/settings/git) сочат към [HHristov22/fortune-bite](https://github.com/HHristov22/fortune-bite) и клон main. Проверено през API. Първото внедряване от Git завърши успешно с [3a37d76](https://github.com/HHristov22/fortune-bite/commit/3a37d760bb02a79753553db4c0888a8029a2ebc1). Собственикът разреши последващи push операции по проекта без force push. Промените в main стартират автоматично внедряване в Production. Преди push прегледай цялата история, включително премахнатите файлове, и провери за нови чужди промени.

## Кодове по имейл

Ако въведеш адрес във формата за вход и избереш „Забравена парола?“, формата за възстановяване се отваря с този адрес. В 0021 Gmail изпраща код при „Моят профил“ → „Потвърди имейла“, при възстановяване с потвърден адрес и при освобождаване на непотвърден адрес. Отвори [Вход](https://fortune-bite.vercel.app/login) → „Забравена парола?“ → „Имам потвърден имейл“. За новите профили запази предварително еднократен ключ от „Моят профил“. Въвеждай кодовете и ключовете само в приложението.

## Връщане към Resend по избор

Старият тестов подател е ограничен до адреса на собственика на акаунта в Resend. Виж [ограничението на тестовия домейн](https://resend.com/docs/knowledge-base/403-error-resend-dev-domain).

За други получатели отвори [Domains](https://resend.com/domains) и избери Add Domain. Въведи свой домейн или поддомейн за поща. Добави точно показаните SPF и DKIM записи при DNS доставчика и потвърди със съответната проверка в Resend. Изчакай Verified. [Указания за проверка на домейн](https://resend.com/docs/dashboard/domains/introduction).

В [Environment Variables](https://vercel.com/hristo-hristovs-projects/fortune-bite/settings/environment-variables) за Production смени MAIL_FROM с адрес от потвърдения домейн. Провери обхвата на съществуващия ключ и избери MAIL_BACKEND=resend. Внедри нова версия с обновените променливи. Провери [статуса](https://fortune-bite.vercel.app/api/v1/status), след това пробна регистрация на втори разрешен адрес. Само доставен и приет код доказва доставката.

## Gmail при липса на собствен домейн

Публичният поддомейн fortunebite.qzz.io няма потвърдена регистрация. [DigitalPlat](https://domain.digitalplat.org/acceptable-use-policy/) забранява автоматичните регистрации. Дори при регистрация потвърждението в Resend остава отделна проверка.

1. Използвай отделен [Gmail профил](https://accounts.google.com/signup) за FortuneBite. Активирай [потвърждаване в две стъпки](https://myaccount.google.com/signinoptions/two-step-verification). В [App passwords](https://myaccount.google.com/apppasswords) създай парола за FortuneBite. [Google може да ограничи тази възможност](https://support.google.com/mail/answer/185833?hl=en).
2. Съхрани адреса в GMAIL_USER и 16-знаковата парола за приложение в GMAIL_APP_PASSWORD като Sensitive само в [Production](https://vercel.com/hristo-hristovs-projects/fortune-bite/settings/environment-variables). Не използвай основната парола. Не споделяй стойностите в чат, снимки, логове или Git.
3. След проверка на входа през TLS избери MAIL_BACKEND=gmail и приложи настройката при следващото публикуване в main. Приложението използва smtp.gmail.com на порт 465, с проверка на сертификата. Старите Resend настройки могат да останат за ръчно връщане. При грешка няма автоматично изпращане през втори доставчик.
4. Провери /api/v1/ready и /api/v1/status. Статус configured показва налични настройки. Само получен и приет код при потвърждаване на адреса доказва доставка. При отказ провери ограниченията на Google и дали паролата за приложение е валидна. За връщане избери MAIL_BACKEND=resend и приложи настройката при следващото публикуване в main.
5. При смяна на подателя отмени ненужните пароли за приложение в Google и премахни вече неизползваните стойности във Vercel. Ограничи достъпа до пощенската кутия и следи изпратената поща за копия на кодове и адреси.
