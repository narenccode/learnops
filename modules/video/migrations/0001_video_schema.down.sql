-- No CASCADE: this fails while any video table is still there, so it never removes data by surprise.
DROP FUNCTION video.is_relative_path(text);
DROP SCHEMA video;
