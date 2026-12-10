-- koliko redova po tabeli i danu
SELECT 'activity_hourly' AS t, event_date, count(*) FROM history.activity_hourly GROUP BY event_date
UNION ALL SELECT 'lang_daily', event_date, count(*) FROM history.lang_daily GROUP BY event_date
UNION ALL SELECT 'hashtag_daily', event_date, count(*) FROM history.hashtag_daily GROUP BY event_date
UNION ALL SELECT 'top_accounts_daily', event_date, count(*) FROM history.top_accounts_daily GROUP BY event_date
UNION ALL SELECT 'dq_batch_hourly', event_date, count(*) FROM history.dq_batch_hourly GROUP BY event_date
ORDER BY 1, 2;


-- provera: dq_batch_hourly vs activity_hourly po satu
WITH a AS (
    SELECT event_date, event_hour, split_part(collection, '.', 4) AS kind,
        sum(events) FILTER (WHERE operation <> 'delete') AS written,
        sum(events) FILTER (WHERE operation = 'delete') AS deleted
    FROM history.activity_hourly
    GROUP BY 1, 2, 3
)
SELECT d.event_date, d.event_hour, d.kind,
    d.written, a.written AS a_written,
    d.deleted, a.deleted AS a_deleted,
    d.written = a.written AND d.deleted = a.deleted AS ok
FROM history.dq_batch_hourly d
LEFT JOIN a USING (event_date, event_hour, kind)
ORDER BY 1, 2, 3;


-- isto, samo redovi koji se ne slazu (treba 0 redova)
WITH a AS (
    SELECT event_date, event_hour, split_part(collection, '.', 4) AS kind,
        sum(events) FILTER (WHERE operation <> 'delete') AS written,
        sum(events) FILTER (WHERE operation = 'delete') AS deleted
    FROM history.activity_hourly
    GROUP BY 1, 2, 3
)
SELECT d.event_date, d.event_hour, d.kind, d.written, a.written AS a_written, d.deleted, a.deleted AS a_deleted
FROM history.dq_batch_hourly d
LEFT JOIN a USING (event_date, event_hour, kind)
WHERE NOT (d.written = a.written AND d.deleted = a.deleted);


-- top 10 hashtagova po danu (po broju autora)
SELECT event_date, hashtag, posts, authors
FROM history.hashtag_daily
ORDER BY event_date, authors DESC
LIMIT 30;


-- top jezici za 2026-12-08
SELECT lang, posts FROM history.lang_daily
WHERE event_date = '2026-12-08'
ORDER BY posts DESC LIMIT 15;


-- live, aktivnost po minutu za poslednjih 10 min
SELECT event_minute, count(*) AS row_count, sum(events) AS events
FROM live.activity_minute
WHERE event_minute > now() - interval '10 minutes'
GROUP BY 1
ORDER BY 1;


-- live, jezici u poslednjem minutu
SELECT *
FROM live.lang_minute
WHERE event_minute = (SELECT max(event_minute) FROM live.lang_minute)
ORDER BY posts DESC
LIMIT 10;


-- live, top hashtagovi u poslednjem punom prozoru od 5 min
SELECT *
FROM live.hashtag_trending
WHERE window_start = (SELECT max(window_start) - interval '4 minutes' FROM live.hashtag_trending)
ORDER BY authors DESC
LIMIT 10;


-- live, koliko hashtagova i postova ima svaki prozor
SELECT window_start, count(*) AS hashtag_count, sum(posts) AS posts
FROM live.hashtag_trending
GROUP BY 1
ORDER BY 1;


-- stream, aktivnost po satu iz minuta
SELECT
    date_trunc('hour', event_minute) AS event_hour,
    collection,
    operation,
    sum(events) AS stream_events
FROM live.activity_minute
WHERE event_minute >= '2026-12-10 20:00+00' AND event_minute < '2026-12-10 21:00+00'
GROUP BY 1, 2, 3
ORDER BY 2, 3;


-- batch, aktivnost za isti sat iz history
SELECT
    (event_date + make_interval(hours => event_hour)) AT TIME ZONE 'UTC' AS event_hour,
    collection,
    operation,
    events AS batch_events
FROM history.activity_hourly
WHERE event_date = '2026-12-10' AND event_hour = 20
ORDER BY 2, 3;


-- stream vs batch po satu
SELECT *
FROM live.stream_vs_batch
ORDER BY event_hour DESC, collection, operation;
