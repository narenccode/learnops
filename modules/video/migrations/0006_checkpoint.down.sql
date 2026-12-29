-- Undo 0006: the checkpoints steps and jobs go first, or narrowing the checks would fail on them.
-- The steps of a checkpoints job go before the job (foreign key). Drafted questions are not
-- kept: a drafted question is never data a mentor approved elsewhere (cues.json is emptied by
-- `video checkpoints <lesson> --remove`, which is the documented undo before running this).
DELETE FROM video.step WHERE name = 'checkpoints';
DELETE FROM video.step WHERE job_id IN (SELECT id FROM video.job WHERE kind = 'checkpoints');
DELETE FROM video.job WHERE kind = 'checkpoints';
ALTER TABLE video.step DROP CONSTRAINT step_name_check;
ALTER TABLE video.step ADD CONSTRAINT step_name_check CHECK (name IN ('validate', 'transcode', 'poster', 'extract_audio', 'transcribe', 'chapters', 'summary', 'slides', 'manifest', 'publish'));
ALTER TABLE video.job DROP CONSTRAINT job_kind_check;
ALTER TABLE video.job ADD CONSTRAINT job_kind_check CHECK (kind IN ('process', 'reprocess', 'bbb_intake', 'bbb_poll'));
DROP TABLE video.checkpoint;
