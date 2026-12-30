# Reproducibility

## 权威环境

目标环境是 Ubuntu 22.04、Python 3.10.12、NEST 3.9.0、BSB/BSB-NEST 7.3.1、NESTML 8.2.0、NumPy 1.26.4、SciPy 1.13.1、h5py 3.16.0。Docker 是正式验收环境，Conda/WSL 是开发备选。

当前 `docker/Dockerfile` 不伪装安装 NEST：只有镜像中 `import nest` 且版本严格为 3.9.0、NESTML 编译和模型接口验证通过后，才可标记权威镜像。

研究脚本和定向测试应通过 `scripts/run_canonical_python.sh` 进入环境。该入口只接受
Python 3.10.x，会自动设置当前工作树的 `PYTHONPATH` 和
`HDF5_USE_FILE_LOCKING=FALSE`，并拒绝系统 Python 3.9。收据中的解释器版本必须由执行
测试的同一解释器写出。

```bash
./scripts/run_canonical_python.sh -m dn_sca_tus doctor
./scripts/run_canonical_python.sh -m pytest -p no:cacheprovider -q tests/unit/test_full_network_*.py

# 机制 TUS adapter 的 fail-closed 审计
./scripts/run_canonical_python.sh scripts/research/audit_mechanistic_backend_adapter.py \
  --output research/full_network_rebuild_20261219/cycle_110/mechanistic_backend_adapter_audit_01
./scripts/run_canonical_python.sh -m pytest -q \
  tests/unit/test_backend_capability.py \
  tests/unit/test_mechanistic_backend_adapter.py \
  tests/unit/test_dn_tus_mechanistic_runtime.py \
  tests/unit/test_dn_tus_mechanistic_stimulation.py \
  tests/unit/test_dn_tus_mechanistic_validation.py

# 以上命令只验证工程接口。当前 backend 已具备逐 GID continuous TUS
# conductance transport，但尚无声学标定、细胞 transfer 或独立留出，
# 因此 transport receipt 不能被解释为生物学结论或治疗剂量。

# 五路线目录与 thermal fail-closed 审计
./scripts/run_canonical_python.sh scripts/research/audit_tus_five_route_catalog.py \
  --output research/full_network_rebuild_20261219/cycle_127/tus_route_catalog_recheck
./scripts/run_canonical_python.sh -m pytest -p no:cacheprovider -q --tb=short \
  tests/unit/test_tus_route_catalog.py \
  tests/unit/test_full_network_route_controls.py \
  tests/unit/test_full_network_thermal_route.py \
  tests/unit/test_tus_bidirectional.py

# 该命令只确认五条路线的枚举、manifest 覆盖和 thermal 的阻断合同。
# sensory/off-focus 的 representative-only smoke 不是实测声场，thermal 不生成电流或电导。
```

若要指定其它已核验的 Python 3.10.x，可设置 `DNSCA_PYTHON_BIN`。错误版本会以非零状态
退出，不会隐式启动仿真。

此服务器在仓库根目录执行 `source scripts/activate_arm64_env.sh` 即可使用已有运行环境。仓库内的预编译模块适用于 Linux ARM64。Linux x86-64 上使用 Conda 构建本机模块，下列命令从仓库根目录执行。

```bash
bash scripts/bootstrap_conda.sh
conda activate dn-sca-tus
export DNSCA_PACKAGE_ROOT="$PWD" HDF5_USE_FILE_LOCKING=FALSE
export DNSCA_CEREBMODULE_PATH="$PWD/.local/nest_module/cerebmodule.so"
python -m dn_sca_tus doctor
```

当前源码用根目录 `SHA256SUMS` 核对，研究数据使用 [分卷和逐文件清单](data/README.md)。历史运行中的绝对路径用于追溯当时的执行，新运行按实际检出位置解析资产。

## 随机性

每个模型在 `model_registry.yaml` 固定默认 `seed_base`。重复运行使用确定性 seed 派生；condition comparisons 必须保留相同 paired seed 规则。每个 run 目录保存完整 resolved config 和 provenance。

## 独立性

运行前执行：

```bash
python scripts/check_dependency_closure.py
dnsca assets verify
```

clean-room 验收必须禁用网络，只挂载解压后的离线包和空输出目录，并证明不访问原工作区。

## 内部 RC 验收状态

2026-07-11 的内部 RC 在新的 `/tmp` 解压目录中完成：嵌入 Conda 包 hash 校验、`conda-unpack`、`dnsca doctor`、23/23 资产校验、0 路径闭包 findings、38 项测试、四状态真实 `n=1`、四状态分析与 strict validation。`DNSCA_OFFLINE=1` 和最小 PATH 全程启用；结果仅证明软件复现闭包，不升级生理机制或治疗证据。

## Full-network audit continuation

The current full-network audit is provenance-locked by
`research/full_network_rebuild_20261219/cycle_87/final_current_provenance_audit_01/`.
The future-only whole-network numerical entry point is
`cycle_82/future_convergence_runner/run_future_convergence_gate.py`. Its default mode is a
Python 3.10 dry-run. It requires an explicit `--execute` before creating a new engineering
receipt and never overwrites cycle-81 outputs.

The current-solver entry point is
`cycle_83/future_solver_validation_runner/run_current_solver_audit.py`. Historical solver
receipts with mismatched manifest or runner hashes are retained as historical engineering
records and are not reused as current-version validation.

adapter 的 ready 分支还会拒绝未知 cell type、时间步不一致和缺少 `G_FAST/G_K_US/G_GABA_TONIC` 语义的 backend。当前后端在进入这些分支前已被 capability gate 阻断，相关测试仅验证 fail-closed 合同。

backend capability source audit 会先剥离 C 注释，再扫描连续 TUS conductance 标识符。注释中出现未来字段名不会被当作后端能力。
