# feedfold

Fold a busy feed into **one Atom entry per day**.

A forum feed like V2EX's returns 50 entries at once — about two and a half hours
of traffic. feedfold keeps every entry it has seen, buckets them by local
calendar day, and publishes a single Atom entry per day once that day has ended.
Subscribe to the output instead of the firehose.

## Usage

```bash
python3 -m feedfold serve        # accumulate + serve  http://127.0.0.1:8787/v2ex
python3 -m feedfold render hn    # accumulate once, print one feed to stdout
```

Both read `.feedfold.toml` from the working directory, or `--config PATH`.
`.feedfold.example.toml` is a commented copy of every key.

```toml
interval = 3600                # seconds between source fetches (serve only)
keep_days = 7                  # delete day files older than this
host = "127.0.0.1"
port = 8787

state = "state"                # per-day JSON files, relative to the config
```

Feeds themselves are **built-in presets** in `feedfold/feeds.py` — source URL,
title, bucket and timezone live in code, not in the config. There is no key to
enable them: every preset is served, at `/<site>`, and accumulates into its own
`<state>/<site>/` directory. Today the only preset is `v2ex`; adding one means
adding a `Preset` to `PRESETS`.

## Output

```xml
<feed xmlns="http://www.w3.org/2005/Atom">
  <title>V2EX daily</title>
  <id>urn:feedfold:v2ex</id>
  <link rel="self" href="http://localhost:8787/v2ex" />
  <link rel="alternate" href="https://www.v2ex.com/" />
  <updated>2026-12-17T08:55:16Z</updated>
  <generator>feedfold</generator>
  <entry>
    <id>urn:feedfold:v2ex:2026-12-16</id>
    <title>2026-12-16</title>
    <published>2026-12-15T16:00:00Z</published>
    <updated>2026-12-16T15:58:11Z</updated>
    <link rel="alternate" href="https://www.v2ex.com/" />
    <category term="分享创造" />
    <category term="程序员" />
    …
    <content type="html">&lt;h4&gt;分享创造&lt;/h4&gt;&lt;ol&gt;&lt;li&gt;…
```

Inside the day entry the topics are grouped by the node V2EX writes into the
title as a `[node]` prefix:

- the node becomes an `<h4>` heading and an Atom `<category term="…">`
- each group is an `<ol>`, one `<li>` per topic: link + excerpt (capped at 400
  characters)
- the `[node]` prefix is stripped from the link text; groups appear in the order
  the day was written in, newest topic first, 推广 pinned to the bottom

Some feeds carry no prefix (`feed/rss.xml` labels 2 of 50 entries), so they fall
into a final heading-less list.

## How a day gets folded

The source feed only returns its latest 50 entries — for `index.xml` that is
about **2.5 hours** of topics, so a day cannot be reconstructed at midnight from
one fetch. So each fetch is merged into the day file it belongs to:

```
state/v2ex/2026-12-17.json     ← today, keeps growing
state/v2ex/2026-12-16.json     ← closed, never written again
state/v2ex/2026-12-15.json
```

- `serve` fetches every `interval` seconds in a background thread and merges what
  it sees, deduped by entry id.
- A day is published once it has ended (`day < today` in `timezone`). **Today is
  never in the feed** — the day entry is immutable, written once, never mutated
  in a reader.
- `keep_days` prunes old day files.
- A restart reads the files back; only the current day's earlier hours are
  re-derivable, the disk copy covers them.

Files are written to a temporary name and moved into place, so a reader never
sees a half-written day.

## The V2EX experiment

Three V2EX feeds behave differently, and the difference decides `bucket`:

| Feed | What it is | Entry timestamps |
|---|---|---|
| `https://www.v2ex.com/index.xml` | 最新主题 — 50 latest topics | all 50 land on today → **needs folding** |
| `https://www.v2ex.com/feed/rss.xml` | latest *replies* | `published` spans 2 years → bucket by `updated` |
| `https://www.v2ex.com/feed/tech.xml` | node feed | ~1 entry per day already |

V2EX times are UTC. Day boundaries must be local: `2026-12-16T16:30:00Z` is
`2026-12-17 00:30` in Asia/Shanghai, so `timezone = "Asia/Shanghai"` puts it in
the right day. Without it, posts made before 08:00 CST land on the previous day —
about a third of the day, i.e. a third of your digest is filed wrong.

## Development

```bash
git config core.hooksPath .githooks   # enable the pre-commit hook
uv tool install ruff                  # the hook skips ruff if it is not on PATH
```

The hook runs the test suite, then `ruff check` and `ruff format --check` over
every tracked and untracked `.py` file.
