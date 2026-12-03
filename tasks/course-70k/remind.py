#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""70k 单人课表提醒。数据源与详细度分级都从 config 读，脚本本身不含任何业务常量。"""
import os, sys, json
from datetime import datetime, timedelta

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from common import course
from common.mailer import send_mail, codeblock

HERE = os.path.dirname(os.path.abspath(__file__))
CFG = json.load(open(os.path.join(HERE, "config.json"), "r", encoding="utf-8"))
SOURCES = json.load(open(os.path.join(ROOT, "common", "course_sources.json"), "r", encoding="utf-8"))
ENV = CFG["env"]
R = CFG["render"]


def main():
    today = datetime.now(course.TZ8).date()
    base = today + timedelta(days=R["base_offset"])
    window = course.detail_plan(base, R["days"], {int(k): v for k, v in R["plan"].items()})
    uuids = [SOURCES[k]["uuid"] for k in CFG["sources"]]
    names = {SOURCES[k]["uuid"]: SOURCES[k]["name"] for k in CFG["sources"]}

    got = course.collect(uuids, window[0][0], window[-1][0])
    lines = []
    for day, level in window:
        by_name = {names[u]: (None if u in got["errors"]
                              else got["by_date"].get(day, {}).get(u, [])) for u in uuids}
        lines += course.render_day(day, today, by_name, level, R["show_time"])

    for u, err in got["errors"].items():
        lines.append("取数失败原因（%s）：%s" % (names[u], err))

    plain = "\n".join(lines)
    today_n = sum(len(v) for v in got["by_date"].get(today, {}).values())
    subject = "课表 %s · 今日%d节%s" % (
        today.strftime("%m-%d"), today_n,
        " · 数据源异常" if got["errors"] else "")
    send_mail(subject, codeblock(plain), plain, ENV, ENV["SENDER_NAME"])
    print(plain)


if __name__ == "__main__":
    main()
