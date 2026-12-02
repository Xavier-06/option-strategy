#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""期权定价与损益测算（Black-Scholes + 组合损益 + SVG 图）。

两个子命令：

  1) quote —— 给定期权链的理论价与希腊值
     python3 option_calc.py quote --spot 96 --days 18 --strikes 75,80,85,90 \
         --iv 0.96,0.962,0.97,0.98 --type put

  2) payoff —— 多腿组合的到期损益与盈亏平衡，可导出 SVG
     python3 option_calc.py payoff --spot 96 --days 18 \
         --legs "put:85:buy:3.41,put:70:sell:0.52" \
         --chart /tmp/payoff.svg

设计约束（改动前先读）：
  - 无风险利率默认取 4.13%（2026-11 联邦基金 3.75-4.00% 加息后隐含），可用 --rate 覆盖。
  - IV 必须来自**真实盘口反解**，不要凭"新股必有大 put skew"之类直觉假设。
    quote 子命令的 --iv 应与 --strikes 一一对应，缺省用 --flat-iv。
  - 输出金额均为「每股」，乘 100 得到每张合约。
"""
import argparse
import json
import math
import sys
from math import exp, log, sqrt


def _N(x):
    return 0.5 * (1 + math.erf(x / sqrt(2)))


def _n(x):
    return exp(-0.5 * x * x) / sqrt(2 * math.pi)


def bs(S, K, r, sigma, T, kind="put"):
    """返回 (price, delta, gamma, theta_per_day, vega_per_1pct)。"""
    if T <= 0 or sigma <= 0:
        intrinsic = max(K - S, 0) if kind == "put" else max(S - K, 0)
        d = -1.0 if (kind == "put" and S < K) else (1.0 if kind == "call" and S > K else 0.0)
        return intrinsic, d, 0.0, 0.0, 0.0
    d1 = (log(S / K) + (r + 0.5 * sigma ** 2) * T) / (sigma * sqrt(T))
    d2 = d1 - sigma * sqrt(T)
    disc = exp(-r * T)
    if kind == "put":
        price = K * disc * _N(-d2) - S * _N(-d1)
        delta = _N(d1) - 1
    else:
        price = S * _N(d1) - K * disc * _N(d2)
        delta = _N(d1)
    gamma = _n(d1) / (S * sigma * sqrt(T))
    theta = (-(S * _n(d1) * sigma) / (2 * sqrt(T)) - r * K * disc * _N(-d2 if kind == "put" else d2)) / 365
    vega = S * _n(d1) * sqrt(T) / 100
    return price, delta, gamma, theta, vega


def parse_legs(spec):
    """解析 "type:strike:side:premium" 逗号列表。side ∈ buy/sell。"""
    legs = []
    for item in spec.split(","):
        parts = [p.strip().lower() for p in item.split(":")]
        if len(parts) != 4:
            sys.exit(f"[err] leg 格式应为 type:strike:side:premium，收到 {item!r}")
        kind, strike, side, prem = parts[0], float(parts[1]), parts[2], float(parts[3])
        if kind not in ("put", "call") or side not in ("buy", "sell"):
            sys.exit(f"[err] leg 非法：{item!r}（type 取 put/call，side 取 buy/sell）")
        legs.append({"kind": kind, "strike": strike, "side": side, "premium": prem})
    return legs


def leg_payoff(leg, ST):
    if leg["kind"] == "put":
        intrinsic = max(leg["strike"] - ST, 0)
    else:
        intrinsic = max(ST - leg["strike"], 0)
    sign = 1 if leg["side"] == "buy" else -1
    return sign * (intrinsic - leg["premium"])


def combo_payoff(legs, ST):
    return sum(leg_payoff(l, ST) for l in legs)


def combo_cost(legs):
    """净支出（每股价差口径，正数=净付出）。"""
    return sum((l["premium"] if l["side"] == "buy" else -l["premium"]) for l in legs)


def breakevens(legs, lo, hi, steps=4000):
    """扫描找盈亏平衡点（线性插值）。"""
    out = []
    prev_x = lo
    prev_y = combo_payoff(legs, lo)
    for i in range(1, steps + 1):
        x = lo + (hi - lo) * i / steps
        y = combo_payoff(legs, x)
        if prev_y == 0:
            out.append(round(prev_x, 2))
        elif prev_y * y < 0:
            t = prev_y / (prev_y - y)
            out.append(round(prev_x + (x - prev_x) * t, 2))
        prev_x, prev_y = x, y
    return sorted(set(out))


def max_profit_loss(legs, lo, hi):
    """在 [lo,hi] 上采样求最大盈亏；若端点最优则标注为「无上限/封顶」。"""
    pts = [lo + (hi - lo) * i / 800 for i in range(801)]
    vals = [combo_payoff(legs, p) for p in pts]
    return max(vals), min(vals)


def svg_chart(legs, spot, lo, hi, path, title="到期损益（美元 / 张）"):
    """生成到期损益 SVG，viewBox 900x400，输出到 path。"""
    pts = [lo + (hi - lo) * i / 300 for i in range(301)]
    vals = [combo_payoff(legs, p) * 100 for p in pts]
    pmin, pmax = min(vals + [0]), max(vals + [0])
    pad = max((pmax - pmin) * 0.12, 50)
    ymin, ymax = pmin - pad, pmax + pad

    def X(s):
        return 80 + (s - lo) / (hi - lo) * 790

    def Y(v):
        return 330 - (v - ymin) / (ymax - ymin) * 270

    poly = " ".join(f"{X(p):.1f},{Y(v):.1f}" for p, v in zip(pts, vals))
    zero_y = Y(0)
    grid = "".join(
        f'<line x1="80" y1="{Y(ymin + (ymax-ymin)*f):.1f}" x2="870" y2="{Y(ymin + (ymax-ymin)*f):.1f}" stroke="#E9EEF2" stroke-width="1"/>'
        for f in (0.2, 0.4, 0.6, 0.8))
    ticks = "".join(
        f'<text x="{X(s):.1f}" y="360" font-size="10" fill="#6B7B8C" text-anchor="middle">{s:g}</text>'
        for s in [lo + (hi - lo) * i / 8 for i in range(9)])
    be = "".join(
        f'<line x1="{X(b):.1f}" y1="55" x2="{X(b):.1f}" y2="342" stroke="#1E7B4D" stroke-width="1" stroke-dasharray="3 3" stroke-opacity=".5"/>'
        for b in breakevens(legs, lo, hi) if lo <= b <= hi)

    svg = f'''<svg viewBox="0 0 900 400" xmlns="http://www.w3.org/2000/svg">
  {grid}
  {be}
  <line x1="80" y1="{zero_y:.1f}" x2="870" y2="{zero_y:.1f}" stroke="#8A98A6" stroke-width="1.6"/>
  <line x1="80" y1="55" x2="80" y2="342" stroke="#C9D6E0" stroke-width="1.5"/>
  <line x1="80" y1="342" x2="870" y2="342" stroke="#C9D6E0" stroke-width="1.5"/>
  <line x1="{X(spot):.1f}" y1="55" x2="{X(spot):.1f}" y2="342" stroke="#C0392B" stroke-width="1.2" stroke-dasharray="5 4" stroke-opacity=".6"/>
  <text x="{X(spot):.1f}" y="48" font-size="10.5" fill="#C0392B" text-anchor="middle" font-weight="700">现价 {spot:g}</text>
  <polyline points="{poly}" fill="none" stroke="#2C5F8A" stroke-width="2.6" stroke-linejoin="round"/>
  {ticks}
  <text x="450" y="26" font-size="12" fill="#1B3A52" font-weight="700" text-anchor="middle">{title}</text>
  <text x="475" y="386" font-size="10.5" fill="#6B7B8C" text-anchor="middle">到期日标的股价（美元）</text>
</svg>'''
    with open(path, "w", encoding="utf-8") as f:
        f.write(svg)
    return path


def cmd_quote(a):
    strikes = [float(x) for x in a.strikes.split(",")]
    if a.iv:
        ivs = [float(x) for x in a.iv.split(",")]
        if len(ivs) != len(strikes):
            sys.exit("[err] --iv 数量必须与 --strikes 一致")
    else:
        ivs = [a.flat_iv] * len(strikes)
    T = a.days / 365
    rows = []
    for K, iv in zip(strikes, ivs):
        p, d, g, th, v = bs(a.spot, K, a.rate, iv, T, a.type)
        rows.append({
            "strike": K, "iv": iv, "price": round(p, 2), "delta": round(d, 3),
            "gamma": round(g, 4), "theta_per_day": round(th, 2), "vega_1pct": round(v, 2),
            "in_spot_pct": round(p / a.spot * 100, 1),
            "breakeven": round(K - p if a.type == "put" else K + p, 2),
            "move_needed_pct": round((K - p) / a.spot * 100 - 100, 1),
        })
    if a.json:
        print(json.dumps(rows, ensure_ascii=False, indent=2))
    else:
        hdr = f"{'strike':>7} {'IV':>6} {'price':>7} {'delta':>7} {'theta':>7} {'BE':>7} {'need':>7}"
        print(f"spot={a.spot} days={a.days} type={a.type} rate={a.rate}")
        print(hdr)
        for r in rows:
            print(f"{r['strike']:>7g} {r['iv']*100:>5.1f}% {r['price']:>7.2f} "
                  f"{r['delta']:>7.3f} {r['theta_per_day']:>7.2f} {r['breakeven']:>7.2f} {r['move_needed_pct']:>6.1f}%")


def cmd_payoff(a):
    legs = parse_legs(a.legs)
    lo = a.lo or a.spot * 0.6
    hi = a.hi or a.spot * 1.15
    cost = combo_cost(legs)
    mp, ml = max_profit_loss(legs, lo, hi)
    bes = breakevens(legs, lo, hi)
    out = {
        "spot": a.spot,
        "net_cost_per_share": round(cost, 2),
        "net_cost_per_contract": round(cost * 100, 0),
        "breakevens": bes,
        "max_profit_contract": round(mp * 100, 0),
        "max_loss_contract": round(ml * 100, 0),
        "rr_ratio": round(abs(mp / ml), 2) if ml else None,
        "scenarios": {f"{s:g}": round(combo_payoff(legs, s) * 100, 0)
                      for s in [lo, a.spot * 0.75, a.spot * 0.85, a.spot * 0.9,
                                a.spot, a.spot * 1.05, hi]},
    }
    if a.chart:
        svg_chart(legs, a.spot, lo, hi, a.chart)
        out["chart"] = a.chart
    print(json.dumps(out, ensure_ascii=False, indent=2))


def main():
    ap = argparse.ArgumentParser(description="期权定价与组合损益测算")
    sub = ap.add_subparsers(dest="cmd", required=True)

    q = sub.add_parser("quote", help="理论价与希腊值")
    q.add_argument("--spot", type=float, required=True)
    q.add_argument("--days", type=int, required=True, help="距到期自然日")
    q.add_argument("--strikes", required=True, help="逗号分隔行使价")
    q.add_argument("--iv", default="", help="逗号分隔，与 --strikes 一一对应")
    q.add_argument("--flat-iv", type=float, default=0.97, help="无 IV 曲线时的统一值")
    q.add_argument("--type", choices=["put", "call"], default="put")
    q.add_argument("--rate", type=float, default=0.0413)
    q.add_argument("--json", action="store_true")
    q.set_defaults(func=cmd_quote)

    p = sub.add_parser("payoff", help="组合到期损益")
    p.add_argument("--spot", type=float, required=True)
    p.add_argument("--legs", required=True, help="type:strike:side:premium，逗号分隔")
    p.add_argument("--lo", type=float, default=None)
    p.add_argument("--hi", type=float, default=None)
    p.add_argument("--chart", default="", help="输出 SVG 路径")
    p.set_defaults(func=cmd_payoff)

    a = ap.parse_args()
    a.func(a)


if __name__ == "__main__":
    main()
