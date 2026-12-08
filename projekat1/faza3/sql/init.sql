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
    PRIMARY KEY (event_date, event_hour, kind)
);