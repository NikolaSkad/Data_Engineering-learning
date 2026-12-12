CREATE SCHEMA IF NOT EXISTS history;

-- aktivnost po satu
CREATE TABLE IF NOT EXISTS history.activity_hourly (
    event_date date NOT NULL,
    event_hour smallint NOT NULL,
    collection text NOT NULL,
    operation text NOT NULL,
    EVENTS bigint NOT NULL,
    PRIMARY KEY (event_date, event_hour, collection, operation)
);

-- jezici
CREATE TABLE IF NOT EXISTS history.lang_daily (
    event_date date NOT NULL,
    lang text NOT NULL,
    posts bigint NOT NULL,
    PRIMARY KEY (event_date, lang)
);

-- hashtagovi, authors = broj razlicitih naloga
CREATE TABLE IF NOT EXISTS history.hashtag_daily (
    event_date date NOT NULL,
    hashtag text NOT NULL,
    posts bigint NOT NULL,
    authors bigint NOT NULL,
    PRIMARY KEY (event_date, hashtag)
);

-- najaktivniji nalozi
CREATE TABLE IF NOT EXISTS history.top_accounts_daily (
    event_date date NOT NULL,
    did text NOT NULL,
    EVENTS bigint NOT NULL,
    PRIMARY KEY (event_date, did)
);

-- kvalitet, iz delta/quality
CREATE TABLE IF NOT EXISTS history.dq_batch_hourly (
    event_date date NOT NULL,
    event_hour smallint NOT NULL,
    kind text NOT NULL,
    READ bigint NOT NULL,
    incomplete bigint NOT NULL,
    duplicates bigint NOT NULL,
    clean bigint NOT NULL,
    written bigint NOT NULL,
    deleted bigint NOT NULL,
    old bigint NOT NULL DEFAULT 0, -- stari zapisi (is_old), ne broje se u agregacijama
    PRIMARY KEY (event_date, event_hour, kind)
);
-- za bazu napravljenu pre kolone old
ALTER TABLE history.dq_batch_hourly ADD COLUMN IF NOT EXISTS old bigint NOT NULL DEFAULT 0;

-- faza 4, brojke iz streaming-a
CREATE SCHEMA IF NOT EXISTS live;

-- aktivnost po minutu, isti minut stize vise puta pa se radi upsert po kljucu
CREATE TABLE IF NOT EXISTS live.activity_minute (
    event_minute timestamptz NOT NULL,
    collection text NOT NULL,
    operation text NOT NULL,
    events bigint NOT NULL,
    PRIMARY KEY (event_minute, collection, operation)
);

-- trending hashtagovi, klizni prozor 5 min koji se pomera svaki minut
-- authors je priblizan broj razlicitih naloga (approx_count_distinct)
CREATE TABLE IF NOT EXISTS live.hashtag_trending (
    window_start timestamptz NOT NULL,
    hashtag text NOT NULL,
    posts bigint NOT NULL,
    authors bigint NOT NULL,
    PRIMARY KEY (window_start, hashtag)
);

-- jezici novih postova po minutu
CREATE TABLE IF NOT EXISTS live.lang_minute (
    event_minute timestamptz NOT NULL,
    lang text NOT NULL,
    posts bigint NOT NULL,
    PRIMARY KEY (event_minute, lang)
);

-- stream vs batch za isti sat, razlika i procenat
-- join zadrzi samo sate koje imaju obe strane
CREATE OR REPLACE VIEW live.stream_vs_batch AS
WITH s AS (
    SELECT
        date_trunc('hour', event_minute) AS event_hour,
        collection,
        operation,
        sum(events) AS stream_events
    FROM live.activity_minute
    GROUP BY 1, 2, 3
),

b AS (
    SELECT
        (event_date + make_interval(hours => event_hour)) AT TIME ZONE 'UTC' AS event_hour,
        collection,
        operation,
        events AS batch_events
    FROM history.activity_hourly
)

SELECT
    event_hour,
    collection,
    operation,
    stream_events,
    batch_events,
    stream_events - batch_events AS diff,
    round(100.0 * (stream_events - batch_events) / batch_events, 1) AS diff_pct
FROM s
INNER JOIN b USING (event_hour, collection, operation);


-- METABASE

-- korisnik za metabase, sme samo da cita history i live
-- lozinka se postavlja posebno iz .env, nije ovde
DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'metabase_ro') THEN
        CREATE ROLE metabase_ro LOGIN;
    END IF;
END
$$;

GRANT CONNECT ON DATABASE bluesky TO metabase_ro;
GRANT USAGE ON SCHEMA history, live TO metabase_ro;
GRANT SELECT ON ALL TABLES IN SCHEMA history, live TO metabase_ro;
-- i tabele koje se naprave kasnije
ALTER DEFAULT PRIVILEGES IN SCHEMA history, live GRANT SELECT ON TABLES TO metabase_ro;
