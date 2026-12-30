"""Read-only import for the optional FlipLens Apps Script buffer."""
import base64
import gzip
import zlib
import io
import json
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path
from statistics import median
from urllib.request import HTTPRedirectHandler, build_opener

FEED = Path("google/feed.txt")
ARCHIVE = Path("history")
REDIRECT = "https://script.googleusercontent.com/"


class GoogleOnly(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not newurl.startswith(REDIRECT):
            raise ValueError("Unexpected redirect")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def fetch(url):
    if not re.fullmatch(r"https://script\.google\.com/macros/s/[\w-]{15,200}/exec", url):
        raise ValueError("Unexpected Apps Script URL")
    with build_opener(GoogleOnly).open(url, timeout=15) as result:
        return json.loads(result.read(600000))


def decode(data, now):
    if data["version"] != 1 or len(data["samples"]) > 180:
        raise ValueError("Unexpected feed format")
    valid = {}
    for stamp, raw in data["samples"]:
        if type(stamp) is not int or not (now.timestamp() - 86400 < stamp/1000 <= now.timestamp()):
            continue
        if not isinstance(raw, str) or len(raw) > 8800:
            raise ValueError("Invalid snapshot size")
        with gzip.GzipFile(fileobj=io.BytesIO(base64.b64decode(raw, validate=True))) as z:
            rows = json.loads(z.read(50000))
        if not 0 < len(rows) <= 300:
            raise ValueError("Unexpected lot count")
        lots = {}
        for uid, sku, ask, rrp, *extra in rows:
            if len(extra) > 1 or (extra and (type(extra[0]) is not int or
                    not stamp - 86400000 < extra[0] < stamp + 86400000)):
                raise ValueError("Invalid scheduled end")
            if (not re.fullmatch(r"[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}", uid)
                    or not re.fullmatch(r"[A-Z0-9._/-]{3,48}", sku)
                    or not (type(ask) is type(rrp) is int and 0 < ask <= rrp < 100000000)
                    or uid in lots):
                raise ValueError("Invalid catalogue row")
            lots[uid] = dict(auction=uid, sku=sku, price=ask/100, rrp=rrp/100)
            if extra:
                lots[uid]["endMs"] = extra[0]
        t = datetime.fromtimestamp(stamp/1000, timezone.utc).isoformat(timespec="milliseconds")
        valid[t] = dict(time=t, lots=list(lots.values()), event="apps_script")
    return valid


def import_valid(feed, now):
    if not isinstance(feed,dict) or feed.get("version") != 1 or not isinstance(feed.get("samples"),list) or len(feed["samples"]) > 180:
        raise ValueError("Unexpected feed format")
    valid, rejected = {}, 0
    for sample in feed["samples"]:
        try:
            batch = decode({"version":1,"samples":[sample]},now)
            if not batch or any(k in valid and valid[k]!=v for k,v in batch.items()):
                rejected += 1
            else:
                valid.update(batch)
        except (OSError, EOFError, KeyError, ValueError, TypeError, OverflowError, RecursionError, zlib.error):
            rejected += 1
    return valid,rejected


def save(samples, now):
    ARCHIVE.mkdir(exist_ok=True)
    by_day, added = {}, 0
    for stamp, row in samples.items():
        by_day.setdefault(stamp[:10], {})[stamp] = row
    for day, incoming in by_day.items():
        f = ARCHIVE / ("google-" + day + ".jsonl")
        known = {}
        if f.exists():
            for line in f.read_text().splitlines():
                row = json.loads(line)
                known[row["time"]] = row
        fresh = incoming.keys() - known.keys()
        if fresh:
            added += len(fresh)
            known.update({k:incoming[k] for k in fresh})
            tmp = f.with_suffix(".tmp")
            tmp.write_text("".join(json.dumps(known[k], separators=(",",":")) + "\n" for k in sorted(known)))
            tmp.replace(f)
    for f in ARCHIVE.glob("google-????-??-??.jsonl"):
        if f.stem[7:] < (now - timedelta(days=30)).date().isoformat():
            f.unlink()
    return added


def update():
    if not FEED.exists():
        return []
    try:
        feed = fetch(FEED.read_text().strip())
        now = datetime.now(timezone.utc)
        samples,rejected = import_valid(feed, now)
        if not samples:
            return ["> Google backup has no recent samples.", ""]
        added = save(samples, now)
        stamps = [datetime.fromisoformat(k) for k in sorted(samples)]
        intervals = [(b-a).total_seconds()/60 for a,b in zip(stamps, stamps[1:])]
        lag = (now-stamps[-1]).total_seconds()/60
        lines = ["## Google backup", "",
                 f"[First-page archive](history/google-{stamps[-1].date()}.jsonl) · {added} newly imported · "
                 f"{len(samples)} buffered · Latest at {stamps[-1]:%Y-%m-%d %H:%M:%S} UTC", ""]
        if intervals:
            lines += [f"Median interval {median(intervals):.1f} min · Largest gap {max(intervals):.1f} min", ""]
        if rejected:
            lines += [f"> Skipped {rejected} invalid or expired samples. Other samples preserved.", ""]
        if lag > 7:
            lines += [f"> Backup is {lag:.0f} minutes old.", ""]
        return lines
    except (OSError, EOFError, KeyError, ValueError, TypeError, OverflowError, RecursionError) as exc:
        return [f"> Google backup unavailable ({type(exc).__name__}). Previous samples preserved.", ""]

