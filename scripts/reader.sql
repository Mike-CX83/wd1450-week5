\getenv reader_pwd LAB_READER_PASSWORD
SELECT 'CREATE ROLE labreader LOGIN' WHERE NOT EXISTS (SELECT FROM pg_roles WHERE rolname='labreader') \gexec
ALTER ROLE labreader PASSWORD :'reader_pwd';
REVOKE CREATE ON SCHEMA public FROM PUBLIC;
GRANT CONNECT ON DATABASE cloudlab TO labreader;
GRANT USAGE ON SCHEMA public TO labreader;
GRANT SELECT ON TABLE sample_data TO labreader;
