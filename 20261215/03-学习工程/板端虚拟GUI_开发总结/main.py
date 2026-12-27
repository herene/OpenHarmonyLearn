# -*- coding: utf-8 -*-
"""板端系统监测：纯 Python 标准库采集 /proc、/sys 数据，生成单文件 HTML 报表。

用法：
  python3 main.py          # 采样并写出同目录 result.html，同时打印一行 JSON 摘要
"""

import json
import os
import platform
import re
import socket
import time

SAMPLES = 6
INTERVAL = 0.5
NET_IF = "wlan0"


# ------------------------------------------------------------------ 采集

def read_text(path, default=""):
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as f:
            return f.read()
    except OSError:
        return default


def read_first_line(path, default=""):
    for line in read_text(path).splitlines():
        line = line.strip()
        if line:
            return line
    return default


def natural_key(text):
    return [int(part) if part.isdigit() else part for part in re.split(r"(\d+)", text)]


def collect_cpu_stat():
    """{名字: {"idle": jiffies, "total": jiffies}}，含 "cpu" 汇总行。"""
    stats = {}
    for line in read_text("/proc/stat").splitlines():
        if not line.startswith("cpu"):
            continue
        parts = line.split()
        try:
            vals = [int(v) for v in parts[1:]]
        except ValueError:
            continue
        idle = vals[3] + (vals[4] if len(vals) > 4 else 0)
        stats[parts[0]] = {"idle": idle, "total": sum(vals)}
    return stats


def collect_meminfo():
    info = {}
    for line in read_text("/proc/meminfo").splitlines():
        key, _, rest = line.partition(":")
        parts = rest.split()
        if parts and parts[0].isdigit():
            info[key] = int(parts[0])
    return info


def collect_thermal():
    zones = []
    base = "/sys/class/thermal"
    try:
        names = sorted(os.listdir(base), key=natural_key)
    except OSError:
        return zones
    for name in names:
        if not name.startswith("thermal_zone"):
            continue
        path = os.path.join(base, name)
        raw = read_first_line(os.path.join(path, "temp"))
        if not raw:
            continue
        try:
            value = int(raw) / 1000.0
        except ValueError:
            continue
        zones.append({
            "name": name,
            "type": read_first_line(os.path.join(path, "type"), name),
            "temp": value,
        })
    return zones


def collect_disk(path="/data"):
    statvfs = getattr(os, "statvfs", None)
    if statvfs is None:
        return None
    try:
        st = statvfs(path)
    except OSError:
        return None
    total = st.f_blocks * st.f_frsize
    free = st.f_bavail * st.f_frsize
    if total <= 0:
        return None
    used = total - free
    return {
        "path": path,
        "total": total,
        "used": used,
        "free": free,
        "percent": used / total * 100.0,
    }


def collect_net():
    base = "/sys/class/net/%s/statistics" % NET_IF
    stats = {}
    for key in ("rx_bytes", "tx_bytes", "rx_packets", "tx_packets"):
        try:
            stats[key] = int(read_text(os.path.join(base, key), "0").strip())
        except ValueError:
            stats[key] = 0
    return {"interface": NET_IF, "rx_bytes": stats["rx_bytes"],
            "tx_bytes": stats["tx_bytes"], "rx_packets": stats["rx_packets"],
            "tx_packets": stats["tx_packets"]}


def collect_uptime():
    parts = read_text("/proc/uptime").split()
    return float(parts[0]) if parts else 0.0


def collect_loadavg():
    parts = read_text("/proc/loadavg").split()
    return [float(p) for p in parts[:3]] if len(parts) >= 3 else [0.0, 0.0, 0.0]


def collect_processes(top=8):
    rows = []
    try:
        entries = os.listdir("/proc")
    except OSError:
        return rows
    for name in entries:
        if not name.isdigit():
            continue
        status = read_text("/proc/%s/status" % name)
        if not status:
            continue
        proc = {"pid": int(name), "name": "", "vmRss": 0}
        for line in status.splitlines():
            if line.startswith("Name:"):
                proc["name"] = line.split(":", 1)[1].strip()
            elif line.startswith("VmRSS:"):
                parts = line.split()
                if len(parts) > 1 and parts[1].isdigit():
                    proc["vmRss"] = int(parts[1])
                break
        rows.append(proc)
    rows.sort(key=lambda r: r["vmRss"], reverse=True)
    return rows[:top]


# ------------------------------------------------------------------ 数值工具

def cpu_percent(prev, cur):
    dt = cur["total"] - prev["total"]
    if dt <= 0:
        return 0.0
    pct = (1.0 - (cur["idle"] - prev["idle"]) / dt) * 100.0
    return max(0.0, min(100.0, pct))


def max_temp(sample):
    zones = sample.get("thermal") or []
    return max((z["temp"] for z in zones), default=0.0)


def fmt_bytes(n):
    value = float(n or 0)
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if abs(value) < 1024.0 or unit == "TB":
            return ("%d B" % value) if unit == "B" else ("%.1f %s" % (value, unit))
        value /= 1024.0
    return "-"


def fmt_kb(kb):
    kb = kb or 0
    if kb >= 1024 * 1024:
        return "%.1f GB" % (kb / 1024.0 / 1024.0)
    if kb >= 1024:
        return "%.1f MB" % (kb / 1024.0)
    return "%d KB" % kb


def fmt_pct(value):
    value = float(value or 0)
    return ("%.0f%%" % value) if value >= 100 else ("%.1f%%" % value)


def fmt_duration(seconds):
    total = int(seconds or 0)
    days, rem = divmod(total, 86400)
    hours, rem = divmod(rem, 3600)
    minutes, secs = divmod(rem, 60)
    if days:
        return "%d天 %d:%02d:%02d" % (days, hours, minutes, secs)
    return "%d:%02d:%02d" % (hours, minutes, secs)


# ------------------------------------------------------------------ 页面

def build_rows(rows, empty, colspan=3):
    if not rows:
        return '<tr><td colspan="%d" class="empty">%s</td></tr>' % (colspan, empty)
    return "\n".join(rows)


def build_html(samples):
    first, last = samples[0], samples[-1]
    mem_total = last["meminfo"].get("MemTotal", 0)
    mem_avail = last["meminfo"].get("MemAvailable", 0)
    mem_used = max(0, mem_total - mem_avail)
    mem_pct = (mem_used / mem_total * 100.0) if mem_total else 0.0
    swap_total = last["meminfo"].get("SwapTotal", 0)
    swap_free = last["meminfo"].get("SwapFree", 0)
    swap_pct = ((swap_total - swap_free) / swap_total * 100.0) if swap_total else 0.0
    cpu_pct = cpu_percent(first["cpu"].get("cpu", {"idle": 0, "total": 0}),
                          last["cpu"].get("cpu", {"idle": 0, "total": 0}))
    disk = last.get("disk") or {}
    zones = last.get("thermal") or []
    hottest = max(zones, key=lambda z: z["temp"]) if zones else None
    span = last["epoch"] - first["epoch"]
    net = last["net"]

    meta_rows = [
        ("主机名", socket.gethostname()),
        ("系统", platform.platform()),
        ("内核", platform.release()),
        ("架构", platform.machine()),
        ("处理器", platform.processor() or "-"),
        ("逻辑核数", os.cpu_count() or 0),
        ("采样时间", time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(last["epoch"]))),
        ("采样间隔", "%.2f 秒（%d 个样本）" % (span, len(samples))),
        ("系统运行时间", fmt_duration(last["uptime"])),
        ("平均负载 1/5/15 分钟", " / ".join("%.2f" % v for v in last["loadavg"])),
        ("网络接口", net["interface"]),
        ("接收 / 发送", "%s / %s" % (fmt_bytes(net["rx_bytes"]), fmt_bytes(net["tx_bytes"]))),
        ("数据目录", disk.get("path", "-")),
    ]
    meta_html = "\n".join(
        "<tr><th>%s</th><td>%s</td></tr>" % (esc(k), esc(v)) for k, v in meta_rows
    )
    thermal_rows = [
        "<tr><td>%s</td><td>%s</td><td class=\"mono\">%.1f °C</td></tr>"
        % (esc(z["type"]), esc(z["name"]), z["temp"])
        for z in zones
    ]
    proc_rows = [
        "<tr><td class=\"mono\">%d</td><td>%s</td><td class=\"mono\">%s</td></tr>"
        % (p["pid"], esc(p["name"]), esc(fmt_kb(p["vmRss"])))
        for p in last.get("processes", [])
    ]
    core_names = sorted(
        (n for n in last["cpu"] if re.match(r"^cpu\d+$", n)),
        key=natural_key,
    )
    core_rows = [
        "<tr><td>%s</td><td class=\"mono\">%s</td><td class=\"mono\">%s</td></tr>"
        % (n, esc(fmt_kb(last["cpu"][n]["idle"])), esc(fmt_kb(last["cpu"][n]["total"])))
        for n in core_names
    ]

    replacements = {
        "__CPU__": fmt_pct(cpu_pct),
        "__CPU_SUB__": "%d 个逻辑核" % len(core_names),
        "__CPU_BAR__": "%.1f" % cpu_pct,
        "__MEM__": fmt_pct(mem_pct),
        "__MEM_SUB__": "%s / %s" % (fmt_kb(mem_used), fmt_kb(mem_total)),
        "__MEM_BAR__": "%.1f" % mem_pct,
        "__TEMP__": ("%.1f °C" % hottest["temp"]) if hottest else "-",
        "__TEMP_SUB__": esc(hottest["type"]) if hottest else "无传感器数据",
        "__DISK__": fmt_pct(disk.get("percent", 0.0)) if disk else "-",
        "__DISK_SUB__": (
            "%s / %s（%s）" % (fmt_bytes(disk["used"]), fmt_bytes(disk["total"]), disk["path"])
            if disk else "无数据"
        ),
        "__DISK_BAR__": "%.1f" % (disk.get("percent", 0.0) if disk else 0.0),
        "__UPTIME__": fmt_duration(last["uptime"]),
        "__LOAD__": " / ".join("%.2f" % v for v in last["loadavg"]),
        "__SWAP__": fmt_pct(swap_pct) if swap_total else "-",
        "__SWAP_SUB__": (
            "%s / %s" % (fmt_kb(swap_total - swap_free), fmt_kb(swap_total))
            if swap_total else "未启用"
        ),
        "__SWAP_BAR__": "%.1f" % swap_pct,
        "__SPAN__": "%.2f 秒" % span,
        "__COUNT__": str(len(samples)),
        "__META__": meta_html,
        "__THERMAL__": build_rows(thermal_rows, "无传感器数据"),
        "__PROCS__": build_rows(proc_rows, "无数据"),
        "__CORES__": build_rows(core_rows, "无数据"),
        "__PAYLOAD__": json.dumps(samples, ensure_ascii=False, separators=(",", ":")),
    }
    html = HTML_TEMPLATE
    for key, value in replacements.items():
        html = html.replace(key, value)
    return html


def esc(value):
    return (str(value).replace("&", "&amp;").replace("<", "&lt;")
            .replace(">", "&gt;").replace('"', "&quot;"))


# ------------------------------------------------------------------ 采样主流程

def take_sample(start):
    epoch = time.time()
    return {
        "epoch": epoch,
        "t": int((epoch - start) * 1000),
        "cpu": collect_cpu_stat(),
        "meminfo": collect_meminfo(),
        "thermal": collect_thermal(),
        "disk": collect_disk("/data"),
        "net": collect_net(),
        "uptime": collect_uptime(),
        "loadavg": collect_loadavg(),
    }


def main():
    start = time.time()
    samples = []
    for index in range(SAMPLES):
        target = start + index * INTERVAL
        now = time.time()
        if now < target:
            time.sleep(target - now)
        samples.append(take_sample(start))
    samples[-1]["processes"] = collect_processes(8)

    html = build_html(samples)
    out_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "result.html")
    with open(out_path, "w", encoding="utf-8") as f:
        f.write(html)

    summary = {
        "ok": True,
        "html": out_path,
        "html_bytes": len(html.encode("utf-8")),
        "samples": len(samples),
        "interval": INTERVAL,
        "cpu_percent": round(cpu_percent(samples[0]["cpu"].get("cpu", {"idle": 0, "total": 0}),
                                         samples[-1]["cpu"].get("cpu", {"idle": 0, "total": 0})), 1),
        "hostname": socket.gethostname(),
        "platform": platform.platform(),
        "python": platform.python_version(),
    }
    print(json.dumps(summary, ensure_ascii=False))


HTML_TEMPLATE = r"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>板端系统监测</title>
<style>
  :root {
    --bg: #0f1419;
    --panel: #171e26;
    --panel-2: #1d2733;
    --border: #2a3644;
    --text: #e6edf3;
    --muted: #8b98a5;
    --accent: #4da3ff;
    --ok: #3fb950;
    --warn: #d29922;
    --bad: #f85149;
  }
  * { box-sizing: border-box; }
  html, body { margin: 0; padding: 0; }
  body {
    background: var(--bg);
    color: var(--text);
    font-family: "Microsoft YaHei", "PingFang SC", "Noto Sans CJK SC", system-ui, sans-serif;
    font-size: 14px;
    line-height: 1.5;
  }
  header {
    padding: 18px 24px 12px;
    border-bottom: 1px solid var(--border);
    background: var(--panel);
  }
  header h1 { margin: 0 0 4px; font-size: 20px; font-weight: 600; }
  header p { margin: 0; color: var(--muted); font-size: 12px; }
  main { padding: 18px 24px 32px; max-width: 1280px; margin: 0 auto; }
  .cards {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(190px, 1fr));
    gap: 14px;
    margin-bottom: 18px;
  }
  .card {
    background: var(--panel);
    border: 1px solid var(--border);
    border-radius: 10px;
    padding: 14px 16px;
  }
  .card .label { color: var(--muted); font-size: 12px; }
  .card .value { font-size: 26px; font-weight: 600; letter-spacing: .5px; margin-top: 2px; }
  .card .sub { color: var(--muted); font-size: 12px; margin-top: 2px; }
  .bar { height: 6px; border-radius: 3px; background: #26303c; margin-top: 8px; overflow: hidden; }
  .bar > i { display: block; height: 100%; width: 0; background: var(--accent); }
  .grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(420px, 1fr)); gap: 14px; }
  .panel {
    background: var(--panel);
    border: 1px solid var(--border);
    border-radius: 10px;
    overflow: hidden;
  }
  .panel h2 {
    margin: 0;
    padding: 10px 14px;
    font-size: 13px;
    font-weight: 600;
    border-bottom: 1px solid var(--border);
  }
  .panel .body { padding: 12px 14px; }
  table { width: 100%; border-collapse: collapse; }
  th, td { padding: 5px 4px; text-align: left; font-size: 13px; border-bottom: 1px solid #222c37; }
  th { color: var(--muted); font-weight: normal; width: 46%; }
  tr:last-child th, tr:last-child td { border-bottom: none; }
  td.mono { font-family: Consolas, "Courier New", monospace; }
  .chart {
    width: 100%;
    height: 170px;
    display: block;
    background: var(--panel-2);
    border-radius: 6px;
  }
  .legend { display: flex; flex-wrap: wrap; gap: 14px; margin-top: 8px; color: var(--muted); font-size: 12px; }
  .legend i { display: inline-block; width: 10px; height: 10px; border-radius: 2px; margin-right: 5px; vertical-align: middle; }
  .empty { color: var(--muted); padding: 14px 0; }
  footer { padding: 14px 24px 28px; color: var(--muted); font-size: 12px; text-align: center; }
</style>
</head>
<body>
<header>
  <h1>板端系统监测</h1>
  <p>数据来自板上 /proc 与 /sys，由 main.py 采样并内联生成</p>
</header>
<main>
  <section class="cards">
    <div class="card">
      <div class="label">CPU 占用</div>
      <div class="value">__CPU__</div>
      <div class="sub">__CPU_SUB__</div>
      <div class="bar"><i style="width:__CPU_BAR__%"></i></div>
    </div>
    <div class="card">
      <div class="label">内存占用</div>
      <div class="value">__MEM__</div>
      <div class="sub">__MEM_SUB__</div>
      <div class="bar"><i style="width:__MEM_BAR__%"></i></div>
    </div>
    <div class="card">
      <div class="label">最高温度</div>
      <div class="value">__TEMP__</div>
      <div class="sub">__TEMP_SUB__</div>
    </div>
    <div class="card">
      <div class="label">磁盘已用</div>
      <div class="value">__DISK__</div>
      <div class="sub">__DISK_SUB__</div>
      <div class="bar"><i style="width:__DISK_BAR__%"></i></div>
    </div>
  </section>

  <section class="cards">
    <div class="card">
      <div class="label">系统运行时间</div>
      <div class="value" style="font-size:20px">__UPTIME__</div>
      <div class="sub">自上次启动</div>
    </div>
    <div class="card">
      <div class="label">平均负载 1 / 5 / 15 分钟</div>
      <div class="value" style="font-size:20px">__LOAD__</div>
      <div class="sub">/proc/loadavg</div>
    </div>
    <div class="card">
      <div class="label">交换分区</div>
      <div class="value" style="font-size:20px">__SWAP__</div>
      <div class="bar"><i style="width:__SWAP_BAR__%"></i></div>
      <div class="sub">__SWAP_SUB__</div>
    </div>
    <div class="card">
      <div class="label">采样间隔</div>
      <div class="value" style="font-size:20px">__SPAN__</div>
      <div class="sub">样本数：__COUNT__</div>
    </div>
  </section>

  <div class="grid">
    <div class="panel">
      <h2>CPU 与内存趋势</h2>
      <div class="body">
        <svg class="chart" id="lineChart" viewBox="0 0 600 170" preserveAspectRatio="none" aria-label="CPU 与内存趋势"></svg>
        <div class="legend">
          <span><i style="background:#4da3ff"></i>CPU %</span>
          <span><i style="background:#3fb950"></i>内存 %</span>
        </div>
      </div>
    </div>
    <div class="panel">
      <h2>温度趋势</h2>
      <div class="body">
        <svg class="chart" id="tempChart" viewBox="0 0 600 170" preserveAspectRatio="none" aria-label="温度趋势"></svg>
        <div class="legend">
          <span><i style="background:#d29922"></i>最高温度 °C</span>
        </div>
      </div>
    </div>
    <div class="panel">
      <h2>设备信息</h2>
      <div class="body">
        <table>
__META__
        </table>
      </div>
    </div>
    <div class="panel">
      <h2>温度传感器</h2>
      <div class="body">
        <table>
          <thead><tr><th style="width:46%">类型</th><th style="width:27%">分区</th><th>温度</th></tr></thead>
          <tbody>
__THERMAL__
          </tbody>
        </table>
      </div>
    </div>
    <div class="panel">
      <h2>内存占用 Top 8 进程</h2>
      <div class="body">
        <table>
          <thead><tr><th style="width:18%">PID</th><th style="width:44%">进程名</th><th>RSS</th></tr></thead>
          <tbody>
__PROCS__
          </tbody>
        </table>
      </div>
    </div>
    <div class="panel">
      <h2>逻辑核累计计数（jiffies）</h2>
      <div class="body">
        <table>
          <thead><tr><th style="width:26%">CPU</th><th style="width:37%">idle</th><th>total</th></tr></thead>
          <tbody>
__CORES__
          </tbody>
        </table>
      </div>
    </div>
  </div>
</main>
<footer>采样数据已完整内联在本页中，页面离线可用</footer>

<script>
(function () {
  "use strict";
  var samples = __PAYLOAD__;

  function cpuPct(a, b) {
    if (!a || !b) return 0;
    var dt = b.total - a.total;
    if (dt <= 0) return 0;
    var p = (1 - (b.idle - a.idle) / dt) * 100;
    return Math.max(0, Math.min(100, p));
  }
  function memPct(s) {
    var total = s.meminfo.MemTotal || 0;
    var avail = s.meminfo.MemAvailable || 0;
    if (!total) return 0;
    return Math.max(0, Math.min(100, (total - avail) / total * 100));
  }
  function maxTemp(s) {
    var m = 0;
    (s.thermal || []).forEach(function (z) { if (z.temp > m) m = z.temp; });
    return m;
  }

  var series = samples.map(function (s, i) {
    var prev = i > 0 ? samples[i - 1] : s;
    return {
      t: s.t,
      cpu: cpuPct(prev.cpu ? prev.cpu.cpu : s.cpu.cpu, s.cpu.cpu),
      mem: memPct(s),
      temp: maxTemp(s)
    };
  });

  var NS = "http://www.w3.org/2000/svg";
  function drawLine(svgId, keys, opts) {
    var svg = document.getElementById(svgId);
    if (!svg) return;
    var W = 600, H = 170, padL = 40, padR = 10, padT = 12, padB = 22;
    var plotW = W - padL - padR, plotH = H - padT - padB;
    var minY = opts.min, maxY = opts.max;
    var count = series.length;
    var xs = count > 1 ? Math.max(1, count - 1) : 1;

    var frag = document.createDocumentFragment();
    for (var g = 0; g <= 4; g++) {
      var gy = padT + plotH * g / 4;
      var gv = maxY - (maxY - minY) * g / 4;
      var line = document.createElementNS(NS, "line");
      line.setAttribute("x1", padL); line.setAttribute("y1", gy.toFixed(1));
      line.setAttribute("x2", W - padR); line.setAttribute("y2", gy.toFixed(1));
      line.setAttribute("stroke", "#26303c"); line.setAttribute("stroke-width", "1");
      frag.appendChild(line);
      var label = document.createElementNS(NS, "text");
      label.setAttribute("x", padL - 6); label.setAttribute("y", (gy + 3).toFixed(1));
      label.setAttribute("fill", "#8b98a5"); label.setAttribute("font-size", "9");
      label.setAttribute("text-anchor", "end");
      label.textContent = gv.toFixed(0);
      frag.appendChild(label);
    }
    keys.forEach(function (key) {
      var pts = series.map(function (p, i) {
        var x = padL + (count > 1 ? plotW * i / xs : plotW / 2);
        var v = Math.max(minY, Math.min(maxY, p[key]));
        var y = padT + plotH * (1 - (v - minY) / (maxY - minY));
        return x.toFixed(1) + "," + y.toFixed(1);
      }).join(" ");
      var poly = document.createElementNS(NS, "polyline");
      poly.setAttribute("points", pts);
      poly.setAttribute("fill", "none");
      poly.setAttribute("stroke", opts.colors[key]);
      poly.setAttribute("stroke-width", "2");
      poly.setAttribute("stroke-linejoin", "round");
      frag.appendChild(poly);
    });
    svg.innerHTML = "";
    svg.appendChild(frag);
  }

  drawLine("lineChart", ["cpu", "mem"],
    { min: 0, max: 100, colors: { cpu: "#4da3ff", mem: "#3fb950" } });
  var tMax = 100;
  series.forEach(function (p) { if (p.temp * 1.1 > tMax) tMax = p.temp * 1.1; });
  drawLine("tempChart", ["temp"],
    { min: 0, max: tMax, colors: { temp: "#d29922" } });
})();
</script>
</body>
</html>
"""


if __name__ == "__main__":
    main()
