# DN-SCA-TUS Model

独立、可审计的齿状核 SCA/TUS 计算模型发布候选。模型固定表述为：

> SWC-informed spatial/connectivity scaffold with NEST enhanced-EGLIF electrophysiology and single-cell-calibrated SONIC/NICE surrogate stimulation.

## 项目导航

本仓库用于内部协作。代码和核心输入随 Git 克隆提供，大型研究数据和历史仿真记录按原路径从私密附件恢复。

| 查找内容 | 入口 |
| --- | --- |
| 从四个条件入口追踪到 BSB/NEST、H5 和指标 | [项目运行逻辑](docs/project-workflow.md) |
| 核心资产、研究数据分组、按需恢复 | [数据索引与下载](data/README.md) |
| 按模型、种子和实际状态查找历史运行 | [历史运行索引](data/run-index.tsv) |
| 最近的模型修订和研究验收 | [阶段索引](research/modeling_revision_status.json) · [正常生理 G2](research/normal_physiology_v2/README.md) |
| 外侧核最终单细胞框架与无动物数据验证 | [执行计划](docs/FINAL_FRAMEWORK_EXECUTION_PLAN.md) · [验证计划](docs/final_model_no_animal_data_validation_plan.md) · [开源数据来源](data/final_model/public_source_cards.json) |
| 服务器自动推送周期、日志和恢复 | [服务器同步说明](docs/server-sync.md) |

## 当前状态

- 四状态主线：Normal、SCA-like、Healthy+TUS、SCA+TUS calibrated overlay。
- DN25–DN26：stim-only 与 DN_I 重建候选。
- DN27–DN30：DN direct TUS proxy，仅用于假说生成。
- DN31–DN59：真实机制准入链；无真实输入时必须 blocked，真实机制 accepted 数为 0。
- 本目录是内部 `v1.0.0-rc1`；由于项目许可证、Purkinje 形态和部分第三方代码许可未解决，尚不可作为公开 release。
- 2026-10-11 的研究索引记录 G1 工程检查通过，G2 正常生理验证仍待独立留出数据，疾病亚型尚待选择。
- 2026-07-11 内部 RC 已通过独立 Conda 解包、38 项测试、四状态真实 `n=1` clean-room、分析和 strict validation；Docker 权威环境与公开许可门仍未完成。

## 十分钟上手

在这台 ARM64 服务器上，先在仓库根目录执行 `source scripts/activate_arm64_env.sh`。在新主机上先安装运行环境并选择匹配架构的 NEST 模块。[环境安装](REPRODUCIBILITY.md) · [端到端示例](docs/project-workflow.md)

```bash
export DNSCA_PACKAGE_ROOT="$PWD"
export PYTHONPATH="$PWD/src"
export HDF5_USE_FILE_LOCKING=FALSE

python -m dn_sca_tus models
python -m dn_sca_tus assets verify
python -m dn_sca_tus doctor
python -m dn_sca_tus run --condition normal --dry-run --output-dir runs
```

安装后可使用 `dnsca` 替代 `python -m dn_sca_tus`。

当前超声调控的模型路线、参数链、运行步骤和对照边界见 `docs/tus_modulation_workflow.md`。

深部齿状核 k-Wave 声场、三类DN独立响应、双向协议和candidate晋级状态见 `docs/dn_tus_candidate_workflow.md`。截至 2026-07-16，该链路工程接口已建立，但真实解剖输入和三类DN直接超声电生理仍缺失，因此candidate保持未注册。

2026-07-24 已冻结真实机制预注册起点，并新增 fail-closed 的
`evidence-pack v2` 导入与 DN54 桥接。接口只验证真实数据合同、原始
trace、动物级 split、许可证和 hash，不会把模板或 proxy 计作真实证据：

```bash
dnsca research verify-dn-tus-freeze \
  --manifest research/dn_tus_preregistration_20260724/freeze_manifest.json
dnsca research import-dn-tus-data \
  --manifest /path/to/real_manifest.json \
  --output-dir research/imported/<pack_id>
```

真实 `n=1` 运行需要 NEST 3.9.0、BSB 7.3.1、BSB-NEST 7.3.1，以及通过 `scripts/build_nest_module.py` 构建的 `cerebmodule.so`：

```bash
dnsca run --condition normal --n-runs 1 --seed-base 26040800 --output-dir runs
dnsca analyze --run-dir runs/<run_id>
dnsca validate --run-dir runs/<run_id> --strict
```

DN59 只接受真实 runner 或 validated high-fidelity 输出：

```bash
dnsca extension run dn59 \
  --input real_runner_raw_output.csv \
  --output-dir runs/dn59
```

## 目录边界

- `src/`：模型 API 与 CLI。
- `legacy_runtime/`：保持已验证仿真行为的私有后端，不作为推荐编程接口。
- `assets/`：由 hash 清单锁定的 scaffold、形态、标定和小型参考证据。
- `models/`：版本化模型配置和证据等级。
- `dist/`：内部离线包；不纳入源码仓库。

完整边界见 `MODEL_CARD.md`、`DATA_CARD.md`、`LIMITATIONS.md` 与 `THIRD_PARTY.yml`。
