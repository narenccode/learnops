-- video.watch.position_order: the order of the save that last set position and layout (FR-X-13). The
-- page sends it with each save, so a save arriving late cannot move the position back. Not personal data.
ALTER TABLE video.watch ADD COLUMN position_order bigint;
-- position_writer: the random name of the page that sent it, which settles two equal orders. It is made
-- anew for each page load and says nothing about the person.
ALTER TABLE video.watch ADD COLUMN position_writer text;
