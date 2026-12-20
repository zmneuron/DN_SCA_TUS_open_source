# 条件预测与算法文件角色的第二轮复核

固定提交为 `ce8112409475bbaaa57b04b1d21d4ae08442c7f3`。旧计划由首轮只读存档 `2d1ac473c8cb4654a9c39eecf233f2d10b594cde` 的代码在独立进程新建，未改写计划和校验函数。样本及标为 `animal` 的记录全部是临时目录内自建的合成材料，网络仿真次数为 0。本文的模块简称均位于 `src/dn_sca_tus/full_network/`。

**结论**　首轮六例直接重用与一例模拟外部交接的重用，七例均在新计划冻结前被拒绝，未打开样本文件，未建立台账。新版应答封装不再读取文件。旧版台账中的已登记留出角色冲突也在下一步受保护操作前被拦截。余下最值得处理的两项分别是开发期禁用的 D_TUS 数据仍可充当算法文件，以及未发包的正常旧计划会因预处理版本改变而在零数据读取时耗掉一次发包机会。

## 新旧判据与观察

| 情形 | 首轮行为或旧版判据 | ce811240 的实际处置 |
|---|---|---|
| 代码、模型、参数各自等于 held 的结局导出文件或登记原件摘要 | 三类摘要仅检查格式，可走完评分 | 6/6 在 `conditional.py` 第 153 行拒绝。0 受保护文件打开，0 台账创建 |
| 参数等于 final 结局导出摘要，模拟 animal 双组且交接清单匹配 | 旧版可接受 | 1/1 同处拒绝，早于第 175 行交接检查。清单匹配不改变判定 |
| 其他留出身份 | 仅检查局部角色 | final 特征原件摘要转为大写，分别登记为检测器、预处理、代码、参数和模型，五例均拒绝。普通预测使用 final 结局作模型或预处理摘要也拒绝 |
| 给应答封装传入路径或错误算法材料 | 路径由封装读取后才比较摘要 | `conditional.py` 第 351–365 行只接受四项不可变字节。四个角色各测一次 Path、路径字符串、bytearray、内容不符的 bytes，再测整套旧路径，共 17 次拒绝。被监测的算法文件和样本文件均未打开 |
| 仅摘要、跨组匿名预测 | 旧标签为 `conditional_on_independent_measurements` | 新标签为 `conditional_on_joint_anonymous_inputs`。联合名册、逐行独立性未核实、派生关系未核实均明确写入评分回执 |

实现依据包括 `cohort.py` 第 299–308、447、584、601–617 行及 `measurements.py` 第 127–132 行。预处理文件仍须符合协议。新封装只处理调用方提供的字节，外部取得这些字节的过程不属于封装行为。这里没有将外部字节加载计作封装提前读取。只读审计钩子跟踪指定文件的打开事件，没有替换业务函数。

## 最强剩余反例。登记为训练组的 D_TUS 结局可充当参数文件

**复现**　`recheck.py` 第 350–396 行。用正式 CSV 导入器登记两组留出鼠和另一只训练鼠。训练鼠的条件为 D_TUS，样本为完整自发放电 CSV。以 `uses=fit` 显式提交该样本，得到 `D_TUS outcomes forbidden during prospective development`。同一份合成记录的字节在内存中生成，改用其登记摘要作为 `parameters_sha256` 并提交 `uses=()`。模拟外部清单匹配，冻结、签发、字节应答、封存和两组揭盲均成功。将训练鼠条件改为 D_sham 时，显式训练授权正常。见 `cases/registered_train_D_TUS/full-animals.csv`、`full-samples.csv`、`train-spikes.csv` 及 `cases/results.json` 的 `registered_nonholdout_roles`。

**解释**　`cohort.py` 第 190–204 行对显式开发操作禁用 D_TUS。第 299–308 行的算法文件排重集合只收录两个留出组。训练组 D_TUS 已登记且受开发限制，却不在这个集合内。本例未重用任何留出结局，`registered_holdout_overlap_checked=true` 在其限定范围内成立。统一提交零预测，未证明算法使用了该样本，更不能由此推断真实研究泄漏。

**修正与验收**　在保留留出查重的基础上，另行排除已登记且前瞻开发禁用的 D_TUS 结局导出和原件摘要。新计划、旧计划复核及普通预测使用一致的禁用规则。验收应在发包前拒绝本例，保留合规 D_sham 训练来源，继续将派生关系和真实执行标记为未核实。

## 旧版真实台账的八项迁移测试

`recheck.py` 第 132–166、196–245 行分别建账和复核。每阶段一份参数冲突计划和一份无冲突对照，普通预测改用模型冲突。旧版冲突计划的应答仅构造旧协议所需的声明，不把任何受保护材料交给旧版应答封装。

| 升级时点 | 有冲突 | 无冲突 |
|---|---|---|
| 计划已固定，尚未签发 | 读取样本和写入 `inputs.opened.json` 前拒绝 | 预处理版本失配，读取样本前已写入 opened、failed，重试遭拒 |
| 已签发，尚未提交 | 写入 `inputs.submitted.json` 前拒绝 | 接受提交，按联合名册封存 |
| 条件预测已封存，尚未揭盲 | 写入 `held_out.opened.json` 前拒绝 | 接受揭盲，使用新版联合标签 |
| 普通预测已封存，尚未揭盲 | 写入 `held_out.opened.json` 前拒绝 | 接受揭盲，保留未声明条件输入标签 |

**原因与验收**　`conditional.py` 第 206–217、278、395、455 行在旧计划的各个入口复查角色。无冲突的旧版预处理摘要受 `clamp.py` 第 61–70 行记录的源码绑定影响。本次变化的文件为 cohort.py、conditional.py、measurements.py。新版第 290 行先消耗发包许可，第 297 行才发现摘要不相符，第 346–348 行写入失败。拒绝版本失配符合预期，但会将未读取数据的兼容性失败记为已尝试访问。建议把与文件内容无关的预处理版本预检移至写入许可之前，保留版本不符时的拒绝及审计记录。验证旧计划无样本读取、无发包、无访问消耗，任何已开始读取数据的失败仍耗用一次许可。

## 联合发包和仅摘要对照

- 模拟外部清单缺失或摘要错误均在冻结时拒绝。匹配清单正常通过，返回 `external_inventory_matched`，同时保留 `verified_origin=null` 和 `independent_origin_verified=false`。
- 人为令合成 EPSC 峰值携带目标数值，仍可得到两组 MAE 均为 0。两组明确为 `summary_only`，`derived_input_lineage_verified=false` 和 `algorithm_execution_verified=false`。该例检验声明边界，不能证明预测能力。
- 固定 held 输入 80 MΩ，仅将 final 输入从 80 改为 160 MΩ，按全包均值除以 20 的规则，held 预测由 4 变为 6 Hz。新版正确记录 `feature_roster=joint_across_registered_splits` 和 `row_independence_verified=false`。没有使用 final 结局。所有试验均未获得动物或生物学验证。

## 复核材料

工作目录为 `/tmp/dn_input_roles13_recheck.7XRF0S65`。两次运行的稳定摘要逐字节相同，位于 `cases/results.json` 和 `repeat/results.json`。新版本 41 个文件与目标 Git 对象逐字节一致，旧版 38 个文件与首轮存档一致。脚本不需要网络、真实资料或仿真。复核时使用新的输出名称。

```bash
cd /tmp/dn_input_roles13_recheck.7XRF0S65
sha256sum --check --quiet SHA256SUMS
bash verify_sources.sh
export PYTHONDONTWRITEBYTECODE=1
name="recheck-$(date +%s%N)"
/root/.cache/dn-sca-tus-arm64/bin/python -B -I recheck.py create_legacy "$name"
/root/.cache/dn-sca-tus-arm64/bin/python -B -I recheck.py check_current "$name"
cmp cases/results.json "$name/results.json"
```
