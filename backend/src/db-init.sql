CREATE TABLE IF NOT EXISTS sample_data (
  id integer PRIMARY KEY,
  name text NOT NULL,
  description text NOT NULL
);
INSERT INTO sample_data (id,name,description) VALUES
 (1,'Frontend','React renders records returned by the API.'),
 (2,'Backend','Express handles same-origin HTTP requests.'),
 (3,'Database','PostgreSQL stores these sample records.')
ON CONFLICT (id) DO NOTHING;
