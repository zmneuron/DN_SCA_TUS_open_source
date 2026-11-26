# Reproducibility

## 权威环境

目标环境是 Ubuntu 22.04、Python 3.10.12、NEST 3.9.0、BSB/BSB-NEST 7.3.1、NESTML 8.2.0、NumPy 1.26.4、SciPy 1.13.1、h5py 3.16.0。Docker 是正式验收环境，Conda/WSL 是开发备选。

当前 `docker/Dockerfile` 不伪装安装 NEST：只有镜像中 `import nest` 且版本严格为 3.9.0、NESTML 编译和模型接口验证通过后，才可标记权威镜像。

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
