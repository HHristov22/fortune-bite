-- Personal copies deliberately survive deletion of the operational event.
ALTER TABLE draws ADD COLUMN hidden_at timestamptz;
CREATE TABLE personal_fortunes (
 draw_id uuid PRIMARY KEY,
 recipient_id uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
 event_id uuid NOT NULL,
 event_title text NOT NULL,
 group_name text NOT NULL,
 display_text text NOT NULL,
 drawn_at timestamptz NOT NULL,
 source text NOT NULL CHECK (source IN ('manual','builtin')),
 author_id uuid REFERENCES users(id) ON DELETE SET NULL
);
CREATE INDEX memories_recipient ON personal_fortunes(recipient_id,drawn_at DESC,draw_id DESC);
CREATE INDEX memories_author ON personal_fortunes(author_id);
CREATE FUNCTION save_personal_fortune() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
 INSERT INTO personal_fortunes
 SELECT NEW.id,NEW.user_id,e.id,e.title,g.name,f.display_text,NEW.drawn_at,
   CASE WHEN f.builtin_id IS NULL THEN 'manual' ELSE 'builtin' END, f.author_id
 FROM events e JOIN groups g ON g.id=e.group_id JOIN fortunes f ON f.event_id=e.id
 WHERE e.id=NEW.event_id AND f.id=NEW.fortune_id;
 IF NOT FOUND THEN RAISE EXCEPTION 'No fortune for draw'; END IF;
 RETURN NEW;
END $$;
CREATE TRIGGER record_memory AFTER INSERT ON draws FOR EACH ROW EXECUTE FUNCTION save_personal_fortune();
CREATE FUNCTION forget_account_memories() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
 DELETE FROM personal_fortunes WHERE recipient_id=NEW.id;
 UPDATE personal_fortunes SET author_id=NULL WHERE author_id=NEW.id;
 RETURN NEW;
END $$;
CREATE TRIGGER forget_memories AFTER UPDATE OF disabled_at ON users
FOR EACH ROW WHEN (OLD.disabled_at IS NULL AND NEW.disabled_at IS NOT NULL)
EXECUTE FUNCTION forget_account_memories();
