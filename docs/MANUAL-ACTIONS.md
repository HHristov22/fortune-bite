# Действия на собственика

Проектът [fortune-bite](https://vercel.com/hristo-hristovs-projects/fortune-bite) и Production базата съществуват. Не изпращай ключове, кодове или адреси за връзка в чат.

## GitHub

[Настройките на проекта](https://vercel.com/hristo-hristovs-projects/fortune-bite/settings/git) сочат към [HHristov22/fortune-bite](https://github.com/HHristov22/fortune-bite) и клон main. Проверено през API. Публичното качване на локалните комити чака разрешение от собственика. Първото внедряване от Git предстои. Преди push прегледай цялата история, включително премахнатите файлове, и провери за нови чужди промени.

## Кодове по имейл

В Production има RESEND_API_KEY и тестов подател. Не е необходим втори ключ. За проба отвори [регистрацията](https://fortune-bite.vercel.app/register) със същия имейл като в Resend. Въведи кода само в приложението. Виж [ограничението на тестовия домейн](https://resend.com/docs/knowledge-base/403-error-resend-dev-domain).

За други получатели отвори [Domains](https://resend.com/domains) и избери Add Domain. Въведи свой домейн или поддомейн за поща. Добави точно показаните SPF и DKIM записи при DNS доставчика и потвърди със съответната проверка в Resend. Изчакай Verified. [Указания за проверка на домейн](https://resend.com/docs/dashboard/domains/introduction).

В [Environment Variables](https://vercel.com/hristo-hristovs-projects/fortune-bite/settings/environment-variables) за Production смени MAIL_FROM с адрес от потвърдения домейн. Провери обхвата на съществуващия ключ. Внедри нова версия с обновените променливи. Провери [статуса](https://fortune-bite.vercel.app/api/v1/status), след това пробна регистрация на втори разрешен адрес. Само доставен и приет код доказва доставката.
