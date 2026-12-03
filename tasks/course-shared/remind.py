#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""两人课表对比提醒。晚上发：基准日自动切到明天；同忙/共同空闲从时段规则算出。"""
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
        show_time=R["show_time"], show_shared=R["show_shared"])
    base, today = info["base"], info["today"]
    plain = "\n".join(lines)
    base_n = sum(len(v) for v in info["by_date"].get(base, {}).values())
    label = "明日" if (base - today).days == 1 else "今日"
    subject = "%s课表 %s · %s%d节%s" % (
        label, base.strftime("%m-%d"), label, base_n,
        " · 数据源异常" if info["errors"] else "")
    send_mail(subject, codeblock(plain), plain, ENV, ENV["SENDER_NAME"])
    print(plain)


if __name__ == "__main__":
    main()
