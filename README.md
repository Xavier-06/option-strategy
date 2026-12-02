# 期权策略生成器（Option Strategy）

> 面向个股期权的 Agent 技能：给定标的、方向（call/put）、到期日，产出一份**可以直接照着下单**的单页 HTML 策略报告。
> 核心纪律：**每一档价格都要有真实盘口背书，IV 一律反解校准，事件必须扫满整个到期窗口。** 不是 BS 理论推演。

## 这个技能解决什么

你说「我要买 XX 的 put」「XX 12月18日的期权怎么选」「财报前买 call 划算吗」，技能把「取标的价 → 抓真实盘口 → 反解 IV → 扫事件 → 定价与结构设计 → 生成 HTML → 交付自查」全流程标准化，输出固定六段：

价格与盘口 → 事件解剖 → 概率与情景 → 期权方案（至少三套：近虚值裸买 / 远虚值裸买 / 价差）→ 宏观日历 → 执行清单（建仓时点 / 行权价 / 挂单价 / 止盈 / 止损）。

## 它防的是什么事故

每条硬纪律都对应实测翻车：

| 纪律 | 防的事故 |
|---|---|
| 收盘价与夜盘价并列，期权按可成交价定价 | 两者差 4%+ 时，按错误基准算出的权利金全表失真 |
| IV 用实盘成交点反解，禁止假设偏斜 | 实测某 AI 新股整条 IV 曲线 96%–99% 近乎平坦，按「新股必有 110%+ put skew」去算，虚值 put 高估 38% |
| bid=0 的行权价单独标红警告 | 只有卖单没有买单，买进去平不掉，等于全额亏损 |
| 事件扫满 [今天, 到期日] 全窗口 | 漏掉窗口内的 FOMC/CPI/解禁，等于为没定价的雷付权利金 |
| 买 put 在反弹、IV 回落时进 | 「看空就等它跌了再买」= 付溢价买已成型的行情（delta 放大 + 内在价值上升，权利金同步变贵） |
| 历史每股价格先做拆股还原 | 招股书拆分前口径直接比现价，得出「后期投资者巨亏 80%」的荒谬结论 |
| 概率标明「非互斥、不加总」+ 主观依据 | 把主观判断包装成期权隐含概率反解，误导仓位决策 |

## 目录结构

```
SKILL.md                      # 技能主文件：执行流程 + 硬性禁忌 + 交付自查
references/
  data-sources.md             # 取数路径与各源特征（价格/盘口/IV/事件日历）
  html-spec.md                # HTML 输出规范：六段结构、配色、SVG 组件约定
scripts/
  option_calc.py              # BS 定价 + IV 反解校准 + 多腿组合损益 + SVG 损益图
assets/
  strategy-template.html      # 单页报告模板（浅色专业风，离线可看，无 CDN）
```

## 快速上手

```bash
# 1. 用实盘已知点校准 IV：调整 --flat-iv 直到理论价与实盘 last 吻合
python3 scripts/option_calc.py quote --spot 91.88 --days 21 --strikes 75 --flat-iv 0.96 --type put

# 2. 校准后把各档真实 IV 填进 --iv，一次性出全表
python3 scripts/option_calc.py quote --spot 96 --days 18 \
    --strikes 70,75,80,85,90 --iv 0.96,0.96,0.962,0.97,0.98 --type put --json

# 3. 组合损益 + 损益图（裸买、价差、蝶式都支持），SVG 直接粘进 HTML
python3 scripts/option_calc.py payoff --spot 96 \
    --legs "put:85:buy:3.41,put:70:sell:0.52" --chart ./payoff.svg
```

脚本仅依赖 Python 3 标准库，无第三方包。输出金额均为「每股」，乘 100 得每张合约。无风险利率默认 4.13%，用 `--rate` 覆盖。

## 环境适配

正文中的工具名是作者本机实现，**方法论与工具无关**。clone 后按下表替换成你自己的配置；「通用纪律」列可直接沿用：

| 正文写法 | 对应能力 | 替换建议 / 通用纪律 |
|---|---|---|
| `mcp__westock-mcp__data_quote`（code 格式 `usTICKER.OQ`） | 美股行情快照（收盘/盘前/盘后/52周高低） | 任何行情 API（yfinance、券商 OpenAPI、富途/老虎）。纪律：必须同时记录正式收盘价与盘前盘后价，注意返回的 `time` 是最后交易日而非查询时刻 |
| WebSearch 抓 Yahoo 期权链摘要 | 期权盘口（last/bid/ask/volume/OI/IV） | Yahoo 直接抓页面会被重定向，走搜索摘要；备用 Cboe 延迟报价 / barchart / moomoo。纪律：bid=0 标红、价差率 >50% 警告、last 超 2 小时不当现价 |
| BLS / BEA / Fed 官网日历 | 宏观事件日程 | 官方源为准，不靠记忆。纪律：同时给美东与北京时间，任何落在到期窗口内的事件必须进报告 |
| CME FedWatch | 利率概率定价 | 官网或中文镜像。纪律：区分单次会议概率与累计概率 |
| `scripts/option_calc.py` | BS 定价 / IV 反解 / 损益图 | 可直接用，或换 QuantLib / py_vollib。纪律：IV 必须实盘反解，理论价只用于插值与情景推演 |

## 安装

把整个目录放进你的 Agent 技能目录（如 `~/.workbuddy/skills/option-strategy/` 或 Claude Code 的 skills 路径），保持 `SKILL.md` 在根、`references/` `scripts/` `assets/` 相对路径不变即可被触发。

## License

MIT © 2026 Xavier-06