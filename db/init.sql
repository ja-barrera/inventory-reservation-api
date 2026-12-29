REVOKE ALL ON DATABASE inventory FROM PUBLIC;
REVOKE ALL ON SCHEMA public FROM PUBLIC;
DO $roles$
BEGIN
    EXECUTE format('CREATE ROLE migrator LOGIN PASSWORD %L', trim(pg_read_file('/run/secrets/migrator')));
    EXECUTE format('CREATE ROLE runtime LOGIN PASSWORD %L', trim(pg_read_file('/run/secrets/runtime')));
END
$roles$;
GRANT CONNECT ON DATABASE inventory TO migrator, runtime;
GRANT USAGE, CREATE ON SCHEMA public TO migrator;
GRANT USAGE ON SCHEMA public TO runtime;
