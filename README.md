# 计算层 README

该目录现在拆分为 **因子模块** 与 **策略模块** 两部分, 并通过 ClickHouse 因子表建立中间缓存层, 以便实时增量计算与按需切换实现。

## 模块拓扑

```
data_fetcher ──► ClickHouse(kline) ──► factors/ ──► ClickHouse(factor cache) ──► strategies/
```

- `data_provider.py`: 负责从 K 线库读取分钟数据并重采样。
- `factors/`: 插件化因子包, 通过 `FactorRegistry` 管理, 可随时新增/切换实现。
- `factor_store.py`: ClickHouse 因子缓存, 提供写入/查询 API。
- `factor_pipeline.py` & `factor_service.py`: 实时执行因子计算, 将结果落入缓存表。
- `strategies/`: 插件化策略包, `StrategyRegistry` 管理风控/仓位逻辑。
- `engine.py`: 将指定因子 + 策略串联, 并优先从缓存表读取最新特征。
- `runner.py`: CLI, 支持选择因子/策略并控制是否启用缓存表。

## 快速开始

### 1. 运行实时因子服务

```bash
python -m strategy.factor_service \
   --symbols BTCUSDT,ETHUSDT \
   --factor-name cta_momentum \
   --factor-table cta_factor_cache \
   --interval 30 \
   --log logs/factor_service.log
```

该服务会循环: 从 K 线库拉取分钟数据 → 计算指定因子 → 写入 `cta_factor_cache` 表。表结构由 `FactorStore` 自动创建 (ReplacingMergeTree, 以 `symbol,factor,as_of` 排序)。每次成功写入, `logs/factor_service.log` 会追加一行 `FACTOR ...` 记录, 包含 as_of、base_signal、vol_weight 等关键信息, 便于追溯。

### 2. 实时策略服务

```bash
python -m strategy.strategy_service \
   --symbols BTCUSDT,ETHUSDT \
   --capital 120000 \
   --factor-name cta_momentum \
   --strategy-name cta_risk \
   --factor-table cta_factor_cache \
   --interval 60 \
   --log logs/strategy_service.log
```

策略服务会持续从因子缓存读取最新快照 (若缺失则回退为实时计算), 结合风控状态生成执行计划, 并把每个 symbol 的 target_notional/target_leverage 等字段写入 `logs/strategy_service.log`。

### 3. 一键常驻脚本

若希望像数据层一样将因子/策略层持续运行，可使用 `scripts/run_cta_services.sh`:

```bash
cd /home/online_bot
./scripts/run_cta_services.sh \
   FACTOR_SYMBOLS="BTCUSDT,ETHUSDT" \
   STRATEGY_SYMBOLS="BTCUSDT" \
   CAPITAL=120000 \
   CH_HOST=127.0.0.1 CH_DB=quant
```

脚本会并行拉起 `factor_service` 与 `strategy_service`，并在任意一方异常退出时自动重启 (默认延迟 5s)。所有输出写入 `logs/factor_service.log` 与 `logs/strategy_service.log`，终端会提示启动/重启事件。可通过环境变量覆盖默认参数，例如 `FACTOR_INTERVAL`、`STRATEGY_INTERVAL`、`FACTOR_TABLE` 等。

### 4. 单次生成执行计划

```bash
python -m strategy.runner \
   --symbol BTCUSDT \
   --capital 120000 \
   --factor-name cta_momentum \
   --strategy-name cta_risk \
   --factor-table cta_factor_cache \
   --output plans/BTCUSDT_dry.json
```

`runner` 会优先从缓存表读取最新因子值; 若缺失则即时计算并写回缓存。通过 `--disable-factor-cache` 可改为完全实时计算。

### 5. 关键输出

- `ExecutionPlan.target_notional`: 风险调整后的名义敞口 (USD)。
- `diagnostics`: 原始因子 + 内部状态 (EMA、funding 百分位、波动权重等)。
- `risk.adjustment`: 风控乘数/停交易标记, 便于审计。

## 自定义因子 / 策略

1. **新增因子**: 在 `factors/` 下创建文件, 继承 `Factor`, 并用 `@register_factor("name")` 装饰。实现 `required_hours` 与 `compute` 两个方法。
2. **新增策略**: 在 `strategies/` 下实现 `Strategy`, 注册后即可在 CLI 中通过 `--strategy-name` 切换。
3. **配置**: `StrategyConfig` 新增 `factor_name` 与 `strategy_name` 字段, 允许在代码中直接指定默认组合。

## ClickHouse 因子缓存

`FactorStore` 默认使用表 `cta_factor_cache`, 字段覆盖全部 `FactorSnapshot` 属性。策略层调用 `StrategyEngine` 时流程如下:

1. 查询缓存表中最新的 `(symbol, factor)` 记录。
2. 若存在且时间满足要求, 直接生成计划。
3. 若不存在, 回落至实时计算, 并在成功后写回缓存表, 保障后续策略/监控模块即时可读。

该设计确保 **数据层 → 因子层 → 策略层** 之间具有松耦合实时接口: 数据层只需维护 K 线库, 因子层负责增量写入缓存表, 策略层则随时读取已计算好的特征。

## 依赖

```
pip install pandas numpy clickhouse-driver
```

其中 clickhouse-driver 由数据层共享, 不需重复安装。

## 故障排查

- **FactorRegistry 报错**: 确认传入的 `--factor-name` 已在 `factors/` 目录注册。
- **因子缓存为空**: 确保 `strategy.factor_service` 正在运行, 或取消 `--disable-factor-cache` 让 runner 自动写入。
- **表结构冲突**: 删除旧表或者修改 `--factor-table` 指定新的表名, 由 `FactorStore` 重新建表。

````
