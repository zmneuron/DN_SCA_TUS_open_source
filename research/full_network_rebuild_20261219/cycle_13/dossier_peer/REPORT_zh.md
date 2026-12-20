# 亚型约束正式 CSV 入口的独立复核

**结论**　提交 `95470755ace4da969eff6d593588e892b03bad81` 已修复五项本征测量的词表冲突。按 `research/full_network_rebuild_20261219/cycle_13/dossier_protocol.md` 独立生成合成元数据，七项测量均通过 `load_registry → load_subtype_intake → SpikePolicy.validate_roster`。同一登记表的主例计为 **7 行测量、5 份样本、2 个登记单元、1 只训练动物、1 个留出编号**。年龄、阶段和病型留空。仅复核元数据，不涉及真实记录、实测数值、病型指定、拟合或仿真。

## 已通过的检查

- 11 个正例通过。三项被动量共享一份样本，阈值和 F–I 各一份。三种协议的单元名经大小写及全角规范化后计为同一单元。EPSC 与 IPSC 分属两份独立来源，登记在另一个共同单元。第二只动物即使使用相同局部编号，仍另计一个单元。
- 80 个明确错配全部被拒绝，其中正式 CSV 导入器拒绝 6 项，资料审查拒绝 73 项，留出名册拒绝 1 项。覆盖每项错误单位、约束、模态、来源、归属与重复行，另含受体双向调换、共享原件、身份不明、混用训练和留出、混合制备及结局替代等。中性模板仍为 pending。被动摘要使用 tau 对应 time_constant。另有 4 项接口拒绝，包括把阈值或 F–I 当成被动特征，以及把资料对象或回执当作运行参数。
- 代码位置为 `src/dn_sca_tus/full_network/measurements.py` 第 25–51、77–100、150–165 行与 `disease.py` 第 118–123、160–185、210–235 行。

## 三个影响结论的边界

1. **跨制备的独立验证尚无保证。** 同一套登记、清单和资料中，训练为 terminal_slice，独立留出为 in_vivo。留出策略也设为 in_vivo 时两个接口均通过。策略改为与训练相同的 terminal_slice 时，名册拒绝。同一训练资料内部混合制备会被拒绝。若主张同制备验证，应额外对齐训练方案与留出策略，跨制备预测另行标注。可对照 `verified/cross_prep_two_nominally_valid_protocols/` 与 `verified/cross_prep_with_shared_policy/`。
2. **单元数和归属依赖登记声明。** 只改 F–I 行的单元编号，原件与导出摘要不变，重新登记后计数从 2 增至 3。交换 D_sham 与 H_sham 的 EPSC 来源，或交换两种电流的来源，再令资料行与新 CSV 一致，均能通过。原始合成清单及其摘要保持不变，独立复核能发现矛盾。顶层摘要与定位文件不符、顶层来源仅为另一动物的记录也能通过。不能将该结果解释为已经证实采集身份。
3. **专用标签不足以确认测量方法。** 一份专门反例的登记和清单均用 spike_threshold，来源描述却明确只有被动测量。接口未打开来源，仍接受声明。应由独立审查核对主动发放判据。留出身份失败的占位样本也能通过名册，编号数不能当作可估计动物数。程序保留 `declared_metadata_only`，原件、测量值、生物验证与自动激活均为 false。

以上边界共检查 11 例。10 例在声明层通过，缺少留出记录的 1 例在名册检查时拒绝。未发现符合登记约束的七项词表仍无法互通的反例。

## 复算

正式摘要为 `verified/summary.json`，全记录与拒绝记录为 `verified/all_checks.json`、`verified/failures_preserved.json` 和 `verified/rejected_api.json`。来源核对见 `verified/source_reconciliation.json`。固定来源与预登记均在 `tree/`。两次正式运行的 439 份文件逐字节相同。初查目录 `precheck/`、`cases/` 不计入正式结果。初查两个单边受体调换例先在注册时因重复单元遭拒，随后新增独立单元与双边换位对照，确认成分检查也会拒绝。

```bash
cd /tmp/dn_input_roles13_dossier.pk2JFTBD
sha256sum --check --quiet SHA256SUMS
bash verify_sources.sh
export PYTHONDONTWRITEBYTECODE=1
name="recheck-$(date +%s%N)"
/root/.cache/dn-sca-tus-arm64/bin/python -B -I examine.py "$name"
/root/.cache/dn-sca-tus-arm64/bin/python -B -I verify_payloads.py "$name"
```
