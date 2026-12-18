ALTER TABLE mentor_live_answers ADD COLUMN response_pauses JSONB NOT NULL DEFAULT '[]'::jsonb;
