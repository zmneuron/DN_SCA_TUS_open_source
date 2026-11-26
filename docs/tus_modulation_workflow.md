# 当前超声调控工作流

## 1. 科学边界

当前网络没有在 NEST 内直接求解声孔效应、膜空化、机械敏感通道或组织声传播。项目采用两级近似：

1. 根据 HDF5 中的真实细胞空间坐标计算椭球形局部声压。
2. 将局部声压通过单细胞 SONIC/NICE 标定或离线查找表转换为 NEST `I_stim` 等效电流。

因此当前结果表示“PC 靶向超声 surrogate 对网络的预测效应”，不能直接解释为临床安全性、真实组织剂量或已确认的治疗效果。

## 2. 当前可用路线

### 路线 A：健康网络纯刺激

- 模型：`mainline.healthy_tus`
- 对照：`mainline.normal`
- 网络：现有 V1 正常 PC–DN–IO 网络。
- 直接靶点：Purkinje cell。
- 模型模式：`sonic_surrogate / pc_dominant`。
- 固定参数：500 kHz、60 kPa、PRF 700 Hz、占空比 0.3、刺激窗口 800–1200 ms。
- 用途：检验健康网络在 PC 等效超声电流下的变化。

### 路线 B：SCA 加超声及校准 overlay

- 模型：`mainline.sca_tus_overlay`
- 基础网络：`mainline.sca`。
- 直接靶点：Purkinje cell。
- 模型模式：`sonic_biophysical_lookup / pc_bidirectional_lookup`。
- 固定参数：500 kHz、200 kPa、PRF 1000 Hz、占空比 0.9、刺激窗口 800–1200 ms。
- 查找表禁止外推，默认禁止注入只有候选证据的抑制电流。
- 同时修改 PC→DN 权重和 DN_I tonic input，因此结果是“超声加网络校准 overlay”的组合效应，不能作为纯 TUS 因果效应。

### 路线 C：stim-only 和 DN direct 扩展

- `stim_only.dn25`、`stim_only.dn26` 用于构造不含治疗状态 overlay 的 SCA 与 PC 靶向刺激配对实验，目前仍是 candidate。
- DN27–DN30 等 direct-DN 路线属于 proxy，只用于假说生成，不能作为真实 DN 超声机制或治疗窗口。
- 正常 V2 当前尚未传播到任何 TUS 分支。

## 3. 一次超声网络仿真的实际步骤

1. **选择模型和对照**：健康刺激必须与正常基线配对；SCA 纯刺激应使用 stim-only 路线，不能直接把 overlay 结果称为纯超声效应。
2. **读取 registry 参数**：CLI 根据模型 ID 读取 scaffold、参数文件、声压、载频、PRF、占空比和刺激窗口。
3. **建立可追踪运行目录**：复制 scaffold，写入 `resolved_config.yaml`、`worker_config.json`、随机种子和输入文件 hash。
4. **构建基础 NEST 网络**：加载 BSB scaffold，应用正常/SCA 参数；overlay 路线在此额外应用突触权重和 tonic-input overrides。
5. **映射细胞 GID**：根据 NEST 模型签名识别 PC、DN_E、DN_I 和 IO，并校验数量。
6. **读取真实空间坐标**：从 HDF5 placement 读取每个细胞坐标，严格校验 placement 与 GID 一一对应。
7. **确定焦点**：PC 靶向模式默认以 PC 空间分布为目标；当前实现对 PC 使用外侧皮层边缘的自动焦点，也可由配置指定手动焦点。
8. **计算局部声压**：使用横向和轴向 FWHM 定义椭球声场，为每个细胞计算局部压力；低于 `nice_p_thresh_kpa` 的细胞不连接刺激波形。
9. **压力分箱**：按 `pressure_bin_step_kpa` 对有效细胞分组，减少 step-current generator 数量。
10. **声压转换为等效电流**：健康路线使用 surrogate profile；lookup 路线根据压力、载频、PRF、占空比、持续时间和 sonophore 半径选择离线 PC 响应，并拒绝超出查找表范围的请求。
11. **生成脉冲波形**：根据 PRF 和占空比计算 pulse-on/pulse-off 时间，量化到 NEST 0.1 ms 时间步。
12. **注入目标细胞**：通过 `step_current_generator` 将波形接入增强 EGLIF 模型的 `I_stim`/`I_tus_sonic` 通道；PC 靶向模式下 DN 和 IO 不接收直接超声电流，它们只通过网络连接间接响应。
13. **运行三个时间窗**：刺激前 0–800 ms、刺激期 800–1200 ms、刺激后 1200–1500 ms。
14. **保存结果和审计信息**：H5 保存 spikes、膜电位/电流记录，以及焦点、局部压力、受刺激细胞数、电流幅值、lookup row、MI 和水中强度估算等 metadata。
15. **分析配对差异**：至少报告 PC、DN_E、DN_I、IO 的放电率、silent fraction、ISI/CV、burst、pause、PSTH、刺激锁相和刺激后恢复；不能只比较全程平均放电率。

## 4. 当前运行命令

```bash
source scripts/activate_arm64_env.sh

# 正常基线
dnsca run --model mainline.normal --n-runs 10 --output-dir runs/tus_controls

# 健康网络 PC 靶向超声 surrogate
dnsca run --model mainline.healthy_tus --n-runs 10 --output-dir runs/tus_controls

# SCA 基线
dnsca run --model mainline.sca --n-runs 10 --output-dir runs/tus_controls

# SCA + TUS + 网络校准 overlay；不能解释为纯 TUS 效应
dnsca run --model mainline.sca_tus_overlay --n-runs 10 --output-dir runs/tus_controls

dnsca analyze --run-dir <run-directory>
dnsca validate --run-dir <run-directory> --strict
```

当前公开 CLI 尚未提供声压、PRF、占空比和刺激起止时间参数。上述参数来自 `model_registry.yaml` 的固定模型定义；要开展剂量扫描，应先新增显式 CLI 参数和 fail-closed 范围验证，而不是直接修改 legacy 全局配置。

## 5. 正确的对照矩阵

| 问题 | 对照 | 刺激组 | 可解释结论 |
|---|---|---|---|
| 健康网络的纯刺激效应 | `mainline.normal` | `mainline.healthy_tus` | 当前 V1 正常网络中的 PC 靶向 surrogate 效应 |
| SCA 的纯刺激效应 | 同一 SCA 参数和同一 scaffold，不刺激 | stim-only PC 刺激 | 纯刺激方向；candidate 阶段 |
| SCA 组合恢复方案 | `mainline.sca` | `mainline.sca_tus_overlay` | TUS 加参数 overlay 的组合变化 |
| DN 直接超声假说 | 相应 proxy 对照 | DN direct extension | 仅假说生成，不是生物物理验证 |

所有配对实验应使用相同的 seed 列表、scaffold、基础病理参数和分析窗口。除超声变量外，不应同时改变连接权重或 tonic input；若确实改变，必须明确标记为组合干预。

## 6. 下一阶段建议顺序

1. 冻结正常 V2，不立即传播到 SCA/TUS。
2. 为健康 V1 超声路线完成 `n=10` 同种子正常–刺激配对，确认当前分析与 metadata 完整。
3. 为 CLI 增加经过范围验证的 pressure、PRF、duty cycle、stim start/stop 参数。
4. 先做单细胞 PC lookup protocol，再做网络剂量扫描；禁止通过网络终点反向选择单细胞超声电流。
5. 建立健康网络纯刺激的安全门，包括异常 burst、过度抑制、silent fraction、IO 异常和刺激后不能恢复。
6. 正常 V2 的 PC 时序和 microzone 验证完成后，再单独建立 `normal_v2_tus_candidate`，不得直接覆盖现有 TUS 模型。
