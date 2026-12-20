# 外侧核疾病资料登记与运行隔离

[空表](../../../models/full_network/subtype_intake.template.json)的入口是 `load_subtype_intake(path, registry=registry)`。空白文件可以不提供主登记表。该入口只读取一个 JSON 文件及内存中的登记表元数据。禁止在登记表里保存留出结果。范例为[合成元数据](intake_01/synthetic_metadata.json)，登记表由 scripts/research/audit_subtype_intake.py 的 fixture 构造。实验材料应保存在受控位置。

## 填写与核验

| 部分 | 填写原则 |
|---|---|
| 来源 | source_locator 是原始记录清单的可追溯位置，source_sha256 是该清单的 SHA-256，registry_sha256 绑定动物和样本主登记。不能用总清单摘要替代单样本摘要。|
| 证据 | pending 保留空表，synthetic 只测试接口，public-neighbor 仅供邻近证据，animal 表示实验来源声明。即使填完所有字段也仍须独立核验原件和授权，不能升级为确认性证据。|
| 物种和亚型 | 限 Mus musculus。subtype 未知填 null，已知用正式亚型如 SCA 加编号。分别登记品系、基因型、遗传背景和鉴定方式。登记程序只能核对格式，无法确认生物学命名及基因分型。|
| 部位和制备 | 每份资料一个核团 Lat、侧别、制备和递质类别。左右、脑片和在体、兴奋性和抑制性分开。identity_method 需指向实测鉴定依据。IPSC 的存在不能确认被记录细胞为抑制性。|
| 训练鼠 | training_subjects 每只 D_sham 训练鼠一行。animal_id、age、age_unit 和 disease_stage 分列，年龄按 days、weeks 或 months 原始单位登记，不用计划年龄补值。|
| 训练测量 | input_measurements 每次测量含 animal_id、sample_id、source_sha256、measurement、unit 和 constraint。只能引用训练集中已确认身份、同制备、同一只动物的样本。同一记录可约束不同特征，同特征不能复用。|
| 独立留出 | holdout_animal_ids 只登记主表中 held_out 或 final_confirmatory 的 D_sham 动物标识。D_TUS 在条件预测中另管。主表应按动物和窝分割，留出结果从未被该入口读取。|

| measurement | modality | unit | constraint |
|---|---|---|---|
| capacitance | intrinsic | pF | C_pF |
| input_resistance | intrinsic | MOhm | effective_resistance |
| threshold | intrinsic | mV | Vth_mV |
| time_constant | intrinsic | ms | effective_tau |
| fi_curve | intrinsic | pA_Hz | intrinsic_response |
| epsc | synaptic_current | pA | excitatory_waveform |
| ipsc | synaptic_current | pA | inhibitory_waveform |

有效输入电阻和时间常数需要按记录条件联合解释。不能直接取电阻倒数作为漏电导。波形对齐、液接电位、驱动力、串联电阻、钳制质量和阻断条件见电生理流程，不能由 EPSC 或 IPSC 向 MF 或 PC 分配权重。收据不会生成电生理测量值、转录组映射、放电结果或参数字典。

## 可执行假说

`DiseaseProfile` 只接收命名的工程扰动。构造运行器时复制并冻结所有层级。D 两臂共享同一快照，H 两臂不接收覆盖。无假说时不传 profile。旧式 disease_overrides 仅用于回归，标为 legacy_pathway_hypothesis，禁止混合来源。已停用 IO 地址绝不能注入伪化学权重。此限制不妨碍诊断中将其他活跃通路设为零。拒绝部分保留标签只是防误用，无法识别以普通名字掩盖的人工映射。独立复核必须继续追踪参数形成过程。
