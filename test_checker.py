import json
import urllib.error
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

import checker

PAGE = Path(__file__).parent
UTC = timezone.utc


def blank():
    return {"checked": "2027-01-01T00:00:00Z", "daily": "", "drops": [], "posts": [], "seen": [], "sent": []}


@pytest.fixture
def run(monkeypatch):
    """Send alerts as if it were `moment`, and return (title, delivery time or None)."""
    out = []
    monkeypatch.setattr(checker, "push", lambda title, message, link, priority, when=None: out.append((title, when)))

    def at(data, moment):
        out.clear()
        monkeypatch.setattr(checker, "now", lambda: moment)
        checker.send(data)
        return list(out)
    return at


def sale(data, **extra):
    checker.add(data, {"title": "Winter Superdrop", "type": "secret_lair", "start": "2027-01-18 09:00 America/Los_Angeles",
                       "url": "https://bsky.app/x"} | extra)


def test_sale_alerts_are_queued_for_the_exact_minute(run):
    data = blank()
    sale(data)
    assert data["drops"][0]["start"] == "2027-01-18T17:00:00Z"
    assert run(data, datetime(2027, 1, 10, 12, 10, tzinfo=UTC)) == [("New: Winter Superdrop", None)]
    assert run(data, datetime(2027, 1, 10, 13, 10, tzinfo=UTC)) == []
    day = datetime(2027, 1, 18, tzinfo=UTC)
    assert run(data, day.replace(hour=12, minute=10)) == [("Get in the queue: Winter Superdrop", day.replace(hour=15, minute=45))]
    assert run(data, day.replace(hour=13, minute=10)) == [("Open now: Winter Superdrop", day.replace(hour=17))]
    assert run(data, day.replace(hour=14, minute=10)) == []


def test_surprise_24_hour_sale(run):
    data, opened = blank(), datetime(2027, 3, 3, 17, tzinfo=UTC)
    sale(data, start="2027-03-03T17:00:00Z", end="2027-03-04T17:00:00Z")
    assert run(data, opened + timedelta(minutes=10)) == [("New: Winter Superdrop", None)]  # one alert, not two
    found = [run(data, opened + timedelta(hours=h, minutes=10)) for h in range(1, 26)]
    assert [x for hour in found for x in hour] == [
        ("Closing soon: Winter Superdrop", opened + timedelta(hours=18)), ("Closing soon: Winter Superdrop", opened + timedelta(hours=23))]


def test_missed_runs_still_alert_and_old_news_does_not(run):
    data = blank()
    sale(data)
    data["sent"] = [f"{data['drops'][0]['id']}:new"]
    assert run(data, datetime(2027, 1, 18, 16, 40, tzinfo=UTC)) == [
        ("Get in the queue: Winter Superdrop", None), ("Open now: Winter Superdrop", datetime(2027, 1, 18, 17, tzinfo=UTC))]
    late = blank()
    sale(late)
    assert run(late, datetime(2027, 1, 25, tzinfo=UTC)) == []


def test_a_failed_alert_is_tried_again(monkeypatch):
    data = blank()
    sale(data)
    monkeypatch.setattr(checker, "now", lambda: datetime(2027, 1, 10, tzinfo=UTC))
    monkeypatch.setattr(checker, "push", lambda *a: 1 / 0)
    checker.send(data)
    assert data["sent"] == []


def test_release_day_and_sold_out(run):
    data = blank()
    checker.add(data, {"title": "Kamigawa", "type": "sealed", "start": "2027-06-04", "url": "https://magic.wizards.com/x"})
    data["sent"] = [f"{data['drops'][0]['id']}:new"]
    assert run(data, datetime(2027, 6, 3, 6, 10, tzinfo=UTC)) == [("Tomorrow: Kamigawa", datetime(2027, 6, 3, 9, tzinfo=UTC))]
    data["sent"] = []
    checker.change(data, data["drops"][0]["id"], {"soldOut": True})
    assert run(data, datetime(2027, 6, 3, 6, 10, tzinfo=UTC)) == []


@pytest.mark.parametrize("bad", [{"url": "javascript:alert(1)"}, {"type": "nonsense"}, {"buy": [["Shop", "http://x"]]}, {"html": "x"},
                                 {"url": "https://click.e.wizards.com/abc"}, {"url": "https://secretlair.wizards.com/eu/en?u=me"},
                                 {"url": "https://mtgdrops.com/x"}, {"buy": [["Shop", "https://click.wizards.com/abc"]]}])
def test_bad_entries_are_refused(bad):
    data = blank()
    with pytest.raises(SystemExit):
        sale(data, **bad)
    assert data["drops"] == []


def test_starting_data_is_complete():
    data = json.loads((PAGE / "data.json").read_text(encoding="utf-8"))
    assert all(d["url"].startswith("https://") and d["type"] in checker.TYPES for d in data["drops"])


def test_when_ntfy_refuses_nothing_more_is_sent_until_the_next_run(monkeypatch, capsys):
    data, tries = blank(), []
    sale(data)
    sale(data, title="Second")

    def full(*args):
        tries.append(args[0])
        raise urllib.error.HTTPError("", 429, "", {}, None)

    monkeypatch.setattr(checker, "now", lambda: datetime(2027, 1, 10, tzinfo=UTC))
    monkeypatch.setattr(checker, "push", full)
    checker.send(data)
    assert len(tries) == 1 and data["sent"] == []
    assert "BACKUP NEEDED: ntfy did not take 2 alerts" in capsys.readouterr().out


def test_emails_are_handled_once_and_their_ids_stay_private(capsys):
    data = blank()
    checker.mail(data, ["abc123", "def456"])
    checker.mail(data, ["abc123", "fff"])
    assert capsys.readouterr().out == "NEW EMAILS: abc123 def456\nNEW EMAILS: fff\n"
    assert "abc123" not in json.dumps(data)


def test_email_alerts_go_once_each_and_before_the_waiting_room(run, capsys):
    data = blank()
    data["mailed"] = []
    sale(data, start="2027-03-03 09:00 America/Los_Angeles", end="2027-03-04 09:00 America/Los_Angeles")
    subjects = {}
    moment = datetime(2027, 3, 1, 12, 10, tzinfo=UTC)
    while moment < datetime(2027, 3, 5, tzinfo=UTC):
        run(data, moment)
        subjects |= {f"{moment:%d %H:%M}": line[9:] for line in capsys.readouterr().out.splitlines() if line.startswith("Subject:")}
        moment += timedelta(hours=1)
    assert subjects == {"01 12:10": "New: Winter Superdrop", "03 15:10": "Get in the queue: Winter Superdrop",
                        "04 10:10": "Closing soon: Winter Superdrop"}


def test_old_drops_are_not_emailed_when_email_is_first_switched_on(run, capsys):
    data = json.loads((PAGE / "data.json").read_text(encoding="utf-8"))
    data.pop("mailed", None)
    run(data, datetime(2026, 12, 30, 9, 10, tzinfo=UTC))
    assert "EMAIL NEEDED" not in capsys.readouterr().out


def test_a_quiet_run_leaves_the_file_untouched(monkeypatch, tmp_path, capsys):
    path = tmp_path / "data.json"
    data = json.loads((PAGE / "data.json").read_text(encoding="utf-8"))
    last = checker.read_time(data["checked"])
    before = json.dumps(data | {"daily": str((last + timedelta(hours=1)).date())}, ensure_ascii=False, indent=1)
    monkeypatch.setenv("NTFY_TOPIC", "test")
    monkeypatch.setattr(checker, "ACCOUNTS", ())
    monkeypatch.setattr(checker, "push", lambda *a: None)

    def hour(hours):
        path.write_text(before, encoding="utf-8")
        monkeypatch.setattr(checker, "now", lambda: last + timedelta(hours=hours))
        for command in ("check", "send"):
            monkeypatch.setattr(checker.sys, "argv", ["checker.py", command, str(path)])
            checker.main()
        return capsys.readouterr().out

    assert "PUBLISH: no" in hour(1) and path.read_text(encoding="utf-8") == before
    assert "PUBLISH: yes" in hour(7) and json.loads(path.read_text(encoding="utf-8"))["checked"] == checker.write_time(last + timedelta(hours=7))
