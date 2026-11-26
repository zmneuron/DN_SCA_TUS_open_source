# 从模型输入到仿真结果

项目用 SWC 形态约束 BSB 网络的空间放置与连接，再用 NEST 的 enhanced-EGLIF 点神经元计算放电。网络包含 Purkinje 细胞（PC）、齿状核兴奋性和抑制性神经元（DN_E、DN_I）、下橄榄核（IO）及苔藓纤维输入。主线超声刺激使用单细胞标定的等效输入。模型声明、历史试验和当前研究门分别见 [模型卡](../MODEL_CARD.md)、[历史运行索引](../data/run-index.tsv) 和 [研究状态](../research/modeling_revision_status.json)。

## 四个主线入口

| CLI 条件 | 兼容脚本 | 注册模型 | 输入与干预 | 单次输出 |
| --- | --- | --- | --- | --- |
| normal | run_normal.py | mainline.normal | 正常骨架，基础活动 | normal.h5 |
| sca | run_sca.py | mainline.sca | SCA 专用骨架与疾病条件 | sca.h5 |
| healthy-tus | run_tus_on_healthy.py | mainline.healthy_tus | 正常骨架，PC 靶向刺激 | healthy_tus.h5 |
| sca-tus-overlay | run_tus.py | mainline.sca_tus_overlay | SCA 骨架，PC 标定查找表与网络校准覆盖 | sca_tus_overlay.h5 |

四个入口共享 models/mainline/frozen_parameters.json。正常与 SCA 读取各自骨架，刺激组还读取对应的协议和标定文件。比较条件时显式传入同一个 seed-base 才能控制配对种子。四条主线各自默认值依次为 26040800、26041800、26042800、26043800。SCA 骨架与正常骨架存在结构差异，overlay 的效果同时包含刺激和网络校准贡献。[模型注册表](../model_registry.yaml) · [超声刺激的参数与实现](tus_modulation_workflow.md)

## 一次运行怎样执行

1. 四个兼容脚本将条件交给同一个 CLI。CLI 根据条件或显式 model ID 生成 RunSpec，解析种子、重复次数、输出目录和可选刺激协议。[CLI](../src/dn_sca_tus/cli.py)
2. runner 先校验资产 SHA-256，再区分主线后端与扩展。主线在新运行目录中复制输入骨架，修正副本内的组件路径，并把配置覆盖项、输入哈希和所用版本写入运行记录。V2 还会校验细胞类别、参数合同与刺激资产。[模型调度](../src/dn_sca_tus/simulation/runner.py) · [运行记录](../src/dn_sca_tus/manifest.py)
3. runner 在独立进程中启动 legacy_worker。worker 将 worker_config.json 与 TUS_CONFIG 合并，保存实际配置，然后调用 run_tus_simulation()。后端加载 BSB 骨架和 NEST 模块，施加细胞与突触参数，按配置记录脉冲及连续量。dry-run 可以检查调用和配置，真实运行才产生仿真 H5。[worker](../src/dn_sca_tus/simulation/legacy_worker.py) · [仿真后端](../legacy_runtime/run_batch_tus.py)
4. 运行身份包括有效配置、输入、后端代码、模块和软件版本。当前 runner 可以识别已有的相同实验，验证原始 H5 哈希后返回复用指针。旧运行的绝对路径、缺失结果、dry-run 和失败状态都应结合原记录读取。[运行身份](../src/dn_sca_tus/simulation/identity.py)
5. analyze 优先读取 data/repeats 下的 H5，单次运行则读取 data 下的结果，写入 metrics/h5_summary.csv 和 metrics/analysis_summary.json。validate --strict 读取配置、溯源、H5 与指标，为适用的模型输出工程检查、放电范围和科学验证状态。[分析](../src/dn_sca_tus/analysis/core.py) · [验证](../src/dn_sca_tus/validation/core.py)

## 从新克隆运行

服务器已有 ARM64 环境可用以下命令。其他 Linux 主机请按[环境说明](../REPRODUCIBILITY.md)安装兼容版本并编译本机模块。

```bash
source scripts/activate_arm64_env.sh
python -m dn_sca_tus models
python -m dn_sca_tus assets verify
python -m dn_sca_tus doctor

run_base=$(mktemp -d)
python -m dn_sca_tus run --condition normal --n-runs 1 --seed-base 26040800 \
  --output-dir "$run_base" > "$run_base/run.json"
run_dir=$(python -c 'import json,sys; print(json.load(open(sys.argv[1]))["run_dir"])' "$run_base/run.json")
python -m dn_sca_tus analyze --run-dir "$run_dir"
python -m dn_sca_tus validate --run-dir "$run_dir" --strict
```

从已恢复历史数据的工作区重复相同实验时，若返回状态 reused，请使用返回的既有运行目录读取原始 H5。主要交付物按以下路径查找。

| 路径 | 用途 |
| --- | --- |
| resolved_config.yaml、worker_config.json、resolved_legacy_config.json | 请求参数、worker 覆盖项及最终生效配置 |
| software_versions.json、execution_identity.json、provenance.json | 环境版本、运行身份、完成状态以及输入输出哈希 |
| data/input_scaffold.hdf5、data/*.h5、data/repeats/ | 本次使用的骨架、单次或多次仿真记录 |
| logs/simulation.log、worker_result.json、metrics/、validation_report.json | 后端日志、返回状态、分析表与分层验证结果 |

2026-11-26 的独立检出复核使用本机 ARM64 环境。四个主线条件各运行 1 次，均生成 H5 并通过分析与严格软件验证。22 项相关测试通过。各条件的种子、原始 H5 哈希、运行编号和分层验证结果可用下列命令恢复。[校验数据索引](../data/server-updates.json)

```bash
python3 scripts/restore_project_data.py --path outputs/repository-verification-20261126
```

## 当前研究进度

截至项目内最近一次阶段更新（2026-10-11），G1 工程检查已通过。G2 正常生理阶段记录了 64 个固定诊断条件，其中 62 项新运行、2 项复用。合格的独立留出目标为 0，G2 尚未通过，疾病亚型仍待选择。Normal V2 在注册表中的状态为 candidate。DN25–26 属于候选分支，DN27–30 属于 proxy，DN31–59 的真实机制准入仍为 blocked。[G1 报告](../research/modeling_revision_execution_v1/G1_engineering_report.json) · [G2 报告](../research/normal_physiology_v2/G2_normal_report.json) · [扩展分支](dn_tus_candidate_workflow.md)

本次整理复核了 7 月预注册清单。9 项中 8 项哈希一致，当前 mechanistic_runtime.py 与冻结版本不同，原命令返回 failed_frozen_asset_drift。原清单与当前代码均保留，可按文件核对差异。[冻结清单](../research/dn_tus_preregistration_20260724/freeze_manifest.json) · [当前机制实现](../src/dn_sca_tus/stimulation/mechanistic_runtime.py)
