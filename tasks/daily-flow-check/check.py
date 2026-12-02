#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""每日人流量缺班检查：规则/数据源读同目录 config.json，Secret 从环境变量来。"""
import sys, os, json
from datetime import datetime, timedelta, timezone
from collections import defaultdict

# 把仓库根目录加入 sys.path，以便 import common.mailer
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
from common.mailer import send_mail

HERE = os.path.dirname(os.path.abspath(__file__))
CFG = json.load(open(os.path.join(HERE, "config.json"), "r", encoding="utf-8"))
RULES = CFG["rules"]
ENV = CFG["env"]
TZ8 = timezone(timedelta(hours=8))
WEEK = ["周一", "周二", "周三", "周四", "周五", "周六", "周日"]
SHIFTS = RULES["shifts"]
SAT_EXEMPT = RULES["saturday_exempt"]


def norm_shift(text):
    if text is None:
        return None
    t = str(text).strip(); c = t.replace(" ", "")
    if c in ("4", "4午间"): return "4 午间"
    if c in ("7", "7晚间"): return "7 晚间"
    if c in ("2", "3", "5", "6"): return c
    return t


def get_field(fvs, kw):
    for fv in fvs or []:
        if kw in fv.get("field", ""): return fv
    return None


def parse_records(records):
    by = defaultdict(lambda: defaultdict(list))
    for rec in records:
        fvs = rec.get("field_values", [])
        d_fv, s_fv, p_fv = get_field(fvs, "日期"), get_field(fvs, "班次"), get_field(fvs, "人数")
        d = None
        if d_fv:
            raw = d_fv.get("string_value") or d_fv.get("number_value")
            if raw not in (None, ""):
                try: d = datetime.fromtimestamp(int(float(raw)) / 1000.0, TZ8).strftime("%Y-%m-%d")
                except (ValueError, TypeError, OSError): d = None
        s = None
        if s_fv:
            ov = s_fv.get("option_value") or {}; items = ov.get("items") or []
            s = norm_shift(items[0].get("text")) if items else norm_shift(s_fv.get("string_value"))
        if not d or not s: continue
        p = p_fv.get("number_value") if p_fv and p_fv.get("number_value") is not None else None
        by[d][s].append(p)
    return by


def required_shifts(day):
    wd = datetime.strptime(day, "%Y-%m-%d").weekday()
    if wd == 5: return [s for s in SHIFTS if s != SAT_EXEMPT], True
    return list(SHIFTS), False


def summarize_day(day, by):
    req, is_sat = required_shifts(day)
    m = by.get(day, {})
    present = [s for s in req if s in m]
    missing = [s for s in req if s not in m]
    wd = WEEK[datetime.strptime(day, "%Y-%m-%d").weekday()]
    people = {}
    for s in req:
        vals = [p for p in m.get(s, []) if p is not None]
        if vals: people[s] = sum(vals) if len(vals) == 1 else vals
    return {"date": day, "weekday": wd, "is_saturday": is_sat, "present": present,
            "missing": missing, "people": people, "has_data": day in by, "required": req}


def build_summary(results):
    parts = []
    for r in results:
        if r["missing"]:
            parts.append(f'{r["date"][5:]}({r["weekday"]})缺{"、".join(r["missing"])}')
    return "；".join(parts) if parts else None


def build_html(summary, results):
    rows = []
    for r in results:
        tag = f'{r["date"]}（{r["weekday"]}）'
        if not r["has_data"]: status = '<span style="color:#c00">无任何上报记录</span>'
        elif r["missing"]: status = f'<span style="color:#c00">缺 {"、".join(r["missing"])}</span>'
        else: status = '<span style="color:#080">全部齐全</span>'
        people = "；".join(f"{k} {v}" for k, v in r["people"].items()) or "—"
        if not r["has_data"]: people = "无任何上报记录"
        rows.append(f'<tr><td>{tag}</td><td>{status}</td><td>已上报 {len(r["present"])}/{len(r["required"])}</td><td>{people}</td></tr>')
    return ('<html><body style="font-family:-apple-system,Segoe UI,Arial,sans-serif;color:#222;line-height:1.6">'
            f'<p style="font-size:16px;font-weight:bold;color:#c00;margin:0 0 12px">{summary}</p>'
            '<table border="1" cellpadding="8" cellspacing="0" style="border-collapse:collapse;border-color:#ddd">'
            '<tr style="background:#f5f5f5"><th align="left">日期</th><th align="left">缺班情况</th><th align="left">上报进度</th><th align="left">人数明细</th></tr>'
            + "".join(rows) + '</table>'
            '<p style="color:#999;font-size:12px">规则：标准班次 2/3/4午间/5/6/7晚间；周六自动豁免「4 午间」；检查执行当天与前一天（UTC+8 日历日）。</p>'
            '</body></html>')


def main():
    if len(sys.argv) < 2:
        print("用法: check.py <records.json>", file=sys.stderr); sys.exit(2)
    data = json.load(open(sys.argv[1], "r", encoding="utf-8"))
    records = data.get("records", []) if isinstance(data, dict) else data
    today = datetime.now(TZ8).date()
    yesterday = today - timedelta(days=1)
    by = parse_records(records)
    results = [summarize_day(d.isoformat(), by) for d in (today, yesterday)]
    summary = build_summary(results)
    if not summary:
        print(f"无缺班，不发送邮件（检查日：{yesterday}、{today}）")
        for r in results: print(f'  {r["date"]}({r["weekday"]})：全部齐全')
        return
    subject = summary  # Subject = 任务结果摘要
    send_mail(subject, build_html(summary, results), summary + "\n\n详见 HTML 正文。", ENV, ENV["SENDER_NAME"])
    print("已发送邮件")
    print("发件人：" + ENV["SENDER_NAME"] + " <" + ENV["SENDER"] + ">")
    print("主题：" + subject)
    print("正文首行：" + summary)
    for r in results:
        st = "、".join(r["missing"]) if r["missing"] else "齐全"
        print(f'  {r["date"]}({r["weekday"]}) 缺班: {st}')


if __name__ == "__main__":
    main()
