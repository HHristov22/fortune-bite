-- Keep foreign keys valid throughout the switch to GlasLab's public IDs.
INSERT INTO voices (id, label) VALUES
    ('yavor', 'Явор'), ('niki', 'Ники'), ('ivo', 'Иво'),
    ('lora', 'Лора'), ('vera', 'Вера'), ('siyana', 'Сияна');

CREATE TEMPORARY TABLE glaslab_mapping (old_id text PRIMARY KEY, new_id text NOT NULL)
    ON COMMIT DROP;
INSERT INTO glaslab_mapping VALUES
    ('woman', 'lora'), ('woman2', 'vera'), ('woman3', 'siyana'),
    ('man', 'niki'), ('man2', 'ivo'), ('man3', 'yavor');
UPDATE groups SET default_voice_id = new_id
FROM glaslab_mapping WHERE default_voice_id = old_id;
UPDATE events SET voice_id = new_id, version = version + 1,
    model_revision = CASE WHEN audio_mode = 'required' AND status NOT IN ('draft','collecting')
                          THEN 'glaslab-v1' ELSE 'unprepared' END,
    status = CASE WHEN audio_mode = 'required' AND status = 'ready'
                  THEN 'preparing' ELSE status END
FROM glaslab_mapping WHERE voice_id = old_id;
DELETE FROM voices WHERE id IN (SELECT old_id FROM glaslab_mapping);

-- Retain private object keys for the existing retention/purge process.
UPDATE audio_assets SET status = 'obsolete' WHERE status <> 'obsolete';
UPDATE jobs SET status = 'cancelled', lease_token = NULL, lease_until = NULL,
    updated_at = now() WHERE status IN ('queued', 'running');
