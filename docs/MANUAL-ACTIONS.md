# Действия на собственика

Проектът [fortune-bite](https://vercel.com/hristo-hristovs-projects/fortune-bite) и Production базата вече съществуват. Не създавай друг проект. Не изпращай ключове, кодове или адреси за връзка в чат.

## GitHub

1. При грешка 401 от GitHub поднови достъпа на HHristov22 във [Vercel Authentication](https://vercel.com/account/authentication). Запази работещ начин за вход.
2. В [GitHub Applications](https://github.com/settings/installations) → Vercel → Configure разреши достъп до fortune-bite и запази останалите избрани хранилища.
3. В [настройките на проекта](https://vercel.com/hristo-hristovs-projects/fortune-bite/settings/git) избери Connect Git Repository → GitHub → HHristov22/fortune-bite. Провери Production Branch main и корен ./.
4. Преди първия push прегледай историята, включително файловете вече премахнати от работната версия. Публикуването в публичното хранилище изисква разрешение от собственика.

## Кодове по имейл

Тестовият подател и защитеният ключ вече са зададени в Production. За първа проверка отвори [регистрацията](https://fortune-bite.vercel.app/register) със същия имейл като в Resend. При нова настройка следвай стъпките по-долу.

1. За проба създай безплатен [акаунт в Resend](https://resend.com/signup) или [влез](https://resend.com/login). Тестовият адрес onboarding@resend.dev може да изпраща само до имейла на този акаунт.
2. В [API Keys](https://resend.com/api-keys) → Create API Key избери име FortuneBite и Sending access. Запази новия ключ директно във [Vercel](https://vercel.com/hristo-hristovs-projects/fortune-bite/settings/environment-variables) като RESEND_API_KEY за Production със Sensitive.
3. За всички получатели добави свой домейн в [Domains](https://resend.com/domains). Задай показаните DNS записи при доставчика, изчакай Verified, ограничи ключа до този домейн и смени MAIL_FROM с подател от него.
4. След смяна на настройки направи ново внедряване. Провери [статуса](https://fortune-bite.vercel.app/api/v1/status), след това [регистрацията](https://fortune-bite.vercel.app/register) с разрешения адрес. Само доставен и приет код доказва доставката.
