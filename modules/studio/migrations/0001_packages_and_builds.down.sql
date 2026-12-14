-- Deletes every package, version and build row. Back the schema up first (module README).
-- The stored package and .mbz files are not touched.
ALTER TABLE studio.package DROP CONSTRAINT package_current_version_is_its_own;
DROP TABLE studio.build;
DROP TABLE studio.package_version;
DROP TABLE studio.package;
DROP FUNCTION studio.is_relative_path(text);
DROP SCHEMA studio;
