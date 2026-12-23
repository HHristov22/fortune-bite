# Действия на собственика

Не поставяй пароли, ключове, еднократни кодове или адреси за връзка в чат. [Процедурата](DEPLOYMENT.md) разделя Preview от Production.

## ACTION REQUIRED FROM HRISTO

**Service** · GitHub, Vercel, Neon · **Milestone** · M1–M6

**Reason** · Собственикът разрешава първия push. Облачно публикуване и покупки изискват отделно решение.

1. Прегледай [репото](https://github.com/HHristov22/fortune-bite) и локално `git diff --stat origin/main..HEAD`. При съгласие отговори „Разрешавам push в клон pilot за M1–M6“. Не е нужен ключ.
2. След push отвори [Vercel](https://vercel.com/new) → Import Git Repository → HHristov22/fortune-bite → Import. Project Name fortune-bite, Root Directory ./ . Не натискай Deploy, ако ще стартира Production. При необходимост създай празен проект преди свързване с Git.
3. За вече създадения проект отвори [Neon Marketplace](https://vercel.com/marketplace/neon) → Install → Create New Neon Account за нова инсталация. Избери наличния Free план, Frankfurt, PostgreSQL 17 при избор, име fortune-bite-preview. Остави Neon Auth и Realtime изключени. При искане за плащане спри.
4. Storage → fortune-bite-preview → Connect to Project → fortune-bite. Избери само Preview. Остави Sensitive включено и Custom Prefix празно. Потвърди с Connect. Провери имената DATABASE_URL и DATABASE_URL_UNPOOLED в Settings → Environment Variables.
5. За реален имейл отвори [Resend Domains](https://resend.com/domains) → Add Domain. Въведи контролиран домейн, добави посочените DNS записи и изчакай Verified. В [API Keys](https://resend.com/api-keys) → Create API Key избери Sending access и домейна. Запази стойността само като RESEND_API_KEY за Preview. В MAIL_FROM въведи адрес на потвърдения домейн. Попълни PREVIEW_RECIPIENTS с разрешени тестови адреси. Настрой двата отделни pepper ключа в защитените настройки на средата.
6. Потвърди кои стъпки са готови и съобщи само името на проекта и средата. При отделно решение за външен CPU хост и storage изпълни [частното внедряване](AUDIO.md). Production остава отделна процедура.

**Estimated time** · 10–20 минути плюс проверката на DNS. **Estimated cost** · 0 за локална разработка и в рамките на безплатните квоти. [Lightsail](https://aws.amazon.com/lightsail/pricing/) с Linux, 2 vCPU и 4 GB RAM е пример за 24 USD месечно преди данъци. Алтернатива е собствен хост по време на подготовката. [R2 Standard](https://developers.cloudflare.com/r2/pricing/) включва 10 GB-месеца в безплатния лимит, с отделни квоти за операции.

**Blocking tasks** · GitHub Actions на отдалечения клон, истински Preview, Neon, Resend и Production. **Tasks you can continue autonomously** · локален старт, тестове и подготовка с Docker.
