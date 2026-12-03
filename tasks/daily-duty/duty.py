#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""任务2：每天推送次日值班人员。
从排班表定位次日所在周，按班次列出值班人；无人值班的班次直接略过。
输出纯文本块（整块复制发工作群），发邮件。
"""
import sys, os, json
from datetime import datetime, timedelta

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
from common import duty_core
from common.mailer import send_mail

HERE = os.path.dirname(os.path.abspath(__file__))
CFG = json.load(open(os.path.join(HERE, "config.json"), "r", encoding="utf-8"))
ENV = CFG["env"]


def build_plain(weeks, target):
    tag = "%s(%s)" % (target.strftime("%m-%d"), duty_core.WEEKCN[target.weekday()])
    lines = ["次日值班 " + tag]
    row = duty_core.duty_row_for_date(weeks, target)
    found = False
    for s in duty_core.SHIFTS:
        who = row.get(s)
        if not who:              # 无人值班 → 略过，不写空
            continue
        found = True
        lines.append("%s班 %s：%s" % (duty_core.SHIFT_SYM[s], duty_core.SHIFT_TIME[s], who))
    if not found:
        lines.append("当日各班次均无人值班")
    return "\n".join(lines)


def main():
    if len(sys.argv) < 2:
        print("用法: duty.py <input.json>", file=sys.stderr); sys.exit(2)
    _, duty_csvs = duty_core.load_input(sys.argv[1])
    weeks = duty_core.parse_duty_csvs(duty_csvs)
    target = datetime.now(duty_core.TZ8).date() + timedelta(days=1)
    plain = build_plain(weeks, target)
    subject = "次日值班 %s(%s)" % (target.strftime("%m-%d"), duty_core.WEEKCN[target.weekday()][1])
    send_mail(subject, duty_core.codeblock(plain), plain, ENV, ENV["SENDER_NAME"])
    print("已发送邮件")
    print("主题：" + subject)
    print("正文：\n" + plain)


if __name__ == "__main__":
    main()
