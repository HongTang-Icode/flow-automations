#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""任务3：每周一统计上周（周一~周日）的工资与人流量，发邮件（Excel 友好表格）。
工资取排班表，人流量取上报表，两套数据源独立。日均<130 带警告。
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
THRESHOLD = CFG["rules"].get("daily_avg_threshold", 130)
AVG_BASIS = CFG["rules"].get("avg_basis", "calendar")  # calendar=按自然日 / data=按有数据天


def main():
    if len(sys.argv) < 2:
        print("用法: stats.py <input.json>", file=sys.stderr); sys.exit(2)
    records, duty_csvs = duty_core.load_input(sys.argv[1])
    flow = duty_core.parse_flow(records)
    weeks = duty_core.parse_duty_csvs(duty_csvs)

    today = datetime.now(duty_core.TZ8).date()
    last_monday = today - timedelta(days=today.weekday() + 7)
    last_sunday = last_monday + timedelta(days=6)

    # 工资
    rows, yw, ym = duty_core.salary_for_range(weeks, last_monday, last_sunday)
    sal_table, grand = duty_core.salary_table_html(rows)

    # 人流量
    flows = duty_core.flow_range(flow, last_monday, last_sunday)
    flow_table = duty_core.flow_table_html(flows)
    total = sum(f["total"] for f in flows)
    ndays = 7 if AVG_BASIS == "calendar" else sum(1 for f in flows if f["has"])
    avg = total / ndays if ndays else 0

    parts = [duty_core.h2("一、工资汇总（按人，金额降序）"), sal_table,
             duty_core.note("计费：②③⑤⑥=12元、④⑦=15元；周六无④。工资合计 %d 元，%d 人。" % (grand, len(rows))),
             duty_core.h2("二、人流量统计（按时段）"), flow_table,
             duty_core.note("本周总人数 %d，日均 %.1f 人（%s）。" % (total, avg, "按7个自然日" if AVG_BASIS == "calendar" else "按有数据天"))]
    if avg < THRESHOLD:
        parts.append(duty_core.warn("本周日均 %.1f 人，低于 %d 人阈值。" % (avg, THRESHOLD)))
    parts.append(duty_core.h2("三、岳-标记统计（岳为单独的人，不计工资）"))
    parts.append(duty_core.note(duty_core.yue_text(yw, ym, total_label="本周合计")))

    title = "%s~%s 周报" % (last_monday.strftime("%m.%d"), last_sunday.strftime("%m.%d"))
    html = duty_core.report_doc(title, parts)
    subject = "%s · 工资%d元 · 日均%.1f人" % (title, grand, avg)
    plain = "%s\n工资合计%d元（%d人）\n总人数%d，日均%.1f人\n岳-：%s" % (
        title, grand, len(rows), total, avg, duty_core.yue_text(yw, ym, total_label="本周合计"))
    send_mail(subject, html, plain, ENV, ENV["SENDER_NAME"])
    print("已发送邮件")
    print("主题：" + subject)


if __name__ == "__main__":
    main()
