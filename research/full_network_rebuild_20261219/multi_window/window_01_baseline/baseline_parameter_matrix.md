# 窗口一参数证据矩阵

说明：当前值来自工程源码，不是动物参数。DOI 只登记主窗口已经核对到的直接或邻近证据。图号/表号、物种、年龄、核团、细胞身份、记录温度和记录模式若未在当前 source card 中逐字段提供，写为“未登记”，不作推断。外推限制用于阻止把结构先验直接提升为 SCA/TUS 拟合参数。

## 群体内在参数

| 群体 | C pF | gL nS | EL mV | Vth mV | Vreset mV | refractory ms | bias pA | tau_ex ms | tau_in ms | tau_slow ms | DOI | 图/表 | 物种/年龄/核团/身份 | 温度/记录模式 | 外推限制 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---|---|---|
| Granule_L | 80.0 | 8.0 | -70.0 | -50.0 | -62.0 | 2.0 | 180.0 | 1.0 | 3.0 | 20.0 | 10.3389/fncom.2019.00035; 10.1016/j.neuroscience.2009.01.028 | 未登记 | 未登记 | 未登记 | 工程 LIF 值；不能直接映射到目标物种、年龄或 SCA 亚型 |
| Golgi_L | 120.0 | 10.0 | -65.0 | -45.0 | -58.0 | 2.0 | 120.0 | 1.0 | 4.0 | 30.0 | 10.3389/fncom.2019.00035; 10.1016/j.neuroscience.2009.01.028 | 未登记 | 未登记 | 未登记 | 工程 LIF 值；不能直接映射到目标物种、年龄或 SCA 亚型 |
| MF_L | 120 | 8 | -65 | -50 | -65 | 1 | 117 | 2 | 3 | 3 | 10.3389/fncom.2019.00035; 10.1016/j.neuroscience.2009.01.028 | 未登记 | 未登记 | 未登记 | 工程 LIF 值；不能直接映射到目标物种、年龄或 SCA 亚型 |
| PC_L | 334.0 | 16.7 | -65.0 | -50.0 | -69.0 | 2.0 | 565 | 1.1 | 2.8 | 2.0 | 10.1523/JNEUROSCI.2789-11.2011; 10.1007/s12311-020-01179-7 | 未登记 | 未登记 | 未登记 | 工程 LIF 值；不能直接映射到目标物种、年龄或 SCA 亚型 |
| Lat_I_NO_L | 56.0 | 1.0 | -40.0 | -39.0 | -55.0 | 3.0 | 22 | 3.64 | 1.14 | 2.0 | 10.1242/dmm.049514 | 未登记 | 未登记 | 未登记 | 工程 LIF 值；不能直接映射到目标物种、年龄或 SCA 亚型 |
| Basket_L | 45.0 | 6.0 | -68.0 | -50.0 | -60.0 | 2.0 | 100.0 | 1.0 | 4.0 | 20.0 | 10.3389/fncom.2019.00035; 10.1016/j.neuroscience.2009.01.028 | 未登记 | 未登记 | 未登记 | 工程 LIF 值；不能直接映射到目标物种、年龄或 SCA 亚型 |
| Lat_E_L | 142.0 | 7.1 | -65.0 | -46.0 | -68.0 | 0.6 | 185 | 1.2 | 2.5 | 100.0 | 10.1242/dmm.049514 | 未登记 | 未登记 | 未登记 | 工程 LIF 值；不能直接映射到目标物种、年龄或 SCA 亚型 |
| Stellate_L | 45.0 | 6.0 | -68.0 | -50.0 | -60.0 | 2.0 | 100.0 | 1.0 | 4.0 | 20.0 | 10.3389/fncom.2019.00035; 10.1016/j.neuroscience.2009.01.028 | 未登记 | 未登记 | 未登记 | 工程 LIF 值；不能直接映射到目标物种、年龄或 SCA 亚型 |
| IO_L | 200.0 | 18.1818181818 | -60.0 | -39.9 | -45.0 | 1.0 | 300.0 | 1.0 | 60.0 | 2.0 | 10.1242/dmm.049514 | 未登记 | 未登记 | 未登记 | 工程 LIF 值；不能直接映射到目标物种、年龄或 SCA 亚型 |
| Lat_I_local_L | 45.0 | 2.25 | -70.0 | -52.0 | -70.0 | 4.0 | 55 | 1.2 | 25.0 | 2.0 | 10.1242/dmm.049514 | 未登记 | 未登记 | 未登记 | 工程 LIF 值；不能直接映射到目标物种、年龄或 SCA 亚型 |

## 目标通路参数

| 通路 | 源→靶 | 边数 | 极性 | 延迟 ms | 峰值 nS | DOI | 图/表 | 物种/年龄/核团/身份 | 温度/记录模式 | 外推限制 |
|---|---|---:|---|---:|---:|---|---|---|---|---|
| mossy_fibers_to_purkinje | MF_L→PC_L | 12600 | excitatory | 4.5 | 0.5 | 10.1016/j.neuroscience.2009.01.028; 10.3389/fncom.2019.00035 | 未登记 | 未登记 | 未登记 | reduced scaffold 地址、权重和时延是工程合同；邻近文献不能提供本模型定量值 |
| mossy_fibers_to_dn_excitatory_glutamatergic | MF_L→Lat_E_L | 1125 | excitatory | 1.5 | 1.5 | 10.1016/j.neuroscience.2009.01.028; 10.3389/fncom.2019.00035 | 未登记 | 未登记 | 未登记 | reduced scaffold 地址、权重和时延是工程合同；邻近文献不能提供本模型定量值 |
| mossy_fibers_to_dn_excitatory_glutamatergic_slow | MF_L→Lat_E_L | 1125 | excitatory | 1.5 | 1.5 | 10.1016/j.neuroscience.2009.01.028; 10.3389/fncom.2019.00035 | 未登记 | 未登记 | 未登记 | reduced scaffold 地址、权重和时延是工程合同；邻近文献不能提供本模型定量值 |
| purkinje_to_dn_excitatory_glutamatergic | PC_L→Lat_E_L | 11250 | inhibitory | 2.0 | 0.8 | 10.1523/JNEUROSCI.0401-14.2014; 10.7554/eLife.91483 | 未登记 | 未登记 | 未登记 | reduced scaffold 地址、权重和时延是工程合同；邻近文献不能提供本模型定量值 |
| dn_inhibitory_local_to_excitatory | Lat_I_local_L→Lat_E_L | 1267 | inhibitory | 2.0 | 0.05 | 未登记 | 未登记 | 未登记 | 未登记 | reduced scaffold 地址、权重和时延是工程合同；邻近文献不能提供本模型定量值 |
| dn_excitatory_to_inhibitory_local | Lat_E_L→Lat_I_local_L | 1681 | excitatory | 2.0 | 0.3 | 未登记 | 未登记 | 未登记 | 未登记 | reduced scaffold 地址、权重和时延是工程合同；邻近文献不能提供本模型定量值 |
| io_to_purkinje | IO_L→PC_L | 360 | excitatory | 4.0 | 30.0 | 未找到匹配的当前目标核团定量原始记录 | 未登记 | 未登记 | 未登记 | reduced scaffold 地址、权重和时延是工程合同；邻近文献不能提供本模型定量值 |
| dn_inhibitory_nucleo_olivary_to_io | Lat_I_NO_L→IO_L | 672 | inhibitory | 3.0 | 0.045 | 未找到匹配的当前目标核团定量原始记录 | 未登记 | 未登记 | 未登记 | reduced scaffold 地址、权重和时延是工程合同；邻近文献不能提供本模型定量值 |
| purkinje_to_dn_inhibitory_nucleo_olivary | PC_L→Lat_I_NO_L | 3920 | inhibitory | 3.5 | 0.15 | 10.1523/JNEUROSCI.0401-14.2014; 10.7554/eLife.91483 | 未登记 | 未登记 | 未登记 | reduced scaffold 地址、权重和时延是工程合同；邻近文献不能提供本模型定量值 |
| dn_excitatory_to_inhibitory_nucleo_olivary | Lat_E_L→Lat_I_NO_L | 2588 | excitatory | 2.0 | 0.2 | 未登记 | 未登记 | 未登记 | 未登记 | reduced scaffold 地址、权重和时延是工程合同；邻近文献不能提供本模型定量值 |
| dn_inhibitory_local_to_local | Lat_I_local_L→Lat_I_local_L | 177 | inhibitory | 2.0 | 0.5 | 未登记 | 未登记 | 未登记 | 未登记 | reduced scaffold 地址、权重和时延是工程合同；邻近文献不能提供本模型定量值 |
| dn_inhibitory_local_to_nucleo_olivary | Lat_I_local_L→Lat_I_NO_L | 391 | inhibitory | 2.0 | 0.1 | 未登记 | 未登记 | 未登记 | 未登记 | reduced scaffold 地址、权重和时延是工程合同；邻近文献不能提供本模型定量值 |
| dn_rim_excitatory_to_excitatory | Lat_E_L→Lat_E_L | 4050 | excitatory | 1.5 | 0.4 | 未登记 | 未登记 | 未登记 | 未登记 | reduced scaffold 地址、权重和时延是工程合同；邻近文献不能提供本模型定量值 |
| io_to_dn_excitatory_glutamatergic | IO_L→Lat_E_L | 2250 | excitatory | 4.0 | 0.4 | 未找到匹配的当前目标核团定量原始记录 | 未登记 | 未登记 | 未登记 | reduced scaffold 地址、权重和时延是工程合同；邻近文献不能提供本模型定量值 |
| io_to_dn_inhibitory_local | IO_L→Lat_I_local_L | 148 | excitatory | 4.0 | 0.4 | 未找到匹配的当前目标核团定量原始记录 | 未登记 | 未登记 | 未登记 | reduced scaffold 地址、权重和时延是工程合同；邻近文献不能提供本模型定量值 |
| io_to_dn_inhibitory_nucleo_olivary | IO_L→Lat_I_NO_L | 448 | excitatory | 4.0 | 0.4 | 未找到匹配的当前目标核团定量原始记录 | 未登记 | 未登记 | 未登记 | reduced scaffold 地址、权重和时延是工程合同；邻近文献不能提供本模型定量值 |
| mossy_fibers_to_dn_inhibitory_local | MF_L→Lat_I_local_L | 185 | excitatory | 1.5 | 1.0 | 10.1016/j.neuroscience.2009.01.028; 10.3389/fncom.2019.00035 | 未登记 | 未登记 | 未登记 | reduced scaffold 地址、权重和时延是工程合同；邻近文献不能提供本模型定量值 |
| mossy_fibers_to_dn_inhibitory_nucleo_olivary | MF_L→Lat_I_NO_L | 560 | excitatory | 1.5 | 0.5 | 10.1016/j.neuroscience.2009.01.028; 10.3389/fncom.2019.00035 | 未登记 | 未登记 | 未登记 | reduced scaffold 地址、权重和时延是工程合同；邻近文献不能提供本模型定量值 |
| purkinje_to_dn_inhibitory_local | PC_L→Lat_I_local_L | 1295 | inhibitory | 3.0 | 0.02 | 10.1523/JNEUROSCI.0401-14.2014; 10.7554/eLife.91483 | 未登记 | 未登记 | 未登记 | reduced scaffold 地址、权重和时延是工程合同；邻近文献不能提供本模型定量值 |
| olivary_to_olivary_registered | IO_L→IO_L | 448 | inactive | 2.0 | 0.0 | 未找到匹配的当前目标核团定量原始记录 | 未登记 | 未登记 | 未登记 | reduced scaffold 地址、权重和时延是工程合同；邻近文献不能提供本模型定量值 |
| Ia_to_MF | Ia→MF_L | 400 | excitatory | 7.0 | 0.22 | 未登记 | 未登记 | 未登记 | 未登记 | reduced scaffold 地址、权重和时延是工程合同；邻近文献不能提供本模型定量值 |
| Skin_to_MF | Skin→MF_L | 200 | excitatory | 6.0 | 0.38 | 未登记 | 未登记 | 未登记 | 未登记 | reduced scaffold 地址、权重和时延是工程合同；邻近文献不能提供本模型定量值 |
| Lat_to_VL | Lat_E_L→VL_R | 768 | excitatory | 3.0 | 1.0 | 未登记 | 未登记 | 未登记 | 未登记 | reduced scaffold 地址、权重和时延是工程合同；邻近文献不能提供本模型定量值 |
| MF_to_Granule | MF_L→Granule_L | 8000 | excitatory | 2.0 | 0.5 | 10.1016/j.neuroscience.2009.01.028; 10.3389/fncom.2019.00035 | 未登记 | 未登记 | 未登记 | reduced scaffold 地址、权重和时延是工程合同；邻近文献不能提供本模型定量值 |
| Golgi_to_Granule | Golgi_L→Granule_L | 4000 | inhibitory | 2.0 | 0.2 | 10.1016/j.neuroscience.2009.01.028; 10.3389/fncom.2019.00035 | 未登记 | 未登记 | 未登记 | reduced scaffold 地址、权重和时延是工程合同；邻近文献不能提供本模型定量值 |
| Granule_to_PC | Granule_L→PC_L | 2160 | excitatory | 2.0 | 0.5 | 10.1016/j.neuroscience.2009.01.028; 10.3389/fncom.2019.00035 | 未登记 | 未登记 | 未登记 | reduced scaffold 地址、权重和时延是工程合同；邻近文献不能提供本模型定量值 |
| Granule_to_Basket | Granule_L→Basket_L | 360 | excitatory | 2.0 | 0.3 | 10.1016/j.neuroscience.2009.01.028; 10.3389/fncom.2019.00035 | 未登记 | 未登记 | 未登记 | reduced scaffold 地址、权重和时延是工程合同；邻近文献不能提供本模型定量值 |
| Granule_to_Stellate | Granule_L→Stellate_L | 360 | excitatory | 2.0 | 0.3 | 10.1016/j.neuroscience.2009.01.028; 10.3389/fncom.2019.00035 | 未登记 | 未登记 | 未登记 | reduced scaffold 地址、权重和时延是工程合同；邻近文献不能提供本模型定量值 |
| Basket_to_PC | Basket_L→PC_L | 1800 | inhibitory | 2.0 | 0.1 | 未登记 | 未登记 | 未登记 | 未登记 | reduced scaffold 地址、权重和时延是工程合同；邻近文献不能提供本模型定量值 |
| Stellate_to_PC | Stellate_L→PC_L | 1800 | inhibitory | 2.0 | 0.1 | 未登记 | 未登记 | 未登记 | 未登记 | reduced scaffold 地址、权重和时延是工程合同；邻近文献不能提供本模型定量值 |

## 被动、F-I 和突触读出参数

| 参数 | 当前状态 | DOI/图表 | 物种/年龄/核团/身份 | 温度/记录模式 | 外推限制 |
|---|---|---|---|---|---|
| 自发率、ISI-CV、CV2、长暂停 | 已对 8 个 synthetic runs 计算，静默指标保留未定义 | 未登记匹配的健康外侧核原始记录 | 未登记 | 未登记 | engineering smoke，不是健康生理验证 |
| F-I | 固定图内首个单元直流探针 | Shakkottai 2011、Bushart 2021 仅为 PC/SCA 竞争背景 | 未登记 | 未登记 | 不能把嵌入网络 probe 当作 patch F-I |
| 输入电阻、膜时间常数 | Golgi/PC/Lat_E 工程探针，部分 tau 未定义 | 未登记 | 未登记 | 未登记 | 需要同制备 current-clamp/voltage-clamp 原始波形 |
| 反跳放电 | PC probe 13 spikes，Golgi/Lat_E 0 | 未登记 | 未登记 | 未登记 | 不能升级为细胞身份或疾病表型 |
| EPSC/IPSC | 端口 EX/IN/SLOW 工程事件统计，`measured_EPSC_IPSC=false` | Husson 2014 可作正常 PC→CN 来源先验；Golgi 连接见 Nakanishi 2009 | 未登记 | 未登记 | 需原始波形、液接修正、串联电阻、身份和动物级留出 |
