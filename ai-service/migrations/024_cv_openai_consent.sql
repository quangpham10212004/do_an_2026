-- Existing opt-ins named the previous provider. Keep them for provenance and
-- require consent specific to OpenAI before sharing a CV with the new provider.
ALTER TABLE cv_documents ADD COLUMN external_ai_provider TEXT;
