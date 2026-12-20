# 第二轮独立交叉复核

受检提交为 `68fd14ada9f6dbebb150927b7b98b989ba7d539d`，源码由 git archive 导出至 baseline。全部为合成夹具。animal 和 public-neighbor 标签只用于越权对照。没有真实动物记录，也未作疗效推断。预登记见 prereg.md 与 supplement.md。以本地指定 Python 3.10 环境运行的四组相关单测 137 项均通过，记录见 targeted-tests.log。

## 重要补充反例

| 风险 | 复现与影响 | 最小修复和验收 |
|---|---|---|
| P0，身份映射 | conditional.py 第 235–236、254–274 行。正常发出匿名特征包并计算响应后，在保管端单个 inputs.issued.json 把 BLIND-0、BLIND-3 的代号归属互换。模型、响应和测量文件均未改变。held_out 总 MAE 4→7，D_TUS 分组 MAE 1→7，final_confirmatory 总 MAE 8→5。此例需要改变保管端单份文件。 | 首次发包前把映射及包的承诺另行固化，在接收预测前独立核对。映射移位、跨分区交换或记录丢失均不得进入冻结和揭盲。避免泄露可被猜解的低熵身份信息。 |
| P0，隐性漏计细胞 | measurements.py 第 50–71、108–116、202–207 行，cohort.py 第 259–260、481–483 行。两细胞 0、100 Hz 的同鼠中位数 50 Hz。第二行 modality 错拼为 spontaneuos，按登记表筛选应交文件后，观测和 MAE 降到 0，注册和可评动物数仍 1，缺失动物数仍 0，missing_reasons 仍为空。 | 对正式导入设置明示模态和角色清单。未识别的样本不得被静默丢弃，必须在冻结前拒绝。未采集与 QC 失败继续保留在分母中。 |
| P1，时钟与特征约束 | measurements.py 第 75–99、187–195 行只要求采样率为正。1 秒窗 0.5 Hz 采样且有 4 个尖峰被计为有效。conditional.py 第 179–195 行允许 1 秒内 3 个事件的 iei_cv=1000 进入匿名包。两个正间隔的样本 CV 严格小于 √2。未选 event_rate 时缺乏计数复核。 | 冻结采样率及插值政策，核对完整窗口与计数相容性。允许真实的亚采样插值。把事件计数独立登记为 QC 元数据，冻结 CV 定义并按计数核对可估性与数学范围。该 CV 测试中预测数值由审查脚本手工提交，不代表运行真实模型。 |
| P1，数值边界 | measurements.py 第 139–158、195 行。原始时间字面量 [28.1,128.100000000000001,228.1] 的两个间隔按十进制只有一个严格大于 100 ms。先转浮点会把长暂停占比从 0.5 算为 0。 | 预先声明精度政策，若以 CSV 原始十进制为准则直接解析十进制并保留非有限、布尔与重复值检查。此例仅为数值边界。 |

## 已修复及证据边界

- 正式登记已拒绝已声明别名跨组、同窝跨组、重复独立细胞、共享原始来源、缺少正式单元、phantom 充当生物样本及分批混制备。开发禁用 D_TUS。未分类默认事件表、未登记手工表及仅 Cohort 的输入被拦截。合法事件表正常。数组与回放自报摘要一起替换、替换细胞/受体及合成冒充原始回放都失败。合法命令为 [0,−5]。
- 正式测量要求独立保管与政策，拒绝任意值和负 Hz 预测。完整静默计 0 Hz，变异系数缺失，技术失败保留缺失。0 与 100 Hz 两个独立细胞汇总为 50 Hz。
- 重复打开、移去 opened 保留 scores、复制账本、同一保管空间另换账本、双分区未冻全即打开及提前打开 final，均为零次读取。双分区正常依次各读取两个文件。全新保管根和全新账本仍能对相同记录再次读取 4 个文件。真实研究须由独立权威约束唯一命名空间。
- 在冻结前同步重写所有标签与元数据并重新生成内容摘要，合成夹具可以自报 animal。最终 animal_confirmatory、biological_validation、external_custody_verified 仍为 false。匿名数据包没有数据集证据标签。仅核对算法文件版本无法证明算法确实执行，同一文件凭据可提交全 0 响应，保护侧有 algorithm_execution_verified=false，最终成绩未同步该字段。建议传递声明来源与已验证来源的区别。源文件真实性和执行证明应由外部托管与可核验执行环境提供。
- 同鼠同一细胞跨特征和结局模态、独立源摘要不同可以登记。当前合同只禁止同模态技术重复和共享原始来源，尚不足以从此直接推断泄漏。

## 可复现材料

| 脚本 | 结果 | 说明 |
|---|---|---|
| round2.py | probes-_gs4gkjz/results.json | 条件输入正常对照及 7 项变体 |
| legacy.py | probes-0057htfo/results.json | 33 项旧反例、对照和读取计数 |
| supplement.py | probes-5sjjigaq/results.json | 同鼠漏计、阈值精度、算法执行声明 |

在 baseline 目录执行下列命令。每次脚本重新创建独立临时结果目录，匿名随机代号每次会变，以解码后逐鼠结果为准。

```bash
export PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=.:src TMPDIR="$(dirname "$PWD")"
py=/root/.cache/dn-sca-tus-arm64/bin/python
sha256sum -c ../prereg.sha256
sha256sum -c ../supplement.sha256
"$py" ../round2.py
"$py" ../legacy.py
"$py" ../supplement.py
```
