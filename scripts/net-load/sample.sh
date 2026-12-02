#!/usr/bin/env bash
# Light production sampling while a net runs. See README.md in this folder.
#
#   scripts/net-load/sample.sh <net id> [more net ids...]
#
# Once a minute: one SSH call (CPU, memory, connections, backend log lines),
# two small HTTP requests timed from outside, and one read-only database query
# through scripts/prod-db-ro. Writes a CSV beside this script (net-load-<date>.csv)
# and stops 10 minutes after no net is ACTIVE or LOBBY, or after 4 hours.
set -u
[ $# -ge 1 ] || { echo "usage: $0 <net id> [net id...]" >&2; exit 2; }
HERE=$(cd "$(dirname "$0")" && pwd)
REPO=$(cd "$HERE/../.." && pwd)
FIRST=$1
IDS=$(IFS=,; echo "$*")
OUT=${NET_LOAD_OUT:-$HERE/net-load-$(date -u +%Y%m%d-%H%M).csv}
echo "utc,load1,cpu_total_pct,app_cpu_pct_of_core,app_rss_mb,mem_avail_mb,ws_conns,log_lines_60s,stats_ms,checkins_ms,live_nets,checkins_total" > "$OUT"
echo "Writing $OUT" >&2

REMOTE='
read_cpu(){ awk "/^cpu /{print \$2+\$3+\$4+\$5+\$6+\$7+\$8+\$9, \$5+\$6}" /proc/stat; }
app=""
for p in $(pgrep -x uvicorn); do
  [ "$(readlink /proc/$p/cwd 2>/dev/null)" = "/home/ectlogger/ectlogger/backend" ] && app=$p
done
t1=$(read_cpu); a1=$(awk "{print \$14+\$15}" /proc/$app/stat 2>/dev/null)
sleep 2
t2=$(read_cpu); a2=$(awk "{print \$14+\$15}" /proc/$app/stat 2>/dev/null)
set -- $t1; tot1=$1; idle1=$2; set -- $t2; tot2=$1; idle2=$2
dt=$((tot2-tot1)); [ $dt -gt 0 ] || dt=1
cpu=$(( (100*(dt-(idle2-idle1)))/dt ))
appcpu=$(( (100*$(nproc)*(a2-a1))/dt ))
rss=$(awk "/VmRSS/{print int(\$2/1024)}" /proc/$app/status 2>/dev/null)
avail=$(awk "/MemAvailable/{print int(\$2/1024)}" /proc/meminfo)
ws=$(ss -tnH state established "( sport = :8001 )" | wc -l)
logs=$(journalctl -u ectlogger --since "-60 sec" --no-pager -q 2>/dev/null | wc -l)
echo "$(cut -d" " -f1 /proc/loadavg),$cpu,$appcpu,$rss,$avail,$ws,$logs"
'
quiet=0
end=$(( $(date +%s) + 14400 ))
while [ "$(date +%s)" -lt "$end" ]; do
  utc=$(date -u +%H:%M:%S)
  host=$(ssh -o ConnectTimeout=10 ectlogger@app.ectlogger.us "$REMOTE" 2>/dev/null || echo ",,,,,,")
  s_ms=$(curl -s -o /dev/null -w "%{time_total}" --max-time 20 "https://app.ectlogger.us/api/nets/$FIRST/stats" | awk '{printf "%d", $1*1000}')
  c_ms=$(curl -s -o /dev/null -w "%{time_total}" --max-time 20 "https://app.ectlogger.us/api/check-ins/nets/$FIRST/check-ins" | awk '{printf "%d", $1*1000}')
  counts=$("$REPO/scripts/prod-db-ro" "SELECT (SELECT COUNT(*) FROM nets WHERE UPPER(status) IN ('ACTIVE','LOBBY')) || ',' || (SELECT COUNT(*) FROM check_ins WHERE net_id IN ($IDS))" 2>/dev/null | sed -n 2p)
  echo "$utc,$host,$s_ms,$c_ms,$counts" >> "$OUT"
  live=${counts%%,*}
  if [ "${live:-1}" = "0" ]; then quiet=$((quiet+1)); else quiet=0; fi
  [ $quiet -ge 10 ] && break
  sleep 55
done
echo "DONE $OUT"
