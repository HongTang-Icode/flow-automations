#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""70k 单人课表提醒。数据源与详细度分级都从 config 读，脚本本身不含任何业务常量。"""
import os, sys, json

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
    sources = [SOURCES[k] for k in CFG["sources"]]
    lines, info = course.build_lines(
        sources, base_offset=R["base_offset"], days=R["days"],
        plan={int(k): v for k, v in R["plan"].items()},
        show_time=R["show_time"])
    today = info["today"]
    plain = "\n".join(lines)
    today_n = sum(len(v) for v in info["by_date"].get(today, {}).values())
    subject = "课表 %s · 今日%d节%s" % (
        today.strftime("%m-%d"), today_n,
        " · 数据源异常" if info["errors"] else "")
    send_mail(subject, codeblock(plain), plain, ENV, ENV["SENDER_NAME"])
    print(plain)


if __name__ == "__main__":
    main()
