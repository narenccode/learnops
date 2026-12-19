-- Deletes every model and speech call record. Back the table up first (README).
DROP TABLE shared.model_calls;
DROP FUNCTION shared.refuse_model_call_update();
