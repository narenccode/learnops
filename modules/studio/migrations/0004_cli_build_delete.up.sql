-- `studio build --undo` (PRD SEC-09; review of #543). A DELETE grant on studio.build would let the
-- command's account delete any build, a mentor's too. The account gets this function instead: it runs with
-- the owner's rights and deletes only a finished build that the command itself made.
CREATE FUNCTION studio.delete_cli_build(build uuid)
    RETURNS TABLE (deleted_path text)
    LANGUAGE sql
    SECURITY DEFINER
    SET search_path = pg_catalog, pg_temp
AS $$
    DELETE FROM studio.build b
     WHERE b.id = delete_cli_build.build
       AND b.requested_by_iss = 'urn:learnops:studio-cli'
       AND b.state IN ('generated', 'failed')
    RETURNING b.mbz_path
$$;

-- PostgreSQL lets everyone call a new function; only the accounts granted below may call this one.
REVOKE ALL ON FUNCTION studio.delete_cli_build(uuid) FROM PUBLIC;
