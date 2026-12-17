# feedfold

Fold a busy feed into **one Atom entry per day**.

A forum feed like V2EX's returns 50 entries at once. feedfold reads that feed,
buckets the entries by local calendar day, and emits a single Atom document
whose one entry per day lists everything posted that day. Subscribe to the
output instead of the firehose.

Stateless by design: no database, no scheduler. It is a pure function
`source feed -> Atom`, so it can be run from cron, wrapped in an HTTP handler,
or piped into a file.

## Usage

```bash
python3 -m feedfold "https://www.v2ex.com/index.xml" --tz Asia/Shanghai
```

```
<?xml version='1.0' encoding='utf-8'?>
<feed xmlns="http://www.w3.org/2005/Atom">
  <title>V2EX daily</title>
  <id>urn:feedfold:v2ex.com</id>
  <link rel="alternate" href="https://www.v2ex.com/" />
  <updated>2026-12-17T08:07:46Z</updated>
  <generator>feedfold</generator>
  <entry>
    <id>urn:feedfold:v2ex.com:2026-12-17</id>
    <title>2026-12-17 · 50 items</title>
    <published>2026-12-16T16:00:00Z</published>
    <updated>2026-12-17T08:07:17Z</updated>
    <link rel="alternate" href="https://www.v2ex.com/" />
    <category term="分享创造" />
    <category term="程序员" />
    <category term="Apple" />
    …
    <content type="html">&lt;h4&gt;分享创造&lt;/h4&gt;&lt;ol&gt;&lt;li&gt;…
```

Inside the day entry the topics are grouped by the node V2EX writes into the title
as a `[node]` prefix:

- the node becomes an `<h4>` heading and an Atom `<category term="…">`
- each group is an `<ol>`, one `<li>` per topic: link + excerpt
- the `[node]` prefix is stripped from the link text; groups appear in the order
  the day was written in, newest topic first, uncategorised topics last

Some feeds carry no prefix (`feed/rss.xml` labels 2 of 50 entries), so they fall
into a final heading-less list.

Options:

| Flag | Default | Meaning |
|---|---|---|
| `--bucket published\|updated` | `published` | which source timestamp decides the day |
| `--tz IANA` | local | timezone for day boundaries |
| `--name` | first source's host, minus `www.` | used in entry ids (`urn:feedfold:<name>:<day>`) |
| `--title` | `<source title> daily` | feed title |
| `--site-link` | first source's link | `rel="alternate"` of the folded feed |
| `--self-link` | *(none)* | add `rel="self"` when serving the feed over HTTP |
| `-o FILE` | stdout | write the Atom document |
| `--serve [PORT]` | *(off)* | serve at `/<name>.xml` instead of printing (default port 8787) |
| `--host` | `127.0.0.1` | address to serve on |
| `--ttl SECONDS` | `300` | reuse a served document this long before refetching the source |

Install as a command: `pip install -e .` gives you `feedfold`.

## Serve it

```bash
python3 -m feedfold https://www.v2ex.com/index.xml --tz Asia/Shanghai --name v2ex --serve 8787
# serving http://127.0.0.1:8787/v2ex.xml
```

Point your reader at that URL. Each request renders the folded feed, cached for
`--ttl` seconds so a reader polling on focus does not hammer the source.

## The V2EX experiment

Three V2EX feeds behave differently, and the difference decides `--bucket`:

| Feed | What it is | Entry timestamps |
|---|---|---|
| `https://www.v2ex.com/index.xml` | 最新主题 — 50 latest topics | all 50 land on today → **needs folding** |
| `https://www.v2ex.com/feed/rss.xml` | latest *replies* | `published` spans 2 years → bucket by `updated` |
| `https://www.v2ex.com/feed/tech.xml` | node feed | ~1 entry per day already |

```bash
# 50 entries today -> 1 Atom entry
python3 -m feedfold https://www.v2ex.com/index.xml --tz Asia/Shanghai

# reply feed: replies happen today to topics opened years ago
python3 -m feedfold https://www.v2ex.com/feed/rss.xml --bucket updated --tz Asia/Shanghai
```

V2EX times are UTC. Day boundaries must be local: `2026-12-16T16:30:00Z` is
`2026-12-17 00:30` in Asia/Shanghai, so `--tz Asia/Shanghai` puts it in the
right day. Without it, posts made before 08:00 CST land on the previous day —
about a third of the day, i.e. a third of your digest is filed wrong.

### Day entries are live

A day's entry keeps the same `<id>` while more topics arrive, and its
`<updated>` advances. Atom readers that honour `updated` replace the entry
in place instead of duplicating it, which is what you want mid-day.

### Known limit

The source feed only exposes its latest 50 entries. A day with more topics
than that loses the ones that scrolled off the top. That is the price of
being stateless; adding a store to accumulate entries over a day is the fix
if the volume ever justifies it.
