-- Undo 0009: the order is dropped; later saves overwrite the position as before.
ALTER TABLE video.watch DROP COLUMN position_writer;
ALTER TABLE video.watch DROP COLUMN position_order;
