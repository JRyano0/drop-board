"""Drop Board checker: run once an hour by a scheduled Claude task. Standard library only.

  python3 checker.py check data.json             list new official posts, and say what else is due
  python3 checker.py mail  data.json ID ...      say which of these emails have not been handled yet
  python3 checker.py add   data.json '{...}'     add a drop
  python3 checker.py set   data.json ID '{...}'  change a drop
  python3 checker.py send  data.json             send or queue phone alerts (needs NTFY_TOPIC), and print any email alert

Times are written "2027-01-18 09:00 America/Los_Angeles", or "2027-02-05" for a date with no time.
"""
import hashlib, json, os, re, sys, urllib.request
from datetime import datetime, timedelta, timezone
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

IRISH = ZoneInfo("Europe/Dublin")
ACCOUNTS = ("mtgsecretlair.com", "magic.wizards.com")  # Wizards' own web addresses
FEED = "https://public.api.bsky.app/xrpc/app.bsky.feed.getAuthorFeed?actor={}&limit=50&filter=posts_no_replies"
NTFY = "https://ntfy.sh/"
STORE = "https://secretlair.wizards.com/eu/en"
BOARD = "https://jryano0.github.io/drop-board/"
OFFICIAL = {"bsky.app", "magic.wizards.com", "wpn.wizards.com", "secretlair.wizards.com", "secretlair-support.wizards.com"}
TYPES = ("secret_lair", "sealed", "event", "store")
FIELDS = {"title", "type", "start", "end", "allDay", "timeKnown", "url", "buy", "notes", "soldOut", "hidden"}
MIN, HOUR = timedelta(minutes=1), timedelta(hours=1)
AHEAD = 4 * HOUR  # queue exact-time alerts this far ahead, so a late or missed run does no harm


def now():
    return datetime.now(timezone.utc)


def read_time(value):
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def write_time(moment):
    return moment.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def to_utc(value):
    """Returns (UTC text, whether it is only a date)."""
    if re.fullmatch(r"\d{4}-\d\d-\d\d", value):
        return write_time(datetime.strptime(value, "%Y-%m-%d").replace(tzinfo=IRISH)), True
    if value.endswith("Z"):
        return write_time(read_time(value)), False
    day, clock, zone = value.split()
    return write_time(datetime.strptime(f"{day} {clock}", "%Y-%m-%d %H:%M").replace(tzinfo=ZoneInfo(zone))), False


def clean(new):
    if unknown := set(new) - FIELDS:
        sys.exit(f"Unknown fields: {sorted(unknown)}")
    if "type" in new and new["type"] not in TYPES:
        sys.exit(f"type must be one of {TYPES}")
    links = [new.get("url", "https://")] + [link for _, link in new.get("buy", [])]
    if not all(link.startswith("https://") for link in links):
        sys.exit("Links must start with https://")
    # Links in emails identify the person they were sent to, and this board is public.
    hosts = [urlsplit(link).hostname or "" for link in links]
    if any("?" in link or "#" in link for link in links) or any(h.endswith("wizards.com") and h not in OFFICIAL for h in hosts):
        sys.exit("That looks like a tracking link. Use the plain address of the page, or " + STORE)
    if "url" in new and hosts[0] not in OFFICIAL:
        sys.exit(f"url must be an official page: {sorted(OFFICIAL)}")
    if "start" in new:
        new["start"], new["allDay"] = to_utc(new["start"])
    if new.get("end"):
        new["end"] = to_utc(new["end"])[0]
    return new


def check(data):
    found = []
    for account in ACCOUNTS:
        request = urllib.request.Request(FEED.format(account), headers={"User-Agent": "mtg-drop-board/0.1"})
        with urllib.request.urlopen(request, timeout=30) as reply:
            for item in json.load(reply)["feed"]:
                post = item["post"]
                text = " ".join(post["record"].get("text", "").split())
                if post["author"]["handle"] != account or not text or post["uri"] in data["seen"]:
                    continue  # reposts, picture-only posts and posts already handled
                if now() - read_time(post["indexedAt"]) > timedelta(days=3):
                    continue
                link = f"https://bsky.app/profile/{account}/post/{post['uri'].rsplit('/', 1)[-1]}"
                found.append({"at": post["indexedAt"][:19] + "Z", "text": text, "url": link, "uri": post["uri"]})
    found.sort(key=lambda post: post["at"])
    data["seen"] = (data["seen"] + [post["uri"] for post in found])[-300:]
    fresh = [{key: post[key] for key in ("at", "text", "url")} for post in found]
    lair = [post for post in fresh if "/mtgsecretlair.com/" in post["url"]]
    data["posts"] = (lair[::-1] + data["posts"])[:8]
    cutoff = now() - timedelta(days=45)
    kept = [d for d in data["drops"] if read_time(d.get("end") or d["start"]) > cutoff]
    pruned, data["drops"] = len(kept) < len(data["drops"]), kept

    print(f"NEW POSTS: {len(fresh)}")
    for post in fresh:
        print(f"- {post['at']} {post['url']}\n  {post['text']}")
    print("DROPS ON THE BOARD (UTC):")
    for d in data["drops"]:
        if read_time(d.get("end") or d["start"]) > now() - timedelta(days=2):
            print(f"- {d['id']} | {d['start']} to {d.get('end') or '?'} | {d['type']} | {d['title']}")
    irish = now().astimezone(IRISH)
    daily = irish.hour >= 8 and data["daily"] != str(irish.date())
    if daily:
        data["daily"] = str(irish.date())
    print("DAILY SEARCH DUE:", "yes" if daily else "no")
    if fresh or daily or pruned or now() - read_time(data["checked"]) > 6 * HOUR:
        data["publish"] = True


def mail(data, ids):
    """Prints the ids not seen before. Only a hash is kept, because data.json is public."""
    marks = {i: hashlib.sha256(i.encode()).hexdigest()[:16] for i in ids}
    fresh = [i for i, mark in marks.items() if mark not in data.setdefault("mail", [])]
    data["mail"] = (data["mail"] + [marks[i] for i in fresh])[-200:]
    if fresh:
        data["publish"] = True
    print("NEW EMAILS:", " ".join(fresh) or "none")


def add(data, new):
    new = clean(new)
    if missing := {"title", "type", "start", "url"} - set(new):
        sys.exit(f"Missing: {sorted(missing)}")
    drop = {"id": re.sub(r"[^a-z0-9]+", "-", new["title"].lower()).strip("-")[:50] + "-" + new["start"][:10], "timeKnown": True} | new
    if any(d["id"] == drop["id"] for d in data["drops"]):
        sys.exit(f"{drop['id']} is already on the board. Use set to change it.")
    data["drops"] = sorted(data["drops"] + [drop], key=lambda d: d["start"])
    data["publish"] = True
    print("Added", drop["id"])


def change(data, drop_id, new):
    drop = next((d for d in data["drops"] if d["id"] == drop_id), None) or sys.exit("No drop has that id.")
    drop.update(clean(new))
    data["publish"] = True
    print("Changed", drop_id)


def alerts(d):
    """Yields (key, when to deliver, no use after, title, message, link, priority)."""
    start = read_time(d["start"])
    end = read_time(d["end"]) if d.get("end") else None
    local, clock = start.astimezone(IRISH), f"{start.astimezone(IRISH):%H:%M}"
    day = f"{local:%a} {local.day} {local:%b}"
    link = d["buy"][0][1] if d.get("buy") else STORE if d["type"] == "secret_lair" else d["url"]
    slot = f"{d['id']}:{d['start']}"
    if d.get("allDay"):
        yield f"{d['id']}:new", now(), start, f"New: {d['title']}", f"Out {day}.", d["url"], 2
        before = (local - timedelta(days=1)).replace(hour=10, minute=0)
        yield f"{slot}:day", before, start, f"Tomorrow: {d['title']}", f"Out {day}.", link, 3
        return
    usual = "" if d.get("timeKnown", True) else " (usual time, not confirmed)"
    closes = end or start + 24 * HOUR
    text = f"On sale since {clock}." if now() >= start else f"Opens {day}, {clock} Irish time{usual}."
    if end:
        text += f" Closes {end.astimezone(IRISH):%a %H:%M}."
    yield f"{d['id']}:new", now(), closes, f"New: {d['title']}", text, link, 5 if now() >= start else 4
    if d["type"] == "secret_lair":
        room = start - HOUR
        yield (f"{slot}:queue", room - 15 * MIN, start, f"Get in the queue: {d['title']}",
               f"The waiting room usually opens at {room.astimezone(IRISH):%H:%M}. Be in it before {clock}.", STORE, 5)
    yield f"{slot}:open", start, start + 2 * HOUR, f"Open now: {d['title']}", "The sale has started.", link, 5
    if end and end - start <= timedelta(days=3):
        for hours in (6, 1):
            yield (f"{slot}:end{hours}", end - hours * HOUR, end - 10 * MIN, f"Closing soon: {d['title']}",
                   f"Orders close at {end.astimezone(IRISH):%H:%M}.", link, 4)


def push(title, message, link, priority, when=None):
    body = {"topic": os.environ["NTFY_TOPIC"], "title": title, "message": message, "click": link, "priority": priority}
    if when:
        body["delay"] = str(int(when.timestamp()))
    request = urllib.request.Request(NTFY, json.dumps(body).encode(), {"User-Agent": "mtg-drop-board/0.1"})
    urllib.request.urlopen(request, timeout=30).close()


def email(data):
    """Prints one email covering every alert due by the next hourly run. Email can't be timed, so it goes a little early."""
    done = data.setdefault("mailed", list(data["sent"]))
    due = []
    for d in data["drops"]:
        if d.get("soldOut") or d.get("hidden"):
            continue
        for key, when, until, title, message, link, _ in alerts(d):
            if key in done or key.endswith((":open", ":end1")) or when > now() + HOUR or now() >= until:
                continue
            done.append(key)
            due.append((title, message, link))
    data["mailed"] = done[-400:]
    if due:
        data["publish"] = True
        print("EMAIL NEEDED\nSubject:", due[0][0] + (f" (and {len(due) - 1} more)" if len(due) > 1 else ""))
        print("Body:\n" + "\n\n".join("\n".join(alert) for alert in due) + f"\n\nThe board: {BOARD}\nEND OF EMAIL")


def send(data):
    failed, refused = 0, False
    email(data)
    for d in data["drops"]:
        if d.get("soldOut") or d.get("hidden"):
            continue
        for key, when, until, title, message, link, priority in alerts(d):
            if key in data["sent"] or when > now() + AHEAD or now() >= until:
                continue
            later = when if when > now() + MIN else None
            # An alert just queued for the opening replaces nothing, but a new sale that is already open needs only one.
            if key.endswith(":open") and f"{d['id']}:new" in data.get("justSent", []) and not later:
                data["sent"].append(key)
                continue
            try:
                if refused:
                    raise RuntimeError("not tried")
                push(title, message, link, priority, later)
            except Exception as error:
                failed += 1
                # 429 means ntfy's free limit is used up for now. Respect it: send nothing more until the next run.
                refused = refused or getattr(error, "code", 0) == 429
                at = f"{when.astimezone(IRISH):%H:%M}" if later else "now"
                print(f"NOT SENT, due {at}: {title}. {message} {link}")
                continue
            data["sent"].append(key)
            data.setdefault("justSent", []).append(key)
            data["publish"] = True
            print("Queued for" if later else "Sent", f"{later.astimezone(IRISH):%H:%M}:" if later else "now:", title)
    data["sent"] = data["sent"][-400:]
    data.pop("justSent", None)
    publish = data.pop("publish", False)
    if publish:  # a quiet run leaves data.json exactly as it was, so there is nothing to commit
        data["checked"] = write_time(now())
    print("PUBLISH:", "yes" if publish else "no")
    if failed:
        print(f"BACKUP NEEDED: ntfy did not take {failed} alerts. Put them in your final message.")


def main():
    command, path, *rest = sys.argv[1:]
    with open(path, encoding="utf-8") as file:
        data = json.load(file)
    if command == "check":
        check(data)
    elif command == "mail":
        mail(data, rest)
    elif command == "add":
        add(data, json.loads(rest[0]))
    elif command == "set":
        change(data, rest[0], json.loads(rest[1]))
    elif command == "send":
        send(data)
    else:
        sys.exit(__doc__)
    with open(path, "w", encoding="utf-8") as file:
        json.dump(data, file, ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()
