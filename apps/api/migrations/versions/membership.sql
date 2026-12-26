-- Existing recipients may have left since drawing. Keep their membership FK
-- and only require active status when assigning a new portion.
ALTER TABLE draws ADD COLUMN group_id uuid;
UPDATE draws d SET group_id=e.group_id FROM events e WHERE e.id=d.event_id;
ALTER TABLE draws
    ALTER COLUMN group_id SET NOT NULL,
    ADD CONSTRAINT draw_group_event FOREIGN KEY(event_id,group_id)
      REFERENCES events(id,group_id) ON DELETE CASCADE,
    ADD CONSTRAINT draw_group_member FOREIGN KEY(group_id,user_id)
      REFERENCES memberships(group_id,user_id),
    DROP CONSTRAINT draws_event_id_fkey,
    DROP CONSTRAINT draws_event_id_user_id_fkey;
CREATE INDEX draws_group_member ON draws(group_id,user_id);
CREATE FUNCTION require_drawing_member() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE actual_group uuid;
BEGIN
    SELECT e.group_id INTO actual_group
    FROM events e JOIN groups g ON g.id=e.group_id
    JOIN memberships m ON m.group_id=g.id AND m.user_id=NEW.user_id
    JOIN users u ON u.id=m.user_id
    WHERE e.id=NEW.event_id AND g.archived_at IS NULL
      AND m.status='active' AND u.disabled_at IS NULL
    FOR SHARE OF g,m,u;
    IF NOT FOUND OR (NEW.group_id IS NOT NULL AND NEW.group_id<>actual_group) THEN
        RAISE EXCEPTION 'Invalid group membership' USING ERRCODE='23514';
    END IF;
    NEW.group_id:=actual_group;
    RETURN NEW;
END $$;
CREATE TRIGGER draw_active_member BEFORE INSERT OR UPDATE OF group_id,event_id,user_id
    ON draws FOR EACH ROW EXECUTE FUNCTION require_drawing_member();
DROP TABLE event_participants;

-- The history copy is independent of the lifetime of the event. An anonymized
-- author must not acquire a new link to a recipient after closure.
UPDATE personal_fortunes p SET author_id=NULL FROM users u
WHERE u.id=p.author_id AND u.disabled_at IS NOT NULL;
CREATE OR REPLACE FUNCTION save_personal_fortune() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
 INSERT INTO personal_fortunes(draw_id,recipient_id,event_id,event_title,group_name,display_text,drawn_at,source,author_id)
 SELECT NEW.id,NEW.user_id,e.id,e.title,g.name,f.display_text,NEW.drawn_at,
   CASE WHEN f.builtin_id IS NULL THEN 'manual' ELSE 'builtin' END,
   CASE WHEN f.author_username IS NOT NULL THEN f.author_id END
 FROM events e JOIN groups g ON g.id=e.group_id JOIN fortunes f ON f.event_id=e.id
 WHERE e.id=NEW.event_id AND f.id=NEW.fortune_id;
 IF NOT FOUND THEN RAISE EXCEPTION 'No fortune for draw'; END IF;
 RETURN NEW;
END $$;
DELETE FROM event_writers w USING memberships m
WHERE (m.group_id,m.user_id)=(w.group_id,w.user_id) AND m.status='removed';
