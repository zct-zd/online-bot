# 简单滴永续合约三因子CTA策略：工程实现文档

 1. 策略逻辑 

本策略是一个为加密货币永续合约设计的中频量化系统，旨在通过融合三个核心因子，实现风险调整后的稳健收益。

- 核心思想: 捕捉趋势 (进攻) + 控制波动 (防御) + 资费控制 (风控)。
- 目标市场: BTC, ETH 等高流动性永续合约。
- 交易频率: 小时级别调仓，日内执行。

---

2. 系统架构 



- 数据层 (Data Layer): 通过 WebSocket 和 REST API 接入交易所，获取 `分钟K线 (OHLCV)`、`资金费率`、`深度簿`。数据需清洗、对齐时间戳。
- 因子/信号/仓位 (Factor/Signal/Position): 核心计算引擎，无状态函数设计，便于回测与仿真。
- 执行与风控 (Execution & Risk): 状态机管理订单生命周期，并与全局风控模块交互。

---

 3. 核心因子实现 (Factor Implementation)

所有因子均基于 `分钟K线` 的收盘价 `close` 和 `资金费率` 数据计算。

 3.1 趋势因子 

- 目的: 判断趋势方向与强度。
- 公式:
  ```
  EMA_fast = EMA(close, period=n_fast)
  EMA_slow = EMA(close, period=n_slow)
  Signal_mom = (EMA_fast / EMA_slow) - 1
  ```
- 工程参数:
  - `n_fast`: 21小时 (短期趋势)
  - `n_slow`: 63小时 (长期趋势)
  - `Signal_mom` > 0: 看涨; < 0: 看跌。绝对值代表强度。

 3.2 波动率控制因子 

- 目的: 恒定风险敞口，使策略年化波动率锚定目标值。
- 公式:
  ```
  log_returns = log(close / close.shift(1))
  vol_asset = stdev(log_returns, period=N) * sqrt(periods_per_year)
  vol_weight = vol_target / vol_asset
  ```
- 工程参数:
  - `N`: 20 * 24 (过去20天的小时波动率)
  - `vol_target`: 0.8 (目标年化波动率80%)
  - `vol_weight` 是一个缩放系数，市场越波动，该值越小，仓位越低。

3.3 资金费率因子 

- 目的: 识别市场拥挤度，过滤由情绪驱动的“垃圾”趋势。
- 公式:
  ```
  fr_ma = MA(funding_rate, period=M)
  fr_percentile = percentile_rank(fr_ma, historical_fr_ma)

  // 定义过滤函数 F(fr_percentile) ->
  // 当费率处于中性区间 (如20%-80%)，F=1；当费率处于极端区间，F->0。
  // 例如，使用Sigmoid函数或分段函数实现平滑过滤。
  filter_weight = F(fr_percentile)
  ```
- 工程参数:
  - `M`: 8小时 (资金费率结算周期)
  - `historical_fr_ma`: 过去180天的资金费率移动平均值分布。
  - `filter_weight` 仅在趋势过热时 (费率极高/极低) 才会显著小于1，起到削弱信号的作用。

---

 4. 仓位计算与杠杆管理 

- 核心公式:
  ```
  // 1. 基础信号 (融合趋势与情绪)
  base_signal = tanh(Signal_mom) * filter_weight

  // 2. 目标仓位 (美元计价)
  target_position_usd = base_signal * vol_weight * total_capital

  // 3. 目标杠杆 (参考)
  target_leverage = abs(base_signal) * vol_weight
  ```
- 说明:
  - `tanh` 函数将趋势信号归一化到 `[-1, 1]`。
  - `total_capital` 是策略分配的总资本。
  - 杠杆是结果而非输入，由市场波动和趋势强度动态决定。
  - 必须设置一个最大允许杠杆 `max_leverage` (例如 3x)，作为最终的风控上限。

---

5. 交易执行与风控 

 5.1 执行模块
- 逻辑:
  - 计算差额: `delta = target_position - current_position`。
  - 拆单算法: 如果 `delta` 超过某个阈值 (如合约市值的0.1%)，则使用 TWAP (时间加权平均价格) 算法在 `T` 分钟内拆分成 `N` 个小订单执行。
  - 滑点控制: 每个子订单设置 `maker-or-cancel` 或 `limit` 价格，并有超时撤销逻辑。

 5.2 风控体系

- 系统级硬限制:
  - 最大回撤 (MDD): 策略净值回撤达到 `20%` 时，仓位减半；达到 `30%` 时，清仓并暂停策略，人工介入。
  - 保证金监控: 账户保证金使用率超过 `80%` 时，禁止开新仓并按比例削减现有仓位，严防爆仓。
  - 单笔风险: 任何单一订单的止损逻辑，其预期损失不得超过总资本的 `2%`。
 

---

 6. 回测与评估 

- 数据: 至少3年以上的分钟级历史数据，覆盖牛、熊、震荡市。
- 方法:
  - 滚动回测 (Walk-Forward Analysis): 采用 `18个月训练 + 6个月样本外测试` 的滚动窗口，模拟真实参数调优过程。
  - 成本模拟: 必须包含 `0.05%` 的双边手续费和滑点成本。
- 关键指标 (KPIs):
  - Sharpe Ratio > 1.2
  - Calmar Ratio > 1.0
  - Max Drawdown < 30%
  - Turnover (换手率): 评估交易成本影响。
