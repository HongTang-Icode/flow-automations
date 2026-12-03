#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""个人日报：晚间明日预告 / 早间今日速报。
天气走 common.weather，课表走 common.course.build_lines，邮件走 common.mailer。
新闻模块首版留空（等信源清单），不编造内容。
"""
import argparse
import datetime as dt
import html as html_lib
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from common import course, weather
from common.mailer import send_mail

HERE = os.path.dirname(os.path.abspath(__file__))
CFG = json.load(open(os.path.join(HERE, "config.json"), "r", encoding="utf-8"))
SOURCES_ALL = json.load(open(os.path.join(ROOT, "common", "course_sources.json"), "r", encoding="utf-8"))
SOURCES = [SOURCES_ALL[k] for k in CFG["sources"]]


def _sources():
    return [dict(s) for s in SOURCES]


def _today(override):
    return dt.date.fromisoformat(override) if override else dt.datetime.now(course.TZ8).date()


def _weather(today):
    locs = CFG["weather"]["locations"]
    by_key, errors = weather.load_all(locs, CFG["weather"]["forecast_days"], timeout=12)
    index = {k: ({r["date"]: r for r in rows} if rows else {}) for k, rows in by_key.items()}
    return index, errors


def _primary():
    """当前所在地点：config.weather.advice_index 决定谁出洗晒建议和预警。"""
    locs = CFG["weather"]["locations"]
    idx = int(CFG["weather"].get("advice_index", 0))
    if not 0 <= idx < len(locs):
        raise ValueError("advice_index 越界：%s，地点共 %d 个" % (idx, len(locs)))
    return locs[idx]


def _row(index, key, day):
    return index.get(key, {}).get(day.isoformat())


def _brief(row):
    return "%.0f~%.0f℃ %s · 降水%d%%" % (
        row["tmin"], row["tmax"], row["text"], row["prob"])


def _named_day(i):
    return {1: "明日", 2: "后日", 3: "大后日"}.get(i, "第%d日" % (i + 1))


def _course_lines(today, mode):
    r = CFG["render"][mode]
    return course.build_lines(
        _sources(), base_offset=r["base_offset"], days=r["days"],
        plan={int(k): v for k, v in r["plan"].items()},
        show_time=r["show_time"], show_shared=r["show_shared"], today=today)


def _flat_lessons(info, day):
    names = {s["uuid"]: s["name"] for s in SOURCES}
    out = []
    for uuid, lessons in info["by_date"].get(day, {}).items():
        for lesson in lessons:
            out.append((names.get(uuid, uuid), lesson))
    out.sort(key=lambda x: x[1]["start"])
    return out


def _source_day_lines(info, day, source):
    """某个人的某天课程，一节课一行，扫读优先。"""
    if source["uuid"] in info["errors"]:
        return ["取数失败，无法判断有无课"]
    lessons = info["by_date"].get(day, {}).get(source["uuid"], [])
    if not lessons:
        return ["无课"]
    return ["%s %s%s" % (
        l["start"], l["name"], (" @" + l["location"]) if l["location"] else "")
        for l in lessons]


def _bedtime(start):
    try:
        h = int(start.split(":")[0])
    except (ValueError, IndexError):
        return "23:30"
    if h <= 8:
        return "23:00"
    if h <= 9:
        return "23:30"
    return "00:00"


def _evening(today, dry_run=False):
    base = today + dt.timedelta(days=1)
    index, werrors = _weather(today)
    primary = _primary()
    today_row = _row(index, primary["key"], today)

    weather_lines, primary_advices = [], []
    for i in range(3):
        day = base + dt.timedelta(days=i)
        row = _row(index, primary["key"], day)
        label = _named_day(i + 1)
        if not row:
            weather_lines.append("%s 天气取数失败" % label)
            continue
        adv = weather.advise(row, today_row)
        primary_advices.append((label, row, adv))
        weather_lines.append("%s %s" % (label, weather.brief(row)))
        weather_lines.append("  晒被：%s ｜ 洗衣：%s" % (adv["dry"], adv["wash"]))
        weather_lines.append("  穿衣：%s ｜ 带伞：%s" % (adv["clothing"], adv["umbrella"]))

    other_lines = []
    for loc in CFG["weather"]["locations"]:
        if loc["key"] == primary["key"]:
            continue
        parts = []
        for i in (0, 1):
            row = _row(index, loc["key"], base + dt.timedelta(days=i))
            parts.append("%s %s" % (_named_day(i + 1), _brief(row) if row else "取数失败"))
        other_lines.append("%s：%s" % (loc["name"], " / ".join(parts)))

    clines, info = _course_lines(today, "evening")
    tomorrow_lessons = _flat_lessons(info, base)

    todo = []
    if tomorrow_lessons:
        first = tomorrow_lessons[0][1]
        todo.append("明早 %s 有课，建议 %s 前睡" % (first["start"], _bedtime(first["start"])))
    elif info["errors"]:
        todo.append("明日课表取数失败，无法判断是否有早课")
    else:
        todo.append("明日无课，可以睡晚一点")
    if primary_advices:
        _, row0, adv0 = primary_advices[0]
        if "不适合" in adv0["wash"] or "暂缓" in adv0["wash"]:
            todo.append("明日有雨，今晚别洗衣服；阳台衣物记得收")
        elif "适合" in adv0["wash"]:
            todo.append("明天适合晾晒，今晚可先洗衣")
        if adv0["umbrella"] == "带伞":
            todo.append("伞放门口")
        if any("降温" in a["clothing"] for _, _, a in primary_advices):
            todo.append("接下来有降温，厚外套提前拿出")

    alerts = []
    for label, row, adv in primary_advices:
        alerts += ["%s %s" % (label, x) for x in adv["alerts"]]
    for key, err in werrors.items():
        if key == primary["key"]:
            alerts.append("天气取数失败：%s" % err)
        else:
            name = next(l["name"] for l in CFG["weather"]["locations"] if l["key"] == key)
            alerts.append("%s 天气取数失败：%s" % (name, err))
    for uuid, err in info["errors"].items():
        alerts.append("课表取数失败（%s）：%s" % (
            next(s["name"] for s in SOURCES if s["uuid"] == uuid), err))
    sections = [
        ("明日天气｜%s" % primary["name"], weather_lines),
        ("其他地点", other_lines),
        ("明日课表", clines),
        ("今晚可做", todo),
    ]
    if alerts:
        sections.append(("预警｜%s" % primary["name"], alerts))
    first_txt = tomorrow_lessons[0][1]["start"] if tomorrow_lessons else "无早课"
    subject = "【明日预告】%s %s · %s" % (
        base.strftime("%m-%d"), course.WEEKCN[base.weekday()], first_txt)
    if werrors or info["errors"]:
        subject += " · 部分取数失败"
    return title_of("明日预告", today), "为你整理明天的天气、课表和今晚要做的事", sections, subject


def _morning(today, dry_run=False):
    index, werrors = _weather(today)
    primary = _primary()
    row = _row(index, primary["key"], today)
    _, info = _course_lines(today, "morning")

    if row:
        adv = weather.advise(row)
        weather_lines = [
            "%s %s" % (weather.day_label(row), _brief(row)),
            "晒被：%s ｜ 洗衣：%s" % (adv["dry"], adv["wash"]),
            "穿衣：%s ｜ 带伞：%s" % (adv["clothing"], adv["umbrella"]),
        ]
    else:
        weather_lines = ["天气取数失败"]

    next_day = today + dt.timedelta(days=1)
    next_lines = []
    for s in SOURCES:
        lessons = ([] if s["uuid"] in info["errors"]
                   else info["by_date"].get(next_day, {}).get(s["uuid"], []))
        next_lines.append("%s %d节%s" % (
            s["name"], len(lessons),
            ("，首节 %s" % lessons[0]["start"]) if lessons else ""))

    others = []
    for loc in CFG["weather"]["locations"]:
        if loc["key"] == primary["key"]:
            continue
        r2 = _row(index, loc["key"], today)
        others.append("%s %s" % (loc["name"], _brief(r2) if r2 else "取数失败"))

    alerts = []
    if row:
        alerts += weather.advise(row)["alerts"]
    for key in werrors:
        if key == primary["key"]:
            alerts.append("天气取数失败")
        else:
            name = next(l["name"] for l in CFG["weather"]["locations"] if l["key"] == key)
            alerts.append("%s 天气取数失败" % name)

    sections = [
        ("今日天气｜%s" % primary["name"], weather_lines),
        ("我的课表", _source_day_lines(info, today, SOURCES[0])),
        ("70k 课表", _source_day_lines(info, today, SOURCES[1])),
        ("明日预告", next_lines),
        ("其他地点", others),
    ]
    if alerts:
        sections.append(("预警｜%s" % primary["name"], alerts))
    count = (len(info["by_date"].get(today, {}).get(SOURCES[0]["uuid"], []))
             if not info["errors"] else "?")
    subject = "【今日速报】%s %s · %s节" % (
        today.strftime("%m-%d"), course.WEEKCN[today.weekday()], count)
    return title_of("今日速报", today), "起床即可扫一眼：天气、课表、预警", sections, subject


def title_of(kind, today):
    return "红糖的 Daily News · %s %s" % (
        kind, today.strftime("%m-%d") + "(" + course.WEEKCN[today.weekday()] + ")")


def to_plain(title, subtitle, sections):
    out = [title, subtitle, ""]
    for head, lines in sections:
        out.append("【%s】" % head)
        out.extend(lines)
        out.append("")
    return "\n".join(out).rstrip()


def to_html(title, subtitle, sections):
    e = html_lib.escape
    parts = ['<div style="max-width:720px;margin:0 auto;color:#1f2937;'
             'font-family:-apple-system,BlinkMacSystemFont,\'Segoe UI\',Arial,sans-serif;">']
    parts.append('<div style="background:#f3f6fa;border-radius:10px;padding:16px 20px;margin-bottom:14px;">')
    parts.append('<div style="font-size:19px;font-weight:700;">%s</div>' % e(title))
    parts.append('<div style="font-size:13px;color:#6b7280;margin-top:4px;">%s</div>' % e(subtitle))
    parts.append('</div>')
    for head, lines in sections:
        parts.append('<section style="border:1px solid #e5e7eb;border-radius:10px;'
                     'padding:12px 16px;margin-bottom:12px;background:#fff;">')
        parts.append('<div style="font-weight:700;font-size:15px;margin-bottom:6px;">%s</div>' % e(head))
        body = "".join('<div style="white-space:pre-wrap;margin:3px 0;">%s</div>' % e(line)
                       for line in lines)
        parts.append('<div style="font-family:Consolas,Monaco,monospace;font-size:13px;'
                     'line-height:1.7;color:#374151;">%s</div>' % body)
        parts.append('</section>')
    parts.append('</div>')
    return "".join(parts)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--mode", choices=["evening", "morning"], required=True)
    p.add_argument("--dry-run", action="store_true", help="只打印正文，不发邮件")
    p.add_argument("--date", help="覆盖今天（YYYY-MM-DD，仅测试用）")
    args = p.parse_args()
    today = _today(args.date)
    if args.mode == "evening":
        title, subtitle, sections, subject = _evening(today, args.dry_run)
    else:
        title, subtitle, sections, subject = _morning(today, args.dry_run)
    plain = to_plain(title, subtitle, sections)
    if args.dry_run:
        print("SUBJECT:", subject)
        print(plain)
        return
    send_mail(subject, to_html(title, subtitle, sections), plain,
              CFG["env"], CFG["env"]["SENDER_NAME"])
    print("SENT:", subject)
    print(plain)


if __name__ == "__main__":
    main()
