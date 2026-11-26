# 独立验证报告：真实齿状核机械性双向超声模型

**审计日期：** 2026年7月17日  
**审计角色：** 独立验证者；未参与参数拟合，未修改机制、协议或 runner。  
**总体结论：** 当前 `research.normal_v2_dn_tus_mechanistic` 已是可运行的电导型研究模型，并在配对 `n=1` 中观察到研究级增强、慢性 GABA 抑制及双相后抑制；但它尚不是真实生物数据完成验证的正式模型，`mainline.normal_v2_dn_tus_candidate` 必须继续阻塞。

## 1. Normal V2 冻结审计

通过。当前文件哈希与冻结门及运行 provenance 一致：

- scaffold：`a9278cba20d120111c9caa5badb98257f9e3b899da37d92482e6218a52f66b6d`
- normal V2 配置：`f1e4ad9bc228985efa35425da51b0a2c2b214ba75a12bd921468eefcd426363e`
- normal V2 参数：`c818cff72990a022f19215ad3536e780de73a3973f13b269c88ca8492938910e`
- normal V2 benchmarks：`d1b29ee0c1818c6a1cbe6a03371999a1a70ef4e19467c8726054919373fd4700`

机械模型只在运行副本中替换三类 DN 神经元模型，没有发现 canonical scaffold 或 normal V2 参数被修改。

## 2. Registry 审计

通过 fail-closed 要求：

- 存在 `research.normal_v2_dn_tus_mechanistic`，证据等级为 `hypothesis_only`。
- 不存在 `mainline.normal_v2_dn_tus_candidate`。
- canonical 指针未改变。
- 精确说明：registry 仍保留先前的 `research.normal_v2_dn_tus_hypothesis`，并且存在非超声的 `mainline.normal_v2_candidate`；因此“只有 mechanistic 条目”若按字面理解并不成立，但关键要求——没有正式 DN-TUS candidate——成立。

## 3. 协议与证据边界

协议约束通过：

- v2 协议拒绝 `I_stim`、`phenomenological_i_stim`、任意 current override 和 cell-type gain。
- 三类 DN 必须使用不同 asset ID 和不同 parameter-family ID；共享参数族会失败。
- 声场、通道、机制和感觉资产均进行 SHA-256 校验。
- 请求点必须位于六维证据凸包；凸包外请求 fail closed。
- formal 模式不能使用当前 `hypothesis_only` 资产。

## 4. 两类差异响应机制

### 同一声场，不同神经元

三类 DN 使用同一协议声场引用，但具有独立参数资产。低剂量增强协议的快速电导峰值不同：

- DN_E：约 `0.267 nS`
- DN_I_local：约 `0.117 nS`
- DN_I_NO：约 `0.100 nS`

因此当前实现确实表达了“同一物理刺激，由于细胞参数族不同而产生不同响应”。不过三类资产均是 `hypothesis_only`，三类 Tier-A 直接超声数据点均为 0，差异目前是机制先验，不是 DN 亚型实验标定结果。

### 同一神经元，不同超声参数

当前实现可使同一 DN_E 在不同离散协议中切换响应：低剂量短 train 以快速兴奋电导为主；中等协议激活快速兴奋和 K/AHP，形成刺激期增强与刺激后抑制；高剂量长 train 可累积慢性 tonic-GABA。

但存在两项重要限制：

1. 电导幅度公式目前显式使用压力和占空比；载频、PRF、脉宽和 train 时长主要用于凸包门、刺激窗口与机制选择，尚不是由 DN 亚型真实数据拟合出的完整六维连续响应面。
2. `build_mechanistic_runtime_plan` 仍暴露 `pressure_kpa_by_cell_type` 可选接口。正式协议引用同一声场，但该 API 本身没有严格禁止在同一空间位置人为给不同细胞类型不同压力。因此“同位置同压力”仍需更强的运行时合同才能达到正式门标准。

## 5. 配对 n=1 结果

所有对比使用相同 seed base `26071700`。必须使用 all-off 配对差值，因为 all-off 条件本身存在明显 pre/during/post 非平稳变化，原始窗口内差值不能直接解释为超声因果效应。

DN_E 的配对效应为：

- 直接增强 during：`+3.076 Hz`
- sensory-only during：`+5.796 Hz`
- combined during：`+11.253 Hz`
- 局部 DN_I 募集 during：`+6.776 Hz`，没有抑制 DN_E，当前机制失败
- tonic-GABA direct during：`−2.972 Hz`，研究级方向符合抑制
- biphasic direct during：`+11.236 Hz`
- biphasic direct post：`−2.211 Hz`

结论：直接快速增强、慢性 GABA 抑制、兴奋后 AHP 双相效应在 `n=1` 的方向上成立；局部 DN_I 募集没有形成 DN_E 抑制。sensory-only 效应大于 direct-only，说明听觉/感觉混杂尚未排除，不能宣称主要效应来自直接 DN 机械转导。

## 6. Readiness 真实性

当前 readiness 报告是诚实的 fail-closed 状态：

- `formal_candidate_ready=false`
- normal V2 frozen gate 通过
- 正式三维声场未通过
- 三类 DN Tier-A 数据均未通过
- formal enhancement/suppression 未通过
- sensory、off-focus、机制消融未通过
- paired `n=10` 未运行
- DN54–DN59 门未通过

严格验证命令返回退出码 `1` 是预期行为，不是软件故障。

## 7. 聚焦测试

运行：

```bash
.venv/bin/python -m pytest -q \
  tests/unit/test_registry.py \
  tests/unit/test_dn_tus_mechanisms.py \
  tests/unit/test_dn_tus_mechanistic_stimulation.py \
  tests/unit/test_dn_tus_mechanistic_runtime.py \
  tests/unit/test_legacy_mechanistic_tus_runtime.py \
  tests/unit/test_dn_tus_mechanistic_validation.py
```

结果：`57 passed, 0 failed`，耗时 `1.16 s`。

## 最终判定

- **软件模型：通过。** 电导通道、感觉分支、协议约束和 fail-closed readiness 可运行。
- **研究级双向性：有限通过。** 配对 `n=1` 支持快速增强、tonic-GABA 抑制和双相后抑制的方向。
- **局部抑制机制：未通过。** DN_I_local 募集没有在当前 `n=1` 中压低 DN_E。
- **真实生物验证：未通过。** 三类 DN 直接数据、正式声场、感觉/离焦控制、机制消融和配对 `n=10` 均未完成。
- **正式 candidate：禁止创建。** 当前只能作为 `hypothesis_only` 研究模型使用。
