# 工程知识检索与机理路径

供准备 PMSM 测试和复盘样机故障的组员使用。调速与加载会在净转矩处汇合，单看速度跌落无法区分正常扰动和反馈偏置。用下面的命令检查可用依据、对照试验和还需要采集的信号。所有命令只读，返回 [CLI v1 信封](case-interface.md)，`status=passed` 表示查询成功，实验和记录状态均为空。

## 选择对象和条件

从项目根目录在 PowerShell 运行。两组版本号是本库的对象资料基线，板卡实物和固件版本仍待确认。

```powershell
.\lab.ps1 knowledge validate --json
$p = @('--object-id','pmsm_virtual_hil','--object-version','comparison-v1')
$b = @('--object-id','tle9877_prototype','--object-version','sample-20261217')
$dual = @('--conditions','comparison','effective_window')
.\lab.ps1 knowledge retrieve @b --query 0xA6 --audit --limit 1 --json
.\lab.ps1 knowledge retrieve @p @dual --query 速度反馈偏置 --limit 3 --json
```

- 不给条件时只选无附加条件的条目。`comparison` 表示双反馈比较模型具备两条注入支路，每次最多一条偏置非零。`effective_window` 表示核对对应假设时，使用注入已生效、排除过渡段并对齐的窗口。两者同时声明才能引用偏置等式。诊断时可并列比较互斥假设，不能据此断言某条偏置已发生。
- `field_1217` 仅用于 2026-12-17 现场复盘。`--audit` 返回被拦截的 ID 与原因。`--task test` 或 `--task diagnosis` 可进一步限定检索范围。
- 先筛对象、版本、条件、任务和审核状态，再优先匹配条目 ID、定义别名（含帧名、ID、PID）、信号名。文本按中文二元组和英文词算 BM25，按字符一至三元组频次算余弦。每路正分命中从第 1 名起贡献 `1/(60+名次)`，同分按 ID 排序。`ranks` 可复算融合分，60 与默认返回 10 条均为开发初值。

## 任务一 · 制订配对测试

```powershell
.\lab.ps1 knowledge trace-test @p --events reference_speed_rpm load_nm --target recovery_ms --hops 8 --json
.\lab.ps1 knowledge trace-test @p @dual --events speed_bias load_nm --json
```

沿允许事件作有向广度优先搜索，每个节点只扩展一次，每个输入取一条最短路径。默认最多 8 跳。`merges` 给出不同支路的汇合点。`H.c` 保存条件，`a` 是事件组合，`pi` 按事件列出边 ID，`P` 给出局部预测和出处，`Q` 给出观察量、反证、规约及逐项撤去事件的配对对照。

保持初态、其余事件与评价窗一致，比较最后一次实际事件后恢复是否变慢。软件预试要求 100 ms 内回到 ±50 rpm，保持到窗末且尾段至少 20 ms。40 A 是电流幅值指令限幅，判断触发还需限幅前后指令或标志。预测仍需实验检验，评分沿用 [P0 的固定窗方法](pmsm-research.md#38-离线基准与复算)。

## 任务二 · 找区分测点

```powershell
.\lab.ps1 knowledge trace-diagnosis @p @dual --symptom model_speed_rpm --available-observations model_speed_rpm controller_speed_rpm iq_raw_a iq_used_a load_nm --json
.\lab.ps1 knowledge trace-diagnosis @b --conditions field_1217 --symptom low_side_pulses --available-observations GL1 GL2 GL3 SHN --json
```

逆向寻找候选后，沿作用方向查预测及状态报告分支。`path` 与 `predictions` 中的 ID 可在 `evidence` 查原条目。`pairs` 仅在同一残差有带内、带外相反预期且所需通道齐全时标出可用判别量。补测先按涉及的未区分候选对数排序，再优先案例要求及多项候选共享的测点。

- 速度差取控制器速度减模型速度，q 轴差取使用电流减注入前电流。须核对时延、独立性、灵敏度与标定健康带。加载还需 `load_nm` 的实际事件时标。去掉 `controller_speed_rpm`，正常加载和速度偏置不能凭剩余签名区分。`distinguishable` 只说明测点组合原则上可区分。调用方只传通道名，故本次原因结论始终为 `unresolved`。
- 三路下管约 2 s 一次、最长约 71 ms 的脉冲串，SHN 接近地及未收到回包均来自现场报告。优先补 StatusLIN 原始帧和错误位、固件状态、独立相电压和分流。ActualSpeed 属于控制器报告。过流、短路、缺相、超功率与启动保护均待查。
- [资料条目](../data/knowledge.json) 中 `t.pending` 保留 TLE9877 与 TLE9879、LIN 建议 10 ms 与同帧名义 20 ms、PWM 边界及分流改动的疑点。芯片手册图 29 标 VDH，现场上桥描述用 VM，节点映射待核。图 30 描述 CSA 能力。实际增益、保护门限、重试和锁止时序均未知。接入准备见[样机接口](tle9877-hil-intake.md)。

## 追溯和冻结

```powershell
$s = .\lab.ps1 knowledge snapshot @p @dual --task diagnosis --json | ConvertFrom-Json
$s.result.sha256
```

将 `result.snapshot` 作为缓存内容，`result.sha256` 填入 P0 `freeze(plan)` 的 `versions.knowledge`。摘要用 P0 规范 JSON，绑定范围、排序后的条目和引用路径。复用前核对摘要。需要固定文件字节时把数据和 Schema 路径加入 `plan.configs`，实现加入 `plan.code`。外部手册、群聊和历史记录按 `source_refs` 的“来源键#定位”查 `sources`，快照不包含原文件字节。

维护时按 [Schema](../configs/knowledge.schema.json) 编辑四张表，先登记对象版本、条件、节点与来源，再运行 `validate`。校验检查结构及引用关系，原文内容须按定位复核。引线表的资料值与芯片手册能力各自标注来源。`approved` 表示允许按所标的证据等级用于本库离线分析。假设仍是 `engineering_hypothesis`，现场案例核准收录后仍可未决。三条 `verified` 签名限于既有软件开发对照，迁移需另行校准。
