# 取数路径与各源特征

按可靠性排序，每个数据点至少交叉两个源。

## 一、标的价格

| 源 | 用法 | 特征 |
|---|---|---|
| `mcp__westock-mcp__data_quote` | `{"code":"usTICKER.OQ"}` | 最可靠。返回 price/prev_close/pre_market/post_market/52周高低/总股本/流通股/市值。**注意 `time` 字段是最后交易日，不是查询时刻** |
| WebSearch `"<TICKER> premarket price"` | 补盘前/夜盘 | 能拿到链上永续（Trade.xyz 之类 7×24 连续交易）和盘前报价，常与收盘价差 3–5% |
| TradingView 新闻摘要 | 补盘中异动与指数事件 | 时效性强，会直接写"pre-market up 3%" |

**关键坑**：美股周末/节假日 westock 返回的是上一交易日收盘，`pre_market_price` 字段可能是**上一交易日**的盘前价，不是今天的。判断方法看 `time` 字段日期，与当前日期比对。

## 二、期权盘口

| 源 | 取法 | 可信度 |
|---|---|---|
| **Yahoo Finance 期权链** | WebSearch `"<TICKER> options chain <月日> put implied volatility bid ask"`，摘要里会带完整表格 | 最高。有 last/bid/ask/volume/OI/IV，且 bid/ask 是 NBBO 口径 |
| Cboe 延迟报价 | `cboe.com/data/quotes/<ticker>/options` | 高，但**只反映单一交易所挂单**，会出现 bid=0.00 而其他所有场所有买价的情况 |
| barchart | `barchart.com/stocks/quotes/<TICKER>/options` | **JS 渲染，WebFetch 抓不到**，只能靠搜索摘要 |
| public.com / moomoo / 富途 | 搜索摘要 | 中。常只有 ATM 附近几档 |

**Yahoo 直接 WebFetch 会被重定向到中国大陆服务公告页，必须走 WebSearch。** 这条踩过。

### 读盘口的四个要点

1. **bid=0 不是"免费"，是没有买盘。** 买进去想平仓只能挂 0，等于全额亏损。这类行权价要在报告里单独警告。
2. **价差率 = (ask-bid)/mid。** 超过 50% 说明流动性极差，实际成交价取决于你有多急。
3. **last 可能过时。** 看 last trade date，超过 2 小时的 last 不能当现价用。
4. **OI=0 但 volume 大**，说明是新开的仓，流动性可能比 OI 显示的好。

## 三、隐含波动率

不要假设，一律反解：

```bash
# 已知 S、K、T、实盘 last，反推 IV
python3 scripts/option_calc.py quote --spot <S> --days <T> --strikes <K> --flat-iv 0.0001
# 调整 flat-iv 直到输出 price ≈ 实盘 last
```

**偏斜的常见误判**：以为"新股/事件驱动标的必然有陡峭 put skew"。实测反例：一只 2026 年 11 月上市的 AI 龙头，12/18 到期的整条 IV 曲线落在 96%–99%，K=75 的 put IV 95.95%、K=75 的 call IV 98.63%——**call 侧反而更高**。按 118% 去算虚值 put，价格会高估 38%。

## 四、事件日历

| 类型 | 权威源 | 频率 |
|---|---|---|
| 非农 / CPI / PPI | BLS 官网发布日程 | 月度，通常周五 8:30 ET |
| PCE / GDP | BEA 官网 | 月度 / 季度 |
| FOMC | federalreserve.gov 日历 | 一年 8 次，决议 14:00 ET |
| 利率概率 | CME FedWatch（`24k99.com/data/interest-rate` 有中文镜像） | 实时 |
| 解禁 | 招股书 424B4「Shares Eligible for Future Sale」表 | 一次性，按批次 |
| 指数纳入 | MSCI / FTSE Russell 公告 | 季度调整 + fast entry |
| 财报 | 公司 IR 页 / westock `data_disclosure` | 季度 |

**注意时区**：所有宏观数据在报告中要同时给美东时间与北京时间（冬令时北京 = 美东 +13h）。

**指数纳入的 fast entry 机制**：大型 IPO 凭上市首日市值与自由流通调整市值达标即可插队，公告日通常在上市首日，执行日在数周后。表述必须写"X 日公告、Y 日收盘执行、Z 日正式生效"，并说明真实买盘集中在公告后到生效前，不是生效当天。

## 五、公司特有数据

| 数据 | 源 |
|---|---|
| 各轮融资价格、股数 | 招股书 424B4 / S-1 |
| 拆股与优先股转换比 | 招股书「Description of Capital Stock」 |
| 持股结构 | 424B4 Principal Stockholders 表 |
| 卖方观点与目标价 | WebSearch `"<TICKER> analyst price target"` |
| 期权成交异动 | 富途/老虎的每日期权复盘 |

**拆股校验必做**：`投后估值 ÷ 每股价格 = 该轮股数`。若与 IPO 完全稀释股数（`IPO 估值 ÷ 发行价`）差一个数量级以上，说明中间有拆股，必须反解折算比后再与现价比较。
