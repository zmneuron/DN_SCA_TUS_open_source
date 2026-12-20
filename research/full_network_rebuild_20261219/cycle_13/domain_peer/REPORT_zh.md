# 同制备预测及独立资料清单的定向复核

目标提交 `d811bc693d41b112778ab8c58954b2613ea5122c`。按 `research/full_network_rebuild_20261219/cycle_13/domain_protocol.md` 制备全新合成记录。使用上轮只读存档 `95470755` 的独立源码副本生成旧计划，未修改任何冻结文件或业务校验函数。以下模块均位于 `src/dn_sca_tus/full_network/`。没有使用真实数据、启动网络或核验实际算法执行。

## 同制备检查

**带 SpikePolicy 且列在 uses 中的跨制备电生理记录均被及时拒绝。** 两个制备方向分别是切片训练、在体留出及反向。每个方向测试自发放电、被动量、阈值、F–I、突触电流、突触事件和摘要，普通及条件预测共 28 次冻结均在建账前拒绝。旧版成功固定的跨制备阈值计划，在新版首次发放输入、提交预测、条件揭盲或普通揭盲时共 8 次拒绝，均未新建相应许可，未打开训练、特征或结局文件。四个新同制备对照及两个已封存旧对照均可评分。未指定用途的其他制备记录可以保留。独立行为记录不会计入电生理数，同一合规记录同时申报 fit 与 preprocess 只计一次。

依据为 `measurements.py` 第 48–52、168–177 行，`conditional.py` 第 176–177、209–223、284、403、463 行，`cohort.py` 第 486–488、596–605 行。

**尚存两种通过路径，范围不同。**

1. **已登记的跨制备记录兼作算法输入。** 新旧普通预测的模型摘要，或新旧条件预测的参数摘要，等于同表中切片训练鼠自发放电 CSV 的实际摘要。留出为在体。uses 只列另一份同制备 F–I 样本。四例均能披露并评分，回执只计 1 份显式开发样本。条件预测应答使用相同的合成内存字节。普通预测只要求模型摘要。`cohort.py` 第 299–314 行仅拦截留出和 D_TUS 来源，`validate_development` 仅遍历 uses。此处有可直接比对的已登记身份，不能证明预测器解析或使用了记录。建议在普通和条件冻结与旧计划复核中，同时检查算法摘要是否对应跨制备的已登记电生理导出或原件。保留无用途的单纯登记记录。证据见 `cases/confirmed_role_overlap.json`。
2. **无测量策略的自由合成结果。** 两份旧计划和一份新计划显式申报跨制备拟合，均可消费手工提供的 Outcome，`declared_ephys_development_samples=null`。这三例没有读取受保护结局文件。`cohort.py` 第 470–475、487–488、597–606 行对 animal 和 public-neighbor 强制要求策略。不能把这三例外推到有测量策略的正式预测。若合成自由评分也要纳入同制备协议，建议要求显式 SpikePolicy 或另行标记未检验制备一致性。

## 来源配对

自写的独立规范 JSON 与 `subtype_inventory_bytes` 返回的字节完全相同。46 次检查包括 42 次预期拒绝，1 次独立构造比对、1 次合规配对及 2 次一致误标。配对函数没有打开测试目录中的任何文件。普通声明入口仍将空表保留为 pending_metadata。

- 固定原清单及独立留存的摘要时，单元改名或合并、所属动物变动、导出与原件交换、成分或采集策略改变、侧别不符或 bilateral、来源定位符不符、增减行、重复键、错误摘要均拒绝。训练与留出制备不同、训练动物缺测量或 D_sham 名册漏掉任一组也会被拒绝。
- 正例为 7 行测量、5 份训练样本、2 个登记单元、1 只训练动物。两只 D_sham 分属两个留出组，3 份自发放电登记中 2 份身份失败或未确认。两只仍在名册，`holdout_animals_estimable=null`。其他条件的留出记录没有被算入 D_sham。
- 保留旧摘要时，两份误标的新清单均失败。若同时采用错误登记或错误同侧声明、重制清单并信任新摘要，F–I 改名单元可令 2 变为 3，原本左侧的记录也能一致标成右侧。程序保留 `independent_origin_verified=false`、`recording_method_verified=false`、`model_fit_verified=false`、`selection_eligible=false` 和 `biological_validation=false`。只能说明所给材料彼此相符。依据为 `subtype_pair.py` 第 17–41、49–68 行。此核验独立于普通和条件预测接口。

## 证据及复算

完整运行保留在 `cases/` 和 `repeat/`。两次的结果摘要、角色核对、预测失败与配对原始记录逐字节相同。输入探查目录 `progress/` 不计入正式结果。旧版计划见 `cases/legacy/index.json`，转换检查见 `cases/legacy/check.json`，新建预测见 `cases/fresh/fresh.json`。配对及失败见 `cases/pair/pair_checks.json` 和 `cases/pair/pair_failures.json`。所有运行使用新输出目录。

```bash
cd /tmp/dn_input_roles13_domain.6sMUkg3L
sha256sum --check --quiet SHA256SUMS
bash verify_sources.sh
name="recheck-$(date +%s%N)"
bash run.sh "$name"
for f in results.json confirmed_role_overlap.json failed_predictions.json fresh/fresh.json legacy/check.json pair/pair_checks.json pair/pair_failures.json; do
    cmp "cases/$f" "$name/$f"
done
```
