-- What the account of `studio build` may change (PRD SEC-09; review of #543). A grant on studio.build
-- covers every row, a mentor's builds too. The account writes through this view and deletes through this
-- function instead; both run with the owner's rights and reach only builds the command itself made.
CREATE VIEW studio.cli_build WITH (security_barrier) AS
    SELECT * FROM studio.build
     WHERE requested_by_iss = 'urn:learnops:studio-cli'
       AND requested_by_sub = 'system:studio-cli'
    WITH CHECK OPTION;

CREATE FUNCTION studio.delete_cli_build(build uuid)
    RETURNS TABLE (deleted_path text)
    LANGUAGE sql
    SECURITY DEFINER
    SET search_path = pg_catalog, pg_temp
AS $$
    DELETE FROM studio.build b
     WHERE b.id = delete_cli_build.build
       AND b.requested_by_iss = 'urn:learnops:studio-cli'
       AND b.requested_by_sub = 'system:studio-cli'
       AND b.state IN ('generated', 'failed')
    RETURNING b.mbz_path
$$;

-- PostgreSQL lets everyone call a new function; only the accounts granted below may call this one.
REVOKE ALL ON FUNCTION studio.delete_cli_build(uuid) FROM PUBLIC;
