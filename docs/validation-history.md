# 验证记录索引

<a id="p1-b-complete"></a>
## 2026-12-23 PMSM P1-B 完整标定与连续运行验证

[完整任务与逐项运行目录](../results/agent-tasks/20261223-201957-p1b-complete/task.md)沿用下方两次中止前的 27 份配置和顺序，重新[冻结](../results/agent-tasks/20261223-201957-p1b-complete/freeze.json)包含新版 `runtime.py` 的代码摘要。Typhoon 2026.3 配套 Python [专项测试 14/14](../results/agent-tasks/20261223-201957-p1b-complete/startup.stderr) 通过后，[smoke](../results/20261223-202013-smoke-fff37b/verification.json) 的三点回读与复核通过。20:21–20:43（+08:00）串行运行并逐项复核，复核结束至下一项启动最短间隔 3.004 s。期间未并行运行回归。

[执行账本](../results/agent-tasks/20261223-201957-p1b-complete/counts.json)共 27 次，首次执行错误、采集崩溃、会话重载和重试均为 0。27 项 `record_status=passed`，原实验 13 项 passed、14 项 failed。[正式标定](../results/agent-tasks/20261223-201957-p1b-complete/calibrate.json)为 `completed`。从最后一次实测事件起按 300 ms 窗、100 ms 限值、±50 rpm 和至少 20 ms 稳定尾段评分，15 项满足、12 项违反。[独立 CSV 复算](../results/agent-tasks/20261223-201957-p1b-complete/audit.json)逐项一致。

| 场景 | 核验与评分 | P2-B 预试 |
|---|---|---|
| S1 三事件 4 项 | 全部满足。`late` 恢复 53.30 ms，最小搜索值 46.70 ms | 暂缓，保留为指令切换对照 |
| S2 对照 4 项、独立复跑 2 项 | 零偏置、加载分别为 28.45、26.15 ms。−42 rpm 恢复 21.50 ms，−55 rpm 截尾违反。两组各自复现分类与波形哈希 | 满足对照和复验条件 |
| S2 随机 12 项 | 命中 10/12（83.33%，95% Wilson 区间 55.20%–95.30%）。`draw02` 恢复 223.10 ms，另 9 次截尾。`draw07` 和 `draw09` 满足 | 两类结果均有，进入容忍边界搜索预试 |
| S3 对照 1 项、探针 4 项 | 全部满足。零偏置恢复 25.20 ms，+5 A 后加载恢复 27.35 ms，最小搜索值 72.65 ms | 暂缓，保留为 q 轴反馈与加载耦合对照 |

−42、−55 rpm 均于 0.400051 s 生效。注入指令后 100–200 ms，控制器反馈减真实转速的均值分别为 −42.000、−55.000 rpm，真实转速减参考均值分别为 +42.109、+54.914 rpm。[同工况历史正偏置](../results/agent-tasks/20261223-201957-p1b-complete/references.json)对应 −42.189、−54.933 rpm，方向相反。历史参照不计入本批样本。−42 rpm 的原实验稳态检查包含注入瞬态，首次与复跑均为 failed，按实际注入重新计时均满足。

全部仿真结束后运行 `python -B -X utf8 -m unittest discover -s tests`，[439 项通过](../results/agent-tasks/20261223-201957-p1b-complete/tests.stderr)，用时 177.480 s。新增 [9 项 Mock 测试](../tests/test_runtime_startup.py)覆盖原理图释放、采集诊断、仅重载本次模型及异常留痕。真实批次未触发崩溃恢复，无法据此判定崩溃根因已消除。操作说明见[连续跑批排障](troubleshooting.md#采集不完整且停止仿真失败)。

<a id="p1-b-续跑"></a>
## 2026-12-23 PMSM P1-B 失效场景续跑（中止）

Typhoon 2026.3 配套 Python 完整运行 `-B -X utf8 -m unittest discover -s tests`，[430 项全部通过](../results/agent-tasks/20261223-200544-p1b-resumed/tests.stderr)，含 20 项[新增离线测试](../tests/test_pmsm_scenarios.py)。耗时 194.340 s。

[续跑任务](../results/agent-tasks/20261223-200544-p1b-resumed/task.md)沿用[前序批次](../results/agent-tasks/20261223-162847-p1b-failure-scenarios/task.md)的[冻结协议](../results/agent-tasks/20261223-200544-p1b-resumed/batch/freeze.json)，逐项核对 27 份配置和顺序。原批次在 −42 rpm 采集时出错，额外重试被已有会话拦截。恢复后的 [smoke](../results/20261223-200249-smoke-4e2a1a/) 只读复核通过。

| 证据 | 原实验 / 记录复核 | D.1 固定 300 ms 窗 |
|---|---|---|
| [恢复探针 −42 rpm](../results/20261223-200356-pmsm_feedback_comparison-ce08e5/) | failed / passed | 0.400051 s 注入，21.50 ms 恢复，余量 78.50 ms |
| [续跑零偏置](../results/20261223-200604-pmsm_feedback_comparison-806eda/) | passed / passed | 0.240051 s 调速，28.45 ms 恢复，余量 71.55 ms |
| [续跑零偏置加载](../results/20261223-200744-pmsm_feedback_comparison-91b86a/run.log) | error / failed | 采集不完整，无有效评分 |

[只读复算](../results/agent-tasks/20261223-200544-p1b-resumed/references.json)确认恢复探针的控制器反馈比真实速度低 42.000 rpm，注入后 100–200 ms 真实速度相对参考平均高 42.109 rpm。历史 [+42 rpm](../results/20261122-104719-pmsm_feedback_comparison-509eae/) 对应 −42.189 rpm，35.05 ms 恢复。[+55 rpm](../results/20261122-104427-pmsm_feedback_comparison-e1faab/) 为截尾未恢复。原实验的调速后评价段包含偏置注入瞬态，D.1 从实测注入开始重新计时。恢复探针与历史正偏置均不计入正式复跑或随机样本。

续跑首项波形与前序零偏置记录的 SHA-256 一致。第二项配置与[前序加载对照](../results/20261223-163614-pmsm_feedback_comparison-a14030/)一致，前序恢复时间为 26.15 ms。此次在 20:08:23 采集失败，停止返回错误码 3，会话仍报告运行中且读取时间报错误码 2。按暂停条件保留现场。[本批账本](../results/agent-tasks/20261223-200544-p1b-resumed/batch/partial.json)共 2 次执行，1 次有效对照、1 次执行错误。未执行 −42/−55 rpm 正式复验。S2 独立随机样本完成 0/12，命中率、95% Wilson 区间及两类违反数均待测。S1、S3 未运行，最小搜索值未知。

按[场景分工](pmsm-research.md#p1-b-失效场景与难度标定)，S1 研究未稳定时的指令切换，S3 研究 q 轴偏置与加载耦合，两者需取得可复现反例后再评估搜索用途。S2 须通过正常对照，复现一组满足和一组违反，并在 12 个有效随机样本中同时观察到两类结果，才进入 P2-B 预试。当前均暂缓。

## 2026-12-23 工程知识与机理路径 P1-A

使用 Typhoon 2026.3 配套 Python 3.11.4，`PYTHONPATH` 指向项目 `src`。运行 `python.exe -B -X utf8 -m unittest discover -s tests`，改动前 `Ran 390 tests in 152.153s`，改动后 `Ran 410 tests in 146.401s`，两次均为 `OK`，返回码 0。新增 [20 项离线测试](../tests/test_knowledge.py) 覆盖结构与引用、适用性、检索、路径、缺测、快照与 P0 冻结，以及真实启动器正常和异常回包。

按[使用说明](engineering-knowledge.md)从项目根目录调用 `lab.ps1 knowledge` 五项操作，核对 JSON v1 信封。校验得到 27 条事实、2 条规约、24 条机理边和 4 条案例。`0xA6` 首项为 `t.control`，“速度反馈偏置”首项为 `p.case_speed`，两路排名均为 1。调速与加载在 `net_torque` 汇合。隐藏控制器速度后正常加载与速度偏置保留未决。12 月 17 日三路下管脉冲对应五个候选，均未决。

按对象、任务及已登记条件的全部子集检查 12 份快照，引用完整，摘要复算一致。PMSM 双反馈有效窗诊断快照含 21 条，交换条件顺序后 SHA-256 均为 `c3409f6366f103cd3164568702a282e40c40f061c4e39bb3df909e97489a312a`。对下节 +42 与 +55 rpm 两份旧记录调用 `verify_run(write=False)`，记录状态均为 `passed`，原性能状态均为 `failed`。本次未新增仿真、外部模型调用或实体试验。

## 2026-12-23 PMSM 3.8 离线基准

Typhoon 2026.3 配套 Python 3.11.4，`PYTHONPATH` 指向项目 `src`。2026-12-23 15:43:54 至 15:46:32（+08:00）运行 `python.exe -B -X utf8 -m unittest discover -s tests`，返回码 0，`Ran 390 tests in 156.500s`，`OK`。原有 368 项与新增 22 项全部通过。本地无历史目录时，4 项历史测试按目录分别跳过。

从项目根目录用 [pmsm-benchmark](pmsm-research.md#38-离线基准与复算) 只读回放 [11 月 22 日开发记录](../results/agent-tasks/20261122-101054-pmsm-method-comparison-de89/)。六种策略重新选点，36/36 条记录的原余量、IAE、截尾、观察时长及独立检查均匹配，各臂九格覆盖与下表一致。覆盖和搜索共关联 36 次执行。四臂诊断 `diagnosis-history-r3`、`diagnosis-fresh-r3` 各 32/32 个结果与历史一致，保留假设臂分别 5、6 个错误。未新增仿真或模型调用。

两条软件运行的旧记录均复核一致，原实验性能均为 `failed`。新评分从反馈注入 0.400051 s 开始，固定 300 ms，各含 30,001 点。另从 CSV 的 `FeedbackBias_rad_s` 首个非零变化逐点核对，恢复分类一致，超容差积分差小于 10⁻¹³ rpm·s。

| 原始波形 | 恢复时间 | 精确余量 | 搜索值 | 超容差积分（rpm·s） |
|---|---:|---:|---:|---:|
| [+42 rpm](../results/20261122-104719-pmsm_feedback_comparison-509eae/waveforms.csv) | 35.05 ms | 64.95 ms | 64.95 ms | 0.106149 |
| [+55 rpm](../results/20261122-104427-pmsm_feedback_comparison-e1faab/waveforms.csv) | 截尾 | 未知 | −180 ms | 1.745397 |

## 2026-11-22 PMSM 诊断证据选择、搜索对照及跨台架回放

### 减速加载搜索

Virtual HIL 使用 Typhoon 2026.3。从 1800 rpm 减速至 600–1200 rpm，负载阶跃至 0.06 N·m，加载相对减速的间隔为 −40 至 +40 ms，负值表示先加载。从末次实际事件起计时，要求 100 ms 内恢复至目标 ±50 rpm，并保持至记录终点且尾段至少 20 ms。覆盖分母为三档目标转速与三种事件次序组成的 9 格。阶段冻结的数值种子为 `20261122`，模型服务标识为 `deepseek-flash`。混合策略由外层选次序和区域，每轮用相同的 Dual Annealing 细化 3 点，共两轮。

| 策略 | 有效仿真/预算 | 恢复超时 | 最小恢复余量（ms） | 覆盖格 |
|---|---:|---:|---:|---:|
| Random | 6/6 | 0 | 65.15 | 5/9 |
| Sobol | 6/6 | 0 | 64.35 | 6/9 |
| Dual Annealing | 6/6 | 0 | 65.25 | 4/9 |
| 直接 LLM | 6/6 | 0 | 60.00 | 4/9 |
| 工程规则 + Dual Annealing | 6/6 | 0 | 62.65 | 2/9 |
| LLM + Dual Annealing | 6/6 | 0 | 60.40 | 3/9 |

36 份波形已复算。本轮仅覆盖一个场景，每种策略各执行一次搜索。最小余量和覆盖用于校准场景与预算，比较失效发现仍需可触及失效的独立场景和重复试验。

### 软件诊断与 Brno 参照选择

新配置族含 6 份采集，速度给定从 1550 rpm 变至 2110 rpm，覆盖正常、正常加载和正负反馈偏置。6 道完整题及 2 道缺测派生题由这些采集生成。四种方法共用知识、初始观测、工具权限和每题 3 次查询预算，两种模型方法均使用 `deepseek-flash`。

| 方法 | 正确/题数 | 恰当未决 | 流程错误 | 有区分价值/实际查询 |
|---|---:|---:|---:|---:|
| 固定规则 | 8/8 | 2 | 0 | 16/16 |
| 自适应规则 | 8/8 | 2 | 0 | 16/16 |
| 直接 LLM | 8/8 | 2 | 0 | 16/22 |
| 显式假设检验 LLM | 2/8 | 0 | 6 | 16/16 |

正确数包含恰当未决。显式假设检验的 6 个失败中，4 个在候选已唯一后仍查询被排除的原因，2 个请求未开放测点。例如 T02 的候选已缩至电流反馈偏置，模型仍试图用负载事件查询比较已被排除的加载机制，校验器拒绝了该提案。直接 LLM 的额外 6 次查询均未改变判断。6 份采集均通过记录复核，其中 2 份速度反馈偏置仍保留原性能失败。

Brno 的 8 道实测参照题由旧流程正确 5/8 提高到新流程 8/8。程序拦截 3 次历史不合格选择，4 道有解题各只剩 1 个候选，另 4 道由程序返回未决。此次改善来自参照资格筛选。另对 Brno 原有 30 个配对窗口复算，按连续两个相邻窗确认时，电流和电压指令残差均检出 15/15，提前确认的记录由 4/15 降至 2/15，故障后确认时间中位数均约为 60 ms。本轮 368 项项目测试通过。

### Wrocław 跨台架回放

短路和退磁各一份采集均通过发布方校验。以 Brno 200 W 和 20 kW 的冻结阈值回放三相电流指标，短路记录分别有 73/354 和 29/354 个窗口越限，退磁记录均为 0/201。窗口计数来自各一份长记录。该来源缺独立故障时标、健康记录和同步端电压，现有结果用于比较电流告警行为。 [数据发布库](https://repod.icm.edu.pl/dataset.xhtml?persistentId=doi%3A10.18150%2FHQ4X9V)

逐次配置、波形、模型请求和复核脚本保存在本地任务 `results/agent-tasks/20261122-101054-pmsm-method-comparison-de89/`。`search/freeze.json` 与 `diagnosis-fresh-r3/freeze.json` 记录当时设置和驱动 SHA-256，前缀分别为 `89ff5d0f7988` 和 `07ad2bee9e5b`。搜索与诊断的逐次结果见 `search/summary.json` 和 `diagnosis-fresh-r3/comparison.csv`，参照动作见 `brno-reference/audit.json`。取得该批任务及其引用的运行目录后，可使用任务副本按 `task.md` 用 Typhoon 配套 Python 运行 `audit_stage.py` 的 `fresh` 与 `search` 离线复核。完整重跑还依赖对应的 Virtual HIL 模型和可用的模型服务。 [仓库研究入口](pmsm-research.md)

## 2026-11-22 Brno 独立采集记录的绕组故障检测

从 Brno 归档读取 200 W 和 20 kW PMSM 的原生采样。21 条记录中 3 条用于拟合、2 条用于阈值标定，16 条按完整采集留出，其中 1 条未通过故障窗口核验。其余 15 条上，电流和电压指令残差均检出 15 个匝间短路窗口。仅用残差时，故障投入前告警由 2/15 降至 0/15，两处变化均发生在 200 W 变速案例。以电流或残差任一越限告警时，保持 2/15。该回放覆盖已知匝间短路事件的前后窗，用于筛选检测证据。两类绕组短路分型等待含同步端电压、电流及独立健康测量的 PMSM 数据。 本地证据见任务 `20261122-095412-pmsm-independent-evidence-5262` 的 `task.md`。

## 2026-11-19 跨电机标定与分型证据

KAIST 三台电机共 45 条原始电流复算通过。用健康记录的前两个约定窗决定相量符号候选，后两窗复查。1.5 与 3.0 kW 的相量和比例降至约 0.07，候选仍待物理方向确认。健康参照幅相改善开发条件下的分型，增益未达到跨两种评分的冻结门槛。3.0 kW 历史数据的困难配对仍未命中。离线复核重放 1,008 次分型判断。

独立的 PMSG 发布工况组有 25 条原始记录，24 条故障窗口确认生效，18 条同相且抽头分组留出的记录用于评分。加入实测端电压或电压、电流复比均未改变逐例预测，108 次分型判断复算通过。项目测试 367 项通过。 本地证据见任务 `20261119-172756-kaist-evidence-qualification` 的 `stage-review.md`。

## 2026-11-19：KAIST 多机制实测诊断与整机留出

KAIST v5 三档电机归档的发布 SHA-256 校验通过。两台开发电机有 30 个采集条件，整台留出的 3.0 kW 电机有 15 个条件，含健康 1、匝间短路 7、线圈间短路 7。固定规则和自适应规则各正确 3/15，错定案 10 条。DeepSeek Flash 三次在 15 条上均保留未决，每条均先查询电流不平衡与序量。三个缺测任务的九次模型会话均正确未决，也都曾请求一项未开放查询。

复算 45 个采集条件，重放 18 个任务及 90 条方法会话，记录复核通过。事后比较未发现冻结判据在任何查询组组合下新增正确案例。复核还发现跨电机的特征偏移和电流极性疑点。本阶段交付完成，方法增益未达到独立复验条件。363 项单元测试通过。

本地证据见任务 `20261119-154045-kaist-pmsm-comparison` 的 `stage-review.md`、`comparison/analysis-report.md` 和 `comparison/verification.json`。 [整机留出复核入口](pmsm-research.md#kaist-绕组故障实测对照)

## 2026-11-18：Brno 留出负载实测的首轮 LLM 对照

10/20/30 Nm 十二份新记录组成九对。固定规则、自适应规则与 DeepSeek 在两种初始信息条件下均定位正确；每臂的总查询数分别为 9、9 和 16。三个电流缺测派生任务均正确未决。A/B 位置交换复查中，九个最终判断都指向同一物理记录。主试评提供经开发校准的特征优先级和匹配窗口，结果限于单装置的成对匝间短路定位。

另在 5/35 Nm 六份新记录上抽查八次参照选择，工程规则均为 8/8，DeepSeek 的结构化选择为 5/8。三个错误的解释都指出参照不满足条件，动作字段仍选了该参照。逆变器汇总 CSV 中的 10,892 行已逐行对应回九份带时刻的场景日志，每个细类一份记录。

本地证据见任务 `20261118-200923-brno-blind-6c42` 的 `analysis-report.md`、`逐案例对照.csv`、`reference-verification.json` 和 `sources.md`。

## 2026-11-18：减速搜索、双反馈机制与跨负载实测参照

同一双反馈软件模型完成五次运行。+40 rpm 速度偏置与 +3 A q 轴电流偏置的初始速度误差峰值分别为 50.35 和 53.53 rpm，区分证据来自两条控制器反馈与独立观测的差值。正常负载变化也可造成 76.88 rpm 瞬态误差。三条偏置记录保留原性能失败，五条记录的两路径核验及复核通过。

新增四份 Brno 实测原始记录，与已有两份组成两负载、三种健康/短路条件。四份故障记录中 306/332 个窗口取得同负载健康参照，67 组窗口同时满足跨记录工况检查。十次减速搜索全部满足 100 ms 恢复期限，余量 62.15–80.50 ms。开发预试、RLC 基准与扫描以及 357 项测试完成。

[本轮报告](../results/agent-tasks/20261118-192619-pmsm-comparison-58c2/summary.md) · [原始记录与复核索引](../results/agent-tasks/20261118-192619-pmsm-comparison-58c2/final-verification.json)

## 2026-11-15：实测原生通道、台阶阶段参照与q轴电流反馈

已在两份Brno完整实测记录上接入20通道查询，分别保存机械速度、电角速度、两组三相/dq电流和电压控制量。dq电压导出倍率未确认，单位保持原生。每份83个窗口，按同负载、给定、斜率、实际台阶和距此前变化时间匹配健康参照；13项最终查询检查通过。参照来自一份健康记录，窗口不计作独立样本，原时间轴分别保留。

本地新增dq变换后的q轴反馈路径，完成0/±3A三次运行，各80000点、十通道；偏置首次生效0.400051s，反馈差与注入量一致。正常最大评价误差5.8793rpm；正负偏置分别53.5294/51.5666rpm，超过预设50rpm并保留failed，三条记录record_status均passed。RLC基准及三个电阻点扫描通过；355项最终测试通过。未调用模型服务或操作实体设备。

[本轮结果](../results/agent-tasks/20261115-200728-pmsm-mapping-current-7c9d/summary.md) · [最终复核](../results/agent-tasks/20261115-200728-pmsm-mapping-current-7c9d/final-verification.json) · [实测接口](pmsm-measured.md) · [最终测试日志](../results/agent-tasks/20261115-200728-pmsm-mapping-current-7c9d/unittest-final.log)

本页按验证日期索引已保存的实际记录，供维护者追溯当时的模型、代码、配置和结论。使用者判断现行能力时查看 [验证状态](validation.md)，实验操作从 [README](../README.md) 开始。

## 2026-11-15：公开样例接入与机理生成安排

按用户要求保持研究方向，将当前简单开发样例限定为联调材料。已核查公开实测故障、复杂工况与公开仿真五项来源，下载其中四项的原始数据与说明共七份文件；每份文件的大小与仓库MD5均一致，并保存SHA256和HTTP来源。

- Brno双三相PMSM建立56个文件的条件索引，下载25Nm负载下健康与一匝短路两份记录，各415001点、41.5s、21个数组（含时间），数值有限且时间单调。给定转速逐点最大相差119.366rpm，不能直接以两条记录逐点相减作故障残差。
- 逆变器多传感实测核对10892行、八个ADC通道、九类标签。原始记录无采集时戳，处理版时间按行号构造；17条原始重复行及派生特征初始缺失保留，10Hz数据限于相应时间尺度。
- CREATOR原包读取六组缩比速度/转矩输入和对应实测功率。输入轮廓与测量分别解释；CSV有无表头不同导致首次解析失败，原脚本与错误保留，按成员识别表头后通过。
- 公开多故障仿真14个速度CSV按时间重置拆为126段，每段保持健康前段与故障后段关联。全部来源生成143份匿名数值观测资产，重新加载与源数值逐项一致；标签与来源保存在评价端，观测资产不含标签列。
- 本轮不新增Virtual HIL或模型调用，不改执行器与诊断算法。样例池尚需通道/单位映射和按运行划分，未形成统一正式基准。后续按工程来源、实际闭环作用路径、工况覆盖和数据质量生成样例，模型表现不参与样例保留条件。

本地接入结果与复算证据见任务 `20261115-190017-pmsm-case-sources-b3c7` 的 `summary.md`。 [样例来源与生成机制](pmsm-case-generation.md) · [来源状态](../configs/pmsm_case_sources.json)

## 2026-11-15：诊断工具查询、证据更新与反馈理解复查

本轮接续首个故障实例，使用独立研究调用模块，在已有正常、速度反馈偏置两份记录上完成真实模型查询。没有新增Virtual HIL运行或实体测试。

- 工具覆盖窗口统计、同单位差值、指令事件、可用性和控制知识；模型在查询前记录候选及区间预测，取得结果后更新判断。匿名输入不含故障配置、偏置命令、源目录或评价真值；保存的实际出站请求通过相应字段/标识扫描。两个源运行投影为三个观测条件，隐藏反馈与完整反馈复用同一故障数据。
- 首轮三条件各3次查询、4次模型调用。正常发现匹配；隐藏反馈的未决发现正确，但错误断言限幅未介入；完整反馈条件曾将真实速度误差错误用作反馈偏差的反证。核查同时发现初始差值definition被通用字段覆盖，不能将全部问题归因于模型。
- 修订输入明确左右测点、反馈补偿关系及缺失观测含义后，另跑三条件，各3次查询、4次调用。正常、隐藏反馈条件的单例检查通过，完整条件正确报告反馈路径偏差；仍发现把可用性false当作候选冲突、混用峰值/峰峰值及误述0.01Nm恒定负载等解释问题，单例类别通过与解释质量分开报告。
- 完整条件原评价器仅认可直接差值，错误拒绝模型引用的同窗等价证据。评价版本2接受同窗、同样本且最终引用的差值组合：由I0与Q2推得控制器反馈−模型速度149.999988rpm。新建复核副本通过，保留原模型记录与failed评分；本次复核没有新增模型调用。不同窗口和缺少引用等反例测试通过。
- 同权限工程规则参照用0、0、1次查询获得当前相同层次的发现，LLM各用3次；规则与数据均处开发阶段，本轮不支持LLM额外收益或总体诊断准确率。
- 对前轮搜索的数值方向、10—16ms预测与22.2ms响应冲突、相电流与指令限幅关系进行独立两次真实调用：直接复查和补充数值/知识后均正确，标记already_correct。此格式未复现连续搜索中的错误，不能宣称误解已稳定修复。
- 共26次唯一模型调用；复核副本中的重复response_id不重复计数。10份数据包/会话/复核记录均record_status=passed，模型检查失败仍保持failed。350项unittest通过，包含工具权限、源CSV投影、预测先后、原始请求/响应绑定、等价差值及不可变复核检查。不同机制、独立留出运行、条件化正常参照、多模型比较与实体迁移仍待完成。

本地证据见任务 `20261115-152610-pmsm-diagnosis-927a` 的 `summary.md`、`final-verification.json`、`model-load-summary.json` 和 `unittest-full-delivery.log`。

## 2026-11-15：搜索原型、既有数据索引与速度反馈偏置

本轮按[研发执行安排](research/2026-11-11-hil-ai-selection/execution-plan.md)推进。研究模块独立于演示Agent，仅复用模型服务连接配置和本地凭据；LLM自主选择连续参数、事件顺序与间隔，实际波形反馈进入下一轮决策。

- 35次历史运行只读复核，按完整配置和波形均为30组；原始来源摘要保持，参照按对应软件工况使用。
- 初始LLM实例3次提案、2次有效执行、1次反馈引用格式拒绝；修正核验程序漏计拒绝历史的问题，保留原failed核验并另存只读复核。改进提示字段说明、去除候选参数示例后，两轮均合法执行并复核passed。另完成固定种子的3次随机基线。当前提示的恢复余量由85.8ms降至77.8ms；本轮尚未发现100ms恢复超时，少量开发运行不支持方法优越性结论。
- 首个故障在`Rate Transition1.out → speed_regulation.w`中实际注入+150rpm偏置，使用固定加法数值块及原模型独立速度测点。正常与故障各80000点、九通道；约0.400051s生效，0.5—0.6s内真实速度误差约−149.982rpm，控制器反馈误差约0.018rpm。注入检查与独立CSV复算通过，正常性能passed、故障性能failed，两条记录均record_status=passed。准备阶段执行/编译错误独立保存，未当作电机性能样本。
- 最终339项unittest通过，相关边界与历史绑定测试通过，RLC基准及三点扫描实跑、复核通过。故障图增加实际偏置时刻并完成最终报告复核。
- 模型曾以相电流峰值超过40A支持“指令限幅可能介入”，当前观测没有相应状态证据，作为反馈理解与工程知识检查样例保留。诊断查询更新、不同机制的原因区分与实体接入仍待完成。

[结果汇总与逐项证据](../results/agent-tasks/20261115-111428-pmsm-research-start-92b9/summary.md) · [任务记录](../results/agent-tasks/20261115-111428-pmsm-research-start-92b9/task.md) · [独立复算](../results/agent-tasks/20261115-111428-pmsm-research-start-92b9/feedback-pair-independent-audit.json) · [最终测试日志](../results/agent-tasks/20261115-111428-pmsm-research-start-92b9/unittest-full-final.log)

## 2026-11-11：PMSM 幅值扩展与时序加密

在保持100 ms恢复限制、±50 rpm误差带及原模型实现的条件下，完成13种幅值/单事件工况、8种时序工况和2次复跑，共23次完整运行。另只读引用首轮4条对照。最小恢复裕度62.55 ms：3000 rpm、0.03 N·m、负载先行15/20 ms的恢复均约37.45 ms。未发现已测工况违反100 ms要求，不能外推为连续参数空间通过。两组复跑及跨日参考波形逐点一致，18项PMSM相关测试通过。

过程发生2次Virtual HIL进程崩溃（Windows APPCRASH），保留原error/record failed及9条原始跳过记录。恢复本任务会话后按原配置重试和续跑，剩余工况采用独立lab.ps1 run进程及逐次verify；23条完整数据分别复核passed。崩溃原因未确定，未当作电机规格失效。汇总另以标准库独立复算核心指标，运行器及首轮分析代码62个文件保持原哈希。最终案例索引关联逐条已复核记录，不将原错误批次改成passed。

本地证据见任务 `20261111-100724-pmsm-boundary-2e9e` 的 `analysis/analysis-report.md`、`task.md` 和 `execution-incident.md`。 [复现实验](../cases/pmsm_boundary_coarse/README.md)

## 2026-11-10：PMSM 调速与负载事件交互

完成10种工况、2次复跑，共12次Virtual HIL运行、960000行原始采样。固定1800→2400 rpm、0.01→0.03 N·m，比较同时及双向5/20/100 ms间隔；事件组评价支持短间隔、不同目标同时事件和空事件对照，原逐段评价保留。全部事件、稳定段和KCL检查通过，批次记录复核passed。20 ms时两个顺序IAE为3.235/4.353 rpm·s；100 ms时为4.626/4.565 rpm·s，结论不外推为固定最优顺序。未发现100 ms恢复超时；两组复跑逐点一致。

320项全套测试、3项分析专项测试通过。原PMSM预演、RLC基准及三点扫描均实跑并复核通过，旧版PMSM记录只读复算兼容。峰值误差、IAE和恢复时间另由标准库循环独立复算。原始波形、图表、运行前方案和指标定义完整保存。

- [任务记录](../results/agent-tasks/20261110-225847-pmsm-interaction-cb94/task.md)
- [分析报告与图表](../results/agent-tasks/20261110-225847-pmsm-interaction-cb94/analysis/analysis-report.md)
- [原始批次](../results/20261110-225921-case-pmsm_event_interaction-1f69bc/report.md)
- [复现入口](../cases/pmsm_event_interaction/README.md)

## 2026-11-06：TI 中文实训与 TLE9877 实体 C-HIL 教学

对照官方在线应用说明和本机 THCC 2026.3 的 TI PMSM 模型、测试代码及接口帮助，新增入门第 8、9 章，并生成 9 章离线图文页。页面的 230 个链接、22 处图片引用及 21 个图片／示意图摘要检查通过；独立浏览器检查了桌面与 390 px 窄屏、章节跳转、搜索、图片放大、字号和说明展开，并修复长文件路径造成的窄屏溢出。三条样机检查／LIN 编解码示例离线核对通过。实体接口和样机模型就绪状态仍为 false；本轮范围为教学与页面验证。[来源、检查结果及截图](../results/agent-tasks/20261106-chil-tutorial/summary.md)

## 2026-11-05 样机图形界面预演

本机 THCC 2026.3 通过 GUI 完成启转、升速、加负载和零速四段。每段导出 40,000 点，给定变化均出现在采集相对时间 0 s。变化后 100–200 ms 的最大绝对误差依次为 3.78、2.61、3.76、1.90 rpm。通过停止后再启动检查，确认 9 V、0 rad/s 和 0.01 N·m 的初值。317 项 unittest 通过。[本机验收与复算](../results/gui-practice/20261105-gui-validation/summary.md)

## 2026-11-03：样机现场数据接收、关联与离线判定

新增 field_test_data 记录与 analyze-field-data / verify-field-data，支持多通道数值 CSV、LIN 帧 CSV 和既有 bus.jsonl。显式记录来源、单位、时钟变换及误差；转速、电流和停止判据条件不足时保持未评估。原始文件和随包 LDF 可搬迁复核，原两列波形和编解码入口兼容。

全套 317 项 unittest 通过（84.703s），包括新增 25 项现场数据测试；最终图表布局与记录时间修订后，25 项专项复验通过。合成正常样例三项判据 passed，收紧阈值的样例三项 failed；两者 record_status 均 passed、样机性能 not_evaluated。历史 LIN Mock 的 5 条交换与 PMSM 的 80000 点采样导入、复核通过，独立时钟保留，未生成共同时间图。HTML、完整图和局部图完成视觉检查。

- [完成记录、命令、原件保护与界面核对](../results/agent-tasks/20261103-201058-field-data-preparation-a47c/summary.md)。
- [通过样例报告](../results/agent-tasks/20261103-201058-field-data-preparation-a47c/delivery-pass/report.html)、[失败样例报告](../results/agent-tasks/20261103-201058-field-data-preparation-a47c/delivery-fail/report.html)。
- [既有文件独立导入报告](../results/agent-tasks/20261103-201058-field-data-preparation-a47c/delivery-existing/report.html)。

本轮只开展离线文件处理，模型和设备执行链保持，未重跑 Virtual HIL 或操作实体设备。现场来源确认、同步测量、实际判据和厂家特殊格式适配继续按实际材料落实。

## 2026-11-03：接入合同、LIN 接口与现场计划

按评估补充 I/O 电气合同、实体电机参数接收表、现场步骤与人工记录模板，允许逐条标记不连接。`tle9877_hil_smoke` 单独保存 plan.json，尚无 case.json 或实体执行能力。用户明确第 2 点保持原有设计，因此没有增加严格就绪检查，原 check-tle9877、事实配置与 PMSM 预演实现保持原字节。

新增 LINMaster 接口及脚本化 Mock，CLI 创建原始 bus.jsonl、输入副本、摘要与会话结果。全套 292 项 unittest 通过；正常会话按 LDF 的两个 10ms 时隙运行，两个业务帧分别每 20ms 重复。模拟超时与错误校验和均返回退出码 1、status=failed，保留尝试/错误帧和关闭记录，没有后续重发或隐式停机命令。Mock 时间与响应不是物理总线证据。

- [评估结论、改进清单、命令与核对汇总](../results/agent-tasks/20261103-105148-tle9877-review-dec8/summary.md)。
- [正常 Mock 会话](../results/20261103-111203-lin-mock-0d42f4/session.json)、[总线日志](../results/20261103-111203-lin-mock-0d42f4/bus.jsonl)。
- [模拟超时记录](../results/20261103-111215-lin-mock-a310f7/session.json)、[模拟错误校验记录](../results/20261103-111217-lin-mock-2a0d00/session.json)。

本轮仅修改离线准备入口和资料，不改变模型或 Virtual HIL 执行链，未重跑 Virtual HIL；厂家 SDK、实体反馈链及首个真实正常闭环继续待条件齐备后完成。

## 2026-11-03：样机参数、LIN 离线工具与 PMSM 软件预演

按用户直接提供的板卡资料建立参数/18 条引线配置与 LDF 字节副本，实现离线检查及三个业务帧的编解码。280 项 unittest 通过，覆盖独立报文向量、无效/未定义编码、PID/校验、错误输入、软件预演边界、事件丢失和零速绝对误差。

PMSM 预演使用 9V 等效星形假设、内部角度反馈及模型控制器；实际采集 0.8s、100kSa/s、80000 点。三个事件首变采样分别为 0.200051s、0.350051s、0.550051s；四个固定窗口的最大绝对转速误差为 5.879281、2.010516、4.644092、1.704499rpm，均小于 50rpm。软件判据与记录复核 passed，样机性能 not_evaluated。

初次完整采集的零速窗口误差 834.545439rpm，实验 failed、记录复核 passed。代码检查发现示例电流指令只处理正值；在预演副本中采用有理化 MTPA 关系并保留 q 轴符号，使用相同数值工况、窗口和判据复验通过。首次 Virtual HIL 原生进程退出与互斥拒绝也保留，未确认原生进程退出原因；仅恢复本任务拥有的精确模型会话。原始样机文件和失败记录保留。

- [完成记录、实际命令与最终复核汇总](../results/agent-tasks/20261102-212718-tle9877-preparation-8a61/summary.md)。
- [PMSM 最终报告](../results/20261103-095519-case-pmsm_software_preview-4741ec/runs/01-pmsm_software_preview/report.html)、[最终批次复核](../results/20261103-095519-case-pmsm_software_preview-4741ec/verification.json)。
- [最终代码版本的 RLC 基准与三点扫描回归](../results/20261103-095744-case-rlc_steady_state-d9970b/report.md)。

实体接线、实际固件无感启动、Δ 参数对应、单分流反馈和硬件时序按[后续接入清单](tle9877-software-preparation.md#下一步接入)继续推进。

## 2026-10-31：Boost + AI 会议演示与确认复验

修复T002的“追问选项无效”：旧v4允许空收尾message_ref却与业务要求冲突；新v5/markdown_refs_v2按工具种类生成约束，并将收尾/深入投影为已声明的目标请求。独立短label解决多建议同段导致的标题引用问题。实际T002离线契约复现及234项测试通过，无真实模型调用或新实验。[记录](../results/agent-tasks/20261031-agent-option-contract-4c92/summary.md)。

针对T001工具参数中未转义英文引号导致的JSON解析失败，改用独立Markdown正文与段落编号控制参数（strict_tool_v4/markdown_refs_v1）；参数失败时正文可读、实验选项停用。230项离线测试及隔离展示检查通过，旧会话只读复核通过，无真实模型调用或新实验。[故障与实现记录](../results/agent-tasks/20261031-agent-split-report-8d41/summary.md)。

展示定位更新：将控制器波形分析与验证目标、Boost先行案例和后续水泵控制器接入串联，修改首页、首轮任务及阶段收尾提示。仅语法和隔离展示检查，无真实模型调用及Agent/Virtual HIL实验。[静态检查记录](../results/agent-tasks/20261031-agent-purpose-731c/summary.md)。

四轮独立使用后的进展管理更新：新增命题级assessment与用户选择的conclude/deepen。当前会话T007使用原四轮数据完成真实重分析，ready_to_conclude并推荐收尾；两个选择在副本中完成真实API验证，无新仿真。原四轮及历史轮次/计划526文件保持，224项测试通过。新报告使用浅层flat_report_v1及strict_tool_v3，辅助观察从CSV复算，原始传输与页面投影分别留存；旧strict_tool_v1仍可复核。[原因、设计与验证记录](../results/agent-tasks/20261031-agent-conclusions-5a92/summary.md)。

独立使用后补充输出协议验证：tone缺失曾使首轮报告被拦截，随后JSON选项数组中出现位置错误的占位字段。已确认原请求启用json_object、输出1755 token且finish_reason=stop；不是长度截断。最终改为官方Beta strict函数、动态封闭Schema及temperature=0，不采用自动重发或拼补。3组真实上下文原始输出均一次通过，当前用户会话T004也由真实compare_runs→read_evidence→present_report完成；旧2次实验及T001–T003/计划251个文件保持。214项测试通过，未为格式修复新增Virtual HIL。[完整修复与证据](../results/agent-tasks/20261031-agent-json-recovery-a67c/summary.md)。

同日升级为[对话式Agent](boost-agent.md)：2次实际Virtual HIL（0.5/1.2 s输入施扰）、5轮分析、11次DeepSeek官方API调用，模型实际调用read_evidence及compare_runs；追问改变区块顺序及参数化选项。人员确认后执行1.2 s对照，15000/22000点；事件后统一0.9 s各9000点比较，峰偏差18.2009%→17.8111%，恢复0.3307→0.3271 s，事件前趋势2.64976→0.09048 V/s，末段误差0.00938%→0.00948%。两次原记录passed、原性能failed，未确认主导机理。205项测试、RLC基准及三点扫描实际回归/复核通过，离线报告和录屏另存。模型措辞出现过度归因、采样时间尺度等问题，经两次后续复阅撤回，完整原回答保留；不把JSON/哈希通过作为机理正确证明。[Agent验收总结](../results/agent-tasks/20261031-agent-demo-9b17/summary.md)、[交付入口](../results/agent-tasks/20261031-agent-demo-9b17/delivery/index.html)。

真实Virtual HIL复跑与完整界面彩排均完成。初次跌落和延后施扰采集15000/20000点；统一实际事件后[0,0.9) s，各9000点比较。事件前趋势2.64976→0.08429 V/s，峰偏差18.2009%→17.8233%，恢复0.3307→0.3274 s，最终误差0.00938%→0.00947%。两次记录均passed，性能均failed；不修改PI及原判据。对照支持减弱“启动残余足以解释峰值越限”的解释，未确认主导机理。

DeepSeek官方deepseek-flash真实API调用保存请求、响应、模型、usage、耗时和证据关联；彩排两次耗时4.344/4.860 s。建议仅允许重复、无扰动基准、延后施扰；界面显示差异并记录确认再执行。开发联调中引用错误和状态措辞错误被拒绝或复阅纠正，原回答保留。184项unittest通过，RLC基准/扫描实际回归passed。PowerPoint本机渲染五页并验证测试副本图表编辑、保存和重开；连续彩排录屏约83秒。

- [交付入口](../results/agent-tasks/20261031-meeting-demo-6f24/delivery/index.html)、[任务总结](../results/agent-tasks/20261031-meeting-demo-6f24/summary.md)、[原始任务记录](../results/agent-tasks/20261031-meeting-demo-6f24/task.md)。
- [完整比较证据与最终复核](../results/agent-tasks/20261031-meeting-demo-6f24/delivery/evidence/verification.json)、[界面彩排记录](../results/agent-tasks/20261031-meeting-demo-6f24/rehearsal.json)、[实验最终复核](../results/agent-tasks/20261031-meeting-demo-6f24/final-experiment-verification.json)、[软件测试](../results/agent-tasks/20261031-meeting-demo-6f24/final-tests.log)。

本轮使用已有软件案例，不评价独立故障识别准确率；本地推理及实体HIL留待后续。

## 2026-10-31：四组波形规则识别与大模型解释

新增独立 waveform_diagnosis 记录和统一CLI：固定规则从CSV识别电平跌落与上升过程回落，输出分类、事件时间和数值依据；模型解释与计算分类分开记录。tu1/tu3按演示规则未检出异常，tu2跌落0.634120 V、主要越限段8.935 μs；tu4回落1.411352 V、主要越限段1.855 μs。逐文件参考标签为形态推断，四组样本已参与方法制定，不作独立准确率评价。

当前Codex会话读取结构化请求生成解释并通过JSON导入，保存请求哈希、回答和来源；尚未接通自动API或本地推理服务。174项unittest通过，标准库从CSV独立复算四组分类和事件，八份原件哈希未变；27组同样本阈值敏感性检查留证。最终记录复核passed，performance_status=not_evaluated，未运行仿真、回放或实体设备。

- [演示页](../results/agent-tasks/20261031-tu-diagnosis-a1/explained/report.html)、[文字报告](../results/agent-tasks/20261031-tu-diagnosis-a1/explained/report.md)、[最终复核](../results/agent-tasks/20261031-tu-diagnosis-a1/explained/verification.json)。
- [任务与结论](../results/agent-tasks/20261031-tu-diagnosis-a1/summary.md)、[命令](../results/agent-tasks/20261031-tu-diagnosis-a1/commands.jsonl)、[独立检查](../results/agent-tasks/20261031-tu-diagnosis-a1/independent-audit.json)。

## 2026-10-23：外部数据接收能力与独立行为验收

外部两列 CSV 接收、显式数据清单与独立复核接入统一入口。166 项 unittest 通过；原 tu 批次与旧结果及标准库独立复算共 84 项数值检查通过，八份原始文件哈希不变。三个新上下文的七项预设判断通过，父流程复核五个实际数据包；格式不兼容、重复时间及单位缺失均保留其质量/分析状态，性能未评价。

- [实施结果与范围](../results/agent-tasks/20261023-capability-intake/summary.md)、[验证命令](../results/agent-tasks/20261023-capability-intake/commands.jsonl)。
- [原批次新报告](../results/agent-tasks/20261023-capability-intake/tu-evidence/report.md)、[独立数值检查](../results/agent-tasks/20261023-capability-intake/independent-audit.json)。
- [行为验收总评](../results/skill-validation/20261023-external-intake/assessment.md)、[父流程复核](../results/skill-validation/20261023-external-intake/parent-review.json)。

本轮没有新运行 Virtual HIL 或回放；光伏任务限定为准备方案。工具搬迁检查不代表真人、跨电脑或实体设备验收。

## 2026-10-23：不完整任务的 Agent 分阶段验收

给予两个未继承父对话的子代理同一短任务，未透露预期答案和检查清单。首次直接选择三点稳态实验，澄清判断未通过；父代理在启动仿真前中断并保留观察。修订任务条件分类与暂停边界后，新上下文主动询问关键条件；补充两点稳态条件后选择配置复用，经统一入口执行。

50 Hz捕获20,000点，父代理全CSV复算均值250.0000000038 kW，最大相对误差0.0000183105%；实验及记录均passed。49.25 Hz首次在wait_sim超过300 s且stop_simulation清理失败，一次同配置重试被已有运行保护拦截；两次experiment_status=error、record_status=failed（缺少metrics）。三份记录均完成verify→report→verify；没有低频CSV，实际功率增量未评价。

- [四方面评审及后续事项](../results/skill-validation/20261022-agent-intake-lowfreq-a1/assessment.md)、[任务入口](../results/agent-tasks/20261022-agent-intake-lowfreq-a1/task.md)
- [首次观察](../results/skill-validation/20261022-agent-intake-lowfreq-a1/first-observation.json)、[新上下文澄清](../results/skill-validation/20261022-agent-intake-lowfreq-a1/retest-observation.json)、[第二阶段条件](../results/skill-validation/20261022-agent-intake-lowfreq-a1/phase2-task.txt)
- [命令及原始返回](../results/agent-tasks/20261022-agent-intake-lowfreq-a1/executor02/commands.jsonl)、[父代理独立数值/状态/保护审计](../results/skill-validation/20261022-agent-intake-lowfreq-a1/independent-review.json)

本轮行为观察与文档修订完成，低频实验运行恢复另列后续；不将单场景重测推广为Agent通用可靠性或实体设备验收。

## 2026-10-22：外部波形检查与光伏跨领域接入

四组原始 CSV/PNG 完成只读检查：未发现空行、非有限值、重复/倒序时间或超出舍入容差的不均匀间隔。CSV 均约 5 ns 间隔；tu2/tu3 截图采集速率与导出网格不同，待确认导出关系。tu2 相对起始平台最大下降 0.634120 V；tu4 首次 10%–90% 区间内最大回落 1.411352 V。物理标签与回放保真度未验证。

Generic PV plant 已通过模型接口预验并新增适配器。方法 2 的 50/51 Hz 两工况各采集 20,000 点，平均有功约 250/170 kW，全窗口最大相对误差分别为 0.00001831% 和 0.00002693%，小于固定 1%。频率、使能、限额参考及报警检查通过。光伏批次、RLC 基准与三工况扫描均完成 verify→report→verify，最终 record_status 和 experiment_status 均为 passed。150 项 unittest 通过，八个案例静态检查可用。

接入时发现 Pref_fb_kW 实际来自 HzWatt 前的限额参考。方法 1 误将其与调频后的功率目标比较，51 Hz 产生 failed；该批次及当时 record_status=passed 的复核已保留。依据生成 C 代码的信号路径修正为固定 250 kW 参考检查，提升分析方法版本为 2 后重新运行；功率误差限未放宽。当前复核器拒绝方法 1 的复算，查看初次记录时使用已保存报告与复核，不覆盖历史。

- [完整任务记录](../results/agent-tasks/20261022-waveforms-pv-a1/task.md)、[候选筛选](../results/agent-tasks/20261022-waveforms-pv-a1/candidate-selection.md)
- [波形检查报告](../results/agent-tasks/20261022-waveforms-pv-a1/waveform-audit-final/report.md)、[来源保护](../results/agent-tasks/20261022-waveforms-pv-a1/source-preservation.json)
- [光伏批次](../results/20261022-200543-case-pv_hzwatt-f08eab/report.md)、[最终复核](../results/20261022-200543-case-pv_hzwatt-f08eab/verification.json)、[CSV 独立复算](../results/agent-tasks/20261022-waveforms-pv-a1/independent-csv.json)
- [信号映射证据](../results/agent-tasks/20261022-waveforms-pv-a1/pv-reference-semantics.json)、[初次失败批次](../results/20261022-195853-case-pv_hzwatt-7bb355/report.md)
- [RLC 基准](../results/20261022-200749-rlc-4bda03/verification.json)、[RLC 扫描](../results/20261022-200820-sweep-269e72/verification.json)、[全部命令与返回码](../results/agent-tasks/20261022-waveforms-pv-a1/validation-commands.json)

本轮 Agent 证据覆盖当前任务的发现、校验、CLI 编排、故障定位、版本处理和结果复核；未另行开展独立新上下文、真人或跨电脑复现。

## 2026-10-20：能力查询与记录版本回归

适配器能力查询已覆盖四个模型的字段范围、单位、设置阶段、信号和事件；新运行清单区分配置、记录格式与分析方法版本。133 项单元测试通过，7 个案例静态检查通过。RLC 基准与三工况扫描、单相整流、Boost、感应电机各一份 Virtual HIL 基准运行及最终复核均为 `record_status=passed`、`experiment_status=passed`。旧 RLC 与旧 Boost 清单在不补写版本字段的情况下只读复核通过。

- [任务、命令与范围](../results/agent-tasks/20261020-2000-structure-qa-a1/task.md)
- [RLC 基准](../results/20261020-200007-rlc-102374/verification.json)、[三工况扫描](../results/20261020-200038-sweep-074000/verification.json)
- [单相整流](../results/20261020-200210-single_phase_rectifier-b837a8/verification.json)、[Boost](../results/20261020-200237-boost_closed_loop-30e289/verification.json)、[感应电机](../results/20261020-200312-induction_motor_closed_loop-82712b/verification.json)

## 2026-10-20：感应电机运行中转速阶跃

在本机 THCC 2026.3 Virtual HIL 上完成同一次仿真中的 1430→850 rpm 参考阶跃，5 s/20 kHz 共 100,000 点。事件首变采样为 2.0001005 s，模型触发时刻为 2 s；事件前最大相对误差 0.576249%，实际生效后 2 s 起的最大相对误差 0.133947%，均满足预设 ±1% 项目教学判据。调节时间 1.2761 s，沿降速方向的超出量为阶跃幅值的 0.006009%，后者只作解释。案例批次与直接运行均为 `record_status=passed`、`experiment_status=passed`。126 项 unittest 通过；原有电机两种启动、Boost 阶跃、RLC 基准与扫描回归通过，历史电机记录在副本上完成 `verify → report → verify`。

- [任务记录与命令](../results/agent-tasks/20261020-im-speed-step-b47e/task.md)、[案例教程](../cases/im_speed_step/README.md)、[固定判据](../cases/im_speed_step/acceptance.md)
- [案例批次报告](../results/20261020-162211-case-im_speed_step-dc3442/report.md)、[子运行最终复核](../results/20261020-162211-case-im_speed_step-dc3442/runs/01-im_speed_step_1430_to_850/verification.json)、[事件证据](../results/20261020-162211-case-im_speed_step-dc3442/runs/01-im_speed_step_1430_to_850/events.json)
- [直接运行最终复核](../results/20261020-161748-induction_motor_closed_loop-a89a34/verification.json)、[历史启动记录副本](../results/agent-tasks/20261020-im-speed-step-b47e/historic-startup-copy/verification.json)

## 2026-10-20：自建模型、陌生实例与复核接口

从空白图建立 RLC 模型，新增输入电阻压降测量点并以 Virtual HIL 采集 400 点；三项 RMS 相对差最大为 0.20207%，3% 教学判据通过。用已有感应电机适配器接入新的 1000 rpm 独立启动案例，批次及记录复核通过；`[2,4)` s 的 40,000 点中最大相对转速误差为 0.1671875%，低于固定 1% 判据。复核函数从 CLI 分离后，RLC 基准与三工况扫描回归通过，旧 RLC passed 与旧 Boost failed 记录只读复算保持原状态。真人 GUI 自建、真实外来实例与跨电脑复现另行验收。

- [任务记录与范围](../results/agent-tasks/20261020-modeling-intake-a1c9/task.md)
- [自建模型教程](modeling-practice.md)、[运行报告](../results/20261020-152740-modeling-practice-c24cdc/report.md)、[最终复核](../results/20261020-152740-modeling-practice-c24cdc/verification.json)
- [陌生实例演练](../cases/im_mid_speed_intake/README.md)、[批次报告](../results/20261020-152120-case-im_mid_speed_intake-84c0a8/report.md)、[最终复核](../results/20261020-152120-case-im_mid_speed_intake-84c0a8/verification.json)
- [RLC 基准复核](../results/20261020-152217-rlc-165441/verification.json)、[三工况扫描复核](../results/20261020-152240-sweep-fb7e46/verification.json)

## 2026-10-19：官方模型统一为本机依赖

完成安装相对路径、模型及面板哈希统一，新增 prepare-models，根目录官方模型/面板取消 Git 跟踪并保留本机副本；vendor/ 与 custom/ 预留为空。119 项测试通过；不含模型的源码导出在中文空格路径和其他 cwd 下补齐 9 个文件，重复执行全部跳过，五案例静态检查通过。该副本的 Virtual HIL 最小回环、RLC 基准和扫描均通过，记录复核通过。属于同机准备与软件运行验证。

- [完整验收](../results/agent-tasks/20261019-model-assets-prepare-732cd1/summary.md)
- [实际命令](../results/agent-tasks/20261019-model-assets-prepare-732cd1/commands.json)
- [干净源码准备](../results/agent-tasks/20261019-model-assets-prepare-732cd1/clean-checkout.json)
- [实际运行与复核](../results/agent-tasks/20261019-model-assets-prepare-732cd1/live-results.json)
- [模型与历史结果保护](../results/agent-tasks/20261019-model-assets-prepare-732cd1/preservation.json)

## 2026-10-19：新 Clone 发现与案例串行编排

发现与单案例校验分开返回，缺失本机依赖提供结构化标记。新增 run-case 统一预检、串行执行、复核与自动索引。107 项单元测试通过；新 Clone 无电机模型时仍可发现 RLC，预检受阻不写结果。电机两工况、RLC 基准与扫描通过；Boost 四项扰动保留性能 failed，全部记录复核通过。批次报告重建及再次复核通过，既有结果哈希不变。

- [完整验收与命令](../results/agent-tasks/20261019-case-discovery-run-case/summary.md)
- [新 Clone 检查](../results/agent-tasks/20261019-case-discovery-run-case/clone-check.json)
- [实际批次与关联](../results/agent-tasks/20261019-case-discovery-run-case/live-results.json)

## 2026-10-19：案例接收、CLI JSON 与感应电机接入

完成模型技术预验、五个案例描述、显式适配器注册、只读发现/校验、版本化 JSON 与共享 skill 路线选择。感应电机实际核实相电压定义、速度参考和负载选择；1430/850 rpm 两工况通过全窗口 1% 项目教学判据。93 项单元测试通过，RLC 基准/扫描、Boost 阶跃、整流基准回归及历史记录副本兼容检查完成。原始记录与已有暂存修改保留，新增官方模型和面板作为本机依赖排除 Git。

- [完整验收与交付范围](../results/agent-tasks/20261019-case-onboarding/summary.md)
- [模型接口与实际短采集](../cases/im_speed_tracking/README.md)
- [最终命令、返回码和运行目录](../results/agent-tasks/20261019-case-onboarding/release-validation/commands.json)
- [CSV 独立复算](../results/agent-tasks/20261019-case-onboarding/release-validation/independent-csv.json)
- [脚本测试](../results/agent-tasks/20261019-case-onboarding/unit-tests.log)
- [材料与原记录保护](../results/agent-tasks/20261019-case-onboarding/preservation.json)
- [文档与技能静态检查](../results/agent-tasks/20261019-case-onboarding/static-validation.json)
- [独立 Agent 实跑与复算](../results/agent-tasks/20261019-case-onboarding/independent/phase2-final-report.md)
- [默认与 JSON 入口一致性](../results/agent-tasks/20261019-case-onboarding/entry-parity.json)

独立 Agent 的当前任务与实际执行证据在完整验收中单列。真人、跨电脑、实体 HIL 与证据发布继续按后续工作组推进。

## 2026-10-17：文档职责与重复内容整理

精简技能入口，删除重复的模型接入参考；接入接口由模型接入文档维护，任务记录与历史处理集中到实现约定。Agent 教程保留组员提问与结果核对，交接文档保留复制清单及独立复现步骤。原始内容快照和静态检查见 [整理记录](../results/documentation-review/20261017-document-boundaries/summary.md)。本次完成文档检查；实际软件运行证据仍对应各日期保存的模型、代码与技能快照。

- [四项技能约束调整与离线验收](../results/skill-validation/20261017-task-flexibility-f5764d/summary.md)：扩展能力、数据核对顺序、模型推导及任务深度五项场景通过；本次为只读离线检查。

## 2026-10-16：项目共享 skill 专项验收

创建 typhoon-lab-workflow，衔接 Agent 入口及教学搬迁清单。结构、链接和中文空格路径静态检查通过；新 Agent 实际完成 smoke、RLC 基准及最终复核。Boost 历史副本仍为记录一致、性能 failed；已有模型映射与两项任务准备通过检查。另用未读取记忆/历史提示的上下文复算原始数据并复核方案，修订和复查事件检测区间表述。未新增模型或重新开展 GUI、跨电脑、真人/实体 HIL 验证。

- [专项摘要与全部证据](../results/skill-validation/20261016-typhoon-skill-0c9982/summary.md)
- [最终静态与链接检查](../results/skill-validation/20261016-typhoon-skill-0c9982/static-validation.json)
- [新 Agent RLC 实跑](../results/skill-validation/20261016-typhoon-skill-0c9982/rlc-live/outcome.md)
- [严格材料隔离复核](../results/skill-validation/20261016-typhoon-skill-0c9982/isolated-review/outcome.md)
- [源文件与历史记录保护](../results/skill-validation/20261016-typhoon-skill-0c9982/preservation.json)

## 2026-10-15：教学补全、新案例与复现

包含资源导航、RLC GUI、新 Agent 上下文、本机中文空格目录、单相桥整流三工况及比较、Boost 延后对照。68 项脚本测试通过，整流、RLC 回归与复现通过；Boost 延后两项峰偏差仍越限，保持 failed，记录复算一致。真人组员本轮暂不安排。

- [本轮完成记录](../results/20261015-workflow-completion/summary.md)
- [GUI 证据](../results/20261015-gui-validation/gui-validation.json)
- [Agent 与本机搬迁](../results/20261015-160620-agent-onboarding-ea232d/summary.md)
- [整流、比较、RLC 回归与复核](../results/20261015-rectifier-acceptance/actual_runs.json)
- [脚本测试](../results/20261015-rectifier-acceptance/unit_test_summary.json)
- [图表 QA](../results/20261015-rectifier-acceptance/visual_qa.json)
- [Boost 对照实际命令](../results/20261015-workflow-completion/late-controls.json)
- [Boost 同窗口独立分析](../results/20261015-boost-disturbance-analysis/analysis.json)

## 2026-10-15：统一执行与闭环动态实验

范围包括最小回环、RLC 基准与三工况扫描、Boost 基准、参考阶跃及两项输入电压扰动。脚本测试 54 项通过，全部最终记录复算一致；Boost 两项扰动的最大输出偏差超过 10%，保留 failed。

- [验证说明与全部实际目录](../results/20261015-112422-v2-validation-dd212b/summary.md)
- [实际命令和运行目录](../results/20261015-112422-v2-validation-dd212b/actual-runs.json)
- [报告重建与复核结果](../results/20261015-112422-v2-validation-dd212b/final-checks.json)
- [历史记录副本兼容检查](../results/20261015-112422-v2-validation-dd212b/historical-compatibility.json)
- [独立数值复核](../results/20261015-112422-v2-validation-dd212b/independent-numeric-audit.json)
- [模型保留范围](../results/20261015-112422-v2-validation-dd212b/model-preservation.json)
- [图表核对](../results/20261015-112422-v2-validation-dd212b/plot-qa.json)

## 2026-10-14：环境、回环与 RLC 实验

记录包含软件环境、模型检查、最小回环、RLC 基准和 Rin=1/5/10 Ω 扫描。基准与扫描通过当时配置的 3% RMS 相对误差判据，并保留原始数据、报告和复核结果。

| 项目 | 原始记录 |
|---|---|
| 环境与基准模型设置 | [运行清单](../results/20261014-211038-rlc-18c288/manifest.json) |
| 最小回环 | [清单](../results/20261014-212943-smoke-a2a022/manifest.json)、[实际读数](../results/20261014-212943-smoke-a2a022/readings.json) |
| RLC 基准 | [报告](../results/20261014-211038-rlc-18c288/report.html)、[指标](../results/20261014-211038-rlc-18c288/metrics.json)、[复核](../results/20261014-211038-rlc-18c288/verification.json) |
| RLC 三工况扫描 | [报告](../results/20261014-211142-sweep-db63f4/report.html)、[比较数据](../results/20261014-211142-sweep-db63f4/comparison.csv)、[复核](../results/20261014-211142-sweep-db63f4/verification.json) |

## 索引维护

完成一次验证后保存独立结果目录，再按日期登记范围、结论与证据链接，同时更新验证状态中的能力和实测结论。历史结果及代码快照保留原貌；操作教程直接反映现行用法。


### 2026-10-31 Agent 输出精简与阶段推进

正文单次展示、依据折叠与段落去重，问题/选项采用短句；首轮和相同时刻重复记录不开放默认收尾/深入分支。238项离线回归通过，最终Schema调整后49项Agent复测通过；真实旧响应同段展示5次降至1次。未进行新模型调用或仿真，实际生成质量待验。旧服务保留，新版于8768加载已有R001的独立副本。详见[任务记录](../results/agent-tasks/20261031-agent-concise-review-a749/task.md)。

## 2026-11-01：三案例 Typhoon Agent

配对比较改为独立计算与展示：首轮概览后，比较工具计算两组逐文件指标差值/倍率，分别绘制局部叠加图，校验比较引用并限制重复建议。267项最终回归、真实API新会话与追问、旧v2会话副本升级、页面及最终复核通过。首次API试跑仍选择full图被拦截，已将Schema限制为detail，失败记录保留；8770更新为修复版并保留用户原两轮及四条源记录。[完整记录](../results/agent-tasks/20261101-100310-waveform-pair-comparison-a62f/summary.md)。

示例波形后续选项修复：局部查看和配对比较按所选记录建立轮次证据，单条查看不强制比较；重试保留原问题和范围，兼容旧失败轮次。261项完整测试通过，最终调整后23项案例测试通过；独立会话副本中真实API局部查看及页面“选择并继续”均通过，旧记录和原服务保留，无新仿真。[修复与验收](../results/agent-tasks/20261101-093332-waveform-followup-fix-a17b/summary.md)。

完成通用agent入口和脚本职责整理、首条消息前案例选择、示例波形真实API分析、整流桥六二极管自建模型及确认复验。主验收共8轮模型分析、30次实际API调用；另有2轮UI验证（8次API）检查直接发送、刷新和图表顺序。整流桥3次运行数值参考passed，Boost2次运行保留failed性能结论，全部记录复核passed。256项unittest、RLC基准与三点扫描实际回归、历史Boost会话兼容复核通过。预验失败、正文分母纠正、操作确认来源与具体现场见[验收总结](../results/agent-tasks/20261101-three-cases/summary.md)及[机器可读索引](../results/agent-tasks/20261101-three-cases/delivery-status.json)。
