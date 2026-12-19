# 当前模型架构、连接和结果边界

本文件区分仓库中仍可复现的旧全网络模型和审查后确定的最终科学框架。旧全网络结果保留用于工程复现和历史比较。最终科学框架目前没有真实 SCA 或超声动物结果。

## 一、旧全网络模型

### 1.1 正常 V2 实际骨架

以下数量来自 `assets/scaffolds/dentate_nucleus_normal_v2.hdf5` 的 placement 读回。

| 层或脑区 | 细胞类型 | 数量 | 运行表示 |
|---|---:|---:|---|
| Purkinje 层，小脑皮层输出 | Purkinje cell | 360 | SWC 形态用于空间放置，NEST enhanced-EGLIF-Ca 点神经元 |
| 齿状核 | DN_E，谷氨酸能兴奋性 | 225 | NEST enhanced-EGLIF-Ca |
| 齿状核 | DN_I_local，局部抑制性 | 37 | NEST enhanced-EGLIF-Ca |
| 齿状核 | DN_I_NO，核橄榄投射抑制性 | 112 | NEST enhanced-EGLIF-Ca |
| 下橄榄核 | IO | 112 | NEST enhanced-EGLIF-Ca，含钙和 AHP 状态 |
| 苔藓纤维输入层 | mossy fibers | 100 | `parrot_neuron` 脉冲源 |
| **总计** |  | **946** |  |

显式建模的脑区只有 Purkinje 层、齿状核、下橄榄核和苔藓纤维输入层。颗粒细胞、星形细胞、篮细胞、分子层、运动丘脑、皮层、脑干、脊髓和肌骨系统没有进入这个 BSB/NEST 网络。超声研究分支中的听觉、前庭和体感路线是外部输入代理，不是额外建立的脑区和细胞群。

### 1.2 正常 V2 连接

边数量是从正常 V2 HDF5 骨架的 `connectivity` 组读出的实际数量。固定入度和连接策略来自 `models/mainline/normal_v2.yaml`。

| 连接 | 规则或入度 | 实际边数 |
|---|---:|---:|
| mossy fibers → Purkinje | 每个 Purkinje 35 | 12,600 |
| IO → Purkinje | 每个 Purkinje 1 | 360 |
| mossy fibers → DN_E 快速 | 每个 DN_E 5 | 1,125 |
| mossy fibers → DN_E 慢速 | 每个 DN_E 5 | 1,125 |
| IO → DN_E | 每个 DN_E 10 | 2,250 |
| Purkinje → DN_E | 每个 DN_E 50 | 11,250 |
| DN_E → DN_E | VoxelIntersection，affinity 0.08 | 4,050 |
| mossy fibers → DN_I_local | 每个细胞 5 | 185 |
| IO → DN_I_local | 每个细胞 4 | 148 |
| Purkinje → DN_I_local | 每个细胞 35 | 1,295 |
| DN_E → DN_I_local | AllToAll，affinity 0.2 | 1,681 |
| DN_I_local → DN_E | AllToAll，affinity 0.15 | 1,267 |
| DN_I_local → DN_I_local | AllToAll，affinity 0.12 | 177 |
| DN_I_local → DN_I_NO | AllToAll，affinity 0.1 | 391 |
| mossy fibers → DN_I_NO | 每个细胞 5 | 560 |
| IO → DN_I_NO | 每个细胞 4 | 448 |
| Purkinje → DN_I_NO | 每个细胞 35 | 3,920 |
| DN_E → DN_I_NO | AllToAll，affinity 0.1 | 2,588 |
| DN_I_NO → IO | 每个 IO 6 | 672 |
| IO → IO | 每个 IO 4 | 448 |

连接极性是兴奋性、Purkinje 抑制性、DN_I 抑制性和 DN_I_NO→IO 抑制性。实际权重必须以运行目录中的 resolved configuration 为准。当前 YAML 连接模型和参数 JSON 对部分权重存在版本差异，例如 PC→DN_E 的数值不能只凭一个源文件直接宣称为最终生物参数。

### 1.3 旧 Normal、SCA 和 SCA 骨架差异

| 骨架 | Purkinje | DN_E | DN_I | IO | mossy fibers | 备注 |
|---|---:|---:|---:|---:|---:|---|
| `dentate_nucleus_20260107.hdf5` | 360 | 225 | 149 | 112 | 101 | 旧 Normal，单一 DN_I 类 |
| `dentate_nucleus_20260108SCA.hdf5` | 360 | 225 | 144 | 112 | 99 | 旧 SCA，单一 DN_I 类 |
| `dentate_nucleus_normal_v2.hdf5` | 360 | 225 | 37 local + 112 NO | 112 | 100 | 三类 DN 的 V2 候选 |

因此旧 SCA 与 Normal 的比较同时包含骨架数量、连接数量和参数覆盖差异。它不是匹配连接组的单因素疾病模型。

## 二、旧模型的三个条件

### Normal 基线

`mainline.normal` 使用旧 PC–DN–IO 骨架和 `frozen_parameters.json`。注册表中的 `validated` 只表示当前软件和抽象层级已经通过工程检查。它不表示完整小脑生理或临床有效性。

### SCA-like 基线

`mainline.sca` 使用 SCA 专用骨架，并把 PC→DN_E 权重覆盖为 `-1.2`。该条件是 SCA-like 网络状态，不能作为已验证 SCA 亚型模型。当前审查建议停止将其作为疾病参数的最终映射。

### 超声条件

`mainline.healthy_tus` 是健康旧网络上的 PC 靶向 surrogate。

- 载频 500 kHz
- 最大标称压力 60 kPa
- PRF 700 Hz
- 占空比 0.3
- 刺激窗口 800–1200 ms

`mainline.sca_tus_overlay` 是 SCA 骨架加 PC lookup 和网络校准覆盖。

- 载频 500 kHz
- 最大标称压力 200 kPa
- PRF 1000 Hz
- 占空比 0.9
- 刺激窗口 800–1200 ms
- 同时覆盖 PC→DN_E、PC→DN_I 和 DN_I tonic input

所以 `sca_tus_overlay` 的变化包含超声 surrogate 和网络参数覆盖两部分，不能解释为纯超声因果效应。DN27–DN30 是 direct-DN proxy，DN31–DN59 的真实机制准入仍为 blocked。

## 三、已有结果图和正确解释

### 注册模型和证据等级

![注册模型和证据等级](../outputs/organized_result_figures_20260715/fig00_result_landscape.png)

该图显示 4 个 validated、2 个 candidate、1 个 proxy 和 1 个 blocked 注册分支。图中 validated 的定义是软件或当前抽象层验证，不是动物疗效验证。

### DN26 候选结果

![DN26 候选结果](../outputs/organized_result_figures_20260715/fig01_dn26_candidate_reconstruction.png)

历史 n=10 候选运行的端点中位数大致为：Purkinje Normal 57.5 Hz、SCA 25.0 Hz、SCA+stim-only 45.0 Hz；DN_E 为 47.5、60.0、52.5 Hz；DN_I 端点中位数均约 2.5 Hz。该图采用历史候选统计规则，包括 population zero-fill 和 active-only 指标，不能作为最终鼠级确认结果。

### DN30 proxy 参数景观

![DN30 proxy 参数景观](../outputs/organized_result_figures_20260715/fig02_dn30_proxy_landscape.png)

61 个窗口被标记为 proxy accepted，496 个为 negative/stress，475 个为其他拒绝。它们是构造层假说窗口，不是治疗窗口。

### 真机制准入

![真机制准入](../outputs/organized_result_figures_20260715/fig03_true_mechanism_admission.png)

DN56、DN57、DN58 和 DN59 的审查虽有部分工程条件通过，但 mechanism-calibrated accepted count 为 0。缺少真实输入时保持阻断是正确结果。

### 深部 DN 超声假说结果

![深部 DN 超声假说](../outputs/dn_tus_complete_model_20260716/dn_tus_final_overview.png)

历史 hypothesis-only 网络运行报告了 DN_E 刺激期增强约 +31.37 Hz，抑制约 −5.94 Hz。三类 DN 直接超声参数点均为 0，正式三维靶向和候选注册门未通过，因此这些数字只能说明假说链可以运行，不能说明真实 DN 机械转导或治疗效果。

## 四、审查后确定的最终科学框架

最终框架不再以旧的全脑网络作为主要证据载体，而采用可由真实外侧核脑片数据约束的导电型适应性 AdEx 单细胞模型。它保留兴奋性和抑制性事件输入、鼠层和细胞层参数、四格输入/内在属性交换、每鼠 ISI CV 统计以及对声明字段 fail-closed 的个体声场格式接口。该接口不能替代真实水听器和温度收据。

当前最终框架没有固定的脑区细胞总数，也没有真实 SCA 或超声效应结果。它是一个完整的计算框架，等待真实四组动物记录、个体声学标定和机制操纵后才可以升级为 animal-confirmatory。
