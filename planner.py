"""로컬 활동 기록과 할 일. 웹과 MCP가 같은 데이터베이스를 사용한다."""

import hashlib
import json
import os
import sqlite3
from contextlib import closing
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlsplit

KST = timezone(timedelta(hours=9))
DATA = Path(os.environ.get("KCU_PLANNER_HOME", Path.home() / ".kcu-campus-planner"))
KINDS = {"program", "notice", "exam"}
BASE = "https://portal.koreacu.ac.kr"
STATUS_URL = BASE + "/ko/portfolio/6core-program/application-status?tab=progress"


def now():
    return datetime.now(KST).isoformat(timespec="seconds")


def connect():
    DATA.mkdir(parents=True, exist_ok=True, mode=0o700)
    db = sqlite3.connect(DATA / "planner.sqlite3", timeout=10)
    db.row_factory = sqlite3.Row
    db.executescript("""
        CREATE TABLE IF NOT EXISTS activities(
            id TEXT PRIMARY KEY, source TEXT NOT NULL, payload TEXT NOT NULL,
            followed INTEGER NOT NULL, attended INTEGER NOT NULL DEFAULT 0,
            surveyed INTEGER NOT NULL DEFAULT 0, personal_day TEXT, seen TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS courses(
            activity TEXT PRIMARY KEY, course_id TEXT UNIQUE NOT NULL, done INTEGER NOT NULL,
            total INTEGER NOT NULL, checked TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS delivered(activity TEXT, day TEXT, PRIMARY KEY(activity,day));
        CREATE TABLE IF NOT EXISTS alerts(
            id INTEGER PRIMARY KEY AUTOINCREMENT, activity TEXT NOT NULL, message TEXT NOT NULL, category TEXT NOT NULL,
            created TEXT NOT NULL);
    """)
    return db


def short(value, limit):
    if not isinstance(value, str) or len(value.strip()) > limit:
        raise ValueError("문자열 형식을 확인해 주세요.")
    return value.strip()


def day(value):
    value = short(value or "", 10)
    if value and date.fromisoformat(value).isoformat() != value:
        raise ValueError("날짜는 YYYY-MM-DD 형식입니다.")
    return value


def clean(item):
    kind = item["kind"]
    if kind not in KINDS:
        raise ValueError("지원하지 않는 종류입니다.")
    key, title = short(item["key"], 550), short(item["title"], 300)
    url = short(item["url"], 600)
    address = urlsplit(url)
    if (
        not key
        or not title
        or address.scheme != "https"
        or address.netloc != "portal.koreacu.ac.kr"
    ):
        raise ValueError("활동 식별자나 포털 주소를 확인해 주세요.")
    result = {
        "kind": kind,
        "key": key,
        "title": title,
        "url": url,
        "day": day(item.get("day")),
        "step": short(item.get("step", ""), 90),
        "group": short(item.get("group", ""), 80),
    }
    for field in ("survey", "attended", "surveyed"):
        result[field] = item.get(field) is True
    return result


def notice(db, uid, msg, category="change"):
    db.execute(
        "INSERT INTO alerts(activity,message,created,category) VALUES(?,?,?,?)",
        (uid, msg, now(), category),
    )


def merge(items):
    if not isinstance(items, list) or len(items) > 500:
        raise ValueError("한 번에 최대 500개를 가져올 수 있습니다.")
    clean_items = [clean(item) for item in items]
    with closing(connect()) as db, db:
        db.execute("BEGIN IMMEDIATE")
        for item in clean_items:
            uid = hashlib.sha256(
                (item["kind"] + "/" + item["key"]).encode()
            ).hexdigest()
            row = db.execute("SELECT * FROM activities WHERE id=?", (uid,)).fetchone()
            previous = json.loads(row["payload"]) if row else {}
            if item["kind"] == "notice" and previous:
                # 목록으로 다시 돌아가도 상세 링크와 본문에서 읽은 마감을 보존한다.
                if len(urlsplit(previous["url"]).path.split("/")) > len(
                    urlsplit(item["url"]).path.split("/")
                ):
                    item["url"] = previous["url"]
                item["day"] = item["day"] or previous["day"]
            for field in ("attended", "surveyed"):
                item[field] = item[field] or previous.get(field, False)
            followed = row["followed"] if row else int(item["kind"] != "notice")
            if not row and item["kind"] == "notice":
                notice(db, uid, "새 모집 공지 · " + item["title"])
            time_changed = (
                item["kind"] == "exam"
                and previous.get("step")
                and previous["step"] != item["step"]
            )
            if (
                followed
                and previous.get("day")
                and item["day"]
                and (previous["day"] != item["day"] or time_changed)
            ):
                db.execute(
                    "DELETE FROM alerts WHERE activity=? AND category IN ('upcoming','rescheduled')",
                    (uid,),
                )
                old_clock = " " + previous["step"] if time_changed else ""
                new_clock = " " + item["step"] if time_changed else ""
                left = (date.fromisoformat(item["day"]) - datetime.now(KST).date()).days
                if 0 <= left <= 7:
                    db.execute(
                        "INSERT OR IGNORE INTO delivered VALUES(?,?)",
                        (uid, item["day"]),
                    )
                notice(
                    db,
                    uid,
                    f"{item['title']} · {previous['day']}{old_clock} → {item['day']}{new_clock} 일정 변경",
                    "rescheduled",
                )
            if (
                item["kind"] == "program"
                and item["survey"]
                and item["attended"]
                and not item["surveyed"]
                and not (row and row["surveyed"])
                and not (previous.get("attended") and previous.get("survey"))
            ):
                notice(
                    db,
                    uid,
                    item["title"] + " · 수강 완료, 설문 참여 여부를 확인해 주세요.",
                )
            db.execute(
                """INSERT INTO activities(id,source,payload,followed,seen) VALUES(?,?,?,?,?)
                          ON CONFLICT(id) DO UPDATE SET payload=excluded.payload,seen=excluded.seen""",
                (
                    uid,
                    item["kind"],
                    json.dumps(item, ensure_ascii=False),
                    followed,
                    now(),
                ),
            )
    return len(clean_items)


def update(uid, action, value):
    columns = {
        "follow": "followed",
        "attend": "attended",
        "survey": "surveyed",
        "date": "personal_day",
    }
    if action not in columns:
        raise ValueError("지원하지 않는 변경입니다.")
    if action == "date":
        value = day(value) or None
    elif type(value) is not bool:
        raise ValueError("상태 값을 확인해 주세요.")
    with closing(connect()) as db, db:
        db.execute("BEGIN IMMEDIATE")
        row = db.execute("SELECT * FROM activities WHERE id=?", (uid,)).fetchone()
        if not row:
            raise ValueError("해당 활동을 찾을 수 없습니다.")
        obj = json.loads(row["payload"])
        if action in ("attend", "survey") and obj["kind"] != "program":
            raise ValueError("비교과 활동에서만 기록할 수 있습니다.")
        if (
            action == "attend"
            and value
            and not row["attended"]
            and not obj["attended"]
            and obj["survey"]
            and not (row["surveyed"] or obj["surveyed"])
        ):
            notice(
                db, uid, obj["title"] + " · 참여를 마쳤습니다. 설문을 확인해 주세요."
            )
        if (action == "follow" and not value) or action == "date":
            db.execute(
                "DELETE FROM alerts WHERE activity=? AND category='upcoming'", (uid,)
            )
        db.execute(
            f"UPDATE activities SET {columns[action]}=? WHERE id=?", (value, uid)
        )


def follow(uid, reminder_date=""):
    personal = day(reminder_date)
    with closing(connect()) as db, db:
        changed = db.execute(
            """UPDATE activities SET followed=1, personal_day=coalesce(?,personal_day)
                                WHERE id=?""",
            (personal or None, uid),
        )
        if changed.rowcount != 1:
            raise ValueError("활동을 찾을 수 없습니다.")


def upcoming(db, activities, today):
    for item in activities:
        if not item["followed"] or item["next"] == "참여 기록 완료":
            continue
        reminder = item["personalDay"]
        if reminder and date.fromisoformat(reminder) == today:
            key = "personal:" + reminder
            added = db.execute(
                "INSERT OR IGNORE INTO delivered VALUES(?,?)", (item["id"], key)
            )
            if added.rowcount:
                notice(
                    db,
                    item["id"],
                    f"{item['title']} · 오늘 챙기기로 한 활동입니다.",
                    "personal",
                )
        when = item["day"]
        if when and 0 <= (date.fromisoformat(when) - today).days <= 7:
            added = db.execute(
                "INSERT OR IGNORE INTO delivered VALUES(?,?)", (item["id"], when)
            )
            if added.rowcount and reminder != when:
                notice(
                    db,
                    item["id"],
                    f"{item['title']} · {when} · {item['next']}",
                    "upcoming",
                )


def course_progress(data):
    title, course_id = short(data["title"], 300), short(data["courseId"], 24)
    done, total = data["done"], data["total"]
    if (
        not course_id.isdigit()
        or type(done) is not int
        or type(total) is not int
        or not 0 <= done <= total <= 5000
        or total == 0
    ):
        raise ValueError("강의 진도 형식을 확인하세요.")
    with closing(connect()) as db, db:
        db.execute("BEGIN IMMEDIATE")
        match = db.execute(
            "SELECT activity FROM courses WHERE course_id=?", (course_id,)
        ).fetchone()
        if match:
            candidates = db.execute(
                "SELECT * FROM activities WHERE id=?", (match["activity"],)
            ).fetchall()
        else:
            candidates = [
                r
                for r in db.execute("SELECT * FROM activities WHERE source='program'")
                if json.loads(r["payload"])["title"] == title
            ]
        if len(candidates) != 1:
            return 0
        row = candidates[0]
        previous = db.execute(
            "SELECT * FROM courses WHERE activity=?", (row["id"],)
        ).fetchone()
        if previous and previous["course_id"] != course_id:
            return 0
        db.execute(
            """INSERT INTO courses VALUES(?,?,?,?,?) ON CONFLICT(activity) DO UPDATE
                      SET done=excluded.done,total=excluded.total,checked=excluded.checked""",
            (row["id"], course_id, done, total, now()),
        )
        obj = json.loads(row["payload"])
        if (
            done == total
            and (not previous or previous["done"] != previous["total"])
            and row["followed"]
            and obj["survey"]
            and not (row["surveyed"] or obj["surveyed"])
        ):
            notice(
                db,
                row["id"],
                title + " · 동영상 수강 완료, 설문 참여 여부를 확인해 주세요.",
            )
        return 1


def agenda():
    with closing(connect()) as db, db:
        db.execute("BEGIN IMMEDIATE")
        result = []
        courses = {c["activity"]: dict(c) for c in db.execute("SELECT * FROM courses")}
        for row in db.execute("SELECT * FROM activities ORDER BY seen DESC, rowid"):
            obj = json.loads(row["payload"])
            attended = bool(row["attended"] or obj["attended"])
            surveyed = bool(row["surveyed"] or obj["surveyed"])
            if obj["kind"] == "program" and attended:
                task = (
                    "설문 참여 여부 확인"
                    if obj["survey"] and not surveyed
                    else "참여 기록 완료"
                )
            else:
                task = obj["step"]
            course = courses.get(row["id"])
            if course and not attended:
                if course["done"] < course["total"]:
                    task = f"동영상 {course['done']}/{course['total']} 완료 · 남은 동영상 수강"
                elif obj["survey"] and not surveyed:
                    task = "동영상 수강 완료 · 설문 참여 여부 확인"
                else:
                    task = "동영상 수강 완료 · 이수조건 확인"
            result.append(
                dict(
                    obj,
                    course=course,
                    id=row["id"],
                    followed=bool(row["followed"]),
                    attended=attended,
                    surveyed=surveyed,
                    portalAttended=obj["attended"],
                    portalSurveyed=obj["surveyed"],
                    personalDay=row["personal_day"],
                    next=task,
                    calendarDay=row["personal_day"] or obj["day"],
                    seen=row["seen"],
                )
            )
        upcoming(db, result, datetime.now(KST).date())
        alerts = [
            dict(row)
            for row in db.execute("SELECT * FROM alerts ORDER BY id DESC LIMIT 100")
        ]
    return {"activities": result, "alerts": alerts}
