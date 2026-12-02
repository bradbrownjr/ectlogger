# Big-net load test

Brad has noticed the app slowing down when one net gets a lot of check-ins. This is
the plan for finding out why on the next big net, before paying for a bigger server.
To start it, ask the agent: "run the big-net load test on net <id>".

## Which net

The two regular nets big enough to show it, from production's history (2026-12-01):

| Net | When (Eastern) | Check-ins per net |
|---|---|---|
| UFB New England Weekly Net (schedule 13) | Sundays 7:30 PM | 27 on average, 40 at most |
| ME Dirigo Net (schedule 3) | Sundays 10:00 AM | 17 on average, 24 at most |

UFB is the better test. The biggest nets so far were one-off exercises: the WSSM SET
(net 137, 74 check-ins) and the GYX SKYWARN exercise (net 15, 67). A drill or
activation like those is the best test of all, if one comes up.

## What we already know

**The small-net baseline (2026-12-01, nets 232 and 233, 8 and 21 check-ins, up to 29
connections).** The backend used 1% of a CPU core most minutes and 26% at its busiest.
The whole server (2 cores) peaked at 17%. Free memory never dropped below 952 MB of
1.9 GB, and requests answered in 190 to 270 ms from outside, most of it network.

**The likeliest suspect is already fixed.** Production ran with `APP_ENV=development`
until 2026-12-01 21:49 UTC, which made SQLAlchemy log every SQL statement with its
parameters (`backend/app/database.py`, `echo=True`). During UFB net 220 (2026-11-30,
38 check-ins) the backend wrote 334,290 log lines in 80 minutes, about 4,200 a minute,
175,000 of them SQL. The same window during the 2026-12-01 nets, after the change,
wrote 7,654. The single backend process does that logging itself, between answering
requests and sending live updates, so heavy logging during a busy net would slow
everything at once. If the next UFB net feels normal, this was probably it.

## The three possible causes, and what each looks like

| Cause | What the samples show |
|---|---|
| Log volume (fixed 2026-12-01) | Backend CPU follows `log_lines_60s`. It should now stay in the hundreds a minute, not thousands |
| The server is too small | Backend CPU near 100% of one core for minutes at a time, or free memory under 300 MB |
| The browser | Server numbers stay low and response times flat, while the page still feels slow |

The backend is one uvicorn process, so it can only use one of the two cores. If it is
CPU-bound, a bigger server helps less than finding the slow request. Adding worker
processes is not simple, because live updates (`ConnectionManager` in `main.py`) live
inside that one process.

## On the night

1. **Before the net**, the agent starts the sampler from the repo root:
   `scripts/net-load/sample.sh <net id>` (several ids if nets overlap). It adds one
   SSH call, two small requests and one read-only query a minute, less than a single
   viewer's browser. It stops by itself 10 minutes after the last net closes.
2. **During the net**, Brad notes the clock time whenever the page feels slow and what
   was happening (a burst of check-ins, scrolling the list, the map open, chat). The
   times matter most: they line up with the samples.
3. **Right away** the agent reports any minute where backend CPU passes 70%, free
   memory drops under 250 MB, or a request takes over 2 seconds. Otherwise it reports
   every 10 minutes.

## Afterwards

1. `scripts/net-load/summarize.py scripts/net-load/net-load-<date>.csv` gives the
   median, 95th percentile and peak of each column and the busiest minutes.
2. Line Brad's slow moments up with the samples and read the table above.
3. If the server numbers stay low, test the browser: on beta, open a copy of net 137,
   add its 74 check-ins at the pace they came in, and record how long the page takes to
   redraw after each one (headless Chrome, its long-task timings). That points at the
   part of the page (check-in list, map, statistics) doing the work.
4. Write the result into this file under "What we already know".

The CSVs (`net-load-*.csv`) stay out of git.
