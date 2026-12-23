-- Стартирай с psql -v ON_ERROR_STOP=1 -f reference/check.sql в тестова БД.
-- Проверява DDL и ограниченията. Едновременните API заявки имат отделни тестове.
\set ON_ERROR_STOP on
BEGIN;
CREATE SCHEMA fortune_bite_check;
SET LOCAL search_path TO fortune_bite_check, public;
\ir schema.sql

DO $checks$
DECLARE
    v_host uuid := gen_random_uuid();
    v_guest uuid := gen_random_uuid();
    v_outsider uuid := gen_random_uuid();
    v_group uuid := gen_random_uuid();
    v_other_group uuid := gen_random_uuid();
    v_event uuid := gen_random_uuid();
    v_other_event uuid := gen_random_uuid();
    v_first uuid := gen_random_uuid();
    v_second uuid := gen_random_uuid();
    v_other uuid := gen_random_uuid();
    v_asset uuid := gen_random_uuid();
    v_builtin uuid := gen_random_uuid();
BEGIN
    INSERT INTO users (id, email, first_name, middle_name, last_name, username) VALUES
        (v_host, 'host@example.invalid', 'Иван', 'Илиев', 'Иванов', 'iii0001'),
        (v_guest, 'guest@example.invalid', 'Яна', 'Петрова', 'Николова', 'ypn0002'),
        (v_outsider, 'other@example.invalid', 'Димо', 'Стоянов', 'Симеонов', 'dss0003');
    BEGIN
        UPDATE users SET username = '@iii0001' WHERE id = v_host;
        RAISE EXCEPTION 'Базата прие @ в username';
    EXCEPTION WHEN check_violation THEN NULL;
    END;
    BEGIN
        UPDATE users SET username = 'iii0001' WHERE id = v_guest;
        RAISE EXCEPTION 'Два профила имат еднакъв username';
    EXCEPTION WHEN unique_violation THEN NULL;
    END;
    INSERT INTO groups (id, name, kind, default_voice_id, default_target_count, default_source_mode) VALUES
        (v_group, 'Първа група', 'family', 'woman2', 2, 'mixed'),
        (v_other_group, 'Втора група', 'friends', 'man3', 1, 'manual');
    INSERT INTO memberships (group_id, user_id, role) VALUES
        (v_group, v_host, 'owner'), (v_other_group, v_outsider, 'owner');
    INSERT INTO personal_invites (group_id, user_id, invited_by, expires_at)
    VALUES (v_group, v_guest, v_host, now() + interval '1 day');
    BEGIN
        INSERT INTO personal_invites (group_id, user_id, invited_by, expires_at)
        VALUES (v_group, v_guest, v_host, now() + interval '1 day');
        RAISE EXCEPTION 'Две чакащи покани за една група и профил';
    EXCEPTION WHEN unique_violation THEN NULL;
    END;
    UPDATE personal_invites SET status = 'accepted' WHERE group_id = v_group AND user_id = v_guest;
    INSERT INTO memberships (group_id, user_id) VALUES (v_group, v_guest);
    UPDATE memberships SET status = 'removed' WHERE group_id = v_group AND user_id = v_guest;
    BEGIN
        INSERT INTO personal_invites (group_id, user_id, invited_by, expires_at)
        VALUES (v_group, v_outsider, v_guest, now() + interval '1 day');
        RAISE EXCEPTION 'Неактивен член изпрати покана';
    EXCEPTION WHEN check_violation THEN NULL;
    END;
    UPDATE memberships SET status = 'active' WHERE group_id = v_group AND user_id = v_guest;
    INSERT INTO personal_invites (group_id, user_id, invited_by, expires_at)
    VALUES (v_group, v_outsider, v_guest, now() + interval '1 day');

    INSERT INTO events (id, group_id, created_by, title, voice_id, model_revision,
                        audio_mode, target_count, source_mode, status)
    SELECT v_event, id, v_host, 'Коледа', default_voice_id, 'test-small',
           'text_only', default_target_count, default_source_mode, 'collecting'
    FROM groups WHERE id = v_group;
    INSERT INTO events (id, group_id, created_by, title, voice_id, model_revision,
                        audio_mode, target_count, source_mode, status)
    VALUES (v_other_event, v_other_group, v_outsider, 'Нова година', 'man3',
            'test-full', 'text_only', 1, 'manual', 'collecting');
    BEGIN
        UPDATE events SET target_count = 201 WHERE id = v_event;
        RAISE EXCEPTION 'Превишен лимит за брой късмети';
    EXCEPTION WHEN check_violation THEN NULL;
    END;
    INSERT INTO event_participants (event_id, user_id, group_id) VALUES
        (v_event, v_host, v_group),
        (v_event, v_guest, v_group),
        (v_other_event, v_outsider, v_other_group);
    INSERT INTO builtin_fortunes (id, display_text, spoken_text, normalized_key)
    VALUES (v_builtin, 'Радост', 'Радост', 'радост');
    BEGIN
        INSERT INTO fortunes (event_id, group_id, author_id, display_text, spoken_text, normalized_key)
        VALUES (v_event, v_group, v_outsider, 'Мир', 'Мир', 'мир');
        RAISE EXCEPTION 'Автор от чужда група';
    EXCEPTION WHEN check_violation THEN NULL;
    END;
    BEGIN
        INSERT INTO fortunes (event_id, group_id, author_id, builtin_id, display_text, spoken_text, normalized_key)
        VALUES (v_event, v_group, v_guest, v_builtin, 'Мир', 'Мир', 'мир');
        RAISE EXCEPTION 'Допуснат късмет и с автор, и от каталога';
    EXCEPTION WHEN check_violation THEN NULL;
    END;
    BEGIN
        INSERT INTO fortunes (event_id, group_id, display_text, spoken_text, normalized_key)
        VALUES (v_event, v_group, 'Мир', 'Мир', 'мир');
        RAISE EXCEPTION 'Допуснат късмет без произход';
    EXCEPTION WHEN check_violation THEN NULL;
    END;
    INSERT INTO fortunes (event_id, id, group_id, author_id, display_text, spoken_text, normalized_key) VALUES
        (v_event, v_first, v_group, v_guest, 'Здраве', 'Здраве', 'здраве'),
        (v_other_event, v_other, v_other_group, v_outsider, 'Успех', 'Успех', 'успех');
    IF (SELECT author_username FROM fortunes WHERE event_id = v_event AND id = v_first)
       IS DISTINCT FROM 'ypn0002' THEN
        RAISE EXCEPTION 'Грешен автор при създаване на късмет';
    END IF;
    BEGIN
        UPDATE fortunes SET author_username = 'iii0001' WHERE event_id = v_event AND id = v_first;
        RAISE EXCEPTION 'Подменен автор';
    EXCEPTION WHEN check_violation THEN NULL;
    END;
    INSERT INTO fortunes (event_id, id, group_id, builtin_id, display_text, spoken_text, normalized_key)
    SELECT v_event, v_second, v_group, id, display_text, spoken_text, normalized_key
    FROM builtin_fortunes WHERE id = v_builtin AND active;
    UPDATE builtin_fortunes SET active = false, display_text = 'Нов текст' WHERE id = v_builtin;
    IF NOT EXISTS (SELECT 1 FROM fortunes WHERE event_id = v_event AND id = v_second
                   AND display_text = 'Радост' AND author_username IS NULL AND author_id IS NULL) THEN
        RAISE EXCEPTION 'Липсва копие на текста от каталога';
    END IF;

    -- Всяка отрицателна проба трябва да предизвика точно очаквания клас грешка.
    BEGIN
        INSERT INTO event_participants (event_id, user_id, group_id)
        VALUES (v_event, v_outsider, v_group);
        RAISE EXCEPTION 'Допуснат е човек без членство в групата';
    EXCEPTION WHEN foreign_key_violation THEN NULL;
    END;
    BEGIN
        INSERT INTO event_participants (event_id, user_id, group_id)
        VALUES (v_event, v_outsider, v_other_group);
        RAISE EXCEPTION 'Празникът е свързан с чужда група';
    EXCEPTION WHEN foreign_key_violation THEN NULL;
    END;

    UPDATE events SET status = 'open', starts_at = now(), ends_at = now() + interval '1 hour' WHERE id IN (v_event, v_other_event);
    PERFORM 1 FROM events WHERE id = v_event FOR UPDATE;
    INSERT INTO draws (event_id, user_id, fortune_id) VALUES (v_event, v_host, v_first);

    BEGIN
        INSERT INTO draws (event_id, user_id, fortune_id) VALUES (v_event, v_host, v_second);
        RAISE EXCEPTION 'Един профил е получил втори късмет на същия празник';
    EXCEPTION WHEN unique_violation THEN NULL;
    END;
    BEGIN
        INSERT INTO draws (event_id, user_id, fortune_id) VALUES (v_event, v_guest, v_first);
        RAISE EXCEPTION 'Един късмет е даден на двама души';
    EXCEPTION WHEN unique_violation THEN NULL;
    END;
    BEGIN
        INSERT INTO draws (event_id, user_id, fortune_id) VALUES (v_event, v_guest, v_other);
        RAISE EXCEPTION 'Раздаден е късмет от чужд празник';
    EXCEPTION WHEN foreign_key_violation THEN NULL;
    END;
    BEGIN
        INSERT INTO draws (event_id, user_id, fortune_id) VALUES (v_event, v_outsider, v_second);
        RAISE EXCEPTION 'Допуснато е теглене от човек извън списъка';
    EXCEPTION WHEN foreign_key_violation THEN NULL;
    END;

    INSERT INTO draws (event_id, user_id, fortune_id) VALUES
        (v_event, v_guest, v_second), (v_other_event, v_outsider, v_other);
    IF (SELECT count(*) FROM draws WHERE event_id = v_event) <> 2
       OR NOT EXISTS (
           SELECT 1 FROM draws d
           JOIN fortunes f ON f.event_id = d.event_id AND f.id = d.fortune_id
           WHERE d.event_id = v_event AND d.user_id = v_host AND f.display_text = 'Здраве'
       ) THEN
        RAISE EXCEPTION 'Липсва или е подменен валиден резултат';
    END IF;

    -- Симулация на останала стара задача за аудио от по-ранна редакция.
    INSERT INTO audio_assets (id, event_id, fortune_id, fingerprint, status)
    VALUES (v_asset, v_event, v_first, 'test-fingerprint', 'obsolete');
    INSERT INTO jobs (asset_id, status) VALUES (v_asset, 'cancelled');
    UPDATE events SET status = 'closed', closed_at = now(), purge_after = now() WHERE id = v_event;
    INSERT INTO audit_log (group_id, actor_id, event_id, action)
    VALUES (v_group, v_host, v_event, 'event.closed');
    DELETE FROM events WHERE id = v_event;
    IF EXISTS (SELECT 1 FROM draws WHERE event_id = v_event)
       OR EXISTS (SELECT 1 FROM fortunes WHERE event_id = v_event)
       OR EXISTS (SELECT 1 FROM event_participants WHERE event_id = v_event)
       OR EXISTS (SELECT 1 FROM audio_assets WHERE id = v_asset)
       OR EXISTS (SELECT 1 FROM jobs WHERE asset_id = v_asset)
       OR NOT EXISTS (SELECT 1 FROM audit_log WHERE group_id = v_group AND event_id IS NULL)
       OR NOT EXISTS (SELECT 1 FROM draws WHERE event_id = v_other_event AND user_id = v_outsider)
    THEN
        RAISE EXCEPTION 'Непълно изчистване или засегната история на друг празник';
    END IF;
END;
$checks$;

ROLLBACK;
\echo 'OK: schema.sql'
