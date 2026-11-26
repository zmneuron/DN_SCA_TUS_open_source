# 正常齿状核模型资料查阅与复现决策包

## 研究边界

本包只研究啮齿动物正常齿状核核心回路：PC–DN_E–DN_I–IO–苔藓纤维。
不使用 SCA 参数，不讨论超声调控，不生成治疗或疾病机制结论。

## 当前结论

当前模型最迫切的问题是正常态**可识别性和验收指标不足**，而不是继续调整
群体平均放电率。当前 `frozen_parameters.json` 中的电流可以让网络输出落入目标区间，
但统一单细胞协议显示它们与 DBBS `dcn_p/dcn_i` EGLIF 参数的基线行为存在显著差异。
这不是直接的生物学否定，而是要求先补齐单细胞和时序验证。

优先级为：

1. 正常态分析基准（I–F、ISI/CV、burst、pause、rebound、同步和跨种子分布）。
2. DN_E/DN_I 细胞级校准和类别分离。
3. PC暂停/同步传递与 PC–DN 短时突触动力学。
4. IO、苔藓纤维和局部连接统计审计。
5. 异质性、空间结构和多区室参考模型。

## 文件索引

- `current_model_fact_sheet.md`：当前正常模型的结构、参数来源和代理边界。
- `literature/literature_inventory.csv`：43篇 PubMed 文献，26篇标为首要证据来源。
- `literature/citation_verification.csv`：43个 DOI 与 CrossRef 标题核验通过。
- `literature/opensource_model_inventory.csv`：12个开源模型/代码候选。
- `evidence_gap_matrix.csv`：当前实现与文献/代码证据的逐项差距。
- `normal_model_optimization_priorities.md`：P0–P3优化优先级。
- `normal_baseline_benchmark_spec.md`：后续实现必须遵守的正常态验收协议。
- `reproduction/`：复现脚本、参数、结果、日志和 Python 图件。

## 复现命令

候选仓库被克隆到临时目录后，执行：

```bash
source scripts/activate_arm64_env.sh
python research/normal_dentate_decision_package_20260715/scripts/build_decision_package.py
python research/normal_dentate_decision_package_20260715/reproduction/scripts/run_reproductions.py \
  --cerebellar-models-repo /tmp/dn_review_repos/cerebellar-models \
  --cereb-nest-repo /tmp/dn_review_repos/cereb-nest \
  --modeldb-repo /tmp/dn_review_repos/modeldb-136175 \
  --output-dir research/normal_dentate_decision_package_20260715/reproduction
```

## 复现状态

- `dbbs-lab/cerebellar-models`：完成静态 DN 配置比较和 dcn_p/dcn_i 单细胞协议复现。
- `dbbs-lab/cereb-nest`：原始 `Check_Models.py` 在当前 NEST 3.9 中因旧模型名/API不兼容而失败；其 EGLIF 细胞协议通过当前兼容模块完成。
- `ModelDBRepository/136175`：源代码、GENESIS 协议和参数已审计；由于环境没有 GENESIS，精确多区室运行明确标记为 blocked。
- `harisorgn/dcn`：Julia 0.6 源代码和详细/简化模型入口已审计；当前环境没有 Julia，精确运行列为后续可选复现。

## 资料检索说明

PubMed 用于建立去重后的核心文献表；CrossRef/DOI 用于引用核验；OpenAlex、GitHub、
ModelDB和 Open Source Brain 用于代码候选发现。综述、非啮齿动物研究和完整皮层模型
只作为背景或长期路线，不直接覆盖当前正常齿状核参数。
