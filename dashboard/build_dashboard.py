# -*- coding: utf-8 -*-
"""
从项目数据生成单文件可视化大屏 dashboard/index.html。

数据来源（全部只读）：
  data/sample.csv      刷卡记录
  data/dim_date.csv    日历表
  result.csv           12 个指标结果（run_all.sh 产物）

运行：python dashboard/build_dashboard.py
生成：dashboard/index.html  （纯静态单文件，双击即可打开，不依赖网络与任何库）
"""
import csv
import io
import json
import os
from collections import defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DATA = os.path.join(ROOT, "data")
OUT = os.path.join(HERE, "index.html")


def readcsv(path):
    with io.open(path, encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


recs = readcsv(os.path.join(DATA, "sample.csv"))
dim = {r["dt"]: r for r in readcsv(os.path.join(DATA, "dim_date.csv"))}
res_path = os.path.join(ROOT, "result.csv")
res = readcsv(res_path) if os.path.exists(res_path) else []

days = sorted({r["trade_time"][:10] for r in recs})
ndays = len(days)

hourly = [0] * 24
daily = defaultdict(int)
line_total = defaultdict(int)
station_total = defaultdict(int)
station_in = defaultdict(int)
station_out = defaultdict(int)
in_total = 0
out_total = 0
heat = [[0] * 24 for _ in range(3)]
month_total = defaultdict(int)
month_days = defaultdict(set)
type_days = [set(), set(), set()]


def dtype(dt):
    """0=工作日 1=周末 2=节假日（互斥，节假日优先）"""
    d = dim.get(dt)
    if not d:
        return 0
    if int(d["is_holiday"]) == 1:
        return 2
    if int(d["is_workday"]) == 1:
        return 0
    return 1


for dt in days:
    type_days[dtype(dt)].add(dt)

for r in recs:
    ts = r["trade_time"]
    dt, h = ts[:10], int(ts[11:13])
    hourly[h] += 1
    daily[dt] += 1
    line_total[r["line_name"]] += 1
    st = r["station"]
    station_total[st] += 1
    if r["in_out"] == "IN":
        station_in[st] += 1
        in_total += 1
    else:
        station_out[st] += 1
        out_total += 1
    heat[dtype(dt)][h] += 1
    ym = dt[:7]
    month_total[ym] += 1
    month_days[ym].add(dt)

heat_avg = [
    [round(v / max(len(type_days[t]), 1), 2) for v in heat[t]]
    for t in range(3)
]


def avg_for(pred):
    ds = [d for d in days if pred(d)]
    return round(sum(daily[d] for d in ds) / len(ds), 4) if ds else 0.0


calendar = {
    "workday": avg_for(lambda d: dtype(d) == 0),
    "weekend": avg_for(lambda d: dtype(d) == 1),
    "holiday": avg_for(lambda d: dtype(d) == 2),
    "nonholiday": avg_for(lambda d: int(dim.get(d, {}).get("is_holiday", 0)) == 0),
    "counts": [len(type_days[t]) for t in range(3)],
}

daily_list = [
    {
        "dt": d,
        "label": d[5:],
        "v": daily[d],
        "t": dtype(d),
    }
    for d in days
]
ma7 = []
for i in range(len(daily_list)):
    if i < 6:
        ma7.append(None)
    else:
        ma7.append(round(sum(x["v"] for x in daily_list[i - 6:i + 1]) / 7.0, 2))

workday_vals = [daily[d] for d in days if dtype(d) == 0]
mean_wd = sum(workday_vals) / len(workday_vals) if workday_vals else 0
var_wd = sum((v - mean_wd) ** 2 for v in workday_vals) / len(workday_vals) if workday_vals else 0
cv = round((var_wd ** 0.5) / mean_wd, 4) if mean_wd else 0

lines = [
    {"name": k, "v": round(v / ndays, 4)}
    for k, v in sorted(line_total.items(), key=lambda x: -x[1])
]
stations = [
    {
        "name": k,
        "v": round(v / ndays, 4),
        "in": station_in[k],
        "out": station_out[k],
        "ratio": round(station_out[k] / station_in[k], 4) if station_in[k] else 0,
    }
    for k, v in sorted(station_total.items(), key=lambda x: -x[1])
]
monthly = []
for ym in sorted(month_total):
    monthly.append({
        "ym": ym,
        "name": "%d月" % int(ym[5:7]),
        "v": round(month_total[ym] / len(month_days[ym]), 4),
        "days": len(month_days[ym]),
    })

# 累计计数异常：按卡号+时间排序后做相邻差分
srt = sorted(recs, key=lambda r: (r["card_id"], r["trade_time"]))
neg = dup = diffs = 0
prev_card = None
prev_c = 0
for r in srt:
    c = int(r["counter"])
    if r["card_id"] != prev_card:
        prev_card, prev_c = r["card_id"], c
        continue
    d = c - prev_c
    diffs += 1
    if d < 0:
        neg += 1
    elif d == 0:
        dup += 1
    prev_c = c
quality = {
    "rate": round((neg + dup) / diffs, 4) if diffs else 0,
    "neg": neg,
    "dup": dup,
    "normal": diffs - neg - dup,
    "total": diffs,
}

peak_hour = max(range(24), key=lambda h: hourly[h])
morning = hourly[7] + hourly[8]
evening = hourly[17] + hourly[18]

# 12 个指标结果（保持仓库已交付数值，不做任何改写）
groups = {}
for r in res:
    mid = r["metric_id"]
    g = groups.setdefault(mid, {"id": mid, "name": r["metric_name"], "rows": []})
    g["rows"].append({"k": r["dim_key"], "v": float(r["value"]), "u": r["unit"]})
metrics = [groups[k] for k in sorted(groups)]

meta = {
    "records": len(recs),
    "days": ndays,
    "start": days[0],
    "end": days[-1],
    "lines": len(line_total),
    "stations": len(station_total),
    "cards": len({r["card_id"] for r in recs}),
    "peak_hour": peak_hour,
    "in_total": in_total,
    "out_total": out_total,
}

payload = {
    "meta": meta,
    "metrics": metrics,
    "hourly": [round(v / ndays, 2) for v in hourly],
    "hourly_total": hourly,
    "daily": daily_list,
    "ma7": ma7,
    "lines": lines,
    "stations": stations,
    "heat": {"labels": ["工作日", "周末", "节假日"], "data": heat_avg},
    "calendar": calendar,
    "monthly": monthly,
    "stability": {"cv": cv, "vals": workday_vals},
    "quality": quality,
    "peak": {
        "hour": peak_hour,
        "morning": round(morning / ndays, 2),
        "evening": round(evening / ndays, 2),
    },
    "inout": {"in": in_total, "out": out_total},
}

TEMPLATE = r'''<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>城市公共交通刷卡数据客流分析系统</title>
<style>
:root{
  --bg:#040a14; --panel:rgba(11,23,41,.74); --line:rgba(80,170,255,.17);
  --cyan:#33e1ff; --blue:#4d8bff; --purple:#a377ff; --pink:#ff5fa8;
  --green:#2fe3a8; --amber:#ffc55c; --text:#e9f5ff; --muted:#7d99ba;
}
*{box-sizing:border-box}
html,body{margin:0;padding:0;min-height:100%}
body{
  background:radial-gradient(1200px 700px at 12% -10%,rgba(30,90,170,.24),transparent 60%),
             radial-gradient(1000px 620px at 90% 0%,rgba(120,60,210,.18),transparent 62%),
             radial-gradient(900px 700px at 55% 110%,rgba(0,140,190,.13),transparent 60%),
             var(--bg);
  color:var(--text);
  font-family:"Microsoft YaHei","PingFang SC","Segoe UI",Arial,sans-serif;
  -webkit-font-smoothing:antialiased;
}
.gridbg{position:fixed;inset:0;pointer-events:none;z-index:0;
  background-image:linear-gradient(rgba(90,160,230,.045) 1px,transparent 1px),
                   linear-gradient(90deg,rgba(90,160,230,.045) 1px,transparent 1px);
  background-size:46px 46px;
  mask-image:linear-gradient(180deg,rgba(0,0,0,.9),rgba(0,0,0,.25));
  -webkit-mask-image:linear-gradient(180deg,rgba(0,0,0,.9),rgba(0,0,0,.25));
}
.scan{position:fixed;left:0;right:0;top:0;height:2px;z-index:3;
  background:linear-gradient(90deg,transparent,var(--cyan),var(--purple),transparent);
  opacity:.65;box-shadow:0 0 18px rgba(51,225,255,.6)}
.orb{position:fixed;border-radius:50%;filter:blur(90px);pointer-events:none;z-index:0}
.orb1{width:420px;height:420px;left:-140px;top:12%;background:rgba(30,120,220,.16)}
.orb2{width:380px;height:380px;right:-130px;top:48%;background:rgba(140,70,230,.13)}
.wrap{max-width:1640px;margin:0 auto;padding:22px 26px 42px;position:relative;z-index:2}
.topbar{display:flex;align-items:center;justify-content:space-between;gap:20px;flex-wrap:wrap;
  padding:16px 22px;border:1px solid var(--line);border-radius:16px;
  background:linear-gradient(100deg,rgba(14,32,58,.9),rgba(12,24,44,.72));
  position:relative;overflow:hidden;box-shadow:0 12px 40px rgba(0,0,0,.3)}
.topbar:before{content:"";position:absolute;top:0;left:0;right:0;height:2px;
  background:linear-gradient(90deg,transparent,var(--cyan) 25%,var(--purple) 70%,transparent)}
.brand{display:flex;align-items:center;gap:16px}
.logo{width:46px;height:46px;border-radius:13px;display:grid;place-items:center;flex:none;
  background:linear-gradient(140deg,rgba(51,225,255,.22),rgba(163,119,255,.2));
  border:1px solid rgba(51,225,255,.45);box-shadow:0 0 26px rgba(51,225,255,.28),inset 0 0 18px rgba(51,225,255,.12)}
h1{font-size:20px;letter-spacing:1.2px;margin:0;font-weight:700}
.sub{font-size:10px;letter-spacing:2.1px;color:var(--muted);margin-top:6px;text-transform:uppercase}
.top-right{display:flex;align-items:center;gap:12px;flex-wrap:wrap;justify-content:flex-end}
.status{font-size:12px;color:var(--muted);display:flex;align-items:center;gap:8px;white-space:nowrap}
.status b{color:var(--cyan);font-family:Consolas,monospace;font-weight:500;letter-spacing:.5px}
.dot{width:7px;height:7px;border-radius:50%;background:var(--green);box-shadow:0 0 10px var(--green);
  animation:pulse 2s infinite}
@keyframes pulse{50%{opacity:.35;box-shadow:0 0 3px var(--green)}}
.chips{display:flex;gap:7px;flex-wrap:wrap}
.chip-s{padding:5px 10px;border:1px solid rgba(90,160,230,.22);border-radius:20px;
  font-size:11px;color:#9fc0e2;background:rgba(30,70,120,.15);white-space:nowrap}
.btn{padding:8px 14px;border:1px solid rgba(51,225,255,.42);border-radius:9px;cursor:pointer;
  font-size:12px;color:var(--cyan);background:rgba(51,225,255,.08);transition:.2s;white-space:nowrap}
.btn:hover{background:rgba(51,225,255,.2);box-shadow:0 0 18px rgba(51,225,255,.25)}
.kpis{display:grid;grid-template-columns:repeat(6,1fr);gap:14px;margin:18px 0 16px}
.kpi{border:1px solid var(--line);border-radius:14px;padding:15px 17px 13px;position:relative;overflow:hidden;
  background:linear-gradient(150deg,rgba(15,32,56,.86),rgba(9,20,36,.8));
  animation:rise .6s both;animation-delay:var(--d,0s)}
.kpi:after{content:"";position:absolute;left:0;top:0;width:34px;height:2px;background:var(--kc,var(--cyan));
  box-shadow:0 0 12px var(--kc,var(--cyan))}
.kpi .lab{font-size:12px;color:var(--muted);letter-spacing:.5px}
.kpi .row{display:flex;align-items:flex-end;justify-content:space-between;gap:8px;margin-top:8px}
.kpi .val{font-family:Consolas,"DIN Alternate",monospace;font-size:29px;font-weight:700;line-height:1;
  color:var(--kc,var(--cyan));text-shadow:0 0 22px color-mix(in srgb,var(--kc,var(--cyan)) 45%,transparent)}
.kpi .unit{font-size:11px;color:var(--muted);margin-left:5px;font-weight:400;text-shadow:none}
.kpi .foot{font-size:10.5px;color:#6d8bab;margin-top:9px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.kpi svg.spark{width:96px;height:30px;flex:none;opacity:.9}
.grid{display:grid;grid-template-columns:repeat(12,1fr);gap:16px}
.panel{border:1px solid var(--line);border-radius:14px;padding:15px 18px 16px;position:relative;overflow:hidden;
  background:var(--panel);backdrop-filter:blur(9px);-webkit-backdrop-filter:blur(9px);
  box-shadow:0 10px 34px rgba(0,0,0,.22);animation:rise .65s both;animation-delay:var(--d,0s)}
.panel:before{content:"";position:absolute;top:0;left:0;width:40px;height:2px;background:var(--cyan);box-shadow:0 0 14px var(--cyan)}
.panel:hover{border-color:rgba(51,225,255,.34)}
.s3{grid-column:span 3}.s4{grid-column:span 4}.s5{grid-column:span 5}
.s7{grid-column:span 7}.s8{grid-column:span 8}
.p-head{display:flex;justify-content:space-between;align-items:flex-start;gap:10px;margin-bottom:6px}
.p-title{font-size:14.5px;font-weight:650;letter-spacing:.6px}
.p-en{font-size:9.5px;letter-spacing:1.8px;color:#5f7fa4;margin-top:4px;text-transform:uppercase}
.p-tag{font-size:10.5px;color:var(--cyan);border:1px solid rgba(51,225,255,.26);
  padding:3px 9px;border-radius:20px;background:rgba(51,225,255,.06);white-space:nowrap}
.cv{width:100%}
svg.chart{width:100%;height:auto;display:block;overflow:visible}
svg text{font-family:"Microsoft YaHei",Arial,sans-serif}
.ax{fill:#6f8fb0;font-size:11px}
.val{fill:#c9e6ff;font-size:11px;font-family:Consolas,monospace}
.band{fill:rgba(255,197,92,.75);font-size:10px;letter-spacing:.5px}
.ln{animation:draw 1.5s ease forwards}
@keyframes draw{from{stroke-dasharray:3000;stroke-dashoffset:3000}to{stroke-dasharray:3000;stroke-dashoffset:0}}
@keyframes rise{from{opacity:0;transform:translateY(14px)}to{opacity:1;transform:none}}
@keyframes cellIn{from{opacity:0;transform:scale(.5)}to{opacity:1;transform:none}}
@keyframes fade{from{opacity:0}to{opacity:1}}
@keyframes numIn{from{opacity:0;transform:translateY(5px)}to{opacity:1;transform:none}}
.scale{display:flex;align-items:center;justify-content:flex-end;gap:8px;font-size:10px;color:var(--muted);margin-top:2px}
.scale i{display:block;width:120px;height:7px;border-radius:4px;
  background:linear-gradient(90deg,#10243f,#155a94,#22a8d8,#33e1ff,#a377ff)}
.hit{cursor:crosshair}
.range{display:flex;gap:5px}
.range button{font-size:10.5px;padding:4px 9px;border-radius:6px;cursor:pointer;
  border:1px solid rgba(90,160,230,.24);background:rgba(30,70,120,.12);color:#8fb0d2;transition:.2s}
.range button.on{color:#04101e;background:var(--cyan);border-color:var(--cyan);font-weight:700}
.range button:hover{border-color:var(--cyan)}
.mini{display:grid;grid-template-columns:1fr 1fr;gap:9px;margin-top:6px}
.mini div{border:1px solid rgba(90,160,230,.16);background:rgba(20,45,78,.35);border-radius:9px;padding:8px 10px}
.mini span{display:block;font-size:10.5px;color:var(--muted)}
.mini b{display:block;font-family:Consolas,monospace;font-size:17px;color:var(--cyan);margin-top:3px}
.legend{display:flex;flex-direction:column;gap:7px;margin-top:4px}
.lg{display:flex;align-items:center;gap:8px;font-size:11.5px;color:#a9c6e4}
.lg i{width:9px;height:9px;border-radius:2px;flex:none}
.lg b{margin-left:auto;font-family:Consolas,monospace;color:#dbefff}
.bigcenter{text-align:center;margin-top:2px}
.bigcenter .n{font-family:Consolas,monospace;font-size:30px;font-weight:700;color:var(--green);
  text-shadow:0 0 22px rgba(47,227,168,.4)}
.bigcenter .t{font-size:11px;color:var(--muted);margin-top:4px}
.note{font-size:11px;color:#87a8c9;margin-top:6px;line-height:1.6}
.note b{color:var(--amber);font-family:Consolas,monospace}
.overview{margin-top:18px;border:1px solid var(--line);border-radius:16px;padding:18px 20px 20px;
  background:linear-gradient(140deg,rgba(13,29,52,.8),rgba(9,20,36,.8));animation:rise .7s both;animation-delay:.6s}
.ov-head{display:flex;justify-content:space-between;align-items:baseline;flex-wrap:wrap;gap:8px;margin-bottom:15px}
.ov-head h2{font-size:16px;margin:0;letter-spacing:.8px}
.ov-head span{font-size:10px;color:var(--muted);letter-spacing:1.6px}
.ov-grid{display:grid;grid-template-columns:repeat(6,1fr);gap:11px}
.mc{border:1px solid rgba(90,160,230,.16);border-radius:11px;padding:11px 12px;
  background:rgba(20,44,76,.32);cursor:pointer;transition:.22s;position:relative;overflow:hidden}
.mc:hover{transform:translateY(-3px);border-color:rgba(51,225,255,.5);box-shadow:0 8px 22px rgba(0,160,230,.18)}
.mc .id{font-family:Consolas,monospace;font-size:11px;color:var(--cyan);letter-spacing:1px}
.mc .nm{font-size:11.5px;color:#b9d4ee;margin-top:5px;height:16px;overflow:hidden;white-space:nowrap;text-overflow:ellipsis}
.mc .mv{font-family:Consolas,monospace;font-size:19px;font-weight:700;color:#eaf7ff;margin-top:7px;line-height:1.1}
.mc .mu{font-size:10px;color:var(--muted);margin-top:4px;height:14px;overflow:hidden}
.mc:after{content:"";position:absolute;right:-14px;bottom:-14px;width:52px;height:52px;border-radius:50%;
  background:radial-gradient(circle,rgba(51,225,255,.14),transparent 70%)}
footer{margin-top:20px;display:flex;justify-content:space-between;gap:14px;flex-wrap:wrap;
  font-size:10.5px;color:#5f7b9c;border-top:1px solid rgba(90,160,230,.12);padding-top:14px}
#tip{position:fixed;z-index:99;pointer-events:none;opacity:0;transition:opacity .12s;
  background:rgba(6,18,34,.96);border:1px solid rgba(51,225,255,.4);border-radius:9px;
  padding:8px 11px;font-size:11.5px;color:#dceeff;line-height:1.7;box-shadow:0 8px 26px rgba(0,0,0,.5);
  max-width:260px}
#tip b{color:var(--cyan);font-family:Consolas,monospace}
#toast{position:fixed;right:24px;bottom:24px;z-index:100;opacity:0;transform:translateY(12px);
  transition:.3s;padding:11px 16px;border-radius:10px;font-size:12px;
  background:rgba(8,26,44,.96);border:1px solid rgba(51,225,255,.45);color:var(--cyan)}
#toast.on{opacity:1;transform:none}
@media(max-width:1250px){
  .kpis{grid-template-columns:repeat(3,1fr)}
  .s3,.s4,.s5,.s7,.s8{grid-column:span 6}
  .ov-grid{grid-template-columns:repeat(4,1fr)}
}
@media(max-width:760px){
  .wrap{padding:14px}
  .kpis{grid-template-columns:repeat(2,1fr)}
  .s3,.s4,.s5,.s7,.s8{grid-column:span 12}
  .ov-grid{grid-template-columns:repeat(2,1fr)}
  h1{font-size:16px}
}
</style>
</head>
<body>
<div class="gridbg"></div><div class="scan"></div>
<div class="orb orb1"></div><div class="orb orb2"></div>
<div id="tip"></div><div id="toast"></div>

<div class="wrap">
  <header class="topbar">
    <div class="brand">
      <div class="logo">
        <svg width="26" height="26" viewBox="0 0 26 26" fill="none">
          <path d="M3 17h20M5 17V9a2 2 0 0 1 2-2h12a2 2 0 0 1 2 2v8" stroke="#33e1ff" stroke-width="1.8" stroke-linecap="round"/>
          <path d="M5 12h16" stroke="#33e1ff" stroke-width="1.4" opacity=".7"/>
          <circle cx="8.5" cy="19.5" r="1.8" fill="#a377ff"/><circle cx="17.5" cy="19.5" r="1.8" fill="#a377ff"/>
          <path d="M8 5.5h10" stroke="#33e1ff" stroke-width="1.4" stroke-linecap="round" opacity=".8"/>
        </svg>
      </div>
      <div>
        <h1>城市公共交通刷卡数据客流分析系统</h1>
        <div class="sub">Urban Transit Smart-Card Passenger Flow Analytics</div>
      </div>
    </div>
    <div class="top-right">
      <div class="status"><span class="dot"></span> 数据已就绪 <b id="clock">--:--:--</b></div>
      <div class="chips" id="chips"></div>
      <label class="btn">导入 result.csv<input type="file" id="file" accept=".csv,text/csv" hidden></label>
    </div>
  </header>

  <section class="kpis" id="kpis"></section>

  <section class="grid">
    <article class="panel s7" style="--d:.08s" id="p-hour">
      <div class="p-head"><div><div class="p-title">24 小时客流剖面</div><div class="p-en">Hourly Flow Profile</div></div>
        <div class="p-tag" id="tag-hour"></div></div>
      <div class="cv" id="c-hour"></div>
    </article>
    <article class="panel s5" style="--d:.13s" id="p-heat">
      <div class="p-head"><div><div class="p-title">日期类型 × 小时 客流热力图</div><div class="p-en">Flow Heatmap</div></div>
        <div class="p-tag">小时日均客流</div></div>
      <div class="cv" id="c-heat"></div>
      <div class="scale">低 <i></i> 高</div>
    </article>

    <article class="panel s8" style="--d:.18s" id="p-trend">
      <div class="p-head"><div><div class="p-title">日客流趋势与 7 日移动平均</div><div class="p-en">Daily Passenger Flow Trend</div></div>
        <div class="range" id="range">
          <button data-range="14">近 14 天</button><button data-range="30">近 30 天</button>
          <button data-range="all" class="on">全部</button>
        </div></div>
      <div class="cv" id="c-trend"></div>
    </article>
    <article class="panel s4" style="--d:.23s" id="p-cal">
      <div class="p-head"><div><div class="p-title">日历维度客流对比</div><div class="p-en">Calendar Segment</div></div>
        <div class="p-tag">指标 05 · 06</div></div>
      <div class="cv" id="c-cal"></div>
      <div class="mini" id="cal-stats"></div>
    </article>

    <article class="panel s4" style="--d:.28s" id="p-line">
      <div class="p-head"><div><div class="p-title">各线路日均客流</div><div class="p-en">Line Load</div></div>
        <div class="p-tag">指标 03</div></div>
      <div class="cv" id="c-line"></div>
    </article>
    <article class="panel s4" style="--d:.33s" id="p-station">
      <div class="p-head"><div><div class="p-title">站点日均客流 TOP 10</div><div class="p-en">Station Ranking</div></div>
        <div class="p-tag">指标 04 · 07</div></div>
      <div class="cv" id="c-station"></div>
    </article>
    <article class="panel s4" style="--d:.38s" id="p-io">
      <div class="p-head"><div><div class="p-title">站点进出站结构</div><div class="p-en">In / Out Structure</div></div>
        <div class="p-tag">指标 10</div></div>
      <div class="cv" id="c-io"></div>
    </article>

    <article class="panel s5" style="--d:.43s" id="p-month">
      <div class="p-head"><div><div class="p-title">月度客流趋势</div><div class="p-en">Monthly Trend</div></div>
        <div class="p-tag">指标 09</div></div>
      <div class="cv" id="c-month"></div>
      <div class="note" id="month-note"></div>
    </article>
    <article class="panel s3" style="--d:.48s" id="p-stab">
      <div class="p-head"><div><div class="p-title">工作日客流稳定性</div><div class="p-en">Stability</div></div>
        <div class="p-tag">指标 11</div></div>
      <div class="cv" id="c-stab"></div>
      <div class="bigcenter"><div class="n" id="cv-num"></div><div class="t">变异系数 CV · 越小越平稳</div></div>
    </article>
    <article class="panel s4" style="--d:.53s" id="p-quality">
      <div class="p-head"><div><div class="p-title">累计计数数据质量</div><div class="p-en">Data Quality</div></div>
        <div class="p-tag">指标 12</div></div>
      <div class="cv" id="c-quality"></div>
      <div class="legend" id="q-legend"></div>
    </article>
  </section>

  <section class="overview">
    <div class="ov-head"><h2>12 项核心指标</h2><span>INDICATOR MATRIX · 点击卡片可跳转对应图表</span></div>
    <div class="ov-grid" id="ov"></div>
  </section>

  <footer>
    <span>数据源：data/sample.csv（刷卡记录）· data/dim_date.csv（日历表）· result.csv（指标结果）</span>
    <span id="foot-right"></span>
  </footer>
</div>

<script>
const RAW = /*__DASH_DATA__*/null;
const C = {cyan:"#33e1ff",blue:"#4d8bff",purple:"#a377ff",pink:"#ff5fa8",green:"#2fe3a8",amber:"#ffc55c"};
const NS = "http://www.w3.org/2000/svg";
let UID = 0, M = RAW.metrics;
const $ = s => document.querySelector(s);

function S(t,a,txt){
  const e=document.createElementNS(NS,t);
  if(a) for(const k in a) e.setAttribute(k,a[k]);
  if(txt!=null) e.textContent=txt;
  return e;
}
function mk(w,h){return S("svg",{viewBox:"0 0 "+w+" "+h,class:"chart"});}
function mount(id,svg){const h=document.getElementById(id);h.innerHTML="";h.appendChild(svg);}
function num(v,d){if(v==null||isNaN(v))return "-";return Number(v).toLocaleString("zh-CN",{minimumFractionDigits:d==null?2:d,maximumFractionDigits:d==null?2:d});}
function gid(){return "gd"+(++UID);}
function vgrad(s,c1,c2){
  const id=gid(),d=S("defs"),g=S("linearGradient",{id:id,x1:0,y1:0,x2:0,y2:1});
  g.appendChild(S("stop",{offset:"0%","stop-color":c1,"stop-opacity":.95}));
  g.appendChild(S("stop",{offset:"100%","stop-color":c2,"stop-opacity":.14}));
  d.appendChild(g);s.appendChild(d);return "url(#"+id+")";
}
function hgrad(s,c1,c2){
  const id=gid(),d=S("defs"),g=S("linearGradient",{id:id,x1:0,y1:0,x2:1,y2:0});
  g.appendChild(S("stop",{offset:"0%","stop-color":c1,"stop-opacity":.35}));
  g.appendChild(S("stop",{offset:"100%","stop-color":c2,"stop-opacity":.9}));
  d.appendChild(g);s.appendChild(d);return "url(#"+id+")";
}
function hex(h){h=h.replace("#","");return [parseInt(h.slice(0,2),16),parseInt(h.slice(2,4),16),parseInt(h.slice(4,6),16)];}
function mix(a,b,t){const A=hex(a),B=hex(b);return "rgb("+A.map((v,i)=>Math.round(v+(B[i]-v)*t)).join(",")+")";}
function grayscale(t){
  const stops=["#10243f","#155a94","#22a8d8","#33e1ff","#a377ff"];
  if(t<=0)return stops[0];
  const seg=(stops.length-1)*Math.min(t,1), i=Math.min(Math.floor(seg),stops.length-2);
  return mix(stops[i],stops[i+1],seg-i);
}
function anim(el,v,d,suffix){
  /* 先写定最终值，保证任何渲染环境（含静态截图）数字都是准确的，再只做淡入 */
  el.textContent=num(v,d)+(suffix||"");
  el.style.animation="numIn .7s both";
}

/* ---------- 折线 / 面积图 ---------- */
function areaLine(id,o){
  const W=o.W,H=o.H,p=o.pad||{l:52,r:16,t:20,b:30};
  const s=mk(W,H),n=o.labels.length;
  let max=o.max||0;
  if(!max)o.series.forEach(se=>se.data.forEach(v=>{if(v!=null&&v>max)max=v;}));
  max=max*1.16||1;
  const pw=W-p.l-p.r,ph=H-p.t-p.b;
  const X=i=>p.l+(n===1?0:i*pw/(n-1));
  const Y=v=>p.t+ph-(v/max)*ph;
  for(let i=0;i<=4;i++){
    const y=p.t+ph*i/4;
    s.appendChild(S("line",{x1:p.l,x2:W-p.r,y1:y,y2:y,stroke:"rgba(120,170,220,.13)","stroke-dasharray":"3 5"}));
    s.appendChild(S("text",{x:p.l-9,y:y+4,"text-anchor":"end",class:"ax"},num(max*(4-i)/4,0)));
  }
  (o.bands||[]).forEach(b=>{
    const x1=X(b.a),x2=X(b.b);
    s.appendChild(S("rect",{x:x1,y:p.t,width:x2-x1,height:ph,fill:b.fill}));
    s.appendChild(S("text",{x:(x1+x2)/2,y:p.t+13,"text-anchor":"middle",class:"band"},b.t));
  });
  const st=o.xstep||Math.ceil(n/9);
  o.labels.forEach((L,i)=>{
    if(i%st===0||i===n-1)s.appendChild(S("text",{x:X(i),y:H-9,"text-anchor":"middle",class:"ax"},L));
  });
  o.series.forEach(se=>{
    let d="";
    se.data.forEach((v,i)=>{if(v==null)return;d+=(d?"L":"M")+X(i).toFixed(1)+","+Y(v).toFixed(1)+" ";});
    const f=se.data.findIndex(v=>v!=null),l=se.data.length-1-[...se.data].reverse().findIndex(v=>v!=null);
    if(se.fill!==false){
      const idg=gid(),df=S("defs"),g=S("linearGradient",{id:idg,x1:0,y1:0,x2:0,y2:1});
      g.appendChild(S("stop",{offset:"0%","stop-color":se.color,"stop-opacity":.32}));
      g.appendChild(S("stop",{offset:"100%","stop-color":se.color,"stop-opacity":0}));
      df.appendChild(g);s.appendChild(df);
      const idx=se.data.map((v,i)=>v==null?null:i).filter(v=>v!=null);
      let a="";
      idx.forEach(i=>{a+=(a?"L":"M")+X(i).toFixed(1)+","+Y(se.data[i]).toFixed(1)+" ";});
      a+="L"+X(idx[idx.length-1]).toFixed(1)+","+Y(0).toFixed(1)+" L"+X(idx[0]).toFixed(1)+","+Y(0).toFixed(1)+" Z";
      s.appendChild(S("path",{d:a,fill:"url(#"+idg+")"}));
    }
    const ln=S("path",{d:d,fill:"none",stroke:se.color,"stroke-width":se.width||2.4,
      "stroke-linecap":"round","stroke-linejoin":"round",class:se.dash?"":"ln"});
    if(se.dash)ln.setAttribute("stroke-dasharray","6 5");
    else ln.style.filter="drop-shadow(0 0 5px "+se.color+"88)";
    s.appendChild(ln);
    if(n<=32)se.data.forEach((v,i)=>{if(v!=null)s.appendChild(S("circle",{cx:X(i),cy:Y(v),r:2.7,fill:"#061225",stroke:se.color,"stroke-width":1.7}));});
  });
  const cur=S("line",{x1:0,x2:0,y1:p.t,y2:p.t+ph,stroke:"rgba(51,225,255,.5)","stroke-width":1,opacity:0});
  s.appendChild(cur);
  const slot=pw/n;
  o.labels.forEach((L,i)=>{
    let tip=o.tipPrefix?o.tipPrefix+L:L;
    o.series.forEach(se=>{if(se.data[i]!=null)tip+="<br><span style=\"color:"+se.color+"\">●</span> "+se.name+" <b>"+num(se.data[i],2)+"</b>";});
    if(o.unit)tip+=" <span style=\"color:#7d99ba\">"+o.unit+"</span>";
    const r=S("rect",{x:X(i)-slot/2,y:p.t,width:slot,height:ph,fill:"transparent",class:"hit","data-tip":tip});
    r.addEventListener("mouseenter",()=>{cur.setAttribute("x1",X(i));cur.setAttribute("x2",X(i));cur.setAttribute("opacity",1);});
    r.addEventListener("mouseleave",()=>cur.setAttribute("opacity",0));
    s.appendChild(r);
  });
  mount(id,s);
}

/* ---------- 垂直柱状图 ---------- */
function vbar(id,o){
  const W=o.W,H=o.H,p={l:o.l||46,r:14,t:24,b:o.b||32};
  const s=mk(W,H),n=o.items.length;
  let max=o.max||0;
  if(!max)o.items.forEach(it=>max=Math.max(max,it.v));
  max=max*1.22||1;
  const pw=W-p.l-p.r,ph=H-p.t-p.b;
  const Y=v=>p.t+ph-(v/max)*ph;
  for(let i=0;i<=4;i++){
    const y=p.t+ph*i/4;
    s.appendChild(S("line",{x1:p.l,x2:W-p.r,y1:y,y2:y,stroke:"rgba(120,170,220,.12)","stroke-dasharray":"3 5"}));
    s.appendChild(S("text",{x:p.l-9,y:y+4,"text-anchor":"end",class:"ax"},num(max*(4-i)/4,0)));
  }
  s.appendChild(S("line",{x1:p.l,x2:W-p.r,y1:p.t+ph,y2:p.t+ph,stroke:"rgba(51,225,255,.35)"}));
  const slot=pw/n,bw=Math.min(o.bw||48,slot*.56);
  o.items.forEach((it,i)=>{
    const cx=p.l+slot*(i+.5),x=cx-bw/2,y=Y(it.v),h=Math.max(p.t+ph-y,1);
    const col=it.color||o.color||C.cyan;
    s.appendChild(S("rect",{x:x,y:y,width:bw,height:h,rx:4,fill:vgrad(s,col,"#0a1b30"),style:"animation:fade .8s both"}));
    s.appendChild(S("rect",{x:x,y:y,width:bw,height:2.5,rx:1,fill:col,style:"filter:drop-shadow(0 0 6px "+col+")"}));
    s.appendChild(S("text",{x:cx,y:y-7,"text-anchor":"middle",class:"val"},num(it.v,o.dec==null?1:o.dec)));
    s.appendChild(S("text",{x:cx,y:H-9,"text-anchor":"middle",class:"ax"},it.name));
    s.appendChild(S("rect",{x:p.l+slot*i,y:p.t,width:slot,height:ph,fill:"transparent",class:"hit",
      "data-tip":it.name+"<br><b>"+num(it.v,o.dec==null?2:o.dec)+"</b> "+(o.unit||"")+(it.tip?"<br>"+it.tip:"")}));
  });
  mount(id,s);
}

/* ---------- 双系列分组柱状图 ---------- */
function gbar(id,o){
  const W=o.W,H=o.H,p={l:46,r:12,t:26,b:36};
  const s=mk(W,H),n=o.items.length;
  let max=0;o.items.forEach(it=>max=Math.max(max,it.a,it.b));max=max*1.2||1;
  const pw=W-p.l-p.r,ph=H-p.t-p.b,Y=v=>p.t+ph-(v/max)*ph;
  for(let i=0;i<=4;i++){
    const y=p.t+ph*i/4;
    s.appendChild(S("line",{x1:p.l,x2:W-p.r,y1:y,y2:y,stroke:"rgba(120,170,220,.12)","stroke-dasharray":"3 5"}));
    s.appendChild(S("text",{x:p.l-8,y:y+4,"text-anchor":"end",class:"ax"},num(max*(4-i)/4,0)));
  }
  s.appendChild(S("line",{x1:p.l,x2:W-p.r,y1:p.t+ph,y2:p.t+ph,stroke:"rgba(51,225,255,.3)"}));
  const slot=pw/n,bw=Math.min(18,slot*.30);
  o.items.forEach((it,i)=>{
    const c=p.l+slot*(i+.5);
    [[it.a,c-bw-2,o.ca],[it.b,c+2,o.cb]].forEach(([v,x,col])=>{
      const y=Y(v),h=Math.max(p.t+ph-y,1);
      s.appendChild(S("rect",{x:x,y:y,width:bw,height:h,rx:3,fill:vgrad(s,col,"#0a1b30"),style:"animation:fade .8s both"}));
      s.appendChild(S("rect",{x:x,y:y,width:bw,height:2.4,rx:1,fill:col}));
      s.appendChild(S("text",{x:x+bw/2,y:y-5,"text-anchor":"middle",class:"val",style:"font-size:9px"},num(v,0)));
    });
    s.appendChild(S("text",{x:c,y:H-10,"text-anchor":"middle",class:"ax",style:"font-size:10px"},it.name));
    s.appendChild(S("rect",{x:p.l+slot*i,y:p.t,width:slot,height:ph,fill:"transparent",class:"hit",
      "data-tip":it.name+"<br>进站 <b>"+num(it.a,0)+"</b> 人次<br>出站 <b>"+num(it.b,0)+"</b> 人次<br>进出比 <b>"+num(it.ratio,4)+"</b>"}));
  });
  [[o.ca,"进站"],[o.cb,"出站"]].forEach((g,i)=>{
    const x=p.l+6+i*76,y=p.t-13;
    s.appendChild(S("rect",{x:x,y:y-8,width:9,height:9,rx:2,fill:g[0]}));
    s.appendChild(S("text",{x:x+13,y:y,class:"ax",style:"font-size:10px"},g[1]));
  });
  mount(id,s);
}

/* ---------- 水平条形图 ---------- */
function hbar(id,o){
  const W=o.W,H=o.H,p={l:o.l||92,r:o.r||54,t:6,b:6};
  const s=mk(W,H),n=o.items.length,rowH=(H-p.t-p.b)/n;
  let max=0;o.items.forEach(it=>max=Math.max(max,it.v));max=max*1.02||1;
  o.items.forEach((it,i)=>{
    const y=p.t+rowH*i+rowH*.17,bh=rowH*.62;
    s.appendChild(S("text",{x:p.l-10,y:y+bh/2+4,"text-anchor":"end",class:"ax"},it.name));
    s.appendChild(S("rect",{x:p.l,y:y,width:W-p.l-p.r,height:bh,rx:3,fill:"rgba(90,150,220,.09)"}));
    const w=(W-p.l-p.r)*it.v/max,col=it.color||o.color||C.cyan;
    s.appendChild(S("rect",{x:p.l,y:y,width:Math.max(w,2),height:bh,rx:3,fill:hgrad(s,"#123a63",col),style:"animation:fade .9s both"}));
    s.appendChild(S("text",{x:W-p.r+6,y:y+bh/2+4,class:"val"},num(it.v,o.dec==null?2:o.dec)));
    s.appendChild(S("rect",{x:0,y:p.t+rowH*i,width:W,height:rowH,fill:"transparent",class:"hit",
      "data-tip":it.name+"<br><b>"+num(it.v,o.dec==null?2:o.dec)+"</b> "+(o.unit||"")+(it.tip?"<br>"+it.tip:"")}));
  });
  mount(id,s);
}

/* ---------- 热力图 ---------- */
function heatmap(id,o){
  const W=o.W,H=o.H,p={l:64,r:12,t:22,b:26};
  const s=mk(W,H),cw=(W-p.l-p.r)/24,ch=(H-p.t-p.b)/3;
  let max=0;o.data.forEach(r=>r.forEach(v=>max=Math.max(max,v)));
  for(let h=0;h<24;h+=3)s.appendChild(S("text",{x:p.l+cw*(h+.5),y:H-8,"text-anchor":"middle",class:"ax"},String(h).padStart(2,"0")));
  o.labels.forEach((lab,r)=>{
    s.appendChild(S("text",{x:p.l-10,y:p.t+ch*(r+.5)+4,"text-anchor":"end",class:"ax"},lab));
    for(let h=0;h<24;h++){
      const v=o.data[r][h];
      const q=S("rect",{x:p.l+cw*h+1.4,y:p.t+ch*r+2,width:cw-2.8,height:ch-4,rx:2,
        fill:grayscale(v/max),class:"hit",
        "data-tip":lab+" "+String(h).padStart(2,"0")+":00<br>日均客流 <b>"+num(v,2)+"</b> 人次"});
      q.style.opacity=0;
      q.style.animation="cellIn .5s "+(h*.018+r*.08).toFixed(2)+"s ease forwards";
      s.appendChild(q);
    }
  });
  mount(id,s);
}

/* ---------- 环形仪表 ---------- */
function donut(id,o){
  const W=o.W,H=o.H,s=mk(W,H);
  const cx=W*.30,cy=H*.5,r=Math.min(H*.34,62),sw=15,CIRC=2*Math.PI*r;
  s.appendChild(S("circle",{cx:cx,cy:cy,r:r,fill:"none",stroke:"rgba(90,150,220,.13)","stroke-width":sw}));
  const len=CIRC*Math.min(o.ratio,1);
  const arc=S("circle",{cx:cx,cy:cy,r:r,fill:"none",stroke:o.color,"stroke-width":sw,
    "stroke-dasharray":"0 "+CIRC,"stroke-linecap":"round",
    transform:"rotate(-90 "+cx+" "+cy+")",style:"filter:drop-shadow(0 0 9px "+o.color+")"});
  s.appendChild(arc);
  const t0=performance.now();
  function grow(t){
    const k=Math.min((t-t0)/1100,1),e=1-Math.pow(1-k,3),L=len*e;
    arc.setAttribute("stroke-dasharray",L+" "+(CIRC-L));
    if(k<1)requestAnimationFrame(grow);
  }
  requestAnimationFrame(grow);
  s.appendChild(S("text",{x:cx,y:cy-2,"text-anchor":"middle",fill:o.color,
    style:"font-family:Consolas,monospace;font-size:24px;font-weight:700"},o.center));
  s.appendChild(S("text",{x:cx,y:cy+17,"text-anchor":"middle",class:"ax"},o.centerSub||""));
  o.legend.forEach((g,i)=>{
    const x=W*.57,y=H*.30+i*26;
    s.appendChild(S("rect",{x:x,y:y-9,width:9,height:9,rx:2,fill:g.c}));
    s.appendChild(S("text",{x:x+15,y:y,class:"ax"},g.t));
    s.appendChild(S("text",{x:W-14,y:y,"text-anchor":"end",class:"val"},g.v));
  });
  mount(id,s);
}

/* ---------- 迷你趋势 ---------- */
function spark(el,data,color){
  const w=120,h=32,s=S("svg",{viewBox:"0 0 "+w+" "+h,class:"spark"});
  const mx=Math.max.apply(null,data)||1,mn=Math.min.apply(null,data);
  const rg=(mx-mn)||1;
  let d="";
  data.forEach((v,i)=>{d+=(d?"L":"M")+(i*w/(data.length-1)).toFixed(1)+","+(h-3-(v-mn)/rg*(h-8)).toFixed(1)+" ";});
  const id=gid(),df=S("defs"),g=S("linearGradient",{id:id,x1:0,y1:0,x2:0,y2:1});
  g.appendChild(S("stop",{offset:"0%","stop-color":color,"stop-opacity":.5}));
  g.appendChild(S("stop",{offset:"100%","stop-color":color,"stop-opacity":0}));
  df.appendChild(g);s.appendChild(df);
  s.appendChild(S("path",{d:d+"L"+w+","+h+" L0,"+h+" Z",fill:"url(#"+id+")"}));
  s.appendChild(S("path",{d:d,fill:"none",stroke:color,"stroke-width":1.8}));
  el.innerHTML="";el.appendChild(s);
}

/* ---------- 指标取值 ---------- */
function mv(id){const g=M.find(x=>x.id===id);return g&&g.rows.length?g.rows[0].v:null;}
function rowsOf(id){const g=M.find(x=>x.id===id);return g?g.rows:[];}

/* ---------- 顶部 ---------- */
function renderTop(){
  const m=RAW.meta;
  $("#chips").innerHTML='<span class="chip-s">'+m.start+" ~ "+m.end+'</span>'+
    '<span class="chip-s">'+m.days+' 天</span>'+
    '<span class="chip-s">'+m.records.toLocaleString()+" 条刷卡记录</span>";
  $("#foot-right").textContent="离线批处理 · HDFS + Hive · 共 "+m.lines+" 条线路 / "+m.stations+" 个站点 / "+m.cards+" 张卡";
  $("#tag-hour").textContent="峰值 "+String(m.peak_hour).padStart(2,"0")+":00 · 指标 01/02/08";
  const items=[
    {t:"总刷卡客流",v:m.records,d:0,u:"人次",c:C.cyan,f:m.days+" 天累计 · 进出站合计"},
    {t:"日均刷卡量",v:mv("01"),d:4,u:"人次/天",c:C.blue,f:"指标 01 · 总客流 / 统计天数"},
    {t:"统计天数",v:m.days,d:0,u:"天",c:C.purple,f:m.start+" ~ "+m.end},
    {t:"覆盖线路 / 站点",v:m.lines,d:0,u:"条 / "+m.stations+" 站",c:C.green,f:"共 "+m.cards+" 张卡产生记录"},
    {t:"高峰小时系数",v:mv("02"),d:4,u:"比例",c:C.amber,f:"最忙小时占全日客流比重"},
    {t:"计数异常率",v:mv("12"),d:4,u:"比例",c:C.pink,f:"指标 12 · 倒退与重复上报"}
  ];
  const box=$("#kpis");box.innerHTML="";
  items.forEach((it,i)=>{
    const d=document.createElement("div");
    d.className="kpi";d.style.setProperty("--kc",it.c);d.style.setProperty("--d",(i*.06)+"s");
    d.innerHTML='<div class="lab">'+it.t+'</div><div class="row"><div><span class="val" data-v="'+(it.v==null?0:it.v)+'" data-d="'+it.d+'">0</span><span class="unit">'+it.u+'</span></div><span class="sp"></span></div><div class="foot">'+it.f+'</div>';
    box.appendChild(d);
    anim(d.querySelector(".val"),it.v==null?0:it.v,it.d);
    spark(d.querySelector(".sp"),RAW.daily.slice(-30).map(x=>x.v),it.c);
  });
}

/* ---------- 各图表 ---------- */
function renderCharts(){
  const hourLabels=Array.from({length:24},(_,i)=>String(i).padStart(2,"0"));
  areaLine("c-hour",{
    W:900,H:270,labels:hourLabels,unit:"人次/天",
    tipPrefix:"时刻 ",
    bands:[{a:7,b:9,fill:"rgba(255,197,92,.09)",t:"早高峰"},{a:17,b:19,fill:"rgba(163,119,255,.09)",t:"晚高峰"}],
    series:[{name:"日均客流",color:C.cyan,data:RAW.hourly}]
  });
  heatmap("c-heat",{W:640,H:270,labels:RAW.heat.labels,data:RAW.heat.data});
  drawTrend("all");
  const c=RAW.calendar;
  vbar("c-cal",{W:500,H:230,dec:1,unit:"人次/天",color:C.blue,items:[
    {name:"工作日",v:c.workday,color:C.cyan,tip:c.counts[0]+" 天"},
    {name:"周末",v:c.weekend,color:C.purple,tip:c.counts[1]+" 天"},
    {name:"节假日",v:c.holiday,color:C.pink,tip:c.counts[2]+" 天"}
  ]});
  $("#cal-stats").innerHTML=
    '<div><span>工作日 / 周末客流比 · 05</span><b>'+num(mv("05"),4)+"</b></div>"+
    '<div><span>节假日客流变化率 · 06</span><b>'+num(mv("06"),4)+"</b></div>";
  vbar("c-line",{W:500,H:230,dec:2,unit:"人次/天",color:C.cyan,
    items:RAW.lines.map((x,i)=>({name:x.name,v:x.v,color:[C.cyan,C.purple,C.green][i%3]}))});
  const top=RAW.stations.slice(0,10);
  hbar("c-station",{W:500,H:230,dec:2,unit:"人次/天",color:C.blue,
    items:top.map((x,i)=>({name:x.name,v:x.v,color:i<3?C.cyan:C.blue,tip:"进出比 "+num(x.ratio,4)}))});
  const ios=RAW.stations.slice(0,6);
  gbar("c-io",{W:500,H:230,ca:C.cyan,cb:C.purple,items:ios.map(x=>({
    name:x.name,a:x.in,b:x.out,ratio:x.ratio
  }))});
  vbar("c-month",{W:640,H:205,dec:2,unit:"人次/天",color:C.green,
    items:RAW.monthly.map((x,i)=>({name:x.name,v:x.v,color:[C.blue,C.green,C.amber][i%3],tip:x.days+" 天"}))});
  const slope=RAW.monthly.length>1?(RAW.monthly[RAW.monthly.length-1].v-RAW.monthly[0].v)/(RAW.monthly.length-1):0;
  $("#month-note").innerHTML="月度日均客流由 <b>"+num(RAW.monthly[0].v,2)+"</b> 变为 <b>"+num(RAW.monthly[RAW.monthly.length-1].v,2)+
    "</b> 人次/天；最小二乘斜率 <b>"+num(mv("09"),4)+"</b> 人次/月，逐月"+(slope>0?"上升":"下降")+"。";
  sparkInto("c-stab",RAW.stability.vals);
  $("#cv-num").textContent=num(mv("11"),4);
  const q=RAW.quality;
  donut("c-quality",{W:500,H:190,ratio:q.rate,color:C.pink,center:num(q.rate*100,2)+"%",centerSub:"异常率",
    legend:[
      {t:"差分记录总数",v:num(q.total,0),c:C.blue},
      {t:"计数倒退",v:num(q.neg,0),c:C.pink},
      {t:"重复上报",v:num(q.dup,0),c:C.amber}
    ]});
  $("#q-legend").innerHTML=
    '<div class="lg"><i style="background:'+C.green+'"></i>正常差分记录<b>'+num(q.normal,0)+"</b></div>"+
    '<div class="lg"><i style="background:'+C.pink+'"></i>计数倒退（差值 &lt; 0）<b>'+num(q.neg,0)+"</b></div>"+
    '<div class="lg"><i style="background:'+C.amber+'"></i>重复上报（差值 = 0）<b>'+num(q.dup,0)+"</b></div>";
}
function sparkInto(id,vals){
  const W=380,H=120,s=mk(W,H),p={t:18,b:8};
  const mx=Math.max.apply(null,vals)||1;
  const Y=v=>H-p.b-(v/mx)*(H-p.t-p.b);
  for(let i=1;i<=3;i++){
    s.appendChild(S("line",{x1:0,x2:W,y1:H*i/4,y2:H*i/4,stroke:"rgba(120,170,220,.1)","stroke-dasharray":"3 5"}));
  }
  const fill=vgrad(s,C.green,"#0b2432");
  const bw=(W-8)/vals.length;
  vals.forEach((v,i)=>{
    const x=4+bw*i,y=Y(v),h=Math.max(H-p.b-y,1);
    s.appendChild(S("rect",{x:x,y:y,width:Math.max(bw-1.3,1),height:h,rx:1,fill:fill,style:"animation:fade .8s both"}));
    s.appendChild(S("rect",{x:x,y:y,width:Math.max(bw-1.3,1),height:1.6,fill:C.green,opacity:.85}));
  });
  const mean=vals.reduce((a,b)=>a+b,0)/vals.length;
  s.appendChild(S("line",{x1:0,x2:W,y1:Y(mean),y2:Y(mean),
    stroke:"rgba(255,197,92,.75)","stroke-dasharray":"5 5"}));
  s.appendChild(S("text",{x:4,y:11,class:"ax"},"最高 "+num(mx,0)+" 人次"));
  s.appendChild(S("text",{x:W-4,y:11,"text-anchor":"end",class:"ax"},"虚线 = 均值 "+num(mean,1)));
  mount(id,s);
}
function drawTrend(range){
  let d=RAW.daily,ma=RAW.ma7;
  if(range!=="all"){const n=parseInt(range,10);d=d.slice(-n);ma=ma.slice(-n);}
  areaLine("c-trend",{
    W:1000,H:250,labels:d.map(x=>x.label),unit:"人次",xstep:Math.max(1,Math.ceil(d.length/10)),
    series:[
      {name:"日客流",color:C.blue,data:d.map(x=>x.v),fill:true,width:1.8},
      {name:"7 日均线",color:C.cyan,data:ma,fill:false,dash:true,width:2.2}
    ]
  });
}

/* ---------- 12 指标矩阵 ---------- */
const GOTO={"01":"p-hour","02":"p-hour","08":"p-hour","03":"p-line","04":"p-station","07":"p-station",
  "05":"p-cal","06":"p-cal","09":"p-month","10":"p-io","11":"p-stab","12":"p-quality"};
function renderOverview(){
  const ov=$("#ov");ov.innerHTML="";
  M.forEach(g=>{
    const multi=g.rows.length>1;
    const topRow=multi?g.rows.reduce((a,b)=>b.v>a.v?b:a):g.rows[0];
    const d=document.createElement("div");
    d.className="mc";
    d.innerHTML='<div class="id">'+g.id+" / 12</div>"+
      '<div class="nm" title="'+g.name+'">'+g.name+"</div>"+
      '<div class="mv">'+num(topRow.v,4)+"</div>"+
      '<div class="mu">'+(multi?g.rows.length+" 项维度 · 最高 "+topRow.k:topRow.u)+"</div>";
    d.addEventListener("click",()=>{
      const t=document.getElementById(GOTO[g.id]);
      if(!t)return;
      t.scrollIntoView({behavior:"smooth",block:"center"});
      t.style.transition="box-shadow .3s";t.style.boxShadow="0 0 0 2px rgba(51,225,255,.6),0 0 34px rgba(51,225,255,.3)";
      setTimeout(()=>t.style.boxShadow="",1400);
    });
    ov.appendChild(d);
  });
}

/* ---------- 交互 ---------- */
document.addEventListener("mousemove",e=>{
  const t=e.target.closest?e.target.closest("[data-tip]"):null,tip=$("#tip");
  if(!t){tip.style.opacity=0;return;}
  tip.innerHTML=t.getAttribute("data-tip");
  tip.style.opacity=1;
  tip.style.left=Math.min(e.clientX+15,window.innerWidth-250)+"px";
  tip.style.top=Math.min(e.clientY+15,window.innerHeight-90)+"px";
});
document.querySelectorAll("#range button").forEach(b=>b.addEventListener("click",()=>{
  document.querySelectorAll("#range button").forEach(x=>x.classList.remove("on"));
  b.classList.add("on");drawTrend(b.getAttribute("data-range"));
}));
function toast(msg){const t=$("#toast");t.textContent=msg;t.classList.add("on");setTimeout(()=>t.classList.remove("on"),2600);}
function parseCSV(text){
  text=text.replace(/^\uFEFF/,"");
  const rows=[];let cur="",row=[],q=false;
  for(let i=0;i<text.length;i++){
    const c=text[i];
    if(q){if(c==="\""){if(text[i+1]==="\""){cur+="\"";i++;}else q=false;}else cur+=c;}
    else if(c==="\"")q=true;
    else if(c===","){row.push(cur);cur="";}
    else if(c==="\n"){row.push(cur);rows.push(row);row=[];cur="";}
    else if(c!=="\r")cur+=c;
  }
  if(cur||row.length){row.push(cur);rows.push(row);}
  return rows.filter(r=>r.length&&r.some(x=>x.trim()!==""));
}
$("#file").addEventListener("change",e=>{
  const f=e.target.files[0];if(!f)return;
  const rd=new FileReader();
  rd.onload=ev=>{
    const rows=parseCSV(ev.target.result);
    const head=rows[0].map(x=>x.trim());
    const idx=head.indexOf("metric_id");
    if(idx<0){toast("请选择 result.csv（含 metric_id 列）");return;}
    const gi=k=>head.indexOf(k),g={};
    for(let i=1;i<rows.length;i++){
      const r=rows[i],id=(r[gi("metric_id")]||"").trim();
      if(!/^\d{2}$/.test(id))continue;
      const o=g[id]||(g[id]={id:id,name:r[gi("metric_name")]||id,rows:[]});
      o.rows.push({k:r[gi("dim_key")]||"-",v:parseFloat(r[gi("value")])||0,u:r[gi("unit")]||""});
    }
    if(!Object.keys(g).length){toast("未读到指标数据");return;}
    M=Object.keys(g).sort().map(k=>g[k]);
    renderTop();renderOverview();renderCharts();
    toast("已载入 "+M.length+" 个指标结果 · 指标矩阵已刷新");
  };
  rd.readAsText(f,"UTF-8");
  e.target.value="";
});
setInterval(()=>{$("#clock").textContent=new Date().toLocaleTimeString("zh-CN",{hour12:false});},1000);
$("#clock").textContent=new Date().toLocaleTimeString("zh-CN",{hour12:false});

renderTop();renderCharts();renderOverview();
</script>
</body>
</html>
'''

html = TEMPLATE.replace("/*__DASH_DATA__*/null", json.dumps(payload, ensure_ascii=False, separators=(",", ":")))
with io.open(OUT, "w", encoding="utf-8", newline="\n") as f:
    f.write(html)

print("生成完成:", OUT)
print("  记录 %d 条 / %d 天 / %d 线路 / %d 站点" % (meta["records"], meta["days"], meta["lines"], meta["stations"]))
print("  峰值小时 %02d:00 · 工作日日均 %.2f · 周末日均 %.2f · 节假日日均 %.2f" %
      (meta["peak_hour"], calendar["workday"], calendar["weekend"], calendar["holiday"]))
print("  异常率 %.4f · 稳定性 CV %.4f · 指标 %d 个" % (quality["rate"], cv, len(metrics)))
print("  文件大小 %.1f KB" % (len(html.encode("utf-8")) / 1024.0))
