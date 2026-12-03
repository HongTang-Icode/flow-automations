#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""课程域数据源：超星课表接口拉取 + 标准化。
只做「uuid + 日期范围 -> 标准课程列表」，不含提醒/邮件逻辑。
接口公开无需鉴权；curriculumUuid 写在 config，不算 Secret。
注意：接口自带 realCurrentWeek 可能远超 maxWeek（学期已结束），
本模块一律按 firstWeekDate + 真实日期算教学周，不信该字段。
"""
import json
import urllib.parse
import urllib.request
from datetime import date, datetime, timedelta, timezone

API = "https://kb.chaoxing.com/curriculum/getOtherLessons"
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/120.0 Safari/537.36")
TZ8 = timezone(timedelta(hours=8))


class CourseSourceError(Exception):
    """数据源异常：拉取失败/返回异常/关键字段缺失/课程列表为空。
    提醒层必须显式报错，不要静默拿旧数据兜底。"""


def fetch(uuid, timeout=20):
    """按 curriculumUuid 拉原始 data 段；urllib 默认 UA 会被 403，必须带 UA。"""
    url = API + "?curriculumUuid=" + urllib.parse.quote(uuid)
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            d = json.loads(r.read().decode("utf-8"))
    except Exception as e:
        raise CourseSourceError("请求失败 %s: %s" % (uuid, e))
    if d.get("result") != 1 or not isinstance(d.get("data"), dict):
        raise CourseSourceError("返回异常 %s: result=%s msg=%s" %
                                (uuid, d.get("result"), d.get("msg")))
    return d["data"]


def _time_of(configs, begin, length):
    """节次 -> (开始, 结束)。configs 是 ["08:00-08:45", ...]，下标从 0 起。"""
    s, e = begin - 1, begin + length - 2
    if s < 0 or e >= len(configs):
        raise CourseSourceError("节次越界: begin=%s length=%s，时间配置共 %d 节" %
                                (begin, length, len(configs)))
    return configs[s].split("-")[0], configs[e].split("-")[1]


def parse(data):
    """原始 data -> 标准化课表 {uuid, 学期元信息, lessons:[...]}。"""
    c = data.get("curriculum") or {}
    configs = c.get("lessonTimeConfigArray") or []
    fw = c.get("firstWeekDate")
    first_week = (datetime.fromtimestamp(fw / 1000.0, TZ8).date()
                  if isinstance(fw, (int, float)) else None)
    raw = data.get("lessonArray")
    if not isinstance(raw, list) or not raw:
        raise CourseSourceError("课程列表为空或缺失，拒绝返回空课表")
    lessons = []
    for x in raw:
        try:
            name = x["name"]
            dow = int(x["dayOfWeek"])
            begin = int(x["beginNumber"])
            length = int(x["length"])
            weeks = sorted({int(w) for w in str(x["weeks"]).split(",") if w.strip()})
            start, end = _time_of(configs, begin, length)
        except (KeyError, ValueError, TypeError) as e:
            raise CourseSourceError("课程字段异常(%s): %s" % (x.get("name"), e))
        lessons.append({
            "name": name,
            "teacher": x.get("teacherName") or "",
            "location": x.get("location") or "",
            "weekday": dow,                 # 1=周一 ... 7=周日
            "start": start, "end": end,
            "start_period": begin, "end_period": begin + length - 1,
            "weeks": weeks,
        })
    lessons.sort(key=lambda l: (l["weekday"], l["start"]))
    # 把 10 个节次配置两两并成 5 个时段，供两人空闲/同忙对比用
    slots = []
    for i in range(0, len(configs) - 1, 2):
        slots.append(("%s-%s" % (configs[i].split("-")[0], configs[i + 1].split("-")[1]),
                      i + 1, i + 2))
    return {
        "uuid": c.get("uuid"),
        "school_year": c.get("schoolYear"),
        "semester": c.get("semester"),
        "first_week": first_week,
        "max_week": c.get("maxWeek"),
        "real_current_week": c.get("realCurrentWeek"),
        "lessons": lessons,
        "slots": slots,
    }


def load(uuid):
    """便捷入口：uuid -> 标准课表。"""
    return parse(fetch(uuid))


def week_of(day, course):
    """真实日期对应的教学周；早于开学或超过 maxWeek 返回 None。"""
    first = course.get("first_week")
    if not first or day < first:
        return None
    n = (day - first).days // 7 + 1
    if course.get("max_week") and n > course["max_week"]:
        return None
    return n


def lessons_for_date(day, course):
    """某天的课程列表（按开始时间排序）。"""
    w = week_of(day, course)
    if w is None:
        return []
    return [dict(l, date=day, week=w)
            for l in course["lessons"]
            if l["weekday"] == day.isoweekday() and w in l["weeks"]]


def lessons_for_range(start, end, course):
    """日期区间 -> {date: [课程...]}，含无课的日期。"""
    out = {}
    d = start
    while d <= end:
        out[d] = lessons_for_date(d, course)
        d += timedelta(days=1)
    return out


def collect(uuids, start, end):
    """多课表：逐个拉取，按日期分组。单个失败不影响其余，失败原因写进 errors。

    返回 {"sources": {uuid: 元信息或错误}, "by_date": {date: {uuid: [课程...]}},
          "errors": {uuid: 原因}}
    """
    sources, by_date, errors, meta = {}, {}, {}, {}
    for uuid in uuids:
        try:
            course = load(uuid)
        except CourseSourceError as e:
            errors[uuid] = str(e)
            sources[uuid] = {"error": str(e)}
            continue
        sources[uuid] = {
            "school_year": course["school_year"],
            "semester": course["semester"],
            "first_week": course["first_week"].isoformat() if course["first_week"] else None,
            "lesson_count": len(course["lessons"]),
        }
        meta[uuid] = course
        for d, lessons in lessons_for_range(start, end, course).items():
            by_date.setdefault(d, {})[uuid] = lessons
    return {"sources": sources, "by_date": by_date, "errors": errors, "_meta": meta}


# ==================== 渲染层：按距离决定详细度 ====================
# 详细度由「距基准日天数」决定，不绑定某个具体日期——
# 早上发：0=带时间详情，1=只课程名，2=只节数；晚上发把基准日设为明天即可。
LEVEL_FULL = "full"      # 时间 + 课名 + 地点
LEVEL_NAMES = "names"    # 只有课程名
LEVEL_COUNT = "count"    # 只有节数
DEFAULT_PLAN = {0: LEVEL_FULL, 1: LEVEL_NAMES, 2: LEVEL_COUNT}
WEEKCN = ["周一", "周二", "周三", "周四", "周五", "周六", "周日"]


def detail_plan(base_day, days=3, plan=None):
    """base_day 起连续 days 天 -> [(date, level)]。plan 覆盖默认分级。"""
    p = dict(DEFAULT_PLAN)
    p.update(plan or {})
    return [(base_day + timedelta(days=i), p.get(i, LEVEL_COUNT)) for i in range(days)]


def _label(day, base_day):
    n = (day - base_day).days
    return {0: "今日", 1: "明日", 2: "后日"}.get(n, day.strftime("%m-%d"))


def render_day(day, today, by_name, level, show_time=True):
    """渲染一天。by_name: {显示名: [课程...] 或 None（None=取数失败）}；
    today 是真实今天，用于今日/明日标签。取数失败绝不渲染成「无课」。"""
    label = _label(day, today)
    head = "%s(%s)" % (label, WEEKCN[day.weekday()])
    failed = [n for n, v in by_name.items() if v is None]
    ok = {n: v for n, v in by_name.items() if v is not None}
    if len(failed) == len(by_name):
        return ["%s课表未取到（数据源异常）" % label]
    if not any(ok.values()):
        lines = ["%s无课" % label]
    elif level == LEVEL_COUNT:
        parts = ["%s %d节" % (n, len(v)) if v else "%s 无课" % n
                 for n, v in ok.items()]
        lines = ["%s：%s" % (head, " / ".join(parts))]
    else:
        lines = [head]
        for name, lessons in ok.items():
            if not lessons:
                lines.append("  %s 无课" % name)
            elif level == LEVEL_NAMES:
                lines.append("  %s：%s" % (name, "、".join(l["name"] for l in lessons)))
            else:
                lines.append("  %s %d节" % (name, len(lessons)))
                for l in lessons:
                    lines.append("    %s-%s  %s%s" %
                                 (l["start"], l["end"], l["name"],
                                  ("  @" + l["location"]) if show_time and l["location"] else ""))
    return lines + ["  %s 取数失败，无法判断有无课" % n for n in failed]


def _norm_loc(loc):
    """地点归一化：去 @、空格、统一大小写，避免 16#205d 与 @16#205D 漏判。"""
    return (loc or "").replace("@", "").replace(" ", "").strip().upper()


def same_class(day, by_name, courses_by_name):
    """真·一起上课：两人同日、节次重叠、地点相同、周次有交集。

    返回 [{时段, 地点, 课程:[{人,课名}]}]；不同教室的同时有课不算。

    备注：本学期 70k/红糖 两份课表没有同地点共课，用不到；
    函数保留，换学期/换人后可能命中，不要删。
    """
    names = list(by_name.keys())
    if len(names) < 2:
        return []
    out = []
    for x in by_name[names[0]]:
        for y in by_name[names[1]]:
            if x["weekday"] != y["weekday"]:
                continue
            if x["start_period"] > y["end_period"] or y["start_period"] > x["end_period"]:
                continue
            if not _norm_loc(x["location"]) or _norm_loc(x["location"]) != _norm_loc(y["location"]):
                continue
            weeks = sorted(set(x["weeks"]) & set(y["weeks"]))
            if not weeks:
                continue
            out.append({
                "slots": "%d-%d节" % (max(x["start_period"], y["start_period"]),
                                     min(x["end_period"], y["end_period"])),
                "location": x["location"],
                "weeks": weeks,
                "courses": [{"name": n, "course": l["name"]}
                            for n, l in ((names[0], x), (names[1], y))],
            })
    return out


def build_lines(sources, base_offset=0, days=3, plan=None, show_time=True,
                show_shared=False, today=None):
    """组装多课表提醒正文行——日报插课表段只需这一行。

    sources: [{"uuid": "...", "name": "显示名"}, ...]
    返回 (lines, info)：lines 是文本行列表；info 含 today/base/by_date/errors 供标题统计用。
    不碰邮件、不读 config，调用方自己决定把这些行塞进日报的哪个位置。
    """
    today = today or datetime.now(TZ8).date()
    base = today + timedelta(days=base_offset)
    window = detail_plan(base, days, plan)
    uuids = [s["uuid"] for s in sources]
    names = {s["uuid"]: s["name"] for s in sources}

    got = collect(uuids, window[0][0], window[-1][0])
    metas = {names[u]: c for u, c in got["_meta"].items()}
    lines = []
    for day, level in window:
        by_name = {names[u]: (None if u in got["errors"]
                              else got["by_date"].get(day, {}).get(u, [])) for u in uuids}
        lines += render_day(day, today, by_name, level, show_time)
        if show_shared and level == LEVEL_FULL and not got["errors"]:
            shared = shared_slots(day, by_name, metas)
            if shared:
                lines.append("  " + "；".join(shared))
    for u, err in got["errors"].items():
        lines.append("取数失败原因（%s）：%s" % (names[u], err))
    return lines, {"today": today, "base": base, "by_date": got["by_date"],
                   "errors": got["errors"]}


def shared_slots(day, by_name, courses_by_name):
    """两人时段对比：共同空闲 + 同地点一起上课（有才输出）。"""
    names = list(by_name.keys())
    if len(names) < 2:
        return []
    slots = None
    for n in names:
        if courses_by_name.get(n, {}).get("slots"):
            slots = courses_by_name[n]["slots"]
            break
    free = []
    if slots:
        for label, s, e in slots:
            has = {n: any(l["start_period"] <= e and l["end_period"] >= s
                          for l in by_name[n]) for n in names}
            if not any(has.values()):
                free.append(label)
    out = []
    for s in same_class(day, by_name, courses_by_name):
        out.append("一起上课：%s %s（%s）" %
                   (s["slots"], s["location"],
                    " / ".join("%s:%s" % (c["name"], c["course"]) for c in s["courses"])))
    if free:
        out.append("共同空闲：" + "、".join(free))
    return out
