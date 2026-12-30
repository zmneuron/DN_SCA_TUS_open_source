# 外侧核资料的来源与制备核验

本页适用于第十三轮起的新材料。[空白资料表](../subtype_intake.template.json)不包含年龄、亚型、病程、参数或结局。资料审查不会激活神经网络。先确认物种、品系、核团定位、侧别、递质身份和确认方法，未知项仍为 null。留出身份仍需登记，包括失败或无可用记录的动物。单个编号并不表示有合格的细胞或可估计的值。

需要把细胞和投射身份绑定到每条突触记录时，使用版本化的 [v2 intake 模板](../subtype_intake_v2.template.json)。v2 只新增 `projection_identity_sidecars`，并要求每个 sidecar 与 `sample_id`、`animal_id`、`unit_id`、EPSC/IPSC 分量、分区和 `source_sha256` 一致。`projection_identity_gate` 通过只表示 metadata-only 资料可以交给主窗口复核，仍不允许参数准入或自动激活。v1 保持原样，不能把旧 `cell_class` 字段重解释为 DN_E、DN_I_local、DN_I_NO、PC 或 MF。

## 名册与测量项目

使用 [animals.csv](animals.csv) 和 [samples.csv](samples.csv)。每只动物及同窝身份只能归一个预设分区；同一动物中同一细胞跨采集协议使用同一 unit_id。重名核验采用 Unicode NFKC、去两端空格、casefold。不同动物可以使用同一本地单元号。一个原件不可拆作多个独立采集单元。三项被动读数可在同一份样本上登记为三个 measurement。技术重复事先汇总，原始扫迹另存。

| measurement | modality | component | unit | constraint | 原件另须核实 |
|---|---|---|---|---|---|
| capacitance | passive_intrinsic | 空 | pF | C_pF | 电容拟合和串联电阻 |
| input_resistance | passive_intrinsic | 空 | MOhm | effective_resistance | 工作点与电流阶跃 |
| time_constant | passive_intrinsic | 空 | ms | effective_tau | 拟合窗口，在条件摘要中名为 tau |
| threshold | spike_threshold | 空 | mV | Vth_mV | 主动发放、参考电位与阈值判据 |
| fi_curve | fi_response | 空 | pA_Hz | intrinsic_response | 各阶跃电流与频率两列、适应及统计窗 |
| epsc | synaptic_current | EPSC | pA | excitatory_waveform | 钳压、隔离证据、驱动力及波形 |
| ipsc | synaptic_current | IPSC | pA | inhibitory_waveform | 钳压、隔离证据、驱动力及波形 |

历史通用 intrinsic 标签不再推断任何测量类型。无法核实类别时保留原档，不能凭文件名补填。F–I 的 pA_Hz 指两列的单位，不能作斜率。动作电位实测阈值与模型发放阈值的对应、有效阻抗与漏电导的对应均待验证。EPSC 和 IPSC 不标识传入细胞类型或被记录细胞的递质身份。synaptic_summary 用于单独的匿名条件输入，不能顶替此表的单条电流记录。

## 三份记录怎样对照

第一份是登记表。第二份是采集保管方依据采集台账独立准备的来源清单。第三份是待复核的资料声明。三份均留在保管端。清单只含登记的训练样本元数据、资料字段、留出名单、注册表及放电方案摘要。不得在清单内填写自发放电数值。保管方须先独立核实原件、派生关系、归属、采集条件和样本号，不从待审核材料临时反向生成所谓独立证据。记录应在研究开始前锁定，同一 registry 与 policy 不能重新分配给其他阶段。

采集保管端以独立保存的 draft_bytes 为起点。它与资料表字段相同，但 source_sha256 留空为 JSON null，source_locator 为该项目固定的清单标识。registry_sha256 对应已锁定的 registry.sha256。training_subjects 每只 D_sham 训练身份一行，指定 animal_id、age、age_unit、disease_stage。input_measurements 每项填写 animal_id、sample_id、source_sha256、measurement、unit、constraint，行内摘要指向样本导出文件。holdout_animal_ids 包含该研究全部 held_out 与 final_confirmatory 的 D_sham 身份。登记来源不得借用任何留出原件或导出文件。

```python
from hashlib import sha256
from dn_sca_tus.full_network import subtype_inventory_bytes

manifest = subtype_inventory_bytes(draft_bytes, registry=registry, policy=policy)
with inventory_path.open("xb") as f:
    f.write(manifest)
retained_digest = sha256(manifest).hexdigest()
```

将 retained_digest 单独保管。资料方把此摘要填入资料顶层 source_sha256，其他字段与清单对应。保管端只向复核程序传入经过准入的元数据字节。相同内容的对象键顺序可变，清单内的数组次序和标识须保持。独立来源字节若含额外换行等改变，摘要校验拒绝通过。

```python
from dn_sca_tus.full_network import check_subtype_pair
from dn_sca_tus.full_network.file_access import SourceHandoff

review = check_subtype_pair(declaration_bytes, registry=registry, policy=policy,
                            handoff=SourceHandoff(manifest, retained_digest))
```

load_subtype_intake 接受受控资料路径，单用时只检查声明。check_subtype_pair 要求训练制备、核团、侧别及细胞类别与 SpikePolicy 相同。双侧来源若无法核实一侧，不自动配对。冻结带 SpikePolicy 的预测还要核查实际声明用于开发的电生理样本的制备。其他制备可以分开保存，不能据此做同制备推断。资料配对不等于预测台账已经引用了这些训练资料。需要另存实际拟合与样本用途凭据。

## 复算和限制

```bash
export PYTHONPATH=.:src PYTHONDONTWRITEBYTECODE=1
out="$(mktemp -d)"
python scripts/research/audit_network_dossier.py --output "$out/dossier"
python scripts/research/audit_network_subtype_pair.py --output "$out/pair"
python -m pytest -q -p no:cacheprovider tests/unit/test_full_network_{domain,dossier,subtype_pair}.py
```

从独立重构树根目录执行。合成例的身份、温度、设备标识和制备标签只供核验软件。若登记端、资料方、清单保管方同时写错相同内容，三份记录仍会一致。程序无法核实来源保管是否独立，也无法验证原始实验方法。核对失败时保留文件及原因。不要替换清单或重新签发已开启过的留出许可。
