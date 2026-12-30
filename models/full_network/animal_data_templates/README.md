# 外侧核记录接入说明

目录中提供空表和接入说明，无动物、剂量和默认生理参数。原始波形、身份表、盲码对照、保管目录与实际记录应留在受控数据存储。复算脚本生成的示例全部为合成数据。

[平衡木盲标与试次接入](BEAM.md)单列了五份模板、时钟、可判后足步、失败记录和开发权限。不要把含组别的保管端文件交给观察员。

[疾病资料、七种测量与放电策略配对](SUBTYPE.md)提供独立来源清单、训练单元去重、同制备检查及合成复算。旧版通用 intrinsic 标签的历史档案保持原样。`models/full_network/subtype_intake_v2.template.json` 是带身份 sidecar 的 metadata-only 版本化模板，只有在 sidecar 与样本、动物、分区、突触分量和原始哈希逐项一致时才进入 coordinator review。它不会激活疾病参数。

[projection_identity.sidecar.template.json](projection_identity.sidecar.template.json)用于记录样本级细胞身份、突触两端身份、投射目标、确认方法和原始哈希。EPSC/IPSC 组件名称不能单独推断 MF、PC、local inhibitory 或 NO projection。命名投射身份缺少目标或确认方法时，接入合同直接拒绝。该 sidecar 只提供 metadata-only 审查接口，不会激活疾病参数或模型通路。

## 文件层次

- `animals.csv` 每只动物一行。动物、窝、批次、条件、分区由保管方预登记，别名列为 JSON 数组。分区可用 pilot、train、calibration、internal_validation、held_out、final_confirmatory。整窝只进一个分区。H_sham、H_TUS、D_sham、D_TUS 是实验条件，登记时不推断亚型。来源显式选择 animal、public-neighbor 或 synthetic，空表可以 pending 打开。
- `samples.csv` 每个独立单元、模态、突触类型一行。用 unit_id 绑定独立细胞或试次，不把重复扫迹、事件和片段登记为新细胞。source_sha256 对应实际导入的单样本文件，original_sha256 对应其独立原始采集单元。不得共用多样本整包摘要。先由保管方核验原件与派生关系。缺测时保存可审计的未采记录或失败凭据，用该凭据作为所登记的来源，禁止虚填实测波形。合法模态见 measurements.FILE_MODALITIES。EPSC/IPSC 分开登记 component，不推断 MF、PC 或其他通路来源。
- `spontaneous.csv` 每文件一条已检测尖峰序列。绑定探测算法、原件、标记、核团、温度、侧别、采样率、完整有效时长和固定窗口。以 ms 为单位，用带双引号转义的 JSON 数组记录事件。如 1000 ms 完整静默，qc_status 为 valid，spike_count 为 0，时间列为 []。失败时状态取 failed、qc_failed、missing、incomplete、not_collected 之一，计数和时间数组两列都留空。结局必须按全体留出登记，不能删除失败行。窗为左开右闭，允许插值，单一采样槽至多一个事件。间隔 CV 用样本标准差，至少两个完整间期。长暂停严格超过 100 ms。该规则仅供工程复算，正式终点仍需独立先导试验。
- `conditional.csv` 每文件一个独立来源，每特征一行。passive_intrinsic 在电流钳下，component、holding_mV、event_count 和 iei_sd 为空。input_resistance 单位 MOhm、capacitance 单位 pF、tau 单位 ms。synaptic_summary 在电压钳下，component 取 EPSC 或 IPSC，钳压用 mV。逐项冻结采样率与时长，逐记录填事件数和 iei_sd=sample。event_rate 用 Hz，mean_abs_peak 用 pA，mean_abs_charge 用 pC，rise 和 decay 用 ms，iei_cv 无量纲用 1。仅导入计划许可的特征。无事件时不能填平均幅度。当前独立细胞设计要求特征与自发结局细胞不同。计划授予条件输入权限，不能利用同一批结果调参。输入缺失时保留失败，当前不做插补或选择完整个案。
- `current.csv` 是训练或独立校准端的单条电流重放接口，保留向外为正的电流符号和钳压，左端点持有到采样间隔结束。与匿名摘要是不同用途。真实数据接入还需提供液接电位、串联电阻、空间钳制、基线漂移、滤波和检测偏差的原始质控证据。两份不同时钟的记录不可直接叠加解释同步。

## 按权限执行

保管方首先用 `measurements.load_registry` 读取名单。只使用非留出记录及预注册用途开发。预先冻结模型、算法、处理、参数、随机种子、终点、测量规则和输入清单。每个独立单元放在单独只读的常规文件中。避免链接、别名、换目录或重建后复用账本。文件标识或内容变动会中断评分。

### 首次交接

采集或保管人员在锁定的只读快照上核实采集标识、原始及派生摘要、设备导出和文件用途，先于预测申请单独签发元数据清单。以下三个变量分别是样本号到结局 CSV、特征 CSV、电压钳原件 JSON 的映射。只有结局时只传第一项。没有电压钳原件时省略最后一项。

```python
from hashlib import sha256
from dn_sca_tus.full_network.file_access import SourceHandoff, handoff_bytes

inventory = handoff_bytes(registry, outcome_files=outcomes,
                          feature_files=features, clamp_files=originals)
with inventory_path.open("xb") as f:
    f.write(inventory)
inventory_digest = sha256(inventory).hexdigest()
```

独立保存 inventory_digest，登记唯一研究编号与原存储快照。接收方用 `SourceHandoff(inventory_path.read_bytes(), independently_retained_digest)` 构造对象，把它通过 handoff 参数传给 `conditional.freeze_inputs` 或单独的 `cohort.freeze_holdout`。animal、public-neighbor 均要求此证据。签发函数只检查元数据，引用名单内现有摘要。不能从待审核的同一份提交临时自签并据此声称独立。未经独立确认的初始清单仍可能映射错误。合成调试可按 sample_id.csv 和 sample_id.json 命名并省略 handoff。清单与路径、设备、inode、字节数、时间戳及原始摘要绑定，不可随目录搬移复用。清单和保管端所有逐记录文件不得发给预测端。

保管方运行 `issue_inputs`，只把返回的匿名包交给预测端。预测端不应能访问保管目录、密钥、路径、完整登记表或任何结局。匿名包含随机排序代号、允许特征、单位、版本标识和来源边界。输入为每鼠每通道已登记细胞的中位数，不能恢复瞬时相关。保管方在冻结前排查两类留出分区的所有样本摘要及原件摘要。它们不能兼作代码、模型、参数、预处理、尖峰检测器或电压钳采集滤波器的文件摘要。旧计划在继续发包、绑定和揭盲前也要复查对应身份。逐字节查重不能发现改写表头、复制数值、预先拟合或其他派生关系，实际处理链和权限仍须独立核验。

前瞻预测同样排除其他分区的 D_TUS 数据充当开发材料。这不妨碍保管方依照登记规则提供预定的条件输入。尚未发包的计划先核对预处理版本，再核销首次读取许可。纯版本不符时保留未用状态并停止发放。涉及读取研究记录的尝试如若失败，许可仍已消耗。不得替换旧计划、解除失败标记或据此重新开启。

第十三轮起，`prediction_response` 的 `artifacts` 参数只接受四项原始字节组成的普通字典。旧的文件路径参数在读取前即拒绝。请在隔离环境内从事前核准的算法制品取得字节。摘要应与保管端预先冻结的内容对应，不向预测端披露结局清单。

```python
from dn_sca_tus.full_network.conditional import prediction_response

reply = prediction_response(packet, predictions, artifacts={
    "code_sha256": code_bytes,
    "model_sha256": model_bytes,
    "parameters_sha256": parameter_bytes,
    "preprocessing_sha256": preprocessing_bytes,
})
```

保管方通过 `seal_predictions` 一次性冻结所有预排留出动物和终点。现行联合匿名包同时含两个分区的输入。即使模型不见任何结局，也可能用其他动物的特征改变本行预测。评分的 `conditional_on_joint_anonymous_inputs` 标识这种条件预测，`row_independence_verified=false`。历史 `conditional_on_independent_measurements` 只代表输入和目标声明为不同记录。面向新个体的逐鼠预测还需要训练端冻结变换、逐行隔离执行、保留执行收据及跨行扰动测试。未取得这些证据前不能把联合评分当作个体外推验证。新版来源摘要变化时不得重新签发已开启的旧留出批次。

保管方使用 `cohort.unblind_holdout` 先评分 held_out。只允许单独的 held_out 或两阶段共同冻结。每次取得访问许可即核销，失败也不重开。各终点先取每鼠合格细胞的中位数，再逐鼠等权计算平均绝对误差。每个单元分别存身份和质量状态，统计缺测只计一次。默认所有冻结终点均为必需项，若有辅助终点则预先通过 required_endpoints 指定非空必需子集。开启 final_confirmatory 前必须满足首批评分凭据完整且每个必需终点至少有一只可测对象。误差大小与方向不影响准入。该最小软件检查不保证效能或平衡。仍须单列缺组、批次混杂和未知来源。新保管根可以绕过本地账本，真实分析应有独立的唯一签发与不可篡改的记录。新版本不能用作旧版解盲的重试入口。

## 隔离复算

在独立重构工作树的根目录，使用项目 Python 3.10 环境。选择尚不存在的输出子目录。

```bash
export PYTHONPATH=.:src PYTHONDONTWRITEBYTECODE=1
out="$(mktemp -d)"
python scripts/research/audit_network_conditional.py --output "$out/conditional"
python scripts/research/audit_network_measurements.py --output "$out/spikes"
python scripts/research/audit_network_cohort.py --output "$out/ledger"
```

条件示例把两个合成事件率相加以检查字段传递。该算式没有生理解释。比较两次运行时应核对解码后的结果和分母，临时路径、文件身份、盲码及相应摘要会变化。

## 电压钳原始样值的保管端复算

每个 synaptic_summary 样本在 conditional.csv 基础上可附一份 clamp.samples.template.json 所示的连续样值导出。登记 source_sha256 指向汇总 CSV，original_sha256 指向单记录 JSON。设备原生文件与导出程序须另行保留并由实验方核对。该入口只能复查导出后的数值，不能证明采集或物理隔离。空模板不能直接运行。样本标识、登记单位、动物、阶段、条件、来源、温度和核团等字段必须与汇总表一致。EPSC 和 IPSC 各自有独立时钟。

1. 每个电压钳通道冻结一份 clamp.rule.template.json 的完整参数，实例化 clamp.ClampRule。极性取 +1 或 −1，必须与校正后保持电位减离子反转电位的符号相同。持有电位的定义为 command_mV 减 junction_mV，反转电位和电极液接校正依据均需实验记录。定义采集滤波器说明文件的 SHA-256，每条记录同时填同一摘要。当前离线滤波仅接受 none，串联电阻补偿仅接受布尔 false，不能将其他采集方式改名通过。记录串联电阻前后值，限值和允许相对变化须在独立先导中确定。保守误差界为最大绝对电流 pA 乘前后较大电阻 MΩ 后除 1000，单位 mV。space_clamp_review 仅接收经实验人员独立审核的 qualified 声明，软件无法据此保证空间钳制充分。
2. 采样索引是整数数组。前置基线为 −baseline_samples 到 −1，分析窗从 0 至 N−1，N 等于时长 ms 乘采样率 Hz 除 1000。current_pA 同长，以向外为正。禁止补零、补帧、从独立记录合成瞬时相关。电流减去前置基线中位数，按指定极性寻找连续达到阈值的片段。保存可见事件及被剔除的过短片段。拒绝疑似污染基线、右端未闭合事件、间隔不足及无法核对的元数据。未分开重叠事件。电荷绝对值仅积分可见的阈上片段，pA·ms 除以 1000 得 pC。此检测器在无事件的平滑漂移下可出现误检，不能当作已验证的实验检测方法。
3. 使用 clamp.preprocessing_bytes(channels,rules) 生成冻结制品，原样保存为二进制文件，供登记与预测端核对。可复算特征为 event_rate、mean_abs_peak、mean_abs_charge 和 iei_cv。无事件只支持频率，间隔 CV 至少需要三个事件。若已冻结的特征不可估，则该批不发包，保留失败及整批名单。原有仅汇总模式还可接收声明的动力学特征，但没有原件验证。被动参数没有从电压钳推断。
4. 在 freeze_inputs 中同时传入 clamp_files 与 clamp_rules，前者按所有突触汇总样本编号指向 JSON，后者为逐通道规则。issue_inputs 传入同一个 clamp_files。保管端在 inputs.clamp.json 留存逐事件结果、规则、原件与导出摘要。此文件及保管身份表绝不可交给预测端。发包时只使用重算的逐细胞特征再取逐鼠中位数。匿名包仍保留 verified_origin=null、algorithm_execution_verified=false。没有原件时两参数均不传，另用 `clamp.summary_preprocessing_bytes()` 冻结仅汇总制品。该制品不核验上游检测器，实验端须另行保留处理代码及参数。匿名包、响应、封存和评分的 input_verification 数值按通道为 sampled_clamp_recomputed 或 summary_only。被动参数始终只核对汇总。
5. 电流字面值须为可经双精度最短十进制表示无损回读的有限数。用声明的十进制值比较阈值和串联电阻变化，包括恰好相等的边界。绝对驱动力必须严格大于未补偿误差上界。以完整电流、采样率及基线长度生成不含身份的数值摘要。同形记录会暂缓整批发包，证据保存在 inputs.signal_conflict.json。平坦的独立记录也可能相同，不能据此删除或断定同源。须另查原生采集文件、独立记录编号、通道及片段范围。技术重复不得当作细胞。冲突不自动解锁，已核销记录保持不变。

从新的空目录运行以下合成实例。它仅用事件率复制作为评分算术检查，未验证网络的条件预测。

```bash
export PYTHONPATH=.:src PYTHONDONTWRITEBYTECODE=1
out="$(mktemp -d)"
python scripts/research/audit_network_clamp.py --output "$out/clamp"
python scripts/research/check_network_clamp.py --data "$out/clamp" --output "$out/check"
python scripts/research/audit_network_detection.py --output "$out/bias"
```

## 新登记的采样时钟和事件间距

自发观测采用 `detected-spike-measurement/4`，电压钳原件复算采用 `threshold-run-clamp/4`，仅摘要采用 `declared-summaries/2`。旧台账与旧版处理规则保留在原版本，禁止将已看过的批次改签为新验证集。实验前先冻结上述合同、来源摘要、测量设置和评估规则。

- 以实际采集时钟填写采样率及完整窗。采样点数等于时长（ms）乘采样率（Hz）除以 1000，必须恰为正整数。终点减起点必须与有效时长精确相等。不再接受旧实现对有效时长的绝对误差。导出时保留原采样索引与时钟，不能用二进制相减后的近似时长替代两端的十进制差，也不要为了通过检查把缺采样窗四舍五入成整数窗。
- CSV 的时刻、时长、采样率、钳压及温度按十进制原值核对，允许等值尾零和科学计数法。仅用 ASCII 数字和小数点，可带正负号。温度须落在冻结的闭区间，原始采样文件与摘要的温度须一致。数值应在可表示的有限双精度范围内，非零不可下溢为零。插值尖峰时间按 JSON 数字保留原十进制位置，连续放电指标最后输出为双精度。恰好位于采样槽右端的峰仍属于该槽，超出右端的属于后续槽。长暂停要求两个完整尖峰间隔端点之差严格大于 100 ms。
- 达阈片段按左闭右开索引保存。片段达到最小宽度才算事件。先在原始采样轴标记过短段，再用后一合格段的起点减前一合格段的终点检查最小间距。过短段所在的位置仍算入间距。例如有向阈值 10 pA、最短 2 格且间隔 3 格时，`[10,10,0,11,0,10,10,0]` 有两个合格段和一个短段。两段间距 3 格，实际只有 2 格低于阈值。此例仅说明导入规则，不是实验阈值建议。

### 长记录和逐行表示

`spike-train-csv/2` 每份自发文件仅有一条完整记录，最后一列为平坦的 JSON 数字数组。数组内有逗号、回车或换行时，必须按 CSV 规则给整个数组加双引号。允许标准 JSON 空白，无需压缩记录。读取时先核对原文件的字节与摘要，长数组不受 Python 默认 CSV 单字段字符上限影响。程序仍需足够内存容纳整段记录。其他列仍按 CSV 解析器的字段上限检查。

同一条件输入文件的多行时长、采样率、温度和非空钳压按精确十进制值比对，例如 `100` 与 `1e2` 表示相同的时长。全部样本标识、通道、计数、来源及其他元数据仍须一致。已消耗的评分机会不得因更换 CSV 解析版本重新开启。

## 2026-12-28 共同轴质量门补充

`full_network.clamp_quality.ClampQuality` 是 EPSC/IPSC 共同时间轴进入新 runner 前的独立质量门。每个真实组件必须提供 holding potential、liquid-junction potential、series resistance、compensation fraction、temperature、correction convention 以及 `quality_label=pass`。该收据只核对元数据和派生保持电位，不静默改写 pA 波形。`review`、`reject` 或缺失任一组件质量记录时，共同轴和 runner 都必须拒绝。现有 `clamp.rule.template.json` 的事件检测规则仍保持原合同，两者不能互相替代。
