# Internal RC Validation — 2026-07-11

## 结论

内部 release candidate 达到源码、资产、Conda 环境和四状态运行的独立复现闭包。该结论是软件构造与可执行性 `pass`，不是治疗有效性或 DN 真实双向机制 `validated`。

## 验收环境

- Ubuntu 22.04 / WSL2；Python 3.10.12；NEST 3.9.0。
- NumPy 1.26.4；SciPy 1.13.1；h5py 3.16.0 / HDF5 1.14.6。
- BSB、BSB-NEST、BSB core/json/yaml 均为 7.3.1；NESTML 8.2.0。
- Conda 归档从新前缀生成，再解压到独立目录执行 `conda-unpack`。
- 最小 PATH、`DNSCA_OFFLINE=1`、`HDF5_USE_FILE_LOCKING=FALSE`。

## 已通过项目

- `dnsca doctor` 全部通过；23/23 bundled assets hash 有效。
- 项目路径闭包扫描为 0 findings；归档中无 `build/`、egg-info、缓存或 `runs/`。
- 全套测试 38 passed；DN58/DN59 合同与 CLI 定向回归 19 passed。
- Normal、SCA、Healthy+TUS、SCA+TUS overlay 均完成真实 `n=1`。
- 四状态 H5 均可分析，且 `validate --strict` 全部通过。
- Healthy+TUS 固定为 `healthy_tus_stim_only`、overlay=false。
- SCA+TUS 固定为 `sca_tus_calibrated_overlay`、overlay=true。
- DN59 synthetic/proxy、metadata-only hash、缺失单位和 paired mismatch 均保持 blocked；CLI 对 `adapter_pass_all=false` 返回非零。

## 未完成与阻断

- Dockerfile 尚未在本机 Docker daemon 中实跑，权威 Docker gate 未通过。
- 项目 `LICENSE`、Purkinje morphology 来源/许可、`cerebellar_models` 上游许可、canonical scaffold 派生发布权未解决。
- 正式 v1 的四状态 `n=10` 科学回归未执行。
- DN27–DN30 仍是 proxy；DN31–DN59 无真实合格输入时仍是 blocked，`mechanism_calibrated_accepted_count=0`。

## 证据边界

归档、doctor、测试和 clean-room 通过只能证明模型代码、配置、资产和运行环境形成独立闭包。不得据此把 DN30 proxy、DN59 adapter pass、平均 DN_E 发放变化或 SCA+TUS overlay 表述为真实 DN 机制或治疗有效性。
