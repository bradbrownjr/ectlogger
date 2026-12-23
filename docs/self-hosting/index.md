---
title: Self-hosting
summary: Running your own ECTLogger instance: installation, deployment behind a reverse proxy, email, logging, and hardening.
kind: Explanation
audience: Server operators
owner: KC1JMH
revised: 2026-12-23
review_by: 2027-09-18
applies_to: ECTLogger, self-hosted
permalink: /docs/self-hosting/
# The retired docs/SELF-HOSTING.md, whose content was folded in here.
redirect_from:
  - /docs/SELF-HOSTING/
  - /docs/SELF-HOSTING.html
---

# Self-hosting

ECTLogger is MIT-licensed and runs on your own hardware. This track is for whoever owns that hardware.

It is a separate track rather than a fifth audience path because it is a separate job. The [administrators](/docs/admins/) path is a browser, a login, and a settings screen. This one is a shell, a service unit, a reverse proxy, and a backup that you have actually tested restoring.

## Should you self-host

**Probably not, if you are a club looking for somewhere to log your Tuesday net.** [app.ectlogger.us](https://app.ectlogger.us) is free, open to anyone with a callsign, maintained, and backed up, and it will stay that way. Self-hosting means the net goes down when your server does, at 7 PM on a Tuesday, with twenty people waiting.

**Worth it if** your group has a policy about where its data lives, you want the instance to survive the public one going away, you are an emergency communications group that needs to run without depending on somebody else's uptime, or you simply want to run your own. All of those are good reasons, and the project is built to be run by other people.

Be honest about the commitment. An instance needs TLS that renews, email that gets delivered rather than filtered, backups, and somebody who notices when it stops.

## What it needs

- **A small Linux server.** The public instance runs on a 1.8 GB VPS. That is enough, but it is not much: it is tight enough that the frontend build gets memory-starved on it, which is why builds happen elsewhere and ship as an artifact. Two gigabytes with swap is a more comfortable floor.
- **Python 3.11 or newer** for the backend, and **Node** to build the frontend.
- **A database.** SQLite by default, and it is a perfectly reasonable answer for a club net. PostgreSQL and MySQL are supported if you already run one.
- **A reverse proxy with TLS.** Caddy on the public instance, and nginx works.
- **Somewhere to send mail from.** ECTLogger's normal login is a magic link in an email, so email delivery is not optional garnish. Budget real time for it.

## Start here

**[Quick start](/docs/QUICKSTART/)** — the shortest path to a running instance, for evaluating it or running it on a LAN.

**[Manual installation](/docs/MANUAL-INSTALLATION/)** — step by step, for understanding what the quick start did.

**[Production deployment](/docs/PRODUCTION-DEPLOYMENT/)** — TLS, a reverse proxy, a service unit, and the things that matter once other people depend on it.

**[Backups](/docs/self-hosting/backups/)** — what a backup holds, what runs the schedule, restoring one, and moving an instance to a new server.

## Configuration

**[Magic link configuration](/docs/MAGIC-LINK-CONFIGURATION/)** — how long a login link stays valid, and why the default is longer than it looks like it should be.

**[Email deliverability](/docs/EMAIL-DELIVERABILITY/)** — SPF, DKIM, DMARC, and the reasons a magic link ends up in somebody's junk folder. The single most common source of "I cannot log in".

**[Logging](/docs/LOGGING/)** — log levels, what gets written where, and what to turn up when something is wrong.

**IP locations** — the activity log and security alerts show an approximate location for each address, from [DB-IP](https://db-ip.com)'s free IP to City Lite database (CC BY 4.0). The server downloads it from `download.db-ip.com` once a month, about 60 MB compressed and 130 MB on disk, into `backend/data/geoip/`. Set `GEOIP_AUTO_DOWNLOAD=false` in `backend/.env` on a server that can't reach the internet and place the `.mmdb` file there yourself, or point `GEOIP_DB_PATH` at it. Without the file, everything works and locations are simply blank. Back up `backend/data/` as usual; the file itself can always be downloaded again.

## Security

**[Passwords and two-factor authentication](/docs/PASSWORD-MFA/)** — the password fallback for when email is down, TOTP enrollment, rate limiting, and recovering an admin account with no working authenticator.

**[Security](/docs/SECURITY/)** — what the application does to protect itself, and what it expects you to do.

**[fail2ban](/docs/FAIL2BAN/)** — banning the addresses that keep trying.

## Upgrading

Deploy by pulling from the repository, not by copying files onto the server. Copying causes drift between what is deployed and what is in version control, and the next deploy silently ships whatever the repository thinks is there. [Production deployment](/docs/PRODUCTION-DEPLOYMENT/) has the procedure, including the part people skip: rebuilding the frontend. A `git pull` alone does not change a single pixel of what users see, because the frontend is a static build.

## Backing it up

ECTLogger backs itself up: the database, every uploaded photo and logo, and both `.env` files, encrypted with a passphrase the server never stores, on a schedule, with copies sent to an SFTP server or S3-compatible storage. `install.sh` offers to set it up; admins manage it in the admin panel.

**[Backups for server operators](/docs/self-hosting/backups/)** covers what is in a backup, what runs the schedule, restoring one, moving an instance to a new server, and setting up an SFTP drop point that an intruder on the application server cannot use against you.

If you already snapshot the whole server or container, set `BACKUP_SCHEDULER=off` and keep doing that; just make sure the snapshot includes `backend/data/` and both `.env` files, not only the database. On SQLite, copy a running database with SQLite's backup call rather than `cp`, which can catch the file halfway through a write:

```bash
python3 -c "import sqlite3; sqlite3.connect('backend/ectlogger.db').backup(sqlite3.connect('$HOME/backups/ectlogger-$(date +%Y%m%d).db'))"
```

Uploaded team files are in every backup. Each team can store 500 MB; set `TEAM_STORAGE_MB` in `backend/.env` to change that, then restart the service.

A backup you have never restored is a hope, not a backup. Use **Check this backup** in the admin panel, or restore one into a scratch directory now and then.

## Moving between environments

`migrate.sh` (and `migrate.ps1` on Windows) rewrites the URLs in your `.env` files when an instance changes address — moving from a LAN IP to a real domain, say. It configures URLs; it does not touch the database schema.

```bash
./migrate.sh --host ect.example.com
```

Database schema changes are separate. After updating, back up the database and run `backend/venv/bin/python backend/scripts/upgrade_db.py`, which brings it up to the code and says so when it is already current. A fresh installation needs nothing: it gets the current schema on first start. An instance last updated before December 2026 first runs the scripts it lacks from `backend/migrations/`, in order, through 111; `upgrade_db.py` stops and says so if any are missing.

## When something is wrong

| What you see | Where to look |
|---|---|
| Nobody can log in; magic links never arrive | [Email deliverability](/docs/EMAIL-DELIVERABILITY/) first, then your SMTP credentials. Gmail needs an App Password, not the account password |
| The service will not start, port already in use | Something else is on 8000 or 3000. `ss -lptn 'sport = :8000'` |
| `Permission denied` running a script | `chmod +x *.sh` |
| The frontend build is killed partway through | Out of memory. Add swap, or build elsewhere and ship the artifact — see [Production deployment](/docs/PRODUCTION-DEPLOYMENT/) |
| A page loads but nothing on it works | The backend is down or unreachable through the proxy. `journalctl -u ectlogger -f` |

The running instance also serves its own API documentation at `/docs` on the backend port, which is the fastest way to confirm the backend is alive and answering.

If none of that gets you there, [open an issue](https://github.com/bradbrownjr/ectlogger/issues) with the relevant lines from `journalctl -u ectlogger`.
