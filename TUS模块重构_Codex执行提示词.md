# Codex 实施任务书：小鼠小脑外侧核 TUS 模块的证据约束重构

> 使用方法：将本文件交给已经打开**真实小脑模型代码仓库**的 Codex，要求它按照本任务书执行，而不是仅提供代码片段。若可以，将前次原始文献报告及超声参数附件一并放在可读路径，供 Codex 核验。没有源码时只能生成审计与待办，不建立与用户仓库无关的假项目。
>
> 本任务书中的目录名、接口签名和测试名是目标设计，**不是对既有代码的事实描述**。实际实现须以仓库调查、现有依赖版本和测试结果为准。
>
> 证据依据：上一轮《SCA 小鼠小脑外侧核双向经颅聚焦超声调控：原始证据审计与计算模型重构报告》§2（附件审查）、§4（逐篇原始文献）、§5–7（回路与竞争机制）、§8–12（数学模型、统计、验证与限制）。本任务不重新作疗效推断。

---

## 0. 角色、任务边界与硬性规则

你是负责计算神经科学、小脑网络、多尺度声学及科学软件工程的资深开发者。任务不是调节任意 gain，使某组群体发放率符合预期，而是以可追溯、可复现、可证伪的方式重构现有 TUS 模块。

### 0.1 已知事实

- 现有工程由用户说明采用 conductance-LIF，并有 `CellTypeTransfer` 接口将声学输入映射为 signed current。真实源码路径、签名、单位、默认值、网络拓扑和数值积分尚未审计。
- 真实动物实验数据 **0**；SCA 基因型、亚型、病程未确定。三类 LCN 细胞：`Lat_E`（DN_E），`Lat_I_local`（DN_I_local），`Lat_I_NO`（DN_I_NO）。旧标识的映射必须检查代码/结构证据，不能仅靠 GABA/Gly 标签自动分类。
- 研究范围：小鼠 LCN及其强相关的 PC、MF、IO、丘脑和感觉通路；不把皮层、海马、人类、视网膜、培养物、膜片数据转成 LCN 定量参数。
- 附件提供厂检中心/峰频 0.48 MHz、名义频率0.50 MHz、门控脉冲回波带宽83.13%，xy 17×17、xz 56×17 的相对 mV 网格。标称 PRF=1 kHz、PW=0.5 ms、单 train=300 ms、DC=50%、间隔标签5 s、I_SPTA 标签640 mW/cm²、输入标签750 mV。间隔语义和强度定义未核验；3 mm 的颅骨前后扫描读数比0.7236039 是相对输出，不是骨厚度/能量/脑内声压测量。
- 尚无完整在用水听器复灵敏度、驱动电压–压力曲线、绝对自由场 P+/PNP、物理 xy/xz 步长、3D个体声场或温度时间序列。不得从 750 mV 或 640 mW/cm² 标签推导治疗剂量，也不得假定现有项目中名为 pressure 的变量确实具有 Pa 或 MPa 单位。

### 0.2 不容违反的规则

1. 不虚构文件、现有接口、动物、基因型、校准证书、细胞、测量值、温升、响应面、证据哈希和测试结果。
2. 保留旧软件行为的可回归版本；不得删除用户原配置、改写原始数据、覆盖健康/疾病网络、盲装依赖、擅自升级 NEST/BSB 或改造无关模块。
3. 不把 TUS 设定为普适正/负电流或“低 PRF 抑制、高 PRF 兴奋”，不按预期疗效调参。
4. 独立区分声学证据、细胞表型、机制辨识、网络或疾病验证。工程测试通过不代表生物学机制成立。
5. 未知值为 `null`（`unknown`），不是零；有意关闭的机制为 `disabled_by_intervention`；明确阻止查询为 `blocked`；实验实测零响应是有来源和不确定度的记录，三者不能相互替代。
6. 不允许 synthetic fixtures、人体或其他脑区论文通过数据准入门槛。不得生成看起来像真实实验的动物数据。所有合成输出必须有 `synthetic=true`、`implementation_verification_only` 水印或元数据。
7. 禁止自动搜索治疗剂量、临床推荐、病理改善/疗效声明。当前可以运行的只是基线回归、显式假设情景及软件测试。
8. 项目若缺少后端能力，真实模型接口保持 blocked；不得用有符号 pA 注入代替电导却标为机制实现。不要将未实现的 TODO 报为测试通过。

---

## 1. Phase 0：仓库调查、现有接口审计与迁移计划（先做）

### 1.1 查找真实代码

读取仓库级和目录级 AGENTS.md、README、环境文件、配置、既有测试；执行并记录 git status，保护用户已有未提交更改。按项目实际结构搜索：

- `CellTypeTransfer` 的定义、构造参数、方法签名、返回值、调用点、基类、序列化方式；
- pressure、intensity、TUS、US、ultrasound、signed_current、gain、carrier、PRF、duty、waveform、pulse 等相关流向；
- conductance-LIF/现有自定义细胞模型的 Vm 更新或 NEST 模型安装/注册、输入 receptor、Cm、E_rev、tau_syn、V_reset、I_e、refractory、数组单位和时间步；
- 旧电流注入机制、stimulus generator、声场矩阵导入、细胞类型/连接映射、已有疾病扰动；
- PC→Lat、MF→Lat、Lat_I_local→Lat_E、Lat_I_NO→IO、IO→PC/Lat、Lat_E→丘脑及现有背景输入的具体实现；若没有这些边，指出缺失而不是创建任意生物连接权重；
- spike、Vm、Ca、conductance、事件及指标记录器，现有仿真入口、CLI、随机种子/RNG 和环境。

区分用户陈述、代码观察、软件运行验证、文献先验。在真实代码不存在或无法访问时停止写代码，只交付缺失项和可执行计划。发现旧类型名称歧义或后端不支持所需功能时保留明确的阻塞报告。

### 1.2 生成迁移基线

在改动前，在原有环境内运行最小可复现 smoke test 与已有测试（可运行才运行），保存：

- 实际配置、环境版本、代码版本/未提交修改摘要、随机种子；
- 同一固定输入下的旧 signed-current 序列、无刺激 Vm/spike 输出、最小刺激时序及同 seed 输出；
- 测试命令、运行结果、失败信息和基准哈希（不伪造 golden output）。

生成 `docs/TUS_MIGRATION_MAP.md`（或项目等效路径），列明 actual_file:line、实际符号、原参数单位、风险、调用者、保持的 API、计划新增接口、后端能力矩阵，记录当前已知和未知。先形成最小改动方案，再逐阶段实施；不做与 TUS 无关的广泛重构。

---

## 2. Phase 1：设计分层模块与兼容模式

按照项目当前目录规范选择具体路径；若已有同功能模块则原位扩展。参考结构：

```text
<existing_package>/
  tus/
    contracts.py            # 类型、单位、状态、结果、异常
    provenance.py           # 原始来源及哈希、版本、数据资格
    acoustics.py            # nominal/relative/calibrated exposure
    timeline.py             # 脉冲时间轴、包络、多速率接口
    response_registry.py    # 细胞×机制×状态×证据
    surfaces.py             # 联合支持域、拟合/查询授权
    mechanisms.py           # fast/K/tonic + optional adaptation
    sensory.py              # 独立 PC/MF/IO 输入驱动
    transfer.py             # 旧 facade 与结构化新接口
    backend_adapter.py      # 接入现有电导模型、能力矩阵
    routes.py               # 五条竞争路线及干预开关
    experiments.py          # replay 与四状态交换
    metrics.py              # 有效窗动力学指标
  ...                       # 保留旧细胞/连接模块
config/
  tus/
    template.yaml
    hypothesis_example.yaml # 显式合成场景，不是生物校准
tests/
  tus/
    fixtures/               # 仅合成、test_only
docs/
  TUS_MIGRATION_MAP.md
  TUS_MODEL_SPEC.md
  TUS_DATA_REQUIREMENTS.md
  TUS_TEST_REPORT.md
```

### 2.1 模式与权限：默认 fail closed

| mode | 输入 | 实际许可 | 当前可用性 |
|---|---|---|---|
| `off` | 操作时间轴、原网络 | 无 TUS 增量；保留基础网络 | 可以 |
| `legacy_signed_current` | 旧输入、旧参数 | 完整保留原数值行为；engineering surrogate | 可以（按源码确认） |
| `hypothesis_only` | 无量纲驱动与显式 synthetic 参数 | 数值方程、机制开关、可辨识性及敏感性分析 | 可以（明确 opt-in） |
| `calibrated_prediction` | 可追踪声场、真实同类数据 | 仅支持域内、经分层授权的预测 | 当前 blocked |

规则：旧配置兼容运行时，由迁移解析器**显式识别旧配置版本**并记录 legacy 状态；新的未声明版本配置缺 mode 时应报错。严禁 calibrated 或 hypothesis 失败后静默退回 legacy。不得自动以某一模式替换生产设置。若原先默认模拟 TUS，保留原入口的数值行为，另提供新配置的安全默认 `off`。

状态字段与模式分开：`unknown`、`blocked`、`hypothesis_only`、`observational_fit`、`mechanism_fit`、`independently_validated`、`disabled_by_intervention`。授权按层而非单一布尔值；声学已标定不等于细胞响应可预测，放电拟合不等于通道机制已辨识。状态变更必须由机器验证的证据及用户/研究者审核共同触发。

### 2.2 保留 CellTypeTransfer 的真实旧签名

先读真实类定义，保留旧接口、参数意义和输出类型。若合适，将旧实现提取为 `LegacySignedCurrentTransfer`，外部兼容 shim 保持调用不变；或者直接保留原实现并新增接口——以最小风险为优先。

禁止悄悄将原返回值 float pA 改为 dict、数组、电导或以 `g(V-E)` 计算的固定电流。若旧来源变量叫 pressure 但无校准，记录 `legacy_input_value` / `legacy_input_unit` 与历史语义，不自动加 Pa 后缀。标记输出 `engineering_surrogate`，不能用于机制响应面或剂量标定。

新调用路径使用独立的结构化接口。目标契约（伪代码，实际以仓库风格适配，不假定已安装 Pydantic 或特定 Python 版本）：

```python
from dataclasses import dataclass
from typing import Optional, Protocol

# 真实旧类的方法签名保持原样。
@dataclass(frozen=True)
class Exposure:
    exposure_id: str
    source_kind: str               # nominal | relative | calibrated | synthetic
    timeline_id: str
    calibration_id: Optional[str]
    field_id: Optional[str]
    position_id: Optional[str]
    p_plus_pa: Optional[float]
    pnp_pa: Optional[float]        # 非负幅值 -min(p(t))
    temperature_trace_id: Optional[str]
    carrier_hz: Optional[float]
    prf_hz: Optional[float]
    pulse_width_ms: Optional[float]
    duty_cycle: Optional[float]
    train_duration_ms: Optional[float]
    evidence_hash: Optional[str]

@dataclass(frozen=True)
class ElectricalDrive:
    g_fast_exc_nS: Optional[float]
    g_K_mech_nS: Optional[float]
    g_GABA_tonic_nS: Optional[float]
    # 状态和反转电位/其引用亦必需，各通道独立

@dataclass(frozen=True)
class SynapticDrive:
    # route -> PC/MF/IO event series 或明确的 event-modulator
    event_spec: object

@dataclass(frozen=True)
class TransferResult:
    electrical: ElectricalDrive
    synaptic: SynapticDrive
    validity: str
    provenance: object
    mode: str
    synthetic: bool
    blocked_reasons: tuple

class MechanismTransfer(Protocol):
    def query(self, *, cell_type, exposure, causal_state, mode) -> TransferResult: ...
```

连续时间状态另由 `MechanismStateBank` 以 `(run_id, neuron_id, mechanism_id)` 管理，如 `initialize / advance / reset / snapshot / restore`。每个细胞有独立状态实例，不能因为共享 cell_type 而共享可变状态对象。参数可按细胞类型读取的不可变集合（非共用 gain）。对禁用机制标 `disabled_by_intervention`；对未知值和查询失败返回明确阻塞或抛 `BlockedError`，实际求解器不得把 None 当数字。必要时数据模型拆分 request、capability、drive、state、result，避免在 query 内暗中修改网络或消费全局 RNG。

### 2.3 后端能力检查

检查当前 backend、内置 neuron model、定制模块（如适用）、可用 receptor/反转电位、导入开销、NEST/BSB 实际版本，形成 capability matrix：

| 能力 | 必须证实 |
|---|---|
| 原 signed-current | 保持旧接口回归 |
| 三个动力学电导状态独立接入 Vm | 真正改变- g(V-E)，而非预计算常电流 |
| 不同 reversal、positive g 与保持原突触动力学 | 单细胞解析或数值测试 |
| 事件时间精度、跨时间层更新 | 误差与收敛检验 |
| PC/MF/IO 事件重放、局部/投射消融 | 连接/delay/delivery 时间不被错误覆盖 |

若原模型只支持脉冲引发固定 receptor 的衰减电导而不是连续任意电导，先在纯 Python/现有测试框架中提供 reference conductance integrator；若适合且现有工具链允许，创建或扩展**真电导式**后端适配器。用 receptor 事件近似连续电导必须验证相位/幅度/积分误差和收敛，不能默认可行。后端无法安装、测试或接入时，标 `backend_blocked`，交付 reference 验证与明确缺口，不伪报 BSB/NEST 已集成。

---

## 3. Phase 2：声学数据与统一时间轴

### 3.1 类型分离及单位系统

物理层统一 SI：压力 Pa、频率 Hz、时间 s（对外 ephys ms 精确转换）、密度 kg/m³、声速 m/s、吸收 Np/m、强度 W/m²、温度变化 °C；细胞层 pF/nS/mV/pA/ms。其中 1 nS×1 mV=1 pA。所有物理量标注单位；未知/未校准不能在字段名暗示已测压力。

数据对象/权限分成三层：

1. `NominalPulseSpec`：名义频率、厂检脉冲回波带宽、PRF/PW/DC、train/间隔标签、未知的波形参数；不生成实际压力。
2. `RelativeFieldPrior`：二维原始 mV 网格、轴索引和切面标签、归一化/同图峰值、原文件 checksum、读数组定义；缺物理步长时不计算 mm、mm³ 或 ROI 覆盖。不同平面分开；不把颅骨扫描位置当骨厚度。相对场数据不作为细胞位置处压力。
3. `CalibratedExposure`：可追踪波形、校准链、自由场/后骨/估算脑内位置、PNP/P+、三维场、温度序列、配准和不确定度、个体与校准版本。引用实际验证证据后才准入。

实现 import/validate skeleton、缺失清单、数据类型隔离。若附件可见且确有需要，可按原表复核 xy 17×17、xz 56×17、3mm 处48.59/67.15，单独存 `relative_voltage_ratio`。不得把复算比值用作独立组织常数。资料仅是 nominal/relative，不拥有 `calibrated` 权限。

将未来标定算法设计为明确接口：在可信带宽做水听器灵敏度与测量链反卷积；P+=max(p(t)), PNP=−min(p(t))，若无正/负峰需按波形定义标缺失/无法使用。自由场及脑内统计不混用；只有经验证的行进波近似和压力波形下才计算 I = mean(p²)/(ρc)，区分 I_SPPA 与 I_SPTA 的空间/时间窗口。不得在无压力数据时实际求 I，或从 report label 逆算 P。通过物理层的授权与细胞层分离。

温度从实测或经独立验证的 Pennes/声热模型输入：`temperature_trace_id`、`delta_T(t)`、基线、区域、采样时钟、测得/估算、误差和恢复。若物理热模型未具备组织属性与校准数据，先定义 schema 与接口，不自动运行或设 ΔT=0。独立热驱动不是自动 g_K_mech；温度效应待数据。

组织力学接口保留 `displacement_m`、`strain`、`membrane_tension_N_per_m`，没有验证跨尺度模型则均为 unknown；无量纲机械代理 `M_hyp(t)` 与真实张力严格隔离。可为未来标定保留 ARF/吸收/黏弹性计算器，但无压力+吸收/力学参数时 blocked，不用 PNP×细胞半径冒充膜张力。

### 3.2 统一时钟与合法波形

名义示例一次 300 ms train、PRF 1 kHz、PW 0.5 ms：理想矩形脉冲周期1 ms，DC=0.5，300个完整周期、总开通150 ms（均仅为标称时序）。用半开区间 [on,off)、统一绝对时间、精确单位转换、离散边沿处理。最小实现 `PulseTimeline` 输出 pulse on/off、train on/off、inter-train、波形/包络定义、刺激前后窗口、阶段及积分开通时间。矩形 DC=PRF×PW_s，0≤DC≤1，拒绝非法或互相矛盾的组合；平滑/嵌套脉冲记录实际包络和能量相关积分，而不将 PRF、PW、DC 视为任意三个独立变量。

5 s 标签未说明 onset-to-onset 或 off-to-next-on；只允许单次名义 train，重复计划必须明确 `interval_semantics`，不可默认洗脱。不能因模拟时间短就在刺激结束时清零慢状态。把每次刺激的 onset、offset 和 post 历史完整传到模型。

载频 0.5 MHz 周期2 μs，远低于以往网络常用的0.2 ms 步长（真实 dt 从项目读取）。不直接在粗粒度 LIF 网格采样载波，不声称产生载波锁相。机制输入取经过验证的包络/能量/机械状态降阶；用准确脉冲边界或子步积分/事件积分。若 PRF 周期或PW与 dt 不相容，继续模拟慢统计必须标 `pulse_phase_unresolved`；要求脉冲级锁相时基于收敛与误差预设降低步长/采用适当事件后端，否则拒绝输出该指标。不得插值编造额外 spike。

---

## 4. Phase 3：三类独立的 TUS 响应模型

### 4.1 类型和响应面

按 canonical enum `Lat_E`、`Lat_I_local`、`Lat_I_NO` 分别配置独立参数与响应表，保留 project_id→canonical 的显式映射、身份/投射证据及原分类。PC/IO/丘脑不能作为其中一类。旧大型细胞不一定等同所有 E；GAD/GlyT2 不能单独确定 I_local/NO；若身份未确认则 calibrated query blocked。Hypothesis-only 允许使用明确标注的功能降阶类。

为每类 c、每个候选机制 m 定义：

```text
z = (P_plus, PNP, carrier_hz, PRF, PW, DC, train_duration,
     envelope, ΔT(t), history, local_position, state,
     genotype, age/stage, cell_identity_method, preparation)
F[c,m](z) -> target activation or conductance effect + uncertainty + domain
R[c](z,time_window) -> observed phenotype prediction + uncertainty
```

严格区分：

- `ResponseSurface`（R）：可用真实同类电生理预测 pre/during/post、相位、CV2、阈及恢复等；数据足够才授权 `observational_fit`，不意味着知道通道原因。
- `MechanismSurface`（F）：由膜电流、I–V、Rin、温度、受体／通道／突触／感觉干预及对应状态辨识。仅有平均率数据，多个机制可能不可辨识，必须保持 blocked。

每一类独立的函数、参数来源、支持域、不确定度、历史效应和验证版本。不使用全局增益、默认组参数、跨类自动复制或单独按 PRF 的硬编码符号。当前生产 registry 三类均为零条真实试次、U级，返回 blocked（或明确关闭时返回 disabled）。

### 4.2 真实数据准入门槛（先实现 gate，不拟合现有不存在的数据）

定义结构化 `BlockedError`/reason codes：
`NO_CALIBRATION`、`NO_FIELD_REGISTRATION`、`NO_THERMAL_TRACE`、`UNKNOWN_CELL_IDENTITY`、`UNKNOWN_GENOTYPE_OR_STATE`、`NO_REAL_TRIALS`、`INSUFFICIENT_DISTINCT_POINTS`、`INSUFFICIENT_INDEPENDENT_ANIMALS`、`OUTSIDE_JOINT_SUPPORT`、`MECHANISM_NOT_IDENTIFIABLE`、`NO_INDEPENDENT_VALIDATION`、`BACKEND_UNSUPPORTED`、`SYNTHETIC_PROVENANCE`。

校验流程：真实且可追溯的同物种同脑区同一身份类试次→匹配 age/stage/genotype/preparation/state 等分层→声学温度时序有效→多独立参数组合与独立动物/批次，达到事先确定的统计设计→在有效联立参数流形、局部邻域或凸包等方法内进行插值（拒绝轴向 min/max 组成的空洞）。大量相同剂量重复只能降低不确定度，不新增独立参数点。稀疏高维域、降秩不足、分类状态不匹配、超域、证据未审批一律 blocked；不使用最近邻强行外推。独立样本数阈值和局部支持标准需研究设计定义，无真实数据时设 null 并阻止授权，不伪造 n。

训练许可与预测许可独立。支持域内可做经过审核的探索性 observational_fit，并标志未独立验证；正式 `calibrated_prediction` 的目标表型/机制子模块还须通过独立动物验证，未经验证的其他支路保持 blocked。代理论文不计为 LCN 多实验点。试验 mock 只在测试依赖注入中使用隔离存储，生产禁止 synthetic 数据解锁 gate。

### 4.3 膜电位方程（细胞数值层）

保留现有经过回归的漏电、突触动力学、阈、reset、refractory、bias、电导基线以及原有 Ca/适应（源码有才保留，避免双计）。新增候选 TUS 电导：

```math
C_i dV_i/dt
 = -g_L,i (V_i - E_L,i)
   - Σ_j g_ij(t) (V_i - E_ij)
   - g_fast_exc,i (V_i - E_cat,i)
   - g_K_mech,i   (V_i - E_K,i)
   - g_GABA_tonic,i (V_i - E_GABA,i)
   - I_adapt,i + I_bias,i
```

使用 pF、mV、nS、pA、ms；g 是非负绝对电导或新增电导。若将来支持基线 conductance shift Δg，Δg 可正负但 total≥0，明确与基线分离。初版 additive 模型仅实现非负增量的候选机制，不能据此排除实验中其它机制。依反转电位与瞬时 V 决定净电流，不能给 all I_local 负电流或 E 正电流。非选择性阳离子 E_cat 不等于 E_Ca；GABA 可能通过分流改变响应，不必然使 Vm 超极化。E_cat/E_K/E_GABA 的真实细胞特异值缺失，生物配置为 null。

### 4.4 快速机械兴奋与 K 电导

对每个 i 单独设置 normalized states a_f,a_K∈[0,1]。

```math
da_f/dt = (F_fast,c(z,M,causal_state,hist) - a_f)/tau_fast,c
da_K/dt = (F_K,c(z,M,causal_state,hist) - a_K)/tau_K,c
g_fast_exc = gbar_fast,c * a_f
g_K_mech = gbar_K,c * a_K
```

激活和去激活可用不同的 tau_on, tau_off，分段常数目标积分：

```math
a(t+h) = a_inf + (a(t)-a_inf) * exp(-h/tau)
```

先实现可复用数学核与参数校验（tau>0，gbar≥0，F∈[0,1]，有限数字）。子区间真正切换边沿；未标定时 F 只能来自显式无量纲 `synthetic_M`（例如人工的单位阶跃或已声明矩形包络代理），禁止 hard-code `sigmoid(Pa)` 阈值、Piezo 密度或 TRAAK 时间常数。可定义 membrane_tension 到 gating 的未来接口，但不假定局部膜张力由颅内 PNP 确定。高/低基线响应方向若不同，是模型候选与实验问题；LIF 未含 Na 复极/失活时不能宣称模拟了高频 K 通道促进。

### 4.5 慢速 GABA 分支（初版为可检验的现象学动力学）

不直接把超声电流变负。为每个细胞提供胶质驱动代理 h_glia 与环境GABA代理 h_G 的慢状态，允许延迟、累积和恢复（时间常数必须在合成情景显式声明或日后实测）：

```math
dh_glia/dt = (F_glia,c(z,M,state,history) - h_glia)/tau_glia
dh_G/dt = (h_glia - h_G)/tau_env
dg_GABA_tonic/dt = (gbar_tonic,c * h_G - g_GABA_tonic)/tau_receptor
```

h_glia、h_G 无量纲；不得标注为细胞外真实 μM。初版是可独立验证的级联动力学，不是对 TRPA1/转运机制的真实参数拟合。未来接口可替换为 `dG_ext/dt = release(A_glia) - uptake(G_ext)`，并用独立实测单位和受体激活曲线。刺激结束后按 off dynamics 衰减，而不是立即清零；检查重复刺激、洗脱、post censoring。另可预留独立胶质谷氨酸候选分支（不在 GABA 变量中使用负电导）；GABA_B 慢通路不在没有证据时默认启用。

### 4.6 内在适应和后刺激恢复的独立模块

如果旧模型已有 adapt/Ca 核，不能重复添加。若需要可实现候选的 spike-triggered adaptation：

```math
dw/dt = (a(V-E_L) - w)/tau_w
w <- w + b at spike
I_adapt = w
```

此时 a 为 nS、w/b 为 pA；它是工程降阶状态，不等于真实 Ca-K 动力学。未来真实 Vm/Ca/K 通道数据支持时才换为 dCa/dt、缓冲和 AHP 电导。无 Ca 电流/容积/F 等标定不输出真实浓度；LIF reset 不等于 AHP、AP 波形或生物 rebound。可先提供指标 capability `unsupported_by_LIF` 与 null，并预留单细胞电导模型/AdEx 的扩展，不在本次强行重写整个网络。

### 4.7 独立 sensory_drive

```math
ds_r/dt = (F_r(envelope, auditory, vibration, vestibular, state) - s_r)/tau_r
input_r(t) = InputModel_r(base_events/state, s_r(t-delay_r))
r ∈ {PC, MF, IO}  (依实际回路)
```

s 是标注来源的向量，不是直接加到 DN 的 pA。可以是明确的时序输入重放、非负合法事件率的 synthetic 调制，或未来实测的输入响应模型；保留跨细胞关联、短时塑性历史、延迟和 RNG。PC、MF、IO 原有事件及权重不得同时因同一刺激重复计数；禁用 sensory 应恢复相同基础输入，不把所有背景输入清零。PC 直接偏焦单独处理，不能将 PC 的本文献代理数字移入 LCN。无真实听觉/体感数据时生产 sensory 为 unknown/blocked；测试输入为人工 event fixture。

---

## 5. Phase 4：参数配置、数据表与权限验证

在真实项目规范下新增/迁移配置，并进行严格 schema 校验。以下 YAML 是可实现的**主配置模板**（静态结构示意，具体键类型按项目适配）。未获授权的值必须保持 null，不可将示例参数图读数作为 pressure。

```yaml
tus:
  schema_version: 2
  mode: "off"
  calibrated_prediction_enabled: false
  synthetic_opt_in: false

  acoustic:
    source_kind: nominal
    nominal:
      carrier_hz: 500000
      reported_factory_echo_center_hz: 480000
      reported_factory_echo_bandwidth_fraction: 0.8313
      generator_input_label_mV: 750
      prf_hz: 1000
      pulse_width_ms: 0.5
      duty_cycle: 0.5
      train_duration_ms: 300
      inter_train_interval_label_ms: 5000
      interval_semantics: null
      reported_unverified_I_SPTA_mW_cm2: 640
    relative_field_prior:
      asset_id: null
      xy_grid_shape: [17, 17]
      xz_grid_shape: [56, 17]
      xy_step_mm: null
      xz_step_mm: null
      relative_voltage_ratio_at_scan_position_3mm: 0.7236039
      pressure_calibrated: false
    calibrated:
      calibration_id: null
      field_id: null
      p_plus_pa: null
      pnp_pa: null
      pressure_position: null
      temperature_trace_id: null
      transform_id: null
      material_property_set_id: null
      uncertainty_id: null
      evidence_hash: null

  experiment:
    genotype: null
    disease_stage: null
    age: null
    route: sham
    replay_input_manifest_id: null

  cell_transfer:
    Lat_E:
      status: blocked
      response_surface_id: null
      verified_real_trials: 0
      fast_exc: {status: blocked, gbar_nS: null, reversal_mV: null, tau_on_ms: null, tau_off_ms: null, surface_id: null, evidence_id: null}
      K_mech: {status: blocked, gbar_nS: null, reversal_mV: null, tau_on_ms: null, tau_off_ms: null, surface_id: null, evidence_id: null}
      GABA_tonic: {status: blocked, gbar_nS: null, reversal_mV: null, tau_glia_ms: null, tau_env_ms: null, tau_receptor_ms: null, surface_id: null, evidence_id: null}
    Lat_I_local:
      status: blocked
      response_surface_id: null
      verified_real_trials: 0
      fast_exc: {status: blocked, gbar_nS: null, reversal_mV: null, tau_on_ms: null, tau_off_ms: null, surface_id: null, evidence_id: null}
      K_mech: {status: blocked, gbar_nS: null, reversal_mV: null, tau_on_ms: null, tau_off_ms: null, surface_id: null, evidence_id: null}
      GABA_tonic: {status: blocked, gbar_nS: null, reversal_mV: null, tau_glia_ms: null, tau_env_ms: null, tau_receptor_ms: null, surface_id: null, evidence_id: null}
    Lat_I_NO:
      status: blocked
      response_surface_id: null
      verified_real_trials: 0
      fast_exc: {status: blocked, gbar_nS: null, reversal_mV: null, tau_on_ms: null, tau_off_ms: null, surface_id: null, evidence_id: null}
      K_mech: {status: blocked, gbar_nS: null, reversal_mV: null, tau_on_ms: null, tau_off_ms: null, surface_id: null, evidence_id: null}
      GABA_tonic: {status: blocked, gbar_nS: null, reversal_mV: null, tau_glia_ms: null, tau_env_ms: null, tau_receptor_ms: null, surface_id: null, evidence_id: null}

  sensory_drive:
    status: blocked
    PC: {response_surface_id: null, delay_ms: null, evidence_id: null}
    MF: {response_surface_id: null, delay_ms: null, evidence_id: null}
    IO: {response_surface_id: null, delay_ms: null, evidence_id: null}
  off_focus:
    status: blocked
    region_exposure_id: null
  thermal:
    status: blocked
    temperature_trace_id: null
    temperature_effect_surface_id: null
```

各组必须独立对象构造，禁止共享可变 YAML anchor 对象；避免全局 fallback。统计 `verified_real_trials` 从经验证数据导入派生，不仅依赖 YAML 自报的数字。校验区分运行 off/legacy 的允许缺项与 calibrated 模式严格必填；禁止因 null 的存在使 off 无法运行。用户原参数不得被模板覆盖。

单独提供 `hypothesis_example.yaml`（明确 synthetic=true、hypothesis_only、synthetic_opt_in=true），可定义人工无量纲 `synthetic_M`，显式人工 gbar/tau/E_rev 用于测试数学—软件行为；参数单位仍服从数值模型，但非生理实测，不准复制到上述真实配置。其数值由测试参考选择并解释，不用论文数值暗示合理治疗剂量。示例仅执行有限 smoke scenarios，不优化放电率、治疗剂量或 SCA 表型。若某分支无显式完整合成参数，保持 disabled 或报缺参，不默认补物理值。

### 5.1 将来实际数据文件

生成空 schema、示例 README、数据清单（空表可以，无虚构动物记录）：

| 数据表 | 必需字段概要 |
|---|---|
| calibration | calibration_id，probe/serial，drive_chain_id，voltage/current 及定义，水听器及复频响，原始波形，采样率/增益/温度，P+/PNP，测量位置与定义，误差，校准版本，hash |
| field | field_id，animal_id 或颅骨样本标识，free_water/skull/estimated_brain，3D物理坐标、步长、配准、ROI，P+/PNP/intensity 等空间图，声/热组织参数，温度时间序列及不确定度，validation_batch |
| exposure/trial | exposure_id、trial_id、route、waveform_id、刺激 on/off、各声学参数、对应 field/calibration、完整历史、对照及间隔语义 |
| animal/cell | animal_id、genotype、age/stage、strain、sex、麻醉/状态、细胞 cell_id、region、cell_type、identity/projection 证据、QC、批次 |
| observation | trial_id×cell_id、spike/Vm/Ca/syn_current URI、有效窗口与 artifact mask、pre/during/post rate、onset、phase reference/R、ISI-CV/CV2、burst/pause、Rin、阈电流、I–F、AHP/反跳、恢复/删失 |
| mechanistic_intervention | trial_id、blocker/genetic manipulation、sham/thermal/sensory/off-focus 控制、测量及对照 QC、干预独立性 |
| fitted_parameter | cell_type、mechanism、参数/单位、方向和时间依赖、训练支持域、数据来源、误差/后验及 fit_version、独立验证状态 |
| evidence | evidence_id、DOI/原文位置、grade、物种脑区细胞、数据来源 measured/estimated/unverified/synthetic、具体来源 hash、限制 |

每个响应参数能回溯到实际试次、原始校准、证据哈希及代码版本；validate hash（不是随意字符串）、数据一致性和 source_kind。不将人工 placeholder 或模拟 spike 数据写入 measured 数据目录。文件缺失时不报“已经标定”，给出逐项理由。

---

## 6. Phase 5：路由与 SCA 机制交换

### 6.1 五条竞争路线

建立 route 配置与显式 intervention mask；route 是实验/仿真假设配置，不是选择唯一因果机制的自动分类器，机制可叠加。真实路线都需相应暴露和对照证据；当前只可做 synthetic 或 legacy 工程测试。

| Route | 应作用的位置 | 必须能独立切换及记录 |
|---|---|---|
| direct-LCN | 细胞局部 fast/K/tonic/适应候选 | 指定 canonical cell 集合；保持 sensory、thermal、off-focus 可关闭；未知局部绝对暴露 blocked |
| sensory-auditory | PC/MF/IO 相关外部输入 | 独立 hearing/vibration/vestibular 控制标志及事件；无真实传递证据 blocked |
| off-focus | 小脑皮层、邻核等区域 | 实际场和区域剂量配准后可使用；不将目标焦点平移任意距离伪作实测 |
| thermal | 已测/验证温度历程的独立输入 | 不默认 ΔT=0，不把热直接当机械电导；匹配的热时序 |
| sham | 操作时序保持，声输出关闭 | passive sham 不等于 active auditory sham；后者可有已匹配感觉输入而非目标超声 |

添加矩形与平滑包络比较，记录峰、实际积分、时长、匹配目标和残差。不能声称平滑一定隔离听觉；等峰、时长、能量同时匹配未必可行。局部加热、听觉、偏焦和 sham 都共享统一时钟；合成情景用 dimensionless 标识，真实物理比较待校准。

### 6.2 DD / UD / DU / UU（冻结输入 vs 闭环）

SCA 的 D 是**明确标为 synthetic perturbation 的候选疾病情景**，不得称为实测 SCA；U 是 TUS 条件的输入或内在转换，非健康或痊愈。原始疾病配置若存在，不改权重/释放概率/汇聚数去迎合目标结果。保留独立基线版本。

```text
DD = Input_D replay + Intrinsic_D
UD = Input_U replay + Intrinsic_D
DU = Input_D replay + Intrinsic_U
UU = Input_U replay + Intrinsic_U
```

按同一 seed 集、初始 neuron/synapse 状态快照、连接/时序、刺激前历史、输入 replay manifest、RNG 子流与记录窗口执行。DD 和 DU 的输入完全相同（按完整 delivery/event 序列及突触历史检查），DD 和 UD 的内在条件一致；UD 与 UU 输入一致、DU 与 UU 内在一致。需检查真实传至细胞的事件、延迟、权重/短时塑性历史及初始状态，而非仅检查总 rate。若完整网络内存在局部回路反馈导致输入变化，则该外部 replay 实验只能称“外源输入冻结”，不能宣称网络所有内部突触都被固定；完整冻结或相应外部 replay 和闭环分析分别命名，报告不可避免的耦合。
  
针对 PC/MF/IO 分别做 replay clamp 等对照，按当前网络结构保留其来源与相关性；若不存在对应事件则 blocked，不生成任意真实数据。提供 I_local→Lat_E 分路干预、I_NO→IO 投射干预、sensory 关闭、偏焦关闭。明确禁用某条边与消融整群细胞的不同含义；初版分路关闭优先，整群消融需单独定义。正常、疾病及 TUS 真实验证需指定同型动物数据。

```math
input_effect = Y_UD - Y_DD
intrinsic_effect = Y_DU - Y_DD
interaction = Y_UU - Y_UD - Y_DU + Y_DD
joint = Y_UU - Y_DD
```

Y 可为各类细胞率、时序/CV2、IO/丘脑输出等；输出时保留置信/不确定度、配对试次、synthetic provenance，不把计算差异叫治疗效果。若仅 replay 外源入力，不将闭环效应归因于孤立单细胞。

---

## 7. Phase 6：记录与统计指标接口

不改变旧输出格式的兼容读取；另添加 run manifest（schema 版本、git rev/dirty 状态、真实环境、配置哈希、输入数据哈希及源状态、校准/fit 版本、seed、求解器/dt、模式、路线、enabled/disabled、blocked reason、synthetic 与是否 biological validation）。输出和状态日志分目录；工程与真实数据目录隔离。

- 记录每类细胞/每试次真实 pre/during/post 有效时窗，刺激/刺激后阶段、spike、Vm、g_fast/g_K/g_tonic、候选慢状态、输入事件、必要时 IO/PC/丘脑。记录能力不足时 null+reason。
- rate=N_spikes/T_valid（秒），群体平均以单细胞率或正确归一化；无有效观察窗→null，合法窗内无spike→0 Hz。
- ISI-CV=sd(ISI)/mean(ISI)（声明 SD 口径）；CV2=mean[2|ISI_next−ISI_prev|/(ISI_next+ISI_prev)]；不足最小 ISI 数、窗口内非平稳及跨 artifact mask 处理，缺数据不填0。
- spike locking vector strength=|mean(exp(iφ))|，phase reference 明确 train/pulse/实际 envelope；无 spike、分辨率不足或不适用时 null/unsupported，禁止粗 dt 生成载波锁相。后续真实数据用预注册试次相位打乱检验。
- onset、burst、pause、rebound、恢复采用明确时间窗和判据；burst/pause 的阈值待项目数据，工程 fixture 明确人工标准，不能套用皮层阈值。未恢复用 censored，不将观察窗长度当 tau；AHP、AP 形态、真实Ca 在 LIF 中 unsupported，I–F/rheobase 只能标模拟值。
- 实验统计预留动物级分层/混合模型接口，动物→细胞→试次；禁止把 NEST 细胞或合成 trials 数当真实动物 N。真实数据用于拟合和独立验证的分组单位是动物及校准/记录批次，不泄漏同动物。没有动物时只报工程重复性、误差/敏感性，不输出疾病显著性或虚拟实验 p 值。

---

## 8. Phase 7：测试和校验（必须运行可运行的部分，不要假设当前环境）

使用项目已有测试框架，若支持 pytest 则添加等效测试；避免为任务擅自装依赖。用 synthetic fixtures 验证逻辑，不把模拟压力/温度标为真实标定。参考测试矩阵：

| 组 | 测试及必要验收 |
|---|---|
| A. 兼容回归 | import 无副作用；旧签名、序列化、数值语义；原配置不变，同 seed、同输入的旧 TUS signed current 数据；off 和全部新机制 disabled 的非刺激基线保持一致。在旧精度先规定容差；不因方便扩大误差。 |
| B. 单位/曝光 | PRF×PW 矩形 DC、时间转换、边沿、单 train 300/150ms nominal 检查；NaN/Inf/负压幅值定义错误、非法 DC、负电导、非正 tau、未知单位 hard fail；mV/label 不能生成 Pa 或 I。5s interval ambiguity 不自动重复。 |
| C. 动力学核 | 解析阶跃及关闭恢复与指数精确解比对；g>=0、状态区间、总电导、随 V−E 变号；合成分流抑制示例验证增加 g 不必超极化；慢级联保持 post、跨 train 历史及状态初始化；tau/dt 收敛、数值稳定；不同细胞和三群实例无共享可变状态。 |
| D. 后端 | 参考单细胞与适配器对比，固定电导膜时间常数 C/(sum g)、稳态 V 的解析结果；check receptor/reversal 正确，保留旧 synapse；在线动态电导与事件近似误差；无真电导能力则报告 blocked，不能宣称完成集成。 |
| E. 模式及权限 | off 无增量；legacy 明示 surrogate；hypothesis 缺 opt-in/参数时报错；calibrated 在当前无实测数据必 blocked；无资料 null 不能当0；物理校准与细胞授权分离；测试 mock 不进入生产。 |
| F. 响应面准入 | 同类/基因型/状态/脑区匹配；单参数点、多重复同点、缺独立动物/校准/温度/证据ID失败；只在实际联合域内查询；组件 min/max 内但联合域外失败；跨类型、跨脑区/物种、synthetic、未独立验证失败；可辨识性不足则 F blocked，即使 rate R 有拟合。用隔离的算法 fixture 验证支持域逻辑，无真实预测。 |
| G. 时间及指标 | 真实脉冲积分、非整步边界、分辨率不足禁止 phase-lock，粗步长只报允许的级别；预/during/post 无交叉错配；无spike 与无观察区分；CV2/ISI-CV 不足、恢复删失、LIF AHP null；synthetic 手工 spike 序列解析验证。 |
| H. 五路线 | 每路和每机制独立开关；sham 不改声学驱动与基础网络之外的变量；active auditory-sham 可有感觉输入却无目标 direct；sensory 只改变输入对象，而不是 DN signed current；off-focus/thermal 缺真实场/热数据 blocked。 |
| I. 机制交换 | 对 DD/DU 的输入 manifest 与实际 delivery 哈希相同，UD/UU 同样；DD/UD、DU/UU 内在 config 各自相同；初始状态、RNG、连接与窗口一致；toy additive Y 的交互项为0，toy 含交互例非0；replay/闭环标签及消融对照；不会无意调整所有其它输入。 |
| J. 复现 | run manifest 可追溯至版本、seed、输入和模式；测试数据不可向真实目录写入；重复运行可比；无隐藏 fallback 以及数据 leakage。 |

建议测试名取实际框架命名规范：
`test_legacy_api_signature`、`test_zero_exposure_baseline`、`test_uncalibrated_voltage_grid_rejected`、`test_calibrated_mode_no_real_records_rejected`、`test_exponential_state_step`、`test_reversal_sign_nS_mV_pA`、`test_three_independent_state_instances`、`test_phase_locking_resolution_guard`、`test_out_of_joint_support_rejected`、`test_sensory_input_not_current`、`test_counterfactual_exchange_invariants`、`test_output_null_metrics` 等。命名为建议，并非已有代码。

### 8.1 当前最低可交付的工程实验

E0：off 与既有不刺激基线；E1：legacy 旧电流，保持原行为；E2：用单位阶跃无量纲 M 验证单个 fast/K/tonic 的激活和恢复；E3：分别打开/关闭三个电导与独立 sensory，人工不同基线状态和输入时序；E4：synthetic replay 的 DD/UD/DU/UU 与交互公式的可复现性；E5：未标定物理/细胞查询正确 blocked。

绘图/输出可以展示合成轨迹与状态变量，清晰标 `synthetic engineering verification`；不得展示“超声剂量 vs 治疗改善”的伪真实曲线。无实际后端或运行环境则列出 skipped/blocked 及精确原因，而不是更改测试以通过。合成 g/tau 示例的唯一目的为检查方程和软件。

### 8.2 未来独立生物验证（现在不执行，不伪造通过）

1. 同一探头/驱动链校准 P+/PNP、波形、自由场、后骨、个体3D配准及热验证；记录不确定度和独立校准批次。
2. WT 三类小鼠 LCN 真实身份鉴定；多独立声学条件和动物，pre/during/post、基线 I–F/Rin、I–V、阻断电流、CV2/locking 等；选定 SCA 基因型/阶段后另做病理基线。
3. 五路线与主动 sham、听觉/体感、温升匹配，以及适当的局部/投射/胶质/通道干预，独立识别机制。不得把异脑区的同频率参数直接移植。例如 Yu 2021 DOI 10.1038/s41467-021-22743-7 与 Sherman 2024 DOI 10.1088/1741-2552/ad731c 约束 PRF 假设；Asan 2021 DOI 10.1016/j.brs.2021.03.004 约束 PC 时间结构；Zhu 2023 DOI 10.1073/pnas.2300291120 为 Piezo1 代理；Sorum 2021 DOI 10.1073/pnas.2006980118 为 K 通道代理；Oh 2019 DOI 10.1016/j.cub.2019.08.021 和 Mishima 2024 DOI 10.3389/fncel.2024.1361242 是不同胶质机制；Najac/Raman 2015 DOI 10.1523/JNEUROSCI.3583-14.2015 支持 NO 不同突触动力学，均不是当前 LCN 直接 TUS 参数授权。
4. 按动物/校准及实验批次分割训练、验证与测试（不可同只动物的不同细胞跨集合），统计功效基于 pilot 与动物间方差；同类真实数据内联合域插值验证、时序和干预匹配。仅均率拟合不足以鉴定机制；使用 posterior predictive checks、基础状态及相位、突触/电导观测，并报告可辨识性和区间，保留竞争模型。
5. 预注册实际验收误差与生理有效性标准；独立验证通过才逐模块授权，不自动打开所有通道，不把电生理响应等同治疗效益。

---

## 9. 实施阶段与完成定义（DoD）

| 阶段 | 本次应做 | 禁止宣称 |
|---|---|---|
| Phase 0 | 真实仓库、调用链、单位/基线及后端审计 | 已看到未获得的文件 |
| Phase 1 | 兼容层、类型和 state registry、权限及 provenance | 原 signed current 属于真实机械电流 |
| Phase 2 | nominal/relative 导入、声校准 schema、统一脉冲时序 | 真实 Pa、温升、焦域已经得到 |
| Phase 3 | 3类独立结构、数学核、synthetic 验证、后端能力校验 | 细胞特异电导数值机制已标定 |
| Phase 4 | 配置模板、数据校验和未来响应面 gate | 存在真实试次/拟合结果 |
| Phase 5 | route、replay、机制交换和分路开关的工程测试 | 已证明 SCA 病理或真实因果 |
| Phase 6 | 元数据、指标能力、可追踪输出 | LIF 还原完整 AP/AHP 或真实 Ca |
| Phase 7 | 实际可运行的回归/单元/集成验证与如实报告 | 工程测试=生物验证 |

### 9.1 验收标准（本次）

- 原项目可在既有环境使用，无无关配置改变；legacy 数值与接口回归已有基线，新的 off 模式没有额外刺激作用。
- 三类状态、参数、支持域及 provenance 独立，未知量 null，合成用显式配置，真实模式缺数据时必失败且给原因。
- 真正的电导方程或已验证 reference integrator 与适配器；如果无法接入原后端，明确写出所阻塞的符号和依赖，以参考实现作为部分完成，严禁以旧电流混充。
- 合法时序、多机制、route、replay/DD 实验及指标逻辑按测试覆盖；未运行测试必须标清，不要求凭空完成生物实验。
- 代码可读、模块低耦合、类型与单位明确、可重现；随项目风格编写 docstrings、解释公式和来源、局部注释，避免不必要依赖和无关改动。
- 若需提交代码，遵从仓库规则，不擅自 commit/push 或更改用户现有修改；输出 git diff/变更清单和运行命令。

### 9.2 最终交付（请 Codex 实际完成并报告）

1. 仓库审计与迁移映射文档（含实际路径/行号、旧接口和能力差异）。
2. 实际改动的源码、配置模板、合成案例、空数据 schema 及验证器；对不存在的目标先容器化接口或标 blocked，勿虚构实际实现。
3. 单元测试、回归、集成测试及本次真实运行日志；列出 pass/fail/skip/blocked，不可仅根据代码推断“测试通过”。
4. 真实运行的最小工程示例、参数和配置清单、结果 manifest、合成分析图/表（可运行才交付）。
5. 文档说明旧接口如何用、新接口如何用、真实数据如何导入、授权如何逐层升级、如何复现；输出实际命令，不引用未存在的 CLI。
6. 最终摘要以表格列：模块、原状、已实现工程、尚待实验、测试状态、关键文件和证据等级。显式区分 **已实现／部分实现／后端阻塞／真实数据阻塞／假设专用**。
7. 不以计划代替已完成实现；若真实工程不在当前 workspace，报告缺失 **并停在 Phase 0**，待用户提供仓库后继续。

核心目标：建立一个目前可严格验证软件正确性、未来能够通过真实实验校准相互竞争机制的 TUS 多尺度传递模型，而非通过任意参数让模型得出预设的双向调控或疗效结果。
