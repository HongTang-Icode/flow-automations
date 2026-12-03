# 个人日报 Daily News

给红糖自己的两封邮件：**21:30 明日预告**（主角）+ **06:50 今日速报**（短行卡片配角）。
两封都发到 `1746335040@qq.com`，课表段直接复用 `common/course.py.build_lines`，不建独立课表任务。

## 运行

```bash
export MAIL_PASSWORD=$(python3 -c 'import json;print(json.load(open("secrets.local.json"))["MAIL_PASSWORD"])')

# 先预览，不发邮件
python3 tasks/daily-news/build.py --mode evening --dry-run
python3 tasks/daily-news/build.py --mode morning --dry-run

# 真发
python3 tasks/daily-news/build.py --mode evening
python3 tasks/daily-news/build.py --mode morning
```

`--date YYYY-MM-DD` 可覆盖"今天"，仅用于测试。

## 两封分工

| 邮件 | 时间 | 内容 |
|---|---|---|
| 晚间明日预告 | 21:30 | 明日天气（新洲主卡，给晒被/洗衣/穿衣/带伞结论）+ 后日/大后日天气；古田二路、汉川马口只报天气；明日课表（两人+共同空闲）；今晚可做；预警 |
| 早间今日速报 | 06:50 | 分短行卡片：今日天气（含洗晒结论）、我的课表（一节课一行）、70k 课表、明日预告、另外两地天气、预警（有才输出）。排版原则是扫读优先，不把多段信息挤在同一行 |

## 数据源

- **天气**：Open-Meteo `api.open-meteo.com`，免费无鉴权，坐标写在 `config.json.weather.locations`。
  - `config.json.weather.advice_index` 是唯一开关：**0=武汉生物工程学院（新洲），1=硚口区古田二路，2=汉川市马口镇**。当前 `0`。
  - 只改这一个数字决定"我在哪"：该地点出洗晒建议和预警，另外两地只报天气。
  - 坐标：学校 30.7173624,114.5198287；古田二路 30.60126,114.197939；马口镇 30.56649,113.82544。
- **课表**：超星公开接口，uuid 在 `common/course_sources.json`。`sources` 为 `["红糖","70k"]`，自己的排前面。
- **新闻**：首版留空。等信源清单确定后接入，不编造内容。
- **待办/截止日**：暂无数据源，暂不输出。

## 天气规则（`common/weather.py`）

- 晒被：日照 ≥3h、无降水、降水概率 <40%、湿度 <88% 才判"适合"；雷暴/降雪/有雨一律"不适合"。
- 洗衣：同晒被逻辑；有雨建议暂缓或烘干；阴天可洗但干得慢。
- 穿衣：按最低温分档；比今天最高温降 ≥6℃ 追加"加件外套"。
- 带伞：降水概率 ≥40% 或降水 ≥1mm 或天气码为雨雪/雷暴。
- 预警：雷暴、降雪、单日降水 ≥25mm、降温 ≥8℃、大风 ≥40km/h、雾。预警标题会写明地点，只对 `advice_index` 指向的地点计算。

取数失败时显式写"取数失败"，**不显示"无课/无雨"**。没有预警时不输出空的"预警"段。

## 不做跨次对比

定时任务每次都是全新环境 clone，留不下上次运行结果，因此不做"与上次/昨晚预报是否一致"的对比，也不写状态快照文件——那种对比在云端是假信息。

## 邮箱

`config.json.env` 里 SENDER/RECEIVER 都是 `1746335040@qq.com`，授权码只从环境变量 `MAIL_PASSWORD` 读，永不入库。
