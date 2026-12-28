-- koliko redova po tabeli i danu
SELECT 'activity_hourly' AS t,
    event_date,
    COUNT(*)
FROM history.activity_hourly
GROUP BY event_date
UNION ALL
SELECT 'lang_daily',
    event_date,
    COUNT(*)
FROM history.lang_daily
GROUP BY event_date
UNION ALL
SELECT 'hashtag_daily',
    event_date,
    COUNT(*)
FROM history.hashtag_daily
GROUP BY event_date
UNION ALL
SELECT 'top_accounts_daily',
    event_date,
    COUNT(*)
FROM history.top_accounts_daily
GROUP BY event_date
UNION ALL
SELECT 'dq_batch_hourly',
    event_date,
    COUNT(*)
FROM history.dq_batch_hourly
GROUP BY event_date
ORDER BY 1,
    2;

-- provera: dq_batch_hourly vs activity_hourly po satu
-- activity broji samo nove (only_new), pa od written oduzmem old
WITH a AS (
    SELECT event_date,
        event_hour,
        split_part(collection, '.', 4) AS kind,
        sum(EVENTS) FILTER (
            WHERE operation <> 'delete'
        ) AS written,
        sum(EVENTS) FILTER (
            WHERE operation = 'delete'
        ) AS deleted
    FROM history.activity_hourly
    GROUP BY 1,
        2,
        3
)
SELECT d.event_date,
    d.event_hour,
    d.kind,
    d.written - d.old AS written_new,
    a.written AS a_written,
    d.deleted,
    a.deleted AS a_deleted,
    d.written - d.old = a.written
    AND d.deleted = a.deleted AS ok
FROM history.dq_batch_hourly d
    LEFT JOIN a USING (event_date, event_hour, kind) -- bez praznih sati (nifi nije radio)
WHERE d.read > 0
ORDER BY 1,
    2,
    3;

-- isto, samo redovi koji se ne slazu (treba 0 redova)
WITH a AS (
    SELECT event_date,
        event_hour,
        split_part(collection, '.', 4) AS kind,
        sum(EVENTS) FILTER (
            WHERE operation <> 'delete'
        ) AS written,
        sum(EVENTS) FILTER (
            WHERE operation = 'delete'
        ) AS deleted
    FROM history.activity_hourly
    GROUP BY 1,
        2,
        3
)
SELECT d.event_date,
    d.event_hour,
    d.kind,
    d.written - d.old AS written_new,
    a.written AS a_written,
    d.deleted,
    a.deleted AS a_deleted
FROM history.dq_batch_hourly d
    LEFT JOIN a USING (event_date, event_hour, kind)
WHERE d.read > 0
    AND NOT (
        d.written - d.old = a.written
        AND d.deleted = a.deleted
    );

-- top 10 hashtagova po danu (po broju autora)
-- row_number po danu, limit bi dao 10 ukupno a ne po danu
SELECT event_date,
    hashtag,
    posts,
    authors
FROM (
        SELECT *,
            row_number() OVER (
                PARTITION BY event_date
                ORDER BY authors DESC
            ) AS rn
        FROM history.hashtag_daily
    ) h
WHERE rn <= 10
ORDER BY event_date,
    authors DESC;

-- broj razlicitih hashtagova i ukupno koriscenja po danu
-- to_char samo za lepsi ispis (1,240,128), vraca tekst
SELECT to_char(COUNT(*), 'FM999G999G999') AS unique_hashtags,
    to_char(sum(posts), 'FM999G999G999') AS total_hst,
    event_date
FROM history.hashtag_daily
GROUP BY event_date;

-- top jezici za 2026-12-21 (ceo dan)
SELECT lang,
    posts
FROM history.lang_daily
WHERE event_date = '2026-12-21'
ORDER BY posts DESC
LIMIT 15;

-- FAZA 4 --
-- live, aktivnost po minutu za poslednjih 10 min
SELECT event_minute,
    COUNT(*) AS row_count,
    sum(EVENTS) AS EVENTS
FROM live.activity_minute
WHERE event_minute > NOW() - INTERVAL '10 minutes'
GROUP BY 1
ORDER BY 1;

-- live, jezici u poslednjem minutu
SELECT *
FROM live.lang_minute
WHERE event_minute = (
        SELECT max(event_minute)
        FROM live.lang_minute
    )
ORDER BY posts DESC
LIMIT 10;

-- live, top hashtagovi u poslednjem punom prozoru od 5 min
SELECT *
FROM live.hashtag_trending
WHERE window_start = (
        SELECT max(window_start) - INTERVAL '4 minutes'
        FROM live.hashtag_trending
    )
ORDER BY authors DESC
LIMIT 10;

-- live, koliko hashtagova i postova ima svaki prozor
SELECT window_start,
    COUNT(*) AS hashtag_count,
    sum(posts) AS posts
FROM live.hashtag_trending
GROUP BY 1
ORDER BY 1;

-- stream, aktivnost po satu iz minuta (sat posle is_old u streamu)
SELECT date_trunc('hour', event_minute) AS event_hour,
    collection,
    operation,
    sum(EVENTS) AS stream_events
FROM live.activity_minute
WHERE event_minute >= '2026-12-21 14:00+00'
    AND event_minute < '2026-12-21 15:00+00'
GROUP BY 1,
    2,
    3
ORDER BY 2,
    3;

-- batch, aktivnost za isti sat iz history
SELECT (event_date + make_interval(hours => event_hour)) AT TIME ZONE 'UTC' AS event_hour,
    collection,
    operation,
    EVENTS AS batch_events
FROM history.activity_hourly
WHERE event_date = '2026-12-21'
    AND event_hour = 14
ORDER BY 2,
    3;

-- stream vs batch po satu
SELECT *
FROM live.stream_vs_batch
ORDER BY event_hour DESC,
    collection,
    operation;

-- dogadjaji po satu za danas
SELECT event_date,
    event_hour,
    sum(EVENTS)
FROM history.activity_hourly
WHERE event_date = current_date
GROUP BY 1,
    2
ORDER BY 2;

-- koliko stream kasni (poslednji minut vs sada)
SELECT max(event_minute),
    NOW()
FROM live.activity_minute;

-- top 10 hashtagova za 2026-12-21 po broju postova
SELECT hashtag,
    posts,
    authors
FROM history.hashtag_daily
WHERE event_date = '2026-12-21'
ORDER BY posts DESC
LIMIT 10;