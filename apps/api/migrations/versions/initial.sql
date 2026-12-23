-- FortuneBite • Проект за Neon PostgreSQL 17 • Справочна схема, не е миграция.
-- Пренеси в SQLAlchemy и Alembic. Проверявай миграциите на истински PostgreSQL.
-- Времената са timestamptz, часовата зона на връзката е UTC. UUID се генерират от БД.
-- Във всички заявки проверявай правата за конкретната група и ресурса.
-- Външните ключове осигуряват принадлежност, а не проверка на роли или на активност.

CREATE TABLE users (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    email text NOT NULL CHECK (email = lower(btrim(email)) AND email <> ''),
    first_name text NOT NULL CHECK (btrim(first_name) <> ''),
    middle_name text NOT NULL CHECK (btrim(middle_name) <> ''),
    last_name text NOT NULL CHECK (btrim(last_name) <> ''),
    username text COLLATE "C" NOT NULL UNIQUE CHECK (username ~ '^[a-z]{3}[0-9]{4}$'),
    created_at timestamptz NOT NULL DEFAULT now(),
    disabled_at timestamptz,
    UNIQUE (email)
);

-- При verify за register подай имената, провери кода и генерирай username без @.
-- При колизия на username генерирай нов. Само register създава профил.
-- Провери и purpose, за да не може код за регистрация да служи за вход.
-- Използвай код с кратък срок, HMAC със сървърен ключ и лимити по имейл и IP.
-- Зачитай неуспешните опити дори при отказ. При нов код обезсили предишния.
CREATE TABLE otp_challenges (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    email text NOT NULL CHECK (email = lower(btrim(email)) AND email <> ''),
    purpose text NOT NULL CHECK (purpose IN ('register','login')),
    code_digest bytea NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    expires_at timestamptz NOT NULL,
    attempts integer NOT NULL DEFAULT 0 CHECK (attempts >= 0),
    consumed_at timestamptz,
    revoked_at timestamptz,
    CHECK (expires_at > created_at)
);
CREATE UNIQUE INDEX otp_pending_email_purpose ON otp_challenges (email, purpose)
    WHERE consumed_at IS NULL AND revoked_at IS NULL;
CREATE INDEX otp_expiry ON otp_challenges (expires_at);

-- В базата се пазят само отпечатъци на секретите за сесията и защитата срещу CSRF.
CREATE TABLE sessions (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id uuid NOT NULL REFERENCES users (id) ON DELETE CASCADE,
    token_digest bytea NOT NULL UNIQUE,
    csrf_digest bytea NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    last_seen_at timestamptz NOT NULL DEFAULT now(),
    expires_at timestamptz NOT NULL,
    revoked_at timestamptz,
    CHECK (expires_at > created_at)
);
CREATE INDEX sessions_by_user ON sessions (user_id);
CREATE INDEX sessions_expiry ON sessions (expires_at);

CREATE TABLE voices (
    id text PRIMARY KEY,
    label text NOT NULL,
    active boolean NOT NULL DEFAULT true
);

-- Глобален каталог, идентификаторите са същите като в POST /v1/tts.
INSERT INTO voices (id, label) VALUES
    ('woman', 'Жена 1'), ('man', 'Мъж 1'),
    ('woman2', 'Жена 2'), ('man2', 'Мъж 2'),
    ('woman3', 'Жена 3'), ('man3', 'Мъж 3');

CREATE TABLE groups (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    name text NOT NULL CHECK (btrim(name) <> ''),
    kind text NOT NULL DEFAULT 'family' CHECK (kind IN ('family','friends','community')),
    default_voice_id text NOT NULL REFERENCES voices (id),
    default_target_count integer NOT NULL CHECK (default_target_count BETWEEN 1 AND 200),
    default_source_mode text NOT NULL CHECK (default_source_mode IN ('manual','builtin','mixed')),
    created_at timestamptz NOT NULL DEFAULT now(),
    archived_at timestamptz
);

-- Създавай групата и активния собственик в една транзакция.
-- За смяна на собственик заключвай групата и прехвърляй ролята атомарно.
-- При напускане сменяй статуса. Пази реда за историята и повторното влизане.
CREATE TABLE memberships (
    group_id uuid NOT NULL REFERENCES groups (id),
    user_id uuid NOT NULL REFERENCES users (id),
    role text NOT NULL DEFAULT 'member' CHECK (role IN ('owner','admin','member')),
    status text NOT NULL DEFAULT 'active' CHECK (status IN ('active','removed')),
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (group_id, user_id),
    CHECK (status = 'active' OR role = 'member')
);
CREATE UNIQUE INDEX one_group_owner ON memberships (group_id) WHERE role = 'owner';
CREATE INDEX memberships_by_user ON memberships (user_id, status);
CREATE INDEX memberships_by_group_status ON memberships (group_id, status);

-- При join заключвай поканата и проверявай срока, отмяната и лимита.
-- Валиден код активира членството директно и консумира употреба в същата транзакция.
-- Повторен join на активен член не консумира употреба.
CREATE TABLE invites (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    group_id uuid NOT NULL,
    created_by uuid NOT NULL,
    code_digest bytea NOT NULL UNIQUE,
    created_at timestamptz NOT NULL DEFAULT now(),
    expires_at timestamptz NOT NULL,
    revoked_at timestamptz,
    max_uses integer CHECK (max_uses > 0),
    uses integer NOT NULL DEFAULT 0 CHECK (uses >= 0),
    FOREIGN KEY (group_id, created_by) REFERENCES memberships (group_id, user_id),
    CHECK (expires_at > created_at),
    CHECK (max_uses IS NULL OR uses <= max_uses)
);
CREATE INDEX invites_by_group ON invites (group_id, expires_at);

-- При адресиране по username запази UUID на получателя. Всяко активно членство
-- допуска изпращане. За нова покана първо маркирай изтеклата като expired.
-- При приемане заключи съответния ред и провери получателя, срока и статуса.
-- Активирай членството и запиши accepted в една транзакция.
CREATE TABLE personal_invites (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    group_id uuid NOT NULL,
    user_id uuid NOT NULL REFERENCES users (id),
    invited_by uuid NOT NULL,
    status text NOT NULL DEFAULT 'pending'
        CHECK (status IN ('pending','accepted','declined','revoked','expired')),
    created_at timestamptz NOT NULL DEFAULT now(),
    expires_at timestamptz NOT NULL,
    FOREIGN KEY (group_id, invited_by) REFERENCES memberships (group_id, user_id),
    CHECK (invited_by <> user_id),
    CHECK (expires_at > created_at)
);
CREATE UNIQUE INDEX one_pending_personal_invite ON personal_invites (group_id, user_id)
    WHERE status = 'pending';
CREATE INDEX personal_invites_inbox ON personal_invites (user_id, status, expires_at);

CREATE FUNCTION check_inviter() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    PERFORM 1 FROM memberships m
    JOIN users u ON u.id = m.user_id
    WHERE m.group_id = NEW.group_id AND m.user_id = NEW.invited_by
      AND m.status = 'active' AND u.disabled_at IS NULL
    FOR SHARE OF m, u;
    IF NOT FOUND THEN
        RAISE EXCEPTION 'Покана може да изпрати само активен член на групата'
            USING ERRCODE = '23514';
    END IF;
    RETURN NEW;
END;
$$;
CREATE TRIGGER require_active_inviter BEFORE INSERT OR UPDATE OF group_id, invited_by, user_id
    ON personal_invites FOR EACH ROW EXECUTE FUNCTION check_inviter();

-- Копирай default_voice_id, default_target_count и default_source_mode от групата
-- в новото събитие. Следващите промени в групата не променят съществуващите събития.
-- Увеличавай version при редакция.
-- Фиксирай ревизията на модела преди подготовка. Описвай и избора small/full.
CREATE TABLE events (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    group_id uuid NOT NULL,
    created_by uuid NOT NULL,
    title text NOT NULL CHECK (btrim(title) <> ''),
    target_count integer NOT NULL CHECK (target_count BETWEEN 1 AND 200),
    source_mode text NOT NULL CHECK (source_mode IN ('manual','builtin','mixed')),
    version bigint NOT NULL DEFAULT 1 CHECK (version > 0),
    status text NOT NULL DEFAULT 'draft'
        CHECK (status IN ('draft','collecting','preparing','ready','scheduled','open','closed')),
    starts_at timestamptz,
    ends_at timestamptz,
    timezone text NOT NULL DEFAULT 'Europe/Sofia',
    voice_id text NOT NULL REFERENCES voices (id),
    model_revision text NOT NULL CHECK (btrim(model_revision) <> ''),
    speed numeric(4,2) NOT NULL DEFAULT 1.00 CHECK (speed BETWEEN 0.80 AND 1.20),
    melody numeric(4,2) NOT NULL DEFAULT 1.00 CHECK (melody BETWEEN 0.70 AND 1.50),
    audio_mode text NOT NULL DEFAULT 'required' CHECK (audio_mode IN ('required','text_only')),
    created_at timestamptz NOT NULL DEFAULT now(),
    closed_at timestamptz,
    purge_after timestamptz,
    FOREIGN KEY (group_id, created_by) REFERENCES memberships (group_id, user_id),
    UNIQUE (id, group_id),
    CHECK (ends_at IS NULL OR starts_at IS NULL OR ends_at > starts_at),
    CHECK (status <> 'scheduled' OR starts_at IS NOT NULL),
    CHECK ((status = 'closed') = (closed_at IS NOT NULL)),
    CHECK (purge_after IS NULL OR (closed_at IS NOT NULL AND purge_after >= closed_at))
);
CREATE INDEX events_by_group ON events (group_id, status, starts_at);
CREATE INDEX events_scheduled ON events (starts_at) WHERE status = 'scheduled';
CREATE INDEX events_open ON events (ends_at) WHERE status = 'open';
CREATE INDEX events_cleanup ON events (purge_after) WHERE status = 'closed';

CREATE TABLE event_participants (
    event_id uuid NOT NULL,
    user_id uuid NOT NULL,
    group_id uuid NOT NULL,
    PRIMARY KEY (event_id, user_id),
    FOREIGN KEY (event_id, group_id) REFERENCES events (id, group_id) ON DELETE CASCADE,
    FOREIGN KEY (group_id, user_id) REFERENCES memberships (group_id, user_id)
);
CREATE INDEX participation_by_member ON event_participants (group_id, user_id);

-- Нормализирай ключовете с еднаква функция за каталога и ръчно въведените
-- текстове (Unicode NFC, интервали и casefold). Не премахвай използвани
-- записи от каталога. Изключвай ги с active = false.
CREATE TABLE builtin_fortunes (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    display_text text NOT NULL CHECK (btrim(display_text) <> ''),
    spoken_text text NOT NULL CHECK (char_length(btrim(spoken_text)) BETWEEN 1 AND 400),
    normalized_key text NOT NULL UNIQUE CHECK (char_length(normalized_key) BETWEEN 1 AND 500),
    active boolean NOT NULL DEFAULT true
);

-- При попълване от каталога копирай текста за екрана, за прочит и нормализирания
-- ключ в самото събитие. Авторите се запазват към момента на създаване.
CREATE TABLE fortunes (
    event_id uuid NOT NULL,
    id uuid NOT NULL DEFAULT gen_random_uuid(),
    group_id uuid NOT NULL,
    author_id uuid,
    author_username text COLLATE "C" CHECK (author_username ~ '^[a-z]{3}[0-9]{4}$'),
    builtin_id uuid REFERENCES builtin_fortunes (id),
    display_text text NOT NULL CHECK (btrim(display_text) <> ''),
    spoken_text text NOT NULL CHECK (char_length(btrim(spoken_text)) BETWEEN 1 AND 400),
    normalized_key text NOT NULL CHECK (char_length(normalized_key) BETWEEN 1 AND 500),
    content_version bigint NOT NULL DEFAULT 1 CHECK (content_version > 0),
    PRIMARY KEY (event_id, id),
    FOREIGN KEY (event_id, group_id) REFERENCES events (id, group_id) ON DELETE CASCADE,
    FOREIGN KEY (group_id, author_id) REFERENCES memberships (group_id, user_id),
    UNIQUE (event_id, normalized_key),
    UNIQUE (event_id, builtin_id),
    CHECK ((author_id IS NOT NULL AND author_username IS NOT NULL AND builtin_id IS NULL)
        OR (author_id IS NULL AND author_username IS NULL AND builtin_id IS NOT NULL))
);
CREATE INDEX fortunes_by_author ON fortunes (group_id, author_id) WHERE author_id IS NOT NULL;

-- Вземай author_id от сесията. Базата копира username от активния профил.
-- Снимката остава непроменена при бъдеща смяна на username или напускане.
CREATE FUNCTION snapshot_fortune_author() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF TG_OP = 'UPDATE' THEN
        IF (NEW.group_id, NEW.event_id, NEW.author_id, NEW.author_username, NEW.builtin_id)
            IS DISTINCT FROM
           (OLD.group_id, OLD.event_id, OLD.author_id, OLD.author_username, OLD.builtin_id)
        THEN
            RAISE EXCEPTION 'Произходът на късмета е неизменим' USING ERRCODE = '23514';
        END IF;
    ELSIF NEW.author_id IS NOT NULL THEN
        SELECT u.username INTO NEW.author_username
        FROM memberships m JOIN users u ON u.id = m.user_id
        WHERE m.group_id = NEW.group_id AND m.user_id = NEW.author_id
          AND m.status = 'active' AND u.disabled_at IS NULL
        FOR SHARE OF m, u;
        IF NOT FOUND THEN
            RAISE EXCEPTION 'Невалиден автор за тази група' USING ERRCODE = '23514';
        END IF;
    END IF;
    RETURN NEW;
END;
$$;
CREATE TRIGGER fortune_author BEFORE INSERT OR UPDATE ON fortunes
    FOR EACH ROW EXECUTE FUNCTION snapshot_fortune_author();

-- Междуредовите правила са задължение на приложението. Всяко добавяне, редакция,
-- премахване, попълване и публикуване първо заключва events с FOR UPDATE.
-- В collecting активен член може да добавя ръчно при manual/mixed и да променя
-- своите записи. Администратор премахва записи и запълва от каталога при
-- builtin/mixed. Спри при target_count. Няма одобрение. Провери повторно
-- броя при подготовка и публикуване. Трябва да има точно target_count
-- уникални текста и между 1 и target_count избрани активни участници.

-- Използвай READ COMMITTED. Заключи реда в events с FOR UPDATE.
-- След това в отделна заявка провери активното членство, участието и стария
-- резултат. При първо теглене провери часа и статуса, избери свободен текст,
-- запиши реда и потвърди преди отговор. Не извиквай TTS в транзакцията.
-- Изтриването на отделен участник или текст с резултат се блокира от FK.
CREATE TABLE draws (
    event_id uuid NOT NULL REFERENCES events (id) ON DELETE CASCADE,
    user_id uuid NOT NULL,
    fortune_id uuid NOT NULL,
    drawn_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    PRIMARY KEY (event_id, user_id),
    UNIQUE (event_id, fortune_id),
    FOREIGN KEY (event_id, user_id) REFERENCES event_participants (event_id, user_id),
    FOREIGN KEY (event_id, fortune_id) REFERENCES fortunes (event_id, id)
);

-- fingerprint обхваща content_version, spoken_text, voice_id, model_revision,
-- speed, melody, формат и версия на обработката. Преизползвай само при съвпадение.
-- Обектният ключ е частен. Записвай само ключ, без подписан URL или аудио байтове.
CREATE TABLE audio_assets (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    event_id uuid NOT NULL,
    fortune_id uuid NOT NULL,
    fingerprint text NOT NULL CHECK (fingerprint <> ''),
    status text NOT NULL DEFAULT 'pending' CHECK (status IN ('pending','ready','failed','obsolete')),
    object_key text UNIQUE,
    duration_ms integer CHECK (duration_ms > 0),
    created_at timestamptz NOT NULL DEFAULT now(),
    FOREIGN KEY (event_id, fortune_id) REFERENCES fortunes (event_id, id) ON DELETE CASCADE,
    UNIQUE (event_id, fortune_id, fingerprint),
    CHECK (status <> 'ready' OR (object_key IS NOT NULL AND duration_ms IS NOT NULL))
);

-- Създай задачата и audio_assets в една транзакция. При поемане на задача
-- използвай FOR UPDATE SKIP LOCKED, генерирай нов lease_token и потвърди.
-- Името на временния обект включва токена на опита. Финализирай единствено
-- под заключване при същия токен, неизтекъл срок и актуален fingerprint.
-- Почиствай осиротели обекти и преотдавай изтекли задачи до max_attempts.
CREATE TABLE jobs (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    asset_id uuid NOT NULL UNIQUE REFERENCES audio_assets (id) ON DELETE CASCADE,
    status text NOT NULL DEFAULT 'queued'
        CHECK (status IN ('queued','running','succeeded','failed','cancelled')),
    attempts integer NOT NULL DEFAULT 0 CHECK (attempts >= 0),
    max_attempts integer NOT NULL DEFAULT 4 CHECK (max_attempts > 0),
    run_after timestamptz NOT NULL DEFAULT now(),
    lease_token uuid,
    lease_until timestamptz,
    last_error_code text,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    CHECK (attempts <= max_attempts),
    CHECK ((status = 'running') = (lease_token IS NOT NULL)),
    CHECK ((status = 'running') = (lease_until IS NOT NULL))
);
CREATE INDEX jobs_available ON jobs (run_after, id) WHERE status = 'queued';
CREATE INDEX jobs_expired ON jobs (lease_until) WHERE status = 'running';

-- Само код на действието и идентификатори. Без кодове за достъп, имейли,
-- текстове, файлове или връзки между конкретен човек и получения късмет.
CREATE TABLE audit_log (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    group_id uuid NOT NULL REFERENCES groups (id),
    actor_id uuid REFERENCES users (id) ON DELETE SET NULL,
    event_id uuid,
    action text NOT NULL CHECK (action <> ''),
    occurred_at timestamptz NOT NULL DEFAULT now(),
    FOREIGN KEY (event_id, group_id) REFERENCES events (id, group_id)
        ON DELETE SET NULL (event_id)
);
CREATE INDEX audit_by_group ON audit_log (group_id, occurred_at DESC);
CREATE INDEX audit_by_event ON audit_log (event_id, group_id);

-- Почистването на събитие е отделен процес. Спри задачите, изтрий файловете
-- с повторяеми заявки, после изтрий events и зависимите редове.
-- Сроковете за сесии, покани, OTP и журнал са отделни от срока на събитието.

CREATE TABLE rate_limits (
    key bytea PRIMARY KEY,
    hits integer NOT NULL,
    resets_at timestamptz NOT NULL
);
CREATE INDEX rate_expiry ON rate_limits(resets_at);
CREATE INDEX draws_history ON draws(user_id, drawn_at DESC);
