-- The video schema (PRD C4.5; decision 0024: a module's first migration creates its schema).
CREATE SCHEMA video;

-- C-08: media paths are stored relative, never as a URL or an absolute path. Checked per path
-- segment, so a file name such as 'notes..txt' is allowed and only a segment that is exactly '..'
-- is refused. chr(92) is the backslash.
CREATE FUNCTION video.is_relative_path(path text) RETURNS boolean
    LANGUAGE sql IMMUTABLE STRICT
    RETURN path <> ''
        AND left(path, 1) <> '/'
        AND strpos(path, '://') = 0
        AND strpos(path, chr(92)) = 0
        AND NOT ('..' = ANY (string_to_array(path, '/')));
