# 外侧核记录接入说明

目录中只有列名，无动物、剂量和默认生理参数。原始波形、身份表、盲码对照、保管目录与实际记录应留在受控数据存储。复算脚本生成的示例全部为合成数据。

## 文件层次

- `animals.csv` 每只动物一行。动物、窝、批次、条件、分区由保管方预登记，别名列为 JSON 数组。分区可用 pilot、train、calibration、internal_validation、held_out、final_confirmatory。整窝只进一个分区。H_sham、H_TUS、D_sham、D_TUS 是实验条件，登记时不推断亚型。来源显式选择 animal、public-neighbor 或 synthetic，空表可以 pending 打开。
- `samples.csv` 每个独立单元、模态、突触类型一行。用 unit_id 绑定独立细胞或试次，不把重复扫迹、事件和片段登记为新细胞。source_sha256 对应实际导入的单样本文件，original_sha256 对应其独立原始采集单元。不得共用多样本整包摘要。先由保管方核验原件与派生关系。缺测时保存可审计的未采记录或失败凭据，用该凭据作为所登记的来源，禁止虚填实测波形。合法模态见 measurements.FILE_MODALITIES。EPSC/IPSC 分开登记 component，不推断 MF、PC 或其他通路来源。
- `spontaneous.csv` 每文件一条已检测尖峰序列。绑定探测算法、原件、标记、核团、温度、侧别、采样率、完整有效时长和固定窗口。以 ms 为单位，用带双引号转义的 JSON 数组记录事件。如 1000 ms 完整静默，qc_status 为 valid，spike_count 为 0，时间列为 []。失败时状态取 failed、qc_failed、missing、incomplete、not_collected 之一，计数和时间数组两列都留空。结局必须按全体留出登记，不能删除失败行。窗为左开右闭，允许插值，单一采样槽至多一个事件。间隔 CV 用样本标准差，至少两个完整间期。长暂停严格超过 100 ms。该规则仅供工程复算，正式终点仍需独立先导试验。
- `conditional.csv` 每文件一个独立来源，每特征一行。passive_intrinsic 在电流钳下，component、holding_mV、event_count 和 iei_sd 为空。input_resistance 单位 MOhm、capacitance 单位 pF、tau 单位 ms。synaptic_summary 在电压钳下，component 取 EPSC 或 IPSC，钳压用 mV。逐项冻结采样率与时长，逐记录填事件数和 iei_sd=sample。event_rate 用 Hz，mean_abs_peak 用 pA，mean_abs_charge 用 pC，rise 和 decay 用 ms，iei_cv 无量纲用 1。仅导入计划许可的特征。无事件时不能填平均幅度。当前独立细胞设计要求特征与自发结局细胞不同。计划授予条件输入权限，不能利用同一批结果调参。输入缺失时保留失败，当前不做插补或选择完整个案。
- `current.csv` 是训练或独立校准端的单条电流重放接口，保留向外为正的电流符号和钳压，左端点持有到采样间隔结束。与匿名摘要是不同用途。真实数据接入还需提供液接电位、串联电阻、空间钳制、基线漂移、滤波和检测偏差的原始质控证据。两份不同时钟的记录不可直接叠加解释同步。

## 按权限执行

保管方首先用 `measurements.load_registry` 读取名单。只使用非留出记录及预注册用途开发。预先冻结模型、算法、处理、参数、随机种子、端点、测量规则和输入清单。执行 `conditional.freeze_inputs` 时预登记所有输入和结局文件位置，仅检查本地文件元数据。请将各独立单元放入独立只读的常规文件，避免链接、别名、换目录或重建后复用账本。文件标识或内容变动会中断评分。

保管方运行 `issue_inputs`，只把返回的匿名包交给预测端。预测端不应能访问保管目录、密钥、路径、完整登记表或任何结局。匿名包含随机排序代号、允许特征、单位、版本标识和来源边界。输入由每鼠每通道独立细胞中位数构成，不能恢复瞬时相关。预测端出具 `prediction_response`，保管方通过 `seal_predictions` 一次性冻结所有预排留出动物和终点。验证算法确曾执行仍需独立运行环境和外部记录。

保管方使用 `cohort.unblind_holdout` 先评分 held_out，成功再评分 final_confirmatory。每分区首次尝试即核销。每鼠先取合格细胞的中位数，再逐鼠等权求绝对误差平均值。各终点保留注册数、可估数和具体缺失。即使得分可算，缺组、批次混杂和未知来源仍须单独报告。新保管根可以绕过本地账本，真实分析应有独立的唯一签发与不可篡改的记录。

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
4. 在 freeze_inputs 中同时传入 clamp_files 与 clamp_rules，前者按所有突触汇总样本编号指向 JSON，后者为逐通道规则。issue_inputs 传入同一个 clamp_files。保管端在 inputs.clamp.json 留存逐事件结果、规则、原件与导出摘要。此文件及保管身份表绝不可交给预测端。发包时只使用重算的逐细胞特征再取逐鼠中位数。匿名包仍保留 verified_origin=null、algorithm_execution_verified=false。没有原件时，两参数均不传，保持摘要核对模式。

从新的空目录运行以下合成实例。它仅用事件率复制作为评分算术检查，未验证网络的条件预测。

```bash
export PYTHONPATH=.:src PYTHONDONTWRITEBYTECODE=1
out="$(mktemp -d)"
python scripts/research/audit_network_clamp.py --output "$out/clamp"
python scripts/research/check_network_clamp.py --data "$out/clamp" --output "$out/check"
python scripts/research/audit_network_detection.py --output "$out/bias"
```
