#!/usr/bin/env python3
import argparse
import json
import math
import random
from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Dict, List, Tuple

DATA_DIR = Path("data")
REPORTS_DIR = Path("reports")
ATTEMPTS_FILE = DATA_DIR / "attempts.jsonl"
PROFILE_FILE = DATA_DIR / "profile.json"
DASHBOARD_FILE = REPORTS_DIR / "dashboard.html"
EVOLUTION_FILE = REPORTS_DIR / "evolution_profile.json"
EVOLUTION_REPORT_FILE = REPORTS_DIR / "evolution.html"

MEMORY_TYPES = {"fact", "narrative", "spatial_sequence", "procedural", "other"}


@dataclass
class Attempt:
    timestamp: str
    memory_type: str
    delay_hours: float
    score: float
    context_switches: int
    sleep_hours: float
    caffeine_mg: float
    emotional_weight: float
    notes: str


def ensure_dirs() -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)


def init_project() -> None:
    ensure_dirs()
    if not PROFILE_FILE.exists():
        profile = {
            "created_at": now_iso(),
            "subject": "default",
            "timezone": "UTC",
            "version": 1,
        }
        PROFILE_FILE.write_text(json.dumps(profile, indent=2) + "\n", encoding="utf-8")
    if not ATTEMPTS_FILE.exists():
        ATTEMPTS_FILE.write_text("", encoding="utf-8")
    print("Initialized Memory Drift Observatory")
    print(f"- {PROFILE_FILE}")
    print(f"- {ATTEMPTS_FILE}")
    print(f"- {REPORTS_DIR}/")


def now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def append_attempt(attempt: Attempt) -> None:
    ensure_dirs()
    with ATTEMPTS_FILE.open("a", encoding="utf-8") as f:
        f.write(json.dumps(attempt.__dict__) + "\n")


def load_attempts() -> List[Attempt]:
    if not ATTEMPTS_FILE.exists():
        return []
    attempts: List[Attempt] = []
    with ATTEMPTS_FILE.open("r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            obj = json.loads(line)
            attempts.append(Attempt(**obj))
    return attempts


def mean(values: List[float]) -> float:
    return sum(values) / len(values) if values else 0.0


def fit_decay_k(points: List[Tuple[float, float]]) -> float:
    # Fit ln(score) = -k * delay with no intercept using least squares.
    valid = [(x, y) for x, y in points if x > 0 and 0 < y <= 1]
    if len(valid) < 2:
        return 0.0
    xs = [x for x, _ in valid]
    ys = [math.log(y) for _, y in valid]
    denom = sum(x * x for x in xs)
    if denom == 0:
        return 0.0
    slope = sum(x * y for x, y in zip(xs, ys)) / denom
    k = max(0.0, -slope)
    return k


def half_life_hours(k: float) -> float:
    if k <= 0:
        return float("inf")
    return math.log(2) / k


def summarize(attempts: List[Attempt]) -> Dict[str, dict]:
    grouped: Dict[str, List[Attempt]] = defaultdict(list)
    for a in attempts:
        grouped[a.memory_type].append(a)

    result: Dict[str, dict] = {}
    for memory_type, items in grouped.items():
        points = [(i.delay_hours, i.score) for i in items]
        k = fit_decay_k(points)
        result[memory_type] = {
            "count": len(items),
            "avg_score": round(mean([i.score for i in items]), 4),
            "avg_delay_hours": round(mean([i.delay_hours for i in items]), 2),
            "avg_context_switches": round(mean([float(i.context_switches) for i in items]), 2),
            "avg_sleep_hours": round(mean([i.sleep_hours for i in items]), 2),
            "avg_caffeine_mg": round(mean([i.caffeine_mg for i in items]), 2),
            "avg_emotional_weight": round(mean([i.emotional_weight for i in items]), 2),
            "decay_k_per_hour": round(k, 6),
            "half_life_hours": (
                "infinite"
                if math.isinf(half_life_hours(k))
                else round(half_life_hours(k), 2)
            ),
        }
    return dict(sorted(result.items(), key=lambda kv: kv[0]))


def html_escape(text: str) -> str:
    return (
        text.replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
        .replace("'", "&#39;")
    )


def generate_dashboard(attempts: List[Attempt]) -> str:
    summary = summarize(attempts)
    total = len(attempts)

    points_by_type: Dict[str, List[dict]] = defaultdict(list)
    for a in attempts:
        points_by_type[a.memory_type].append(
            {
                "delay_hours": a.delay_hours,
                "score": a.score,
                "context_switches": a.context_switches,
                "sleep_hours": a.sleep_hours,
                "caffeine_mg": a.caffeine_mg,
                "emotional_weight": a.emotional_weight,
                "timestamp": a.timestamp,
            }
        )

    data_blob = json.dumps(
        {
            "total_attempts": total,
            "summary": summary,
            "points_by_type": points_by_type,
        },
        separators=(",", ":"),
    )

    return f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>Memory Drift Observatory</title>
  <style>
    :root {{
      --bg: #f5f5ef;
      --ink: #14231e;
      --accent: #136f63;
      --accent-2: #ef7b45;
      --card: #ffffff;
      --line: #d6d9cf;
    }}
    * {{ box-sizing: border-box; }}
    body {{
      margin: 0;
      font-family: "Avenir Next", "Segoe UI", sans-serif;
      color: var(--ink);
      background: radial-gradient(circle at 20% -10%, #fff6dc 0%, var(--bg) 45%) fixed;
    }}
    .wrap {{
      max-width: 1100px;
      margin: 0 auto;
      padding: 28px 16px 40px;
    }}
    h1 {{ margin: 0; font-size: 2rem; letter-spacing: 0.3px; }}
    .sub {{ margin: 8px 0 24px; opacity: .82; }}
    .grid {{
      display: grid;
      gap: 14px;
      grid-template-columns: repeat(auto-fit, minmax(220px, 1fr));
      margin-bottom: 16px;
    }}
    .card {{
      background: var(--card);
      border: 1px solid var(--line);
      border-radius: 12px;
      padding: 14px;
      box-shadow: 0 6px 20px rgba(20, 35, 30, 0.05);
    }}
    .big {{ font-size: 1.8rem; font-weight: 700; }}
    .label {{ font-size: .85rem; opacity: .75; text-transform: uppercase; letter-spacing: .06em; }}
    table {{
      width: 100%;
      border-collapse: collapse;
      background: var(--card);
      border: 1px solid var(--line);
      border-radius: 12px;
      overflow: hidden;
      margin-top: 14px;
    }}
    th, td {{
      text-align: left;
      padding: 10px;
      border-bottom: 1px solid #ecefe5;
      font-size: 0.94rem;
    }}
    th {{
      background: #edf3ea;
      font-size: .8rem;
      letter-spacing: .03em;
      text-transform: uppercase;
    }}
    .chart-wrap {{
      margin-top: 16px;
      background: var(--card);
      border: 1px solid var(--line);
      border-radius: 12px;
      padding: 10px;
    }}
    #chart {{ width: 100%; height: 380px; }}
    .legend {{
      display: flex;
      gap: 12px;
      flex-wrap: wrap;
      margin-top: 8px;
      font-size: .9rem;
    }}
    .dot {{
      width: 10px;
      height: 10px;
      border-radius: 99px;
      display: inline-block;
      margin-right: 4px;
      vertical-align: middle;
    }}
    .empty {{
      border: 1px dashed var(--line);
      background: #fff;
      border-radius: 10px;
      padding: 18px;
    }}
  </style>
</head>
<body>
  <main class="wrap">
    <h1>Memory Drift Observatory</h1>
    <p class="sub">Empirical recall trends by memory type and delay.</p>

    <section class="grid">
      <article class="card">
        <div class="label">Total Attempts</div>
        <div class="big" id="total-attempts">0</div>
      </article>
      <article class="card">
        <div class="label">Memory Types Seen</div>
        <div class="big" id="types-count">0</div>
      </article>
      <article class="card">
        <div class="label">Best Avg Recall Type</div>
        <div class="big" id="best-type">-</div>
      </article>
      <article class="card">
        <div class="label">Worst Drift Type</div>
        <div class="big" id="worst-type">-</div>
      </article>
    </section>

    <section class="chart-wrap">
      <svg id="chart" viewBox="0 0 900 380" role="img" aria-label="Recall score by delay chart"></svg>
      <div class="legend" id="legend"></div>
    </section>

    <table>
      <thead>
        <tr>
          <th>Memory Type</th>
          <th>Attempts</th>
          <th>Avg Score</th>
          <th>Avg Delay (h)</th>
          <th>Decay k / hour</th>
          <th>Half-life (h)</th>
          <th>Avg Sleep</th>
          <th>Avg Context Switches</th>
        </tr>
      </thead>
      <tbody id="summary-body"></tbody>
    </table>

    <div id="empty" class="empty" style="display:none; margin-top: 14px;">
      No attempts yet. Add one with:<br /><br />
      <code>python3 memory_observatory.py add-attempt --memory-type fact --delay-hours 24 --score 0.7</code>
    </div>
  </main>

  <script>
    const data = {html_escape(data_blob)};

    const colors = ["#136f63", "#ef7b45", "#4c6fff", "#b35c00", "#6a994e", "#3a86ff"];

    function setText(id, text) {{
      document.getElementById(id).textContent = text;
    }}

    function renderTopCards(summary) {{
      const types = Object.keys(summary);
      setText("total-attempts", String(data.total_attempts));
      setText("types-count", String(types.length));

      if (!types.length) {{
        setText("best-type", "-");
        setText("worst-type", "-");
        return;
      }}

      const best = types
        .slice()
        .sort((a, b) => summary[b].avg_score - summary[a].avg_score)[0];

      const worst = types
        .slice()
        .sort((a, b) => summary[b].decay_k_per_hour - summary[a].decay_k_per_hour)[0];

      setText("best-type", best);
      setText("worst-type", worst);
    }}

    function renderTable(summary) {{
      const body = document.getElementById("summary-body");
      body.innerHTML = "";
      for (const [type, stats] of Object.entries(summary)) {{
        const tr = document.createElement("tr");
        tr.innerHTML = `
          <td>${{type}}</td>
          <td>${{stats.count}}</td>
          <td>${{stats.avg_score}}</td>
          <td>${{stats.avg_delay_hours}}</td>
          <td>${{stats.decay_k_per_hour}}</td>
          <td>${{stats.half_life_hours}}</td>
          <td>${{stats.avg_sleep_hours}}</td>
          <td>${{stats.avg_context_switches}}</td>
        `;
        body.appendChild(tr);
      }}
    }}

    function renderScatter(pointsByType) {{
      const svg = document.getElementById("chart");
      const legend = document.getElementById("legend");
      svg.innerHTML = "";
      legend.innerHTML = "";

      const types = Object.keys(pointsByType);
      if (!types.length) return;

      const allPoints = types.flatMap((t) => pointsByType[t]);
      const maxDelay = Math.max(24, ...allPoints.map((p) => p.delay_hours));

      const pad = {{ l: 50, r: 20, t: 20, b: 35 }};
      const w = 900, h = 380;
      const plotW = w - pad.l - pad.r;
      const plotH = h - pad.t - pad.b;

      const x = (d) => pad.l + (Math.max(0, d) / maxDelay) * plotW;
      const y = (s) => pad.t + (1 - Math.max(0, Math.min(1, s))) * plotH;

      function line(x1, y1, x2, y2, stroke) {{
        const el = document.createElementNS("http://www.w3.org/2000/svg", "line");
        el.setAttribute("x1", x1); el.setAttribute("y1", y1);
        el.setAttribute("x2", x2); el.setAttribute("y2", y2);
        el.setAttribute("stroke", stroke);
        svg.appendChild(el);
      }}

      line(pad.l, pad.t, pad.l, h - pad.b, "#9aa59a");
      line(pad.l, h - pad.b, w - pad.r, h - pad.b, "#9aa59a");

      for (let i = 0; i <= 4; i++) {{
        const score = i * 0.25;
        const yy = y(score);
        line(pad.l, yy, w - pad.r, yy, "#ecf0e8");
      }}

      types.forEach((type, idx) => {{
        const color = colors[idx % colors.length];
        const points = pointsByType[type];

        points.forEach((p) => {{
          const c = document.createElementNS("http://www.w3.org/2000/svg", "circle");
          c.setAttribute("cx", x(p.delay_hours));
          c.setAttribute("cy", y(p.score));
          c.setAttribute("r", "4");
          c.setAttribute("fill", color);
          c.setAttribute("opacity", "0.85");
          c.appendChild(document.createElementNS("http://www.w3.org/2000/svg", "title")).textContent =
            `${{type}} | delay=${{p.delay_hours}}h | score=${{p.score}} | sleep=${{p.sleep_hours}}h | switches=${{p.context_switches}}`;
          svg.appendChild(c);
        }});

        const item = document.createElement("span");
        item.innerHTML = `<span class='dot' style='background:${{color}}'></span>${{type}}`;
        legend.appendChild(item);
      }});
    }}

    function main() {{
      const summary = data.summary || {{}};
      if (!Object.keys(summary).length) {{
        document.getElementById("empty").style.display = "block";
      }}
      renderTopCards(summary);
      renderTable(summary);
      renderScatter(data.points_by_type || {{}});
    }}

    main();
  </script>
</body>
</html>
"""


def cmd_add_attempt(args: argparse.Namespace) -> None:
    memory_type = args.memory_type.strip().lower()
    if memory_type not in MEMORY_TYPES:
        raise SystemExit(
            f"Invalid --memory-type '{args.memory_type}'. Choose one of: {', '.join(sorted(MEMORY_TYPES))}"
        )

    if args.delay_hours < 0:
        raise SystemExit("--delay-hours must be >= 0")
    if not (0 <= args.score <= 1):
        raise SystemExit("--score must be between 0 and 1")
    if args.context_switches < 0:
        raise SystemExit("--context-switches must be >= 0")
    if args.sleep_hours < 0:
        raise SystemExit("--sleep-hours must be >= 0")
    if args.caffeine_mg < 0:
        raise SystemExit("--caffeine-mg must be >= 0")
    if not (0 <= args.emotional_weight <= 1):
        raise SystemExit("--emotional-weight must be between 0 and 1")

    attempt = Attempt(
        timestamp=now_iso(),
        memory_type=memory_type,
        delay_hours=round(args.delay_hours, 4),
        score=round(args.score, 4),
        context_switches=args.context_switches,
        sleep_hours=round(args.sleep_hours, 2),
        caffeine_mg=round(args.caffeine_mg, 2),
        emotional_weight=round(args.emotional_weight, 3),
        notes=args.notes or "",
    )
    append_attempt(attempt)
    print("Logged attempt:")
    print(json.dumps(attempt.__dict__, indent=2))


def cmd_summary() -> None:
    attempts = load_attempts()
    if not attempts:
        print("No attempts logged yet.")
        return

    summary = summarize(attempts)
    print(f"Total attempts: {len(attempts)}")
    for memory_type, stats in summary.items():
        print(f"\n[{memory_type}]")
        for k, v in stats.items():
            print(f"- {k}: {v}")


def cmd_dashboard() -> None:
    ensure_dirs()
    attempts = load_attempts()
    html = generate_dashboard(attempts)
    DASHBOARD_FILE.write_text(html, encoding="utf-8")
    print(f"Wrote {DASHBOARD_FILE}")


def load_evolution_profile() -> Dict[int, Dict[str, dict]]:
    if not EVOLUTION_FILE.exists():
        return {}
    raw = json.loads(EVOLUTION_FILE.read_text(encoding="utf-8"))
    parsed: Dict[int, Dict[str, dict]] = {}
    for k, v in raw.items():
        parsed[int(k)] = v
    return dict(sorted(parsed.items(), key=lambda kv: kv[0]))


def generate_evolution_report(profile: Dict[int, Dict[str, dict]]) -> str:
    data_blob = json.dumps(profile, separators=(",", ":"))
    return f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>Evolution Timeline</title>
  <style>
    :root {{
      --bg: #f7f4ee;
      --ink: #1b1f24;
      --card: #ffffff;
      --line: #dcd8cc;
      --accent: #004e89;
      --accent2: #ff6b35;
      --accent3: #2a9d8f;
    }}
    * {{ box-sizing: border-box; }}
    body {{
      margin: 0;
      font-family: "Avenir Next", "Segoe UI", sans-serif;
      color: var(--ink);
      background: linear-gradient(180deg, #f1ead8 0%, var(--bg) 25%);
    }}
    .wrap {{ max-width: 1150px; margin: 0 auto; padding: 24px 16px 40px; }}
    h1 {{ margin: 0 0 6px; font-size: 2rem; }}
    .sub {{ margin: 0 0 16px; opacity: .78; }}
    .card {{
      background: var(--card);
      border: 1px solid var(--line);
      border-radius: 12px;
      padding: 12px;
      box-shadow: 0 6px 18px rgba(0,0,0,0.04);
      margin-bottom: 14px;
    }}
    #k-chart, #ctx-chart {{ width: 100%; height: 320px; }}
    table {{
      width: 100%;
      border-collapse: collapse;
      background: #fff;
      border: 1px solid var(--line);
      border-radius: 10px;
      overflow: hidden;
    }}
    th, td {{
      text-align: left;
      padding: 10px;
      border-bottom: 1px solid #ece8de;
      font-size: .92rem;
    }}
    th {{ background: #f4f0e6; font-size: .82rem; text-transform: uppercase; }}
    .legend {{ display: flex; gap: 10px; flex-wrap: wrap; margin: 6px 0 0; font-size: .9rem; }}
    .dot {{ width: 10px; height: 10px; border-radius: 99px; display: inline-block; margin-right: 4px; }}
    .empty {{ border: 1px dashed var(--line); border-radius: 10px; padding: 16px; background: #fff; }}
  </style>
</head>
<body>
  <main class="wrap">
    <h1>Evolution Timeline</h1>
    <p class="sub">Week-over-week drift in memory profile parameters.</p>

    <section id="empty" class="empty" style="display:none;">
      No evolution profile found. Run:<br /><br />
      <code>python3 memory_observatory.py evolve --weeks 8 --export-profile</code>
    </section>

    <section id="content" style="display:none;">
      <article class="card">
        <strong>Decay k by memory type</strong>
        <svg id="k-chart" viewBox="0 0 960 320" role="img" aria-label="Decay k trend"></svg>
        <div class="legend" id="k-legend"></div>
      </article>
      <article class="card">
        <strong>Global context drift (fatigue / stress / training)</strong>
        <svg id="ctx-chart" viewBox="0 0 960 320" role="img" aria-label="Context trend"></svg>
        <div class="legend" id="ctx-legend"></div>
      </article>
      <table>
        <thead>
          <tr>
            <th>Week</th>
            <th>Type</th>
            <th>k</th>
            <th>Recall Bias</th>
            <th>Fatigue</th>
            <th>Training</th>
            <th>Stress</th>
          </tr>
        </thead>
        <tbody id="rows"></tbody>
      </table>
    </section>
  </main>
  <script>
    const profile = {html_escape(data_blob)};
    const colors = ["#004e89", "#ff6b35", "#2a9d8f", "#8d5a97", "#6b705c", "#d1495b"];
    const types = ["fact","narrative","spatial_sequence","procedural","other"];

    function drawAxes(svg, w, h, pad) {{
      function mkLine(x1, y1, x2, y2, stroke) {{
        const el = document.createElementNS("http://www.w3.org/2000/svg", "line");
        el.setAttribute("x1", x1); el.setAttribute("y1", y1);
        el.setAttribute("x2", x2); el.setAttribute("y2", y2);
        el.setAttribute("stroke", stroke);
        svg.appendChild(el);
      }}
      mkLine(pad.l, pad.t, pad.l, h - pad.b, "#94a093");
      mkLine(pad.l, h - pad.b, w - pad.r, h - pad.b, "#94a093");
    }}

    function linePath(points, x, y) {{
      return points.map((p, i) => `${{i === 0 ? "M" : "L"}}${{x(p.x)}},${{y(p.y)}}`).join(" ");
    }}

    function renderKChart(weeks) {{
      const svg = document.getElementById("k-chart");
      const legend = document.getElementById("k-legend");
      svg.innerHTML = "";
      legend.innerHTML = "";
      const w = 960, h = 320, pad = {{ l: 45, r: 20, t: 20, b: 32 }};
      const maxWeek = Math.max(1, ...weeks);
      const kVals = [];
      for (const wk of weeks) for (const t of types) kVals.push(profile[wk][t].k);
      const maxK = Math.max(0.05, ...kVals);
      const minK = Math.min(0.007, ...kVals);
      const x = (n) => pad.l + (n / maxWeek) * (w - pad.l - pad.r);
      const y = (k) => pad.t + (1 - (k - minK) / (maxK - minK || 1)) * (h - pad.t - pad.b);
      drawAxes(svg, w, h, pad);

      types.forEach((type, idx) => {{
        const color = colors[idx % colors.length];
        const points = weeks.map((wk) => ({{ x: wk, y: profile[wk][type].k }}));
        const p = document.createElementNS("http://www.w3.org/2000/svg", "path");
        p.setAttribute("d", linePath(points, x, y));
        p.setAttribute("fill", "none");
        p.setAttribute("stroke", color);
        p.setAttribute("stroke-width", "2");
        svg.appendChild(p);

        const item = document.createElement("span");
        item.innerHTML = `<span class='dot' style='background:${{color}}'></span>${{type}}`;
        legend.appendChild(item);
      }});
    }}

    function renderContextChart(weeks) {{
      const svg = document.getElementById("ctx-chart");
      const legend = document.getElementById("ctx-legend");
      svg.innerHTML = "";
      legend.innerHTML = "";
      const w = 960, h = 320, pad = {{ l: 45, r: 20, t: 20, b: 32 }};
      const maxWeek = Math.max(1, ...weeks);
      const x = (n) => pad.l + (n / maxWeek) * (w - pad.l - pad.r);
      const y = (v) => pad.t + (1 - (v + 0.5) / 1.1) * (h - pad.t - pad.b);
      drawAxes(svg, w, h, pad);

      const ctxSeries = [
        ["fatigue", "#d1495b"],
        ["training", "#2a9d8f"],
        ["stress", "#004e89"],
      ];
      for (const [key, color] of ctxSeries) {{
        const points = weeks.map((wk) => ({{ x: wk, y: profile[wk]["fact"][key] }}));
        const p = document.createElementNS("http://www.w3.org/2000/svg", "path");
        p.setAttribute("d", linePath(points, x, y));
        p.setAttribute("fill", "none");
        p.setAttribute("stroke", color);
        p.setAttribute("stroke-width", "2");
        svg.appendChild(p);

        const item = document.createElement("span");
        item.innerHTML = `<span class='dot' style='background:${{color}}'></span>${{key}}`;
        legend.appendChild(item);
      }}
    }}

    function renderTable(weeks) {{
      const body = document.getElementById("rows");
      body.innerHTML = "";
      for (const wk of weeks) {{
        for (const t of types) {{
          const v = profile[wk][t];
          const tr = document.createElement("tr");
          tr.innerHTML = `
            <td>${{Number(wk) + 1}}</td>
            <td>${{t}}</td>
            <td>${{v.k}}</td>
            <td>${{v.recall_bias}}</td>
            <td>${{v.fatigue}}</td>
            <td>${{v.training}}</td>
            <td>${{v.stress}}</td>`;
          body.appendChild(tr);
        }}
      }}
    }}

    function main() {{
      const weeks = Object.keys(profile).map((k) => Number(k)).sort((a,b) => a - b);
      if (!weeks.length) {{
        document.getElementById("empty").style.display = "block";
        return;
      }}
      document.getElementById("content").style.display = "block";
      renderKChart(weeks);
      renderContextChart(weeks);
      renderTable(weeks);
    }}
    main();
  </script>
</body>
</html>
"""


def cmd_evolution_report() -> None:
    ensure_dirs()
    profile = load_evolution_profile()
    html = generate_evolution_report(profile)
    EVOLUTION_REPORT_FILE.write_text(html, encoding="utf-8")
    print(f"Wrote {EVOLUTION_REPORT_FILE}")


def build_signature(summary: Dict[str, dict]) -> List[str]:
    if not summary:
        return ["No data yet. Log attempts or run simulate first."]

    types = list(summary.keys())
    best_recall = max(types, key=lambda t: summary[t]["avg_score"])
    worst_drift = max(types, key=lambda t: summary[t]["decay_k_per_hour"])
    strongest_sleep_link = max(types, key=lambda t: summary[t]["avg_sleep_hours"])
    overload_risk = max(types, key=lambda t: summary[t]["avg_context_switches"])

    lines = [
        f"Best recall stability: {best_recall} (avg score {summary[best_recall]['avg_score']}).",
        f"Fastest decay signal: {worst_drift} (k={summary[worst_drift]['decay_k_per_hour']}/h).",
        f"Most recovered with sleep-rich sessions: {strongest_sleep_link} (avg sleep {summary[strongest_sleep_link]['avg_sleep_hours']}h).",
        f"Most exposed to context switching: {overload_risk} ({summary[overload_risk]['avg_context_switches']} switches/session).",
    ]
    return lines


def cmd_signature() -> None:
    attempts = load_attempts()
    if not attempts:
        print("No attempts logged yet.")
        return
    summary = summarize(attempts)
    print("Forgetting Signature")
    print("====================")
    for line in build_signature(summary):
        print(f"- {line}")


def clamp(x: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, x))


def simulate_attempts(days: int, attempts_per_day: int, seed: int) -> List[Attempt]:
    rng = random.Random(seed)
    now = datetime.now(timezone.utc).replace(microsecond=0)
    base_decay = {
        "fact": 0.030,
        "narrative": 0.018,
        "spatial_sequence": 0.022,
        "procedural": 0.015,
        "other": 0.024,
    }
    delay_choices = [1, 4, 8, 12, 24, 36, 48, 72, 96]

    out: List[Attempt] = []
    for day in range(days):
        day_time = now - timedelta(days=(days - day))
        for _ in range(attempts_per_day):
            mem = rng.choice(sorted(MEMORY_TYPES))
            delay_h = float(rng.choice(delay_choices))
            sleep_h = round(clamp(rng.normalvariate(7.0, 1.2), 3.0, 9.5), 2)
            switches = max(0, int(round(rng.normalvariate(5, 2.5))))
            caffeine = round(clamp(rng.normalvariate(120, 70), 0, 420), 2)
            emotional = round(clamp(rng.random() * 1.1, 0, 1), 3)

            k = base_decay[mem]
            context_penalty = switches * 0.012
            sleep_boost = max(0.0, (sleep_h - 6.0) * 0.03)
            emotional_boost = emotional * 0.06
            caffeine_penalty = max(0.0, (caffeine - 220.0) / 500.0)
            noise = rng.normalvariate(0, 0.055)
            raw = math.exp(-k * delay_h) - context_penalty + sleep_boost + emotional_boost - caffeine_penalty + noise
            score = round(clamp(raw, 0.03, 0.99), 4)

            attempt_time = day_time + timedelta(minutes=rng.randint(0, 1380))
            out.append(
                Attempt(
                    timestamp=attempt_time.isoformat(),
                    memory_type=mem,
                    delay_hours=delay_h,
                    score=score,
                    context_switches=switches,
                    sleep_hours=sleep_h,
                    caffeine_mg=caffeine,
                    emotional_weight=emotional,
                    notes="synthetic",
                )
            )
    return sorted(out, key=lambda a: a.timestamp)


def cmd_simulate(args: argparse.Namespace) -> None:
    ensure_dirs()
    attempts = simulate_attempts(days=args.days, attempts_per_day=args.attempts_per_day, seed=args.seed)

    if args.replace:
        ATTEMPTS_FILE.write_text("", encoding="utf-8")
    for a in attempts:
        append_attempt(a)

    total = len(load_attempts())
    print(f"Simulated {len(attempts)} attempts (seed={args.seed}).")
    print(f"Data file now has {total} attempts.")


def evolve_profiles(weeks: int, rng: random.Random) -> Dict[int, Dict[str, dict]]:
    base = {
        "fact": {"k": 0.030, "recall_bias": 0.00},
        "narrative": {"k": 0.018, "recall_bias": 0.02},
        "spatial_sequence": {"k": 0.022, "recall_bias": 0.01},
        "procedural": {"k": 0.015, "recall_bias": 0.03},
        "other": {"k": 0.024, "recall_bias": 0.00},
    }
    by_week: Dict[int, Dict[str, dict]] = {}

    current = {k: dict(v) for k, v in base.items()}
    for week in range(weeks):
        # Week-level context drift shared across memory types.
        fatigue = clamp(rng.normalvariate(0.0, 0.18), -0.4, 0.5)
        training = clamp(rng.normalvariate(0.0, 0.15), -0.3, 0.4)
        stress = clamp(rng.normalvariate(0.0, 0.2), -0.4, 0.6)

        this_week: Dict[str, dict] = {}
        for mem, params in current.items():
            local_jitter = rng.normalvariate(0.0, 0.0018)
            delta_k = fatigue * 0.0015 + stress * 0.0018 - training * 0.0012 + local_jitter
            new_k = clamp(params["k"] + delta_k, 0.008, 0.050)

            delta_bias = training * 0.015 - fatigue * 0.012 + rng.normalvariate(0.0, 0.01)
            new_bias = clamp(params["recall_bias"] + delta_bias, -0.15, 0.18)

            this_week[mem] = {
                "k": round(new_k, 6),
                "recall_bias": round(new_bias, 6),
                "fatigue": round(fatigue, 4),
                "training": round(training, 4),
                "stress": round(stress, 4),
            }

        by_week[week] = this_week
        current = {k: {"k": v["k"], "recall_bias": v["recall_bias"]} for k, v in this_week.items()}
    return by_week


def evolve_attempts(weeks: int, attempts_per_day: int, seed: int) -> Tuple[List[Attempt], Dict[int, Dict[str, dict]]]:
    rng = random.Random(seed)
    delay_choices = [1, 4, 8, 12, 24, 36, 48, 72, 96]
    now = datetime.now(timezone.utc).replace(microsecond=0)
    profile_by_week = evolve_profiles(weeks=weeks, rng=rng)

    out: List[Attempt] = []
    for week in range(weeks):
        profile = profile_by_week[week]
        for day in range(7):
            absolute_day = (weeks - week) * 7 - day
            base_time = now - timedelta(days=absolute_day)
            for _ in range(attempts_per_day):
                mem = rng.choice(sorted(MEMORY_TYPES))
                cfg = profile[mem]
                delay_h = float(rng.choice(delay_choices))

                sleep_h = round(clamp(rng.normalvariate(6.9 - cfg["fatigue"] * 0.7, 1.0), 3.3, 9.5), 2)
                switches = max(0, int(round(rng.normalvariate(5.2 + cfg["stress"] * 1.6, 2.2))))
                caffeine = round(clamp(rng.normalvariate(130 + cfg["fatigue"] * 80, 60), 0, 420), 2)
                emotional = round(clamp(rng.random() * 1.1 + cfg["training"] * 0.08, 0, 1), 3)

                context_penalty = switches * 0.011
                sleep_boost = max(0.0, (sleep_h - 6.0) * 0.032)
                emotional_boost = emotional * 0.05
                caffeine_penalty = max(0.0, (caffeine - 230.0) / 520.0)
                noise = rng.normalvariate(0, 0.05)
                raw = (
                    math.exp(-cfg["k"] * delay_h)
                    + cfg["recall_bias"]
                    - context_penalty
                    + sleep_boost
                    + emotional_boost
                    - caffeine_penalty
                    + noise
                )
                score = round(clamp(raw, 0.03, 0.99), 4)
                tstamp = base_time + timedelta(minutes=rng.randint(0, 1380))
                out.append(
                    Attempt(
                        timestamp=tstamp.isoformat(),
                        memory_type=mem,
                        delay_hours=delay_h,
                        score=score,
                        context_switches=switches,
                        sleep_hours=sleep_h,
                        caffeine_mg=caffeine,
                        emotional_weight=emotional,
                        notes=f"evolved_week_{week + 1}",
                    )
                )
    return sorted(out, key=lambda a: a.timestamp), profile_by_week


def cmd_evolve(args: argparse.Namespace) -> None:
    ensure_dirs()
    attempts, profile = evolve_attempts(
        weeks=args.weeks,
        attempts_per_day=args.attempts_per_day,
        seed=args.seed,
    )
    if args.replace:
        ATTEMPTS_FILE.write_text("", encoding="utf-8")
    for a in attempts:
        append_attempt(a)
    if args.export_profile:
        EVOLUTION_FILE.write_text(json.dumps(profile, indent=2) + "\n", encoding="utf-8")

    total = len(load_attempts())
    print(f"Evolved simulation wrote {len(attempts)} attempts across {args.weeks} weeks (seed={args.seed}).")
    print(f"Data file now has {total} attempts.")
    if args.export_profile:
        print(f"Week profiles written to {EVOLUTION_FILE}")


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="Memory Drift Observatory CLI")
    sp = p.add_subparsers(dest="command", required=True)

    sp.add_parser("init", help="Initialize local data/report folders")

    add = sp.add_parser("add-attempt", help="Add one memory recall attempt")
    add.add_argument("--memory-type", required=True, help="fact|narrative|spatial_sequence|procedural|other")
    add.add_argument("--delay-hours", type=float, required=True)
    add.add_argument("--score", type=float, required=True, help="0.0 to 1.0")
    add.add_argument("--context-switches", type=int, default=0)
    add.add_argument("--sleep-hours", type=float, default=0.0)
    add.add_argument("--caffeine-mg", type=float, default=0.0)
    add.add_argument("--emotional-weight", type=float, default=0.5)
    add.add_argument("--notes", default="")

    sp.add_parser("dashboard", help="Generate HTML dashboard")
    sp.add_parser("evolution-report", help="Generate weekly profile drift report from evolution_profile.json")
    sp.add_parser("summary", help="Print aggregate summary")
    sp.add_parser("signature", help="Print forgetting-signature insights")

    sim = sp.add_parser("simulate", help="Generate synthetic attempts for exploration")
    sim.add_argument("--days", type=int, default=30, help="How many past days to simulate")
    sim.add_argument("--attempts-per-day", type=int, default=4, help="Attempts per simulated day")
    sim.add_argument("--seed", type=int, default=7, help="Random seed for reproducibility")
    sim.add_argument("--replace", action="store_true", help="Replace existing attempts before writing")

    evo = sp.add_parser("evolve", help="Simulate memory profiles that drift week-over-week")
    evo.add_argument("--weeks", type=int, default=8, help="How many weeks to generate")
    evo.add_argument("--attempts-per-day", type=int, default=5, help="Attempts per day")
    evo.add_argument("--seed", type=int, default=17, help="Random seed for reproducibility")
    evo.add_argument("--replace", action="store_true", help="Replace existing attempts before writing")
    evo.add_argument("--export-profile", action="store_true", help="Write weekly evolution profile to reports/")

    return p


def main() -> None:
    parser = build_parser()
    args = parser.parse_args()

    if args.command == "init":
        init_project()
    elif args.command == "add-attempt":
        cmd_add_attempt(args)
    elif args.command == "dashboard":
        cmd_dashboard()
    elif args.command == "evolution-report":
        cmd_evolution_report()
    elif args.command == "summary":
        cmd_summary()
    elif args.command == "signature":
        cmd_signature()
    elif args.command == "simulate":
        if args.days <= 0:
            raise SystemExit("--days must be > 0")
        if args.attempts_per_day <= 0:
            raise SystemExit("--attempts-per-day must be > 0")
        cmd_simulate(args)
    elif args.command == "evolve":
        if args.weeks <= 0:
            raise SystemExit("--weeks must be > 0")
        if args.attempts_per_day <= 0:
            raise SystemExit("--attempts-per-day must be > 0")
        cmd_evolve(args)
    else:
        parser.error("unknown command")


if __name__ == "__main__":
    main()
