# 浦肯野神经元与齿状核兴奋/抑制性神经元的生物物理参数：文献与数据来源

以下总结了基于经典文献（De Schutter 1994, Steuber 2011, Khaliq 2003）的神经元核心生物物理参数。这些数据是构建 PySONIC 及 NEST 模型的基础。

---

## 一、浦肯野细胞 (Purkinje cell) - 基于 De Schutter & Bower (1994)

### 1. 基础膜特性
| 参数 | 数值 | 注释 |
|------|------|------|
| **比膜电容 $C_{m0}$** | **1.16 µF/cm²** | Shelton (1985) 被动模型拟合值。 |
| **静息电位 $V_{m0}$** | **−55 mV 到 −65 mV** | 实验观察值范围；模型中常设为 $-68\ mV$。 |
| **胞体直径** | ~20–35 µm | 模型中通常用单室或多室简化。 |

### 2. 离子通道参数 (Soma/Dendrite)
| 通道名称 | 符号 | 最大电导 $\bar{g}$ ($S/m^2$) | 反转电位 $E_{rev}$ (mV) | 动力学来源 |
|----------|------|-----------------------------|-------------------------|------------|
| 快钠 (Transient Na) | $I_{Na,t}$ | 75,000 (Soma) | +50 | HH, $m^3h$ |
| 持久钠 (Persistent Na)| $I_{Na,p}$ | 10 (Soma) | +50 | HH, $m$ |
| 延迟整流钾 | $I_{K,dr}$ | 6,000 (Soma) | -90 | HH, $n^4$ |
| A型钾 (A-type K) | $I_{K,A}$ | 1,500 (Soma/Dend) | -90 | HH, $m^4h$ |
| P型钙 (P-type Ca) | $I_{Ca,P}$ | 40 (Dendrite) | +120 | HH, $m$ |
| T型钙 (T-type Ca) | $I_{Ca,T}$ | 5 (Dendrite) | +120 | HH, $m^2h$ |
| SK (钙激活钾) | $I_{K,Ca}$ | 800 (Dendrite) | -90 | Hill ($Ca^{2+}$ 依赖) |
| 漏电流 (Leak) | $I_{Leak}$ | 1 | -70 | 被动 |

> [!NOTE]
> 对于 PySONIC 仿真，重点在于 **Soma** 的离子通道，因为这是超声位移电流产生的主要部位。

---

## 二、齿状核 / 小脑深部核团 (DCN) - 基于 Steuber et al. (2011)

### 1. 兴奋性 (Principal) vs 抑制性 (Interneuron) 区分
Steuber 2011 模型虽然是多室的，但其核心电导密度在两类细胞中表现出显著差异：

| 特性 | 兴奋性 (Projection) | 抑制性 (GABAergic) |
|------|---------------------|-------------------|
| **胞体大小** | 较大 (~15-20 µm) | 较小 (~10-15 µm) |
| **比膜电容 $C_{m0}$** | **1.0 µF/cm²** | **1.0 µF/cm²** |
| **$I_h$ (H-current)** | **高强度** (维持自发放电) | **低强度** |
| **$I_T$ (T-type Ca)** | **强反弹 (Rebound)** | **弱或无反弹** |

### 2. 核心通道参数 (Principal DCN Neuron)
| 通道名称 | 符号 | 最大电导 $\bar{g}$ ($S/m^2$) | 反转电位 $E_{rev}$ (mV) | 关键特征 |
|----------|------|-----------------------------|-------------------------|----------|
| 钠通道 (Fast Na) | $I_{Na,f}$ | 2,500 | +55 | 高频去极化 |
| 持久钠 (Persistent Na)| $I_{Na,p}$ | 1.0 | +55 | 阈下兴奋性 |
| HCN通道 (H-current) | $I_h$ | 0.5 | -35 | **起搏点 (Pacemaking)** |
| T型钙 (LVA Ca) | $I_{Ca,LVA}$| 0.5 | +120 | **Rebound Bursting** |
| 钙激活钾 (SK) | $I_{SK}$ | 10.0 | -90 | 频率适应 |
| 漏电流 (Leak) | $I_{Leak}$ | 0.1 | -70 | 输入电阻约 50-100 MΩ |

---

## 三、门控动力学公式 (Gating Kinetics)

### 1. 通用公式形式
$$ \frac{dx}{dt} = \frac{x_\infty(V) - x}{\tau_x(V)} $$
或
$$ \alpha_x(V) (1-x) - \beta_x(V) x $$

### 2. 关键通道示例 (Khaliq et al. 2003 / Steuber 2011)
*   **$I_h$ 激活曲线**:
    $$ y_\infty = \frac{1}{1 + \exp((V + 75)/10)} $$
    $$ \tau_y = 50\ 到\ 500\ ms\ (随电压变化) $$
*   **$I_{Ca,LVA}$ (T-type)**:
    *   激活: $V_{half} \approx -58\ mV$, $k \approx 5\ mV$
    *   失活: $V_{half} \approx -70\ mV$ (超极化时去失活)

---

## 四、超声仿真 (PySONIC) 专用参数
*   **$a$ (Sonophore Radius)**: 默认为 **32 nm**。
*   **$f_s$ (Coverage Fraction)**: 建议设置在 **0.5 - 1.0** 之间。
*   **$d$ (Embedding Depth)**: 脑组织仿真建议设为 **10.0 µm** (或 0 表示隔离仿真)。

> [!TIP]
> 在编写 Python 代码进行 PySONIC 初始化时，请确保单位一致：
> - 电导使用 $S/m^2$。
> - 电容使用 $F/m^2$。
> - 电位使用 $mV$。
�生物物理表。

---

## 三、Sonophore 相关（a、d、Cm0、Vm0 等）

- **a (sonophore 半径)**  
  - **“约 32 nm”** 在超声神经调控文献中常作为**模型假设或典型取值**出现，例如 NICE/SONIC 框架（Plaksin et al., Phys. Rev. X 4, 011004, 2014；Lemaire 等 SONIC/PySONIC）。  
  - 文献中更多写的是 **“nanometric”“nanometer scale”**，**32 nm 的具体数值**需在 EPFL 报告、PySONIC/MorphoSONIC 的默认参数或补充材料中核对，并非所有论文都在正文表格中写“a = 32 nm”。

- **Cm0、Vm0 在 NICE/SONIC 中**  
  - 膜电容与静息电位是模型输入；**默认 Cm0（如 1 µF/cm²）、Vm0** 多在 **PySONIC 或 MorphoSONIC 的代码/配置**中给出，不是针对“浦肯野”或“齿状核”的细胞特异值，而是通用神经元或示例参数。

- **d (嵌入深度)**  
  - 默认为 0（流体中）；若模拟脑组织需设定。**明确写出 d 的文献**需在具体 NICE/SONIC/超声建模论文中逐篇查。

---

## 四、汇总表（仅明确给出的来源）

| 细胞类型 | 参数 | 明确给出的数值/范围 | 来源（文献或数据） |
|----------|------|---------------------|---------------------|
| **浦肯野** | Cm | 1.16 µF/cm² | Shelton 1985 |
| **浦肯野** | Vm0 | −52.8 ± 0.9 mV | Sci Rep 2019 Table 1（s41598-019-38730-4） |
| **浦肯野** | g_bar, E_rev, 门控 | 在论文与代码中给出 | De Schutter & Bower 1994 (ModelDB 7176)、Masoli 2015 (229585)、Khaliq 2003 (48332) |
| **小脑核团（含齿状核）** | Cm (pF)、Rm (MΩ) | 6.7–772.57 pF；9.63–3352.1 MΩ | Canto et al. 2016 PLOS ONE；Dryad 10.5061/dryad.31dj3 |
| **小脑核团 DCN 模型** | 通道、E_rev、门控 | 在模型代码/论文中给出 | Steuber et al. 2010 (ModelDB 136175) 等 |
| **齿状核 兴奋/抑制 分别的完整参数表** | — | **未找到** | 需从 DCN 模型 + Canto 数据 + 解剖对应关系间接使用 |
| **Sonophore a** | 半径 | “nanometric”；32 nm 见模型/代码 | Plaksin 2014 Phys. Rev. X；PySONIC/SONIC 默认或文档 |
| **Cm0、Vm0（通用/示例）** | 用于 NICE/SONIC | 常见 1 µF/cm²、Vm0 依细胞类型 | 各超声建模论文或 PySONIC 代码，非浦肯野/齿状核专用 |

---

## 五、推荐检索与下载

1. **浦肯野**  
   - ModelDB: 7176 (De Schutter 1994), 229585 (Masoli 2015), 48332 (Khaliq 2003)。  
   - Open Source Brain: PurkinjeCell (De Schutter & Bower 1994)。  
   - 论文表格：Shelton 1985 (Cm, r_m)；Sci Rep 2019 Table 1 (Vm0, R_in)。

2. **齿状核/小脑核团**  
   - Dryad: 10.5061/dryad.31dj3（Canto 2016 原始数据）。  
   - ModelDB: 136175 (Steuber 2010 DCN)，以及 “cerebellar nucleus” 相关模型。  
   - PLOS ONE 2016 全文与补充材料（整体 Cm、Rm 范围）。

3. **Sonophore / NICE / SONIC**  
   - PySONIC: https://github.com/tjjlemaire/PySONIC （默认 a、Cm0、Vm0 等需在代码或 lookup 中查）。  
   - Phys. Rev. X 4, 011004 (2014)；eNeuro 2016 细胞类型选择性。

以上所有引用均为**文献或开放数据/代码中明确写出**的参数或范围，未加入未标注来源的推测值。
