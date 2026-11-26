# DN-TUS真实机制计划实施状态

日期：2026-07-24

## 已完成

- 冻结 normal V2、mechanistic V2 与增强、抑制、双相三套起始协议。
- 建立可重复验证的预注册 hash 清单。
- 实现 `evidence-pack v2`，严格检查原始 trace、剂量、细胞身份、许可证、hash 和动物级 split。
- formal 离体包强制要求每类 DN 至少10个细胞、5只动物和2个直接参数点。
- formal 在体包强制要求 sham、听觉、体感、两个 off-focus、combined 和安全哨兵条件。
- 支持七类 DN54 标准数据块的自动桥接。
- 修复 DN54、DN55、DN57、DN58 和 DN59 的 `--input` 路由及 blocked 非零退出码。
- 离散协议契约可表达增强、抑制和双相，并在 schema v2 中绑定证据包、机制消融和局部剂量限制。
- 提供实验团队使用的参数、控制、验收门和记录模板。
- 建立开源数据下载器，支持断点续传、只读原始文件和逐文件 SHA-256 校验。
- 已下载并校验 DANDI 000173、000955、001200 和 GEO GSE184385。
- 建立机器可读 source registry、NWB/GEO 审计和 evidence-transfer matrix。
- 生成 447 个 unit-level、38 个 session-level 的 S1/POm tFUS 描述性响应先验；1 个 session 因4个极端刺激锁定单元而被 QC 阻塞。
- 所有开放数据派生资产均标记 `formal_parameter_transfer=false`。
- 全部184个开放数据文件、290,935,759字节完成本地 SHA-256 复验。
- 全套测试结果：215 passed，0 failed；另有12条既有 matplotlib/pyparsing 弃用警告。

## 当前可用的开源证据

- DANDI 000173：118 个 NWB、30只大鼠、2425个 unit-table 行、约2793万个 spike；但所有本地 identifier 均含 `sham`，真实/假刺激映射未解析。
- DANDI 000955：11 个 NWB、1只大鼠、134个 unit-table 行；可用于 PRF、pulse duration 和 drive voltage 的 S1 响应形状先验，但没有每单元 CaMKII/PV 标签。
- DANDI 001200：54 个 NWB、2只大鼠、516个 unit-table 行；可用于 S1/POm 区域和参数依赖先验，但 `celltype_label` 实际是脑区标签，病毒类型只是 session 级上下文。
- GEO GSE184385：480个 VGLUT2-related 小鼠小脑核细胞；`Kcnn2`、`Kcnk10`、`Gabra1` 和 `Gabra2` 的表达覆盖高于 `Piezo1`、`Piezo2` 和 `Trpc6`，仅用于候选机制排序。
- Dryad 与 OSF 候选来源已登记，但当前自动下载端点返回401/403，未绕过访问控制，也未伪造为已下载数据。

## 尚未完成且不能由代码替代

- 许可证明确并完成配准的大鼠 CT/MRI/图谱。
- 通过 DN/PC 选择性和网格收敛的正式三维声场。
- 水听器实测验证。
- DN_E、DN_I_local、DN_I_NO 三类直接超声电生理。
- 听觉、体感、off-focus 和正常健康成本在体数据。
- SCA 动物状态依赖疗效和安全数据。
- 独立人员与独立批次盲法重复。

因此正式 candidate 继续保持未注册，真实机制 accepted 数保持0。若未来获得实验数据，应先通过 `dnsca research import-dn-tus-data` 导入；在此之前不得修改冻结机制和协议来迎合开放替代数据。

在当前无法开展新实验的约束下，执行路线调整为：继续搜索许可证明确的 DN/DCN 电生理、细胞身份、声场和听觉混杂开放数据；把 S1/POm tFUS 与小脑核转录组仅接入 hypothesis-only 机制排序和分析流程验证；formal DN response surface、DN54–DN59 通过状态和 candidate 晋级保持阻塞，直到出现真正的 DN 亚型直接超声数据。
