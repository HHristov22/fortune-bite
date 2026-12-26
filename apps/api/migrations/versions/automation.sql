CREATE TABLE worker_leases (task text PRIMARY KEY, token uuid NOT NULL, expires_at timestamptz NOT NULL);
CREATE TABLE retired_objects (object_key text PRIMARY KEY, queued_at timestamptz NOT NULL DEFAULT now());
CREATE INDEX retired_queue ON retired_objects(queued_at);
ALTER TABLE personal_invites ADD COLUMN finished_at timestamptz;
ALTER TABLE invites ADD COLUMN finished_at timestamptz;
CREATE FUNCTION stamp_invitation() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
 IF TG_TABLE_NAME='invites' THEN
   IF NEW.revoked_at IS NOT NULL OR NEW.uses>=NEW.max_uses THEN NEW.finished_at:=coalesce(NEW.finished_at,now()); END IF;
 ELSIF NEW.status<>'pending' THEN NEW.finished_at:=coalesce(NEW.finished_at,now());
 END IF;
 RETURN NEW;
END $$;
CREATE TRIGGER finish_invite BEFORE UPDATE ON invites FOR EACH ROW EXECUTE FUNCTION stamp_invitation();
CREATE TRIGGER finish_personal BEFORE UPDATE ON personal_invites FOR EACH ROW EXECUTE FUNCTION stamp_invitation();
