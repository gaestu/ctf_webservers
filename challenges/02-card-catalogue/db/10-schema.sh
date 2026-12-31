#!/bin/sh
set -eu
psql -v ON_ERROR_STOP=1 -v flag="$FLAG" -v app_password="$DB_APP_PASSWORD" \
  --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" <<'SQL'
CREATE TABLE books (
  id     serial PRIMARY KEY,
  title  text NOT NULL,
  author text NOT NULL,
  year   integer NOT NULL,
  shelf  text NOT NULL
);
INSERT INTO books (title, author, year, shelf) VALUES
  ('Frankenstein', 'Mary Shelley', 1818, 'F-SHE'),
  ('Pride and Prejudice', 'Jane Austen', 1813, 'F-AUS'),
  ('Emma', 'Jane Austen', 1815, 'F-AUS'),
  ('Moby-Dick', 'Herman Melville', 1851, 'F-MEL'),
  ('Jane Eyre', 'Charlotte Bronte', 1847, 'F-BRO'),
  ('Wuthering Heights', 'Emily Bronte', 1847, 'F-BRO'),
  ('Dracula', 'Bram Stoker', 1897, 'F-STO'),
  ('The Time Machine', 'H. G. Wells', 1895, 'S-WEL'),
  ('The War of the Worlds', 'H. G. Wells', 1898, 'S-WEL'),
  ('Walden', 'Henry David Thoreau', 1854, 'N-THO'),
  ('On the Origin of Species', 'Charles Darwin', 1859, 'N-DAR'),
  ('Middlemarch', 'George Eliot', 1871, 'F-ELI');

CREATE SCHEMA closed_stacks;
CREATE TABLE closed_stacks.holdings (
  id     serial PRIMARY KEY,
  item   text NOT NULL,
  remark text NOT NULL
);
INSERT INTO closed_stacks.holdings (item, remark) VALUES
  ('Town charter, 1402', 'Handle with gloves'),
  ('Letters of the founder', 'Box 3 is missing its lid'),
  ('Sealed envelope', :'flag'),
  ('Harbour map, 1688', 'On loan to the museum until spring');

-- The application account can read everything and change nothing, so one
-- participant cannot break the challenge for the others.
CREATE ROLE catalogue LOGIN PASSWORD :'app_password';
ALTER ROLE catalogue SET statement_timeout = '3s';
REVOKE ALL ON DATABASE library FROM PUBLIC;
GRANT CONNECT ON DATABASE library TO catalogue;
GRANT USAGE ON SCHEMA public, closed_stacks TO catalogue;
GRANT SELECT ON ALL TABLES IN SCHEMA public, closed_stacks TO catalogue;
SQL
