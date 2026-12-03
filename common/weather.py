#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""天气域共享模块：Open-Meteo 免费接口（无鉴权）+ 洗晒/洗衣/穿衣建议。
只做「地点列表 + 天数 -> 逐日天气」和规则化结论，不碰邮件、不读 config。
"""
import json
import urllib.parse
import urllib.request

API = "https://api.open-meteo.com/v1/forecast"
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/120.0 Safari/537.36")

DAILY_VARS = [
    "weather_code", "temperature_2m_max", "temperature_2m_min",
    "precipitation_sum", "precipitation_probability_max",
    "sunshine_duration", "wind_speed_10m_max", "relative_humidity_2m_mean",
]

CODE_CN = {
    0: "晴", 1: "晴间多云", 2: "多云", 3: "阴",
    45: "雾", 48: "雾凇",
    51: "小毛毛雨", 53: "毛毛雨", 55: "大毛毛雨",
    56: "冻毛毛雨", 57: "冻毛毛雨",
    61: "小雨", 63: "中雨", 65: "大雨",
    66: "冻雨", 67: "冻雨",
    71: "小雪", 73: "中雪", 75: "大雪", 77: "米雪",
    80: "阵雨", 81: "阵雨", 82: "强阵雨", 85: "阵雪", 86: "强阵雪",
    95: "雷阵雨", 96: "雷阵雨伴冰雹", 99: "强雷暴伴冰雹",
}

CLEAR_CODES = {0, 1, 2}
RAIN_CODES = {51, 53, 55, 56, 57, 61, 63, 65, 66, 67, 80, 81, 82}
STORM_CODES = {95, 96, 99}
SNOW_CODES = {71, 73, 75, 77, 85, 86}
FOG_CODES = {45, 48}


class WeatherSourceError(Exception):
    """天气数据源异常：调用方必须显式标注，不能拿旧数据冒充实时预报。"""


def _num(v, default=0.0):
    try:
        return float(v)
    except (TypeError, ValueError):
        return default


def fetch(location, days=5, timeout=20):
    """单个地点 -> 逐日天气列表。任一天字段缺失即视为取数失败。"""
    params = {
        "latitude": location["lat"],
        "longitude": location["lon"],
        "daily": ",".join(DAILY_VARS),
        "timezone": "Asia/Shanghai",
        "forecast_days": days,
    }
    url = API + "?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            data = json.loads(r.read().decode("utf-8"))
    except Exception as e:
        raise WeatherSourceError("请求失败 %s: %s" % (location.get("name"), e))
    daily = data.get("daily") or {}
    times = daily.get("time") or []
    if not times or any(not daily.get(k) for k in DAILY_VARS):
        raise WeatherSourceError("返回字段缺失 %s" % location.get("name"))
    rows = []
    for i, t in enumerate(times):
        code = int(_num(daily["weather_code"][i]))
        rows.append({
            "date": t,
            "code": code,
            "text": CODE_CN.get(code, "未知天气(%s)" % code),
            "tmax": _num(daily["temperature_2m_max"][i]),
            "tmin": _num(daily["temperature_2m_min"][i]),
            "precip": _num(daily["precipitation_sum"][i]),
            "prob": int(_num(daily["precipitation_probability_max"][i])),
            "sun_hours": round(_num(daily["sunshine_duration"][i]) / 3600.0, 1),
            "wind": _num(daily["wind_speed_10m_max"][i]),
            "humidity": int(_num(daily["relative_humidity_2m_mean"][i])),
        })
    return rows


def load_all(locations, days=5, timeout=12):
    """多地点拉取：单个失败不影响其余。返回 (by_key, errors)。"""
    by_key, errors = {}, {}
    for loc in locations:
        try:
            by_key[loc["key"]] = fetch(loc, days, timeout)
        except WeatherSourceError as e:
            by_key[loc["key"]] = None
            errors[loc["key"]] = str(e)
    return by_key, errors


def named_day(i):
    """相对今天的日标签。"""
    return {0: "今日", 1: "明日", 2: "后日", 3: "大后日"}.get(i, "第%d日" % (i + 1))


def day_label(row):
    """12-04(周五) 形式。"""
    import datetime as _dt
    d = _dt.date.fromisoformat(row["date"])
    wd = ["周一", "周二", "周三", "周四", "周五", "周六", "周日"][d.weekday()]
    return "%s(%s)" % (d.strftime("%m-%d"), wd)


def brief(row):
    """一行天气：12-04(周五) 14~22℃ 小雨 · 降水71%"""
    return "%s %.0f~%.0f℃ %s · 降水%d%%" % (
        day_label(row), row["tmin"], row["tmax"], row["text"], row["prob"])


def _clothing(row, today_row=None):
    tmin, tmax = row["tmin"], row["tmax"]
    if tmin < 5:
        s = "厚羽绒服/棉服"
    elif tmin < 10:
        s = "羽绒服或厚外套+毛衣"
    elif tmin < 15:
        s = "外套+毛衣/卫衣"
    elif tmin < 20:
        s = "薄外套/长袖"
    elif tmin < 25:
        s = "短袖/薄长袖"
    else:
        s = "短袖"
    if today_row and tmax < today_row["tmax"] - 6:
        s += "；比今天明显降温，加件外套"
    return s


def advise(row, today_row=None):
    """给主地点用的四条结论 + 是否预警。规则保守，宁可少晒不要误晒。"""
    code, prob, precip = row["code"], row["prob"], row["precip"]
    rainy = code in RAIN_CODES or prob >= 40 or precip >= 1.0
    storm = code in STORM_CODES
    snow = code in SNOW_CODES
    sunny = code in CLEAR_CODES and row["sun_hours"] >= 3.0

    if rainy or snow or storm:
        dry = "不适合（有降水/日照不足）"
        wash = "暂缓或改用烘干"
    elif sunny and row["humidity"] < 88:
        dry = "适合"
        wash = "适合洗+晾"
    elif sunny:
        dry = "尚可，但湿度偏高"
        wash = "可洗，建议通风或烘干"
    else:
        dry = "一般（日照不足）"
        wash = "可洗但干得慢"

    umbrella = "带伞" if rainy or snow or storm else "不用带伞"
    clothing = _clothing(row, today_row)

    alerts = []
    if storm:
        alerts.append("%s 雷暴" % day_label(row))
    if snow:
        alerts.append("%s 降雪" % day_label(row))
    if precip >= 25:
        alerts.append("%s 降水 %.0fmm" % (day_label(row), precip))
    if today_row and row["tmax"] < today_row["tmax"] - 8:
        alerts.append("%s 降温 %.0f℃" % (day_label(row), today_row["tmax"] - row["tmax"]))
    if row["wind"] >= 40:
        alerts.append("%s 大风 %.0fkm/h" % (day_label(row), row["wind"]))
    if code in FOG_CODES:
        alerts.append("%s 有雾，通勤留时间" % day_label(row))

    return {"dry": dry, "wash": wash, "clothing": clothing,
            "umbrella": umbrella, "alerts": alerts}
