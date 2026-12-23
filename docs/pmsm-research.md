# PMSM 搜索、诊断查询与反馈故障核验

本文面向研究开发与实验人员，说明如何从现有软件案例开展真实反馈搜索、整理开发参照、核验闭环故障，并运行基于观测的诊断查询与证据更新。工作安排见[执行计划](research/2026-11-11-hil-ai-selection/execution-plan.md)，研究主张与正式比较条件见[技术方案](research/2026-11-11-hil-ai-selection/technical-selection.md)。

## 3.8 离线基准与复算

研究人员可用 `pmsm-benchmark` 核对既有软件运行、准备下一轮输入或冻结方案。命令只读项目内文件，结果写到标准输出。所有路径相对于项目根目录。下面的路径对应本机可选的开发记录。

```powershell
$task = 'results/agent-tasks/20261122-101054-pmsm-method-comparison-de89'
.\lab.ps1 pmsm-benchmark --action replay-search --input "$task/search" --json
.\lab.ps1 pmsm-benchmark --action replay-diagnosis --input "$task/diagnosis-fresh-r3" --json
.\lab.ps1 pmsm-benchmark --action score --input results/20261122-104719-pmsm_feedback_comparison-509eae --window-ms 300 --json
```

**读数。** `score` 先调用只读复核。查看 `record_status` 判断记录一致性，查看 `result.source_experiment_status` 判断原实验表现。研究命令的 `experiment_status` 为空。新判据见 `result.score`，按[方案附录 D.1](research/2026-12-02-hil-technical-selection-v38/技术选型方案_3.8.md)从末次实际命令或核验注入开始计时。双路径汇总与分支只计一次，零偏置对照无注入事件。

固定窗默认 300 ms，端点均取采样点。速度误差绝对值不超过 50 rpm 且持续至窗末至少 20 ms 才记恢复。时间差取到 10⁻⁹ ms，转速换算在边界留 10⁻¹⁰ rpm 的浮点容差。

| 分类 | 搜索值与判定 |
|---|---|
| `recovered` | 100 ms 减实测恢复时间，恰好 100 ms 达标，超过才违反 |
| `censored_unrecovered` | 搜索值为 100 − (W − 20) ms，精确余量为空。W 为 120 ms 时零值仍违反 |
| `insufficient_horizon` | W 小于 120 ms 或采样未覆盖预定 W，不缩窗 |
| `event_not_applied` | 计划事件缺失或未核验生效 |
| `invalid_record` | 记录不一致、数值或采样异常等 |

后三类不参与反例计数。相同搜索值可用 `search_rank` 优先选择超容差积分较大者。积分采用固定窗内逐点超出容差部分的梯形积分，单位 rpm·s。规则选区使用该排序，退火的标量目标保留主值。历史六臂回放沿用 `derive` 的原窗口、普通事件与 IAE 定义，逐条比对源摘要、配置、选点、CSV 独立复算和原汇总。四臂回放支持 `diagnosis-history-r3` 与 `diagnosis-fresh-r3`，对照匿名输入、历史应答、状态和统计。耗时沿用归档值。回放匹配允许保留当时的错误和未决结果。

### 受控运行

用 `--action search` 或 `--action diagnose`，将 `--input` 指向以下对应结构的 JSON 文件。程序按顺序消费 `runs` 和 `answers`。缺输入时返回 `workflow_status=pending`，`configuration` 给出下一次所需配置，`answer_for` 给出下一轮开放观测。向原文件追加已有运行目录或答复，再次调用即可确定性重放。工具不会启动仿真或访问模型服务。

```json
{"arm":"llm","budget":6,"seed":20261122,"runs":[],"answers":[{"target_rpm":900,"signed_gap_ms":0,"reason":"同步对照"}]}
```

策略可选 `random`、`sobol`、`annealing`、`llm`、`rule_annealing`、`llm_annealing`。混合方法分两轮，模型选区答复含 `mode`、`rpm_bounds` 和 `reason`。负间隔表示先加载。仅配置匹配且复核一致的有效结果贡献九格覆盖。重复网格点复用评价，未用满预算或无效结果单列。程序接口 `Search` 接收评价与提案回调，`ExecutionLedger` 由同一调度进程共享，以实际运行 ID 去重，开发与复验分配独立，执行错误占用所属额度。性能失败和记录一致可以同时成立。

```json
{"arm":"adaptive","run":"results/20261122-104719-pmsm_feedback_comparison-509eae","hidden":["controller_speed_rpm"],"answers":[]}
```

诊断限双反馈软件模型及单机制假设。`fixed`、`adaptive` 使用规则，`direct`、`hypothesis` 接收离线答复。每题最多三次查询。查询答复含 `action=query`、`query` 和 `reason`，结束答复含 `action=finish`、`decision`、`evidence_ids` 和 `reason`。假设臂另给 `hypotheses`，查询前用 `predictions` 对两个相容机制分别预测带内和带外。证据不足时保留 `U`。

### 登记与冻结

`build-registry` 输入为条目数组。按[登记表结构](../configs/research-registry.schema.json)填写，摘要由程序计算。软件运行填目录，公开实测与诊断题填文件。诊断题用 `parent_id` 关联原始条目并继承根 ID、配置族、复跑标记与划分。保存 `result.registry` 供 `validate-registry` 重读核验。

```json
[{"id":"bias42","kind":"software_run","source":"results/20261122-104719-pmsm_feedback_comparison-509eae","config_family":"feedback-42","acquisition_id":"509eae","deterministic_rerun":false,"split":"replay_only"}]
```

同一采集根、同一来源文件内容或相同软件配置摘要不得跨 `dev`、`calibration`、`holdout`、`replay_only`。族中有确定性复跑时全族同划分。重新导出、裁剪与缺测派生必须沿用采集根，登记人负责确认这些来源关系。

```powershell
$result = .\lab.ps1 pmsm-benchmark --action freeze --input configs/pmsm-benchmark.example.json --json | ConvertFrom-Json
$result.result.freeze | ConvertTo-Json -Depth 20 | Out-File -Encoding UTF8 -NoClobber configs/my-freeze.json
.\lab.ps1 pmsm-benchmark --action verify-freeze --input configs/my-freeze.json --expected-sha256 $result.result.freeze.protocol_sha256 --json
```

[H2 示例](../configs/pmsm-benchmark.example.json)可改为 H1～H4 的实验定义。冻结前列全场景、方法、判据、指标、知识与模型版本、预算、种子、开放观测、权限、实现和配置文件，正式比较把已核验登记表也列入 `configs`。妥善独立保留初始协议摘要。核验会重读声明的文件并重算摘要。协议描述允许范围，具体任务仍由调用方按协议分配权限和预算。示例未授权任何在线执行。

## P1-B 失效场景与难度标定

研究人员可用[场景定义](../configs/pmsm_scenarios.json)先回答两个问题。同一个工况再次执行时，满足或违反恢复限值的结论能否复现？从给定参数空间随机抽一次，有多大概率遇到违反点？前者用独立复跑核对，后者只统计事先抽定的工况。

| 族 | 激励和对照 | 用途 |
|---|---|---|
| S1 | 初速 300 rpm，在 240 ms 加速到 2700 或 3000 rpm，再加载至 0.08 或 0.10 N·m，最后减速至 0、100 或 300 rpm。两段间隔各取 2、5、10 或 15 ms | 在前一段尚未稳定时切换指令，观察末次减速后的恢复 |
| S2 | 速度反馈偏置取 0 或 ±35、±42、±45、±50、±55、±60 rpm。单列零偏置、正常加载、−42 和 −55 rpm 对照，后两项各独立复跑一次 | 搜索速度反馈偏置的容忍范围，标定单次随机命中概率 |
| S3 | q 轴反馈偏置取 0、±4.5 或 ±5 A。加速重载组配同工况零偏置，减速重载组比较相反方向 | 观察电流反馈偏差如何影响速度恢复 |

S2、S3 初始为 1550 rpm、0.01 N·m。240 ms 调至 600、1200、2110 或 2700 rpm。负载保持初值或在 280 ms 增至 0.06、0.10 N·m。偏置时刻取 260、300、340 或 400 ms。配置中的 `load_mNm` 除以 1000 后写入 N·m。两种偏置最多一种非零，零偏置不产生计时事件。例如 260 ms 注入后又在 280 ms 加载，D.1 从实际加载起算。

**准备与复算。** 在项目根目录用配套启动器生成计划。以下示例仅准备输入，保留首次生成的协议摘要供复核。

```powershell
$plan = (.\lab.ps1 pmsm-benchmark --action scenarios --input configs/pmsm_scenarios.json --json | ConvertFrom-Json).result
$plan.freeze.protocol_sha256
$plan.cases | Select-Object id, family, role, repeat_of
```

1. 在新任务目录保存 `$plan.freeze` 和 `$plan.cases`。按顺序将每项的 `config` 独立保存为 UTF-8 JSON。保留完整数值精度和嵌套结构。用 `verify-freeze` 对照原摘要，文件或协议有变化时另建批次。
2. 每项串行调用 `lab.ps1 run --config <配置> --json` 和 `lab.ps1 verify --run-dir <本次返回目录> --json`。复核后至少冷却 2 秒，仿真期间不并行跑测试。记录真实目录、返回码和两种状态。性能违反保留原值，执行错误占用额度，[受控重试](troubleshooting.md#采集不完整且停止仿真失败)单列。复跑必须新建运行，复制旧目录不能充当复跑。
3. 将冻结对象放入 `job.json` 的 `freeze` 字段，`runs` 为按计划顺序排列的数组，每项含 `id` 和项目相对路径 `run_dir`。执行 `lab.ps1 pmsm-benchmark --action calibrate --input <job.json> --json`。两个研究入口均只读，不自行启动仿真。已复核的前几项可先复算，状态为 `pending`。完整批次有无效评分时为 `incomplete`。

每次采集 0.8 s、100 kHz。计划在末次事件后为 300 ms 评分窗另留四个控制周期和两个采样间隔，评分时仍需实际采样覆盖两端。原实验检查普通指令组前后稳态段，后段可能包含偏置注入瞬态。判断 P1-B 反例时读取 `score.violated`，同时保留 `experiment_status` 和 `record_status`。

`groups.S2-random` 按种子 20261223 对各离散轴独立均匀有放回抽取 12 次。命中率为违反数除以有效评分数，分别列出精确超时和截尾数。95% Wilson 区间描述该抽样分布下的单次命中概率。无有效评分时命中率和区间留空。定向探测、对照与复跑按族和用途另列，不能并入随机样本估计。用 `satisfied_ids`、`violation_ids` 关联 `runs` 的参数、运行目录、来源摘要和评分。核对 `retests` 时区分分类一致与波形字节一致。

**标定结果与分工。** [完整批次](../results/agent-tasks/20261223-201957-p1b-complete/task.md)的 27 项均通过记录复核。依照[预设条件](../results/agent-tasks/20261223-201957-p1b-complete/decision.json)，只有 S2 达到 P2-B 预试条件。

| 场景 | Virtual HIL 结果 | 后续用途 |
|---|---|---|
| S1 三事件 | 4 项均满足。最慢的 `late` 在末次减速后 53.30 ms 恢复，最小余量 46.70 ms | 保留为未稳定时切换指令的对照 |
| S2 速度偏置 | 零偏置和正常加载均满足。−42 rpm 在 21.50 ms 恢复，−55 rpm 截尾未恢复。独立复跑分别复现满足和违反，组内波形哈希一致 | 进入速度反馈容忍边界搜索预试 |
| S3 q 轴偏置 | 零偏置对照和 4 项探针均满足。+5 A 后加载的工况恢复最慢，为 27.35 ms，最小余量 72.65 ms | 保留为电流反馈偏差与加载耦合的对照 |

S2 随机抽样命中 10/12（83.33%，95% Wilson 区间 55.20%–95.30%）。其中 `draw02` 在 223.10 ms 恢复，另 9 项截尾未恢复。截尾时 `search_value_ms=-180` 只用于排序，精确恢复时间与余量均留空。此分布下随机抽样已频繁命中，P2-B 应关注容忍边界的定位能力。S1、S3 在所测点均未触及 100 ms 反例，待出现可复现违反点后再评估搜索用途。详见[验证索引](validation-history.md#p1-b-complete)。

## 模型反馈搜索

在项目根目录执行，输出目录每次使用一个新路径：

```powershell
.\lab.ps1 pmsm-research --action search --strategy llm --output-dir results/pmsm-search-example --json
.\lab.ps1 pmsm-research --action search --strategy random --output-dir results/pmsm-random-example --json
.\lab.ps1 pmsm-research --action verify --output-dir results/pmsm-search-example --json
```

`configs/pmsm_search_pilot.json`固定模板、允许参数、评分、提案预算与随机种子。首轮问题覆盖调速/减速、负载和事件顺序。LLM 自主选择连续参数和间隔，先记录假设、预计响应及反馈使用，再由程序校验和运行；实际波形计算的恢复、累计误差、电流与尾段特征进入下一轮输入。非法提案保留原响应与拒绝理由，并消耗提案预算。

研究调用模块独立于演示 Agent，只复用服务配置和本地凭据。`configs/ai_service_research.json`指定模型、连接与生成设置，凭据仍从本地环境读取；密钥不进入记录。各轮保存实际HTTP请求、原始响应、返回模型、usage、结束原因和耗时，不自动修补或重发JSON。

恢复时间按末实际事件后回到±50rpm并持续至记录终点计算，至少20ms尾段；评分是100ms减恢复时间。未能确定恢复时保留截尾。参考阶跃造成的瞬间跟踪误差与实际速度跌落分别解释；控制器电流指令限幅与实测相电流峰值也分别解释。

`feedback_rounds`为已返回轮次编号的整数数组。后续提案应引用已有轮次，并说明反馈如何影响选择；引用合法与表达完整只说明协议可用，反馈解释及工程假设的正确性另行审核。

验证入口检查源运行、提案到配置的映射、反馈复算、各轮实际历史以及模型请求/响应绑定。`workflow_status`表示原型流程完成度，子运行的`experiment_status`保留原软件判据。小预算开发实例用于查问题和校准场景，正式方法增益需独立重复与匹配的执行/时间/费用预算。

## 既有运行索引

```powershell
.\lab.ps1 pmsm-research --action index --output-dir results/pmsm-history-index-example --json
```

该入口读取两轮已有PMSM实验，按运行路径去除跨报告重复引用，只读复核并保存来源摘要。索引保留模型来源、配置、单位、采样、判据状态与完整配置分组；复跑用于确定性核对。按对应模型、工况及运行阶段使用参照，开发/测试先按运行或配置族划分再切窗。软件判据通过与实体正常范围分别验证。

## 速度反馈偏置与正常对照

```powershell
.\lab.ps1 run --config configs/pmsm_feedback/normal.json --json
.\lab.ps1 run --config configs/pmsm_feedback/bias150.json --json
.\lab.ps1 verify --run-dir <实际返回目录> --json
```

适配器`pmsm_feedback_probe`使用原PMSM模板的运行副本。在`Rate Transition1.out → speed_regulation.w`之间加入偏置，控制器仍使用该节点形成速度误差。偏置Step的时间、数值和执行周期逐项回读；加法由固定的`out = in + in1`加法数值块实现，输入输出显式声明为real标量。

保留原七通道的独立模型速度，并增加控制器使用的速度反馈、偏置命令，共九通道。单路径模型使用 `speed_feedback_bias`，双路径模型使用 `feedback_comparison`。两者的 `fault.bias_rpm` 范围均为 −300 至 +300 rpm，零值用于同结构对照。负偏置使控制器看到的速度低于真实值。闭环稳定跟踪时，真实速度减参考速度的均值应向正方向偏移，可用 `true_tracking_mean_error_rpm` 核对。上述范围仅用于软件预演。

分析分别检查偏置前零值、偏置后电平和生效时刻，以及后段反馈差与注入量的关系。后段取注入后100—200ms、关系误差容差2rpm，用于核验存在控制周期传播的采样链；同时保存真实速度与控制器反馈各自相对参考的误差。原±50rpm性能判据保留：故障使真实跟踪未达标时，`experiment_status=failed`，记录一致性可以仍为`passed`。

该实例验证的是模型内速度反馈偏置及观测路径。下面的诊断器仅接收预先开放的观测与工具，故障配置和隐藏真值由评价器保管；原因区分还需补充相似症状的不同机制与独立运行。

## q轴电流反馈偏置与正常对照

```powershell
.\lab.ps1 run --config configs/pmsm_current_feedback/normal.json --json
.\lab.ps1 run --config configs/pmsm_current_feedback/bias3.json --json
.\lab.ps1 run --config configs/pmsm_current_feedback/bias_minus3.json --json
.\lab.ps1 verify --run-dir <实际返回目录> --json
```

`pmsm_current_feedback_probe`在运行副本的`From15（iq信号）→ Current_regulation.iq`之间加入q轴电流反馈偏置，实际改变电流调节器的输入。原三相电流、机械速度、给定、负载与转矩保留；新增原始q轴电流、控制器使用的q轴电流和注入量，共十通道。该机制位于dq变换后，具体相电流传感器故障与绕组匝间短路需要各自的模型和路径。

`fault.kind=q_current_feedback_bias`，`bias_a`范围为−5至5A，0为相同观测结构的正常对照；发生时间位于控制网格且前后保留分析窗口。范围是当前软件原型范围。准备阶段核对原连接、输出连接及Step属性回读；分析检查初始零值、后段电平、首次变化时刻，以及注入后100—200ms内“使用电流−原始电流−偏置”的绝对均值≤0.1A、RMS≤0.5A。时刻允许采样与四个控制周期的传播范围。

原有速度跟踪及三相电流和判据继续使用。注入是否生效、软件性能是否通过、记录是否一致分别保存；电流环受到扰动后可由速度环补偿，后段恢复与暂态超差分别解释。当前正常、正负偏置的实际结果见[验证记录](validation-history.md)。

## 在同一模型上比较速度反馈、电流反馈与负载变化

使用 `pmsm_feedback_comparison` 可在每种工况下同时采集模型机械速度、控制器速度反馈、原始与控制器使用的 q 轴电流。以下配置把两处偏置都设为零，作为同测点正常对照。

```powershell
.\lab.ps1 run --config configs/pmsm_comparison/normal.json --json
.\lab.ps1 verify --run-dir <返回的运行目录> --json
```

复制配置后，以 `fault.bias_rpm` 或 `fault.bias_a` 设置一处偏置，两项共享 `fault.at_s`。正常负载扰动使用零偏置并添加 `load_torque_nm` 事件。每次运行都在两条控制路径设置相同结构的加法块与探针。分别检查偏置命令、实际反馈差、性能判据和记录复核。运行报告保留全部十二个信号；诊断使用匿名的十个观测，排除两条注入命令和原文件名。

## 实测六相/dq查询与条件化参照

已下载的双三相实测数据通过独立的`pmsm-measured`入口查询，保留原生通道、单位证据和台阶工况，不转换为本地八通道数据。通道表、工况匹配规则、命令及标定缺口见[实测映射](pmsm-measured.md)。它提供诊断查询层；现有`pmsm-diagnosis run`的本地速度偏置任务与评价器继续按原协议运行，实测任务的初始证据、原因标签和正式评分需按数据特点单独冻结。

## KAIST 绕组故障实测对照

该入口供课题组比较三种证据选择策略。输入目录放置 [KAIST v5](https://data.mendeley.com/datasets/rgn5brrgrn/5) 的三个原始 ZIP 和发布仓库的文件元数据数组 `repository-files.json`。文件名、尺寸和 SHA-256 必须与发布清单一致。输入为两组开发电机和一组留出电机的固定台架工况，健康重复文件按内容去重。

```powershell
.\lab.ps1 pmsm-diagnosis --action freeze-measured-comparison --dataset-dir <原始归档目录> --output-dir <新结果目录> --json
.\lab.ps1 pmsm-diagnosis --action compare-measured --dataset-dir <原始归档目录> --output-dir <同一结果目录> --json
.\lab.ps1 verify --run-dir <同一结果目录> --json
```

冻结阶段只读取 1.0 和 1.5 kW 波形进行数值校准。3.0 kW 归档在冻结后读取波形和建立匿名查询任务。初始证据使用电流幅值摘要。额外查询可用三组证据，分别是电流不平衡与序量、电流谐波以及振动频谱。相同的测点和两次查询预算对固定顺序规则、自适应规则和模型开放。模型请求只含匿名观测和开发校准摘要。

运行目录保留来源映射、冻结协议、原始模型输入输出、逐案选择、工具值、评分、主报告与统计附录。通用复核从校验过的原始 TDMS 重算窗口特征，离线重放原答复及实际动作，并重新核对对照分母和研究决策。记录通过与 LLM 是否取得增益分别判定。模型调用失败会留在分母，技术状态见 `workflow_status`。

## 跨电机标定与分型证据验证

```powershell
.\lab.ps1 pmsm-diagnosis --action qualify-measured-evidence --source-session <通过复核的KAIST对照目录> --output-dir <新结果目录> --json
.\lab.ps1 verify --run-dir <同一结果目录> --json
```

每台电机以健康记录的前两个约定窗建立幅相参考，以后两个窗检查相量符号。分型比较沿用初始摘要，逐一加入原始、试算翻号或健康参照的证据组。1.0 与 1.5 kW 互留，已曝光的 3.0 kW 用于历史回放。健康记录用于校准，两类故障用于分型。本轮六种可在一至两次补查内取得的组合均未达到开发阶段门槛。 [阶段验收](../results/agent-tasks/20261119-172756-kaist-evidence-qualification/stage-review.md)

```powershell
.\lab.ps1 pmsm-diagnosis --action screen-pmsg-voltage --dataset-dir <PMSG来源目录> --output-dir <新结果目录> --json
.\lab.ps1 verify --run-dir <同一结果目录> --json
```

PMSG 来源目录由发布版本的 25 条固定工况原始 MAT 和 `receipt.json` 组成。该入口核对三相电流、电压、时间轴和故障支路，控制相别并按不共用抽头的组别留出。比较仅电流、加入端电压以及加入基频电压、电流复比。试评仅覆盖独立发电机台架的固定工况，PMSM 独立批次复验继续使用新 PMSM 实测。 [PMSG 数据接入与复算](../results/agent-tasks/20261119-172756-kaist-evidence-qualification/pmsg-voltage-report.md)

## 诊断查询与证据更新

先将已复核的正常、故障运行投影为匿名观测包，再对一个观测条件运行模型。以下源目录是已有软件记录；数据包和会话的输出目录均须使用新路径。

```powershell
.\lab.ps1 pmsm-diagnosis --action prepare --normal-source results/20261115-115154-pmsm_feedback_probe-51481c --anomaly-source results/20261115-115320-pmsm_feedback_probe-e217ef --output-dir results/pmsm-diagnosis-data-example --json
.\lab.ps1 pmsm-diagnosis --action run --dataset-dir results/pmsm-diagnosis-data-example --case-id C03 --query-budget 3 --output-dir results/pmsm-diagnosis-session-example --json
.\lab.ps1 pmsm-diagnosis --action verify --output-dir results/pmsm-diagnosis-session-example --json
```

数据包将转速统一为rpm，保留独立模型速度、控制器反馈、给定、负载、转矩与三相电流；偏置命令、原始路径和真值不进入模型请求。当前生成正常、完整故障、隐藏控制器反馈三个条件，编号固定种子打乱。隐藏条件与完整条件复用同一故障波形，来源仍是两份软件运行。`private.json`供评价与复核使用，模型仅能通过受限工具查询开放信号。

| 工具 | 用途与边界 |
|---|---|
| `statistics` | 指定窗口的均值、最小/最大值、RMS和峰峰值，保留单位 |
| `difference` | 同单位测点的left−right差值，保留窗口与样本数 |
| `events` | 给定或负载指令的实际变化 |
| `availability` | 核对是否开放测点；不可用表示缺少观测 |
| `controller_knowledge` | 速度环关系、40A电流指令限幅含义及未记录状态 |

模型自主选择工具和窗口，查询前保存候选、引用和预期数值区间；工具返回数值及预测符合/冲突检查，随后由模型更新判断。工具禁止任意程序与文件访问，缺失数据返回`unavailable`，参数错误返回`invalid_query`。默认预算为3次查询，可设1—5次，至多调用预算加1次模型；非法模型响应或预算耗尽均保留失败记录，不自动修补和重发。

初始证据I0是0.6—0.7s的“模型速度−给定”。新数据包使用`observation_schema_version=2`，显式保存左右测点；首批版本1曾被通用definition字段覆盖，历史包保留当时内容，复核按原版本解释。控制关系说明真实速度偏离给定与反馈偏置可以同时成立。相电流与限幅前后指令是不同信号，当前数据不能确认指令限幅是否介入。

`workflow_status`报告流程是否完成，`evaluation.json`检查本例发现与限幅观测状态，`record_status`检查来源、原始请求/响应、预测先后、数值复算与历史一致性。解释正确性另行审核；单例检查通过不表示整段解释均正确。诊断记录的`experiment_status`为空，源运行性能状态保持原值。

评价版本2接受最终引用的直接测点差，或同一窗口、同一样本集的代数等价差值。例如“控制器反馈−给定”减“模型速度−给定”可得到反馈与模型速度的差异。评价规则修订时创建复核副本：

```powershell
.\lab.ps1 pmsm-diagnosis --action review --source-session results/pmsm-diagnosis-session-example --output-dir results/pmsm-diagnosis-reviewed-example --json
```

该操作不调用模型，保存原评价、来源摘要和复核代码；原会话保持不变。不同窗口或没有最终引用的证据不能合并。版本1的原评分仍可复现。

`fixed_reference`提供同权限工程规则参照：先用初始50rpm跟踪带，再在反馈开放时查询2rpm测点差，缺少区分观测时保留未决。本轮规则用0、0、1次查询取得与修订后模型相同层次的发现，模型各用3次；这些简单开发样例尚未支持LLM额外收益。

## 搜索反馈理解复查

```powershell
.\lab.ps1 pmsm-diagnosis --action feedback-check --search-dir results/agent-tasks/20261115-111428-pmsm-research-start-92b9/llm-search-current --output-dir results/pmsm-feedback-review-example --json
```

该入口从既有两轮搜索复算恢复裕度、IAE与原预测区间，先直接请模型判断，再提供数值和控制知识后复查；两次原始调用分别保存。评价区分数值方向、预测是否兑现与限幅证据是否充分。本轮两次均正确，标记`already_correct`：此前连续搜索中的误解未在这一明确复查格式中复现，仍需在实际连续任务中验证。

## 当前验证与待办

后续样例按[来源与生成机制](pmsm-case-generation.md)准备。当前少量开发样例用于联调与错误检查，研究方向由覆盖实际问题的样例和独立比较评价；公开实测与机理生成同步补充。

实际运行、失败尝试、修订与适用范围见[验证记录](validation-history.md)和[诊断研发结果](../results/agent-tasks/20261115-152610-pmsm-diagnosis-927a/summary.md)。当前已有首批搜索与诊断查询更新；下一步优先补充条件化正常参照、相似症状的不同机制和独立留出运行，并检查缺失证据引用、峰值/峰峰值及负载解释。数值搜索基线、正式方法比较和分任务多模型筛选按各自数据条件推进。
