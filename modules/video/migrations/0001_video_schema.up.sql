-- The video schema (PRD C4.5; decision 0024: a module's first migration creates its schema).
CREATE SCHEMA video;

-- C-08: media paths are stored relative. This is the B6 relative_path rule
-- ($defs/relative_path in contracts/lesson-manifest.v1.schema.json), checked against the same
-- shared vectors (contracts/test-vectors/relative-path.v1.json):
--   no empty, '.' or '..' segment (so not empty, not absolute, no '//' and no trailing '/');
--   no URL scheme or drive letter at the start; no backslash, '?', '#' or '%';
--   no whitespace, and no Unicode 15.0.0 control (Cc) or format (Cf) character.
-- A file name such as 'notes..txt' is allowed. chr(92) is the backslash. Needs a UTF8 database.
CREATE FUNCTION video.is_relative_path(path text) RETURNS boolean
    LANGUAGE sql IMMUTABLE STRICT
    RETURN path <> ''
        AND NOT (string_to_array(path, '/') && ARRAY['', '.', '..'])
        AND path !~ '^[A-Za-z][A-Za-z0-9+.-]*:'
        AND strpos(path, chr(92)) = 0
        AND path !~ '[?#%]'
        -- whitespace
        AND path !~ '[\u0009-\u000D\u001C-\u0020\u0085\u00A0\u1680\u2000-\u200A\u2028-\u2029\u202F\u205F\u3000]'
        -- control characters (Cc)
        AND path !~ '[\u0001-\u001F\u007F-\u009F]'
        -- format characters (Cf)
        AND path !~ '[\u00AD\u0600-\u0605\u061C\u06DD\u070F\u0890-\u0891\u08E2\u180E\u200B-\u200F\u202A-\u202E\u2060-\u2064\u2066-\u206F\uFEFF\uFFF9-\uFFFB\U000110BD\U000110CD\U00013430-\U0001343F\U0001BCA0-\U0001BCA3\U0001D173-\U0001D17A\U000E0001\U000E0020-\U000E007F]';
