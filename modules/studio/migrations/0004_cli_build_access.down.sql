-- Undo 0004: `studio build` cannot write or undo a build with its own account; no row changes.
DROP FUNCTION studio.delete_cli_build(uuid);
DROP VIEW studio.cli_build;
