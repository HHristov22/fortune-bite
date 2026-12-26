ALTER TABLE voices ADD COLUMN last_seen_at timestamptz;
ALTER TABLE builtin_fortunes ALTER COLUMN spoken_text DROP NOT NULL;
ALTER TABLE fortunes ALTER COLUMN spoken_text DROP NOT NULL;
UPDATE builtin_fortunes SET spoken_text=NULL WHERE spoken_text=display_text;
UPDATE fortunes SET spoken_text=NULL WHERE spoken_text=display_text;
CREATE FUNCTION compact_reading() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
 NEW.spoken_text := nullif(NEW.spoken_text,NEW.display_text);
 RETURN NEW;
END $$;
CREATE TRIGGER compact_fortune BEFORE INSERT OR UPDATE OF display_text,spoken_text ON fortunes
FOR EACH ROW EXECUTE FUNCTION compact_reading();
CREATE TRIGGER compact_builtin BEFORE INSERT OR UPDATE OF display_text,spoken_text ON builtin_fortunes
FOR EACH ROW EXECUTE FUNCTION compact_reading();

DO $$
BEGIN
 IF EXISTS(SELECT FROM events WHERE speed<>1 OR melody<>1) THEN
   RAISE EXCEPTION 'Non-default speech profiles require explicit migration';
 END IF;
END $$;
ALTER TABLE events DROP COLUMN speed, DROP COLUMN melody;

ALTER TABLE audio_assets ADD COLUMN obsolete_at timestamptz;
UPDATE audio_assets SET obsolete_at=now() WHERE status='obsolete';
CREATE FUNCTION mark_obsolete() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
 IF NEW.status='obsolete' THEN NEW.obsolete_at:=coalesce(NEW.obsolete_at,now());
 ELSE NEW.obsolete_at:=NULL; END IF;
 RETURN NEW;
END $$;
CREATE TRIGGER mark_obsolete BEFORE UPDATE OF status ON audio_assets
FOR EACH ROW EXECUTE FUNCTION mark_obsolete();
CREATE INDEX obsolete_expiry ON audio_assets(obsolete_at) WHERE status='obsolete';
CREATE INDEX completed_jobs ON jobs(updated_at) WHERE status IN ('succeeded','cancelled');
CREATE INDEX audit_expiry ON audit_log(occurred_at);
CREATE TABLE maintenance_runs (task text PRIMARY KEY, completed_at timestamptz NOT NULL, summary jsonb NOT NULL);
