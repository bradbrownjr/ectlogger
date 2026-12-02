#!/usr/bin/env python3
"""Summarize a net-load CSV from sample.sh: median, 95th percentile and peak of
each column while a net was live, plus the five busiest minutes."""
import csv
import statistics
import sys

rows = [r for r in csv.DictReader(open(sys.argv[1])) if r["load1"] and r["live_nets"] not in ("", "0")]
if not rows:
    sys.exit("No samples taken while a net was live.")
for key in ["load1", "cpu_total_pct", "app_cpu_pct_of_core", "app_rss_mb", "mem_avail_mb",
            "ws_conns", "log_lines_60s", "stats_ms", "checkins_ms"]:
    values = sorted(float(r[key]) for r in rows if r[key])
    print(f"{key:20} median {statistics.median(values):>8g}  p95 {values[int(.95 * (len(values) - 1))]:>8g}  "
          f"min {values[0]:>8g}  max {values[-1]:>8g}")
print(f"\n{len(rows)} live samples. Busiest minutes (backend CPU):")
for r in sorted(rows, key=lambda r: -float(r["app_cpu_pct_of_core"] or 0))[:5]:
    print(f"  {r['utc']}Z  backend {r['app_cpu_pct_of_core']}%  total {r['cpu_total_pct']}%  "
          f"conns {r['ws_conns']}  check-ins {r['checkins_total']}  stats {r['stats_ms']} ms")
