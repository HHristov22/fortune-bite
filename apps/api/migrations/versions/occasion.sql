ALTER TABLE events
    ADD COLUMN writer_mode text NOT NULL DEFAULT 'self'
        CHECK (writer_mode IN ('self','all','selected')),
    ADD COLUMN writing_host_id uuid,
    ADD FOREIGN KEY (group_id,writing_host_id) REFERENCES memberships (group_id,user_id);

-- NULL writing_host_id means the creator. A host explicitly changing the
-- policy can claim "only me" without modifying the original creator.
CREATE TABLE event_writers (
    event_id uuid NOT NULL,
    group_id uuid NOT NULL,
    user_id uuid NOT NULL,
    PRIMARY KEY (event_id,user_id),
    FOREIGN KEY (event_id,group_id) REFERENCES events (id,group_id) ON DELETE CASCADE,
    FOREIGN KEY (group_id,user_id) REFERENCES memberships (group_id,user_id)
);
CREATE INDEX writers_by_member ON event_writers (group_id,user_id);
