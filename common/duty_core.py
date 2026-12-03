#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""核心解析与渲染：人流量、排班表、工资、时段汇总、岳-统计、邮件正文。
工单域 4 个任务共用；Secret 不在此文件，由 common.mailer 从环境变量读取。
"""
import re, os, sys, json
from datetime import datetime, timedelta, timezone, date
from collections import defaultdict

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)
from common.mailer import codeblock  # 通知类正文封装全局只此一份，工单脚本经 duty_core.codeblock 调用

TZ8 = timezone(timedelta(hours=8))
SHIFTS = ["2", "3", "4", "5", "6", "7"]
SHIFT_SYM = {"2": "②", "3": "③", "4": "④", "5": "⑤", "6": "⑥", "7": "⑦"}
SHIFT_TIME = {"2": "08:00-10:00", "3": "10:00-12:00", "4": "12:00-14:00",
              "5": "14:00-16:00", "6": "16:00-18:00", "7": "18:00-21:00"}
PRICE = {"2": 12, "3": 12, "4": 15, "5": 12, "6": 12, "7": 15}
WEEKCN = ["周一", "周二", "周三", "周四", "周五", "周六", "周日"]
SAT_EXEMPT = "4"           # 周六不设「4 午间」班次
YUE_PREFIX = "岳-"         # 岳是单独的人，此类标记只计次数、不计工资


# ==================== 通用小工具 ====================
def load_input(path):
    """读取统一输入 JSON：{"flow_records":[...], "duty_csvs":{"000001":"...","t92mwl":"..."}}"""
    data = json.load(open(path, "r", encoding="utf-8"))
    return data.get("flow_records", []), data.get("duty_csvs", {})


def tbl(headers, rows, bold_last=False, small=False):
    """报表类表格：内联样式 + border 属性，框选复制到 Excel 可保格式。"""
    fs = "12px" if small else "13px"
    th = "".join('<th style="border:1px solid #999;padding:6px 8px;background:#e9e9e9;'
                 'font-weight:bold;text-align:center;white-space:nowrap;">%s</th>' % h for h in headers)
    body = []
    for i, r in enumerate(rows):
        st = "border:1px solid #999;padding:6px 8px;text-align:center;white-space:nowrap;"
        if bold_last and i == len(rows) - 1:
            st += "background:#f5f5f5;font-weight:bold;"
        tds = "".join('<td style="%s">%s</td>' % (st, v) for v in r)
        body.append("<tr>%s</tr>" % tds)
    return ('<table border="1" cellspacing="0" cellpadding="6" '
            'style="border-collapse:collapse;font-family:Arial,sans-serif;font-size:%s;">'
            '<tr>%s</tr>%s</table>' % (fs, th, "".join(body)))


def warn(text):
    return ('<p style="color:#c00;font-weight:bold;margin:10px 0;padding:8px 12px;'
            'border-left:4px solid #c00;background:#fdf2f2;">警告：%s</p>' % text)


def note(text):
    return '<p style="color:#888;font-size:12px;">%s</p>' % text


def h2(text):
    return '<p style="font-weight:bold;margin:14px 0 4px;">%s</p>' % text


def report_doc(title, parts):
    return ('<div style="font-family:Arial,sans-serif;font-size:14px;color:#222;">'
            '<p style="font-size:16px;font-weight:bold;">%s</p>%s</div>' % (title, "".join(parts)))


# ==================== 人流量（智能表格 records） ====================
def norm_flow_shift(text):
    if text is None:
        return None
    t = str(text).strip()
    c = t.replace(" ", "")
    sym = {"②": "2", "③": "3", "④": "4", "⑤": "5", "⑥": "6", "⑦": "7"}
    if c in sym:
        return sym[c]
    if c in ("2", "3", "5", "6"):
        return c
    if c in ("4", "4午间", "午间"):
        return "4"
    if c in ("7", "7晚间", "晚间"):
        return "7"
    return c


def _get_field(fvs, kw):
    for fv in fvs or []:
        if kw in fv.get("field", ""):
            return fv
    return None


def parse_flow(records):
    """-> {日期字符串: {班次: [人数]}}。
    同一天同一班次重复提交取人数最高的一条；人数为空不建键（视为未报）。
    """
    by = defaultdict(lambda: defaultdict(list))
    for rec in records:
        fvs = rec.get("field_values", [])
        d_fv = _get_field(fvs, "日期")
        s_fv = _get_field(fvs, "班次")
        p_fv = _get_field(fvs, "人数")
        d = None
        if d_fv:
            raw = d_fv.get("string_value") or d_fv.get("number_value")
            if raw not in (None, ""):
                try:
                    d = datetime.fromtimestamp(int(float(raw)) / 1000.0, TZ8).strftime("%Y-%m-%d")
                except (ValueError, TypeError, OSError):
                    d = None
        s = None
        if s_fv:
            ov = s_fv.get("option_value") or {}
            items = ov.get("items") or []
            s = norm_flow_shift(items[0].get("text")) if items else norm_flow_shift(s_fv.get("string_value"))
        if not d or not s:
            continue
        p = p_fv.get("number_value") if p_fv and p_fv.get("number_value") is not None else None
        if p is None:
            continue
        cur = by[d][s]
        if not cur or p > cur[0]:
            by[d][s] = [p]
    return by


def flow_range(by, start, end):
    """某日期区间的人流量：返回 [{date, weekday, early, after, evening, total}]。"""
    out = []
    d = start
    while d <= end:
        m = by.get(d.isoformat(), {})
        def sval(keys):
            return sum(p for k in keys for p in m.get(k, []) if p is not None)
        early, after, evening = sval(["2", "3"]), sval(["4", "5", "6"]), sval(["7"])
        out.append({"date": d, "weekday": WEEKCN[d.weekday()],
                    "early": early, "after": after, "evening": evening,
                    "total": early + after + evening, "has": d.isoformat() in by})
        d += timedelta(days=1)
    return out


# ==================== 排班表（在线表格 CSV） ====================
_CIRCLE = {"②": "2", "③": "3", "④": "4", "⑤": "5", "⑥": "6", "⑦": "7"}


def _parse_title(line, today=None):
    """从 '智源书院（八周10/19-10/25）排班表' 提取 (周名, 结束日期)。

    标题不含年份，取距 today 最近的合理年份：12 月读到 1 月 → 次年，
    1 月读到 12 月 → 上年。只服务最近一两个月的排班，不依赖固定年份。
    """
    m = re.search(r"（\s*(.+?)周\s*(.+?)）\s*排班表", line)
    if not m:
        return None
    name = m.group(1).strip() + "周"
    rng = m.group(2)
    # 优先取范围结尾 "11.23-11.29" → 11.29；兼容单日期 "12.6" → 12.6
    e = re.search(r"[-－]\s*(\d{1,2})[./](\d{1,2})", rng)
    if not e:
        e = re.search(r"(\d{1,2})[./](\d{1,2})", rng)
    if not e:
        return None
    today = today or datetime.now(TZ8).date()
    month, day = int(e.group(1)), int(e.group(2))
    candidates = []
    for y in (today.year - 1, today.year, today.year + 1):
        try:
            candidates.append(date(y, month, day))
        except ValueError:
            continue
    if not candidates:
        return None
    end = min(candidates, key=lambda d: abs((d - today).days))
    return name, end


def _norm_shift_label(label):
    label = label.strip()
    if label in _CIRCLE:
        return _CIRCLE[label]
    m = re.match(r"时间段\s*([2-7])", label)
    return m.group(1) if m else None


def _norm_cell(val):
    v = val.strip()
    if v in ("", "无", "None", "-"):
        return None
    c = v.replace(" ", "")
    return c  # 岳-开门/岳-关门 原样保留；人名去空格（"岳宏 图"→"岳宏图"）


def parse_duty_csvs(csvs):
    """csvs: {sheet_name: csv文本} -> [{name, sunday, data:{shift:[周一..周日]}}]"""
    weeks = []
    for sheet_name in sorted(csvs.keys()):
        text = csvs[sheet_name] or ""
        cur = None
        for line in text.splitlines():
            if "排班表" in line and "周" in line:
                t = _parse_title(line)
                if t:
                    cur = {"name": t[0], "sunday": t[1], "data": {}}
                    weeks.append(cur)
                continue
            if cur is None:
                continue
            if line.strip().startswith("日期,"):
                continue
            cells = line.split(",")
            sh = _norm_shift_label(cells[0])
            if not sh:
                continue
            vals = [_norm_cell(x) for x in cells[1:8]]
            while len(vals) < 7:
                vals.append(None)
            cur["data"][sh] = vals[:7]
    return weeks


def _week_monday(week):
    return week["sunday"] - timedelta(days=6)


def find_duty_cell(weeks, d, shift):
    """按自然日定位排班表某班次的值班人（找不到该日期返回 None）。"""
    for w in weeks:
        mon = _week_monday(w)
        if mon <= d <= w["sunday"]:
            cells = w["data"].get(shift, [None] * 7)
            idx = (d - mon).days
            return cells[idx] if idx < 7 else None
    return None


def duty_row_for_date(weeks, d):
    """某天所有班次的值班人 {shift: value or None}。"""
    return {s: find_duty_cell(weeks, d, s) for s in SHIFTS}


def salary_for_range(weeks, start, end):
    """按自然日归属统计 [start,end] 工资。
    返回 (rows[(name,{shift:cnt},amt)], yue_by_week, yue_by_month)。"""
    cnt = defaultdict(lambda: defaultdict(int))
    yue_by_week = defaultdict(lambda: defaultdict(int))
    yue_by_month = defaultdict(int)
    for w in weeks:
        mon = _week_monday(w)
        for sh, cells in w["data"].items():
            for i, cell in enumerate(cells):
                d = mon + timedelta(days=i)
                if not (start <= d <= end) or not cell:
                    continue
                if cell.startswith(YUE_PREFIX):
                    yue_by_week[w["name"]][cell] += 1
                    yue_by_month[cell] += 1
                else:
                    cnt[cell][sh] += 1
    rows = []
    for n, c in cnt.items():
        amt = sum(c[s] * PRICE[s] for s in SHIFTS)
        rows.append((n, c, amt))
    rows.sort(key=lambda r: (-r[2], r[0]))
    return rows, yue_by_week, yue_by_month


def yue_text(yue_by_week, yue_by_month, week_order=None, total_label="月合计"):
    """total_label 由调用方按统计区间给：月报传「月合计」，周报传「本周合计」。"""
    order = week_order or list(yue_by_week.keys())
    parts = ["%s：%s" % (w, "、".join("%s %d次" % (k, v) for k, v in yue_by_week[w].items()))
             for w in order if w in yue_by_week]
    total = "、".join("%s %d次" % (k, v) for k, v in yue_by_month.items()) if yue_by_month else "无"
    return "按周：" + ("；".join(parts) if parts else "无") + "。%s：" % total_label + total + "（仅统计次数，不计工资）"


def salary_table_html(rows):
    headers = ["姓名"] + [SHIFT_SYM[s] for s in SHIFTS] + ["金额(元)"]
    out = []
    for n, c, amt in rows:
        out.append([n] + [str(c[s]) for s in SHIFTS] + [str(amt)])
    grand = sum(r[2] for r in rows)
    out.append(["合计"] + [str(sum(r[1][s] for r in rows)) for s in SHIFTS] + [str(grand)])
    return tbl(headers, out, bold_last=True), grand


def flow_table_html(flows):
    """时段为行、日期为列的横向长表。"""
    headers = ["指标"] + [f["date"].strftime("%m-%d") for f in flows]
    week = ["星期"] + [f["weekday"][1] for f in flows]
    early = ["早班 ②③"] + [str(f["early"]) for f in flows]
    after = ["下午班 ④⑤⑥"] + [str(f["after"]) for f in flows]
    evening = ["晚班 ⑦"] + [str(f["evening"]) for f in flows]
    return tbl(headers, [week, early, after, evening], small=True)
