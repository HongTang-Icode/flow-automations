#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""任务1：每日人流量缺班检查。
检查执行当天与前一天，联动排班表点名到人：
  - 排班有人但未报人数 → "班次 姓名 未报人数"
  - 排班无人且未报人数 → "班次 无人 缺少人数"（让用户知情）
输出纯文本块（可整块复制发工作群），发邮件。
"""
import sys, os, json
from datetime import datetime, timedelta
from collections import defaultdict

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
from common import duty_core
from common.mailer import send_mail

HERE = os.path.dirname(os.path.abspath(__file__))
CFG = json.load(open(os.path.join(HERE, "config.json"), "r", encoding="utf-8"))
ENV = CFG["env"]
SAT_EXEMPT = CFG["rules"].get("saturday_exempt", duty_core.SAT_EXEMPT)


def required_shifts(d):
    if d.weekday() == 5:
        return [s for s in duty_core.SHIFTS if s != SAT_EXEMPT]
    return list(duty_core.SHIFTS)


def build_plain(flow, weeks, days):
    lines = ["人流量上报缺班（%s 检查）" % days[0].isoformat()]
    has_issue = False
    for d in days:
        tag = "%s(%s)" % (d.strftime("%m-%d"), duty_core.WEEKCN[d.weekday()])
        by = flow.get(d.isoformat(), {})
        need = required_shifts(d)
        missing = [s for s in need if s not in by]
        if not missing:
            lines.append("%s 班次齐全" % tag)
            continue
        has_issue = True
        for s in missing:
            sym = duty_core.SHIFT_SYM[s]
            who = duty_core.find_duty_cell(weeks, d, s)
            if who and not who.startswith(duty_core.YUE_PREFIX):
                lines.append("%s %s班 %s 未报人数" % (tag, sym, who))
            elif who and who.startswith(duty_core.YUE_PREFIX):
                lines.append("%s %s班 %s 未报人数" % (tag, sym, who))
            else:
                lines.append("%s %s班 无人 缺少人数" % (tag, sym))
    return "\n".join(lines), has_issue


def main():
    if len(sys.argv) < 2:
        print("用法: check.py <input.json>", file=sys.stderr); sys.exit(2)
    records, duty_csvs = duty_core.load_input(sys.argv[1])
    flow = duty_core.parse_flow(records)
    weeks = duty_core.parse_duty_csvs(duty_csvs)
    today = datetime.now(duty_core.TZ8).date()
    days = [today, today - timedelta(days=1)]
    plain, has_issue = build_plain(flow, weeks, days)

    # 摘要取所有"缺/无人"行；全齐时摘要为"无缺班"
    issue_lines = [l for l in plain.splitlines()[1:] if ("未报" in l or "无人" in l)]
    subject = "；".join(issue_lines) if issue_lines else "人流量上报 无缺班"
    send_mail(subject, duty_core.codeblock(plain), plain, ENV, ENV["SENDER_NAME"])
    print("已发送邮件")
    print("发件人：" + ENV["SENDER_NAME"] + " <" + ENV["SENDER"] + ">")
    print("主题：" + subject)
    print("正文：\n" + plain)


if __name__ == "__main__":
    main()
