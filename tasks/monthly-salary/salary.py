#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""任务4：每月1号统计上月工资与人流量，发邮件（Excel 友好表格）。
人流量为"时段为行、日期为列"的横向长表；岳-按周分解+月合计，不计工资。
日均<130 带警告。
"""
import sys, os, json, calendar
from datetime import datetime, date

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
from common import duty_core
from common.mailer import send_mail

HERE = os.path.dirname(os.path.abspath(__file__))
CFG = json.load(open(os.path.join(HERE, "config.json"), "r", encoding="utf-8"))
ENV = CFG["env"]
THRESHOLD = CFG["rules"].get("daily_avg_threshold", 130)


def main():
    if len(sys.argv) < 2:
        print("用法: salary.py <input.json>", file=sys.stderr); sys.exit(2)
    records, duty_csvs = duty_core.load_input(sys.argv[1])
    flow = duty_core.parse_flow(records)
    weeks = duty_core.parse_duty_csvs(duty_csvs)

    today = datetime.now(duty_core.TZ8).date()
    if today.month == 1:
        y, m = today.year - 1, 12
    else:
        y, m = today.year, today.month - 1
    start, end = date(y, m, 1), date(y, m, calendar.monthrange(y, m)[1])
    dim = calendar.monthrange(y, m)[1]

    # 工资
    rows, yw, ym = duty_core.salary_for_range(weeks, start, end)
    sal_table, grand = duty_core.salary_table_html(rows)

    # 人流量
    flows = duty_core.flow_range(flow, start, end)
    flow_table = duty_core.flow_table_html(flows)
    total = sum(f["total"] for f in flows)
    ndata = sum(1 for f in flows if f["has"])
    avg_all = total / dim
    avg_data = total / ndata if ndata else 0

    parts = [duty_core.h2("一、工资汇总（按人，金额降序）"), sal_table,
             duty_core.note("计费：②③⑤⑥=12元、④⑦=15元；周六无④。工资合计 %d 元，%d 人。" % (grand, len(rows))),
             duty_core.h2("二、人流量统计（按时段）"), flow_table,
             duty_core.note("本月总人数 %d，有数据 %d 天 / 自然日 %d 天；日均(按自然日) %.1f 人，日均(按有数据天) %.1f 人。" % (
                 total, ndata, dim, avg_all, avg_data))]
    if avg_all < THRESHOLD:
        parts.append(duty_core.warn("本月日均 %.1f 人，低于 %d 人阈值。" % (avg_all, THRESHOLD)))
    parts.append(duty_core.h2("三、岳-标记统计（岳为单独的人，不计工资）"))
    parts.append(duty_core.note(duty_core.yue_text(yw, ym)))

    title = "%d月月报" % m
    html = duty_core.report_doc(title, parts)
    subject = "%s · 工资%d元 · 日均%.1f人" % (title, grand, avg_all)
    plain = "%s\n工资合计%d元（%d人）\n总人数%d，日均(自然日)%.1f人\n岳-：%s" % (
        title, grand, len(rows), total, avg_all, duty_core.yue_text(yw, ym))
    send_mail(subject, html, plain, ENV, ENV["SENDER_NAME"])
    print("已发送邮件")
    print("主题：" + subject)


if __name__ == "__main__":
    main()
