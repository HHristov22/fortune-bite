ALTER TABLE draws
    DROP CONSTRAINT draws_pkey,
    ADD COLUMN id uuid NOT NULL DEFAULT gen_random_uuid(),
    ADD COLUMN request_id uuid NOT NULL DEFAULT '00000000-0000-0000-0000-000000000000',
    ADD PRIMARY KEY (id),
    ADD UNIQUE (event_id,user_id,request_id);
