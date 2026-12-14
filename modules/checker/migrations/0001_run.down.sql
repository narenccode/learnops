-- Deletes every stored run. Take a backup first: pg_dump --schema=checker
DROP TABLE checker.run;
DROP SCHEMA checker;
