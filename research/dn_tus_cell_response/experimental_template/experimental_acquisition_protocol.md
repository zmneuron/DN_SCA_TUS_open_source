# 三类 DN 细胞超声响应实验采集规范

## 目标

分别获得以下细胞在同一可校准声学系统下的独立 pre/during/post 电生理响应：

- `dn_excitatory_glutamatergic`
- `dn_inhibitory_local`
- `dn_inhibitory_nucleo_olivary`

数据在满足身份、声学、时序、混杂和原始数据可追溯要求前，不得标记为 `direct_experimental`。

## 细胞身份硬门

- DN_E：使用 VGLUT2/SLC17A6 遗传标记、原位/免疫确认或经验证的谷氨酸能投射标记。
- DN_I_local：必须证明为局部抑制细胞；仅有 GAD/GlyT2 阳性不足以排除投射细胞。
- DN_I_NO：必须通过逆行 IO 示踪结合 GABA 能身份确认；不能仅凭小细胞体或低放电率推断。
- 每个细胞保存原始图像、示踪/荧光证据、切片坐标和盲法判定结果。

## 声学记录硬门

每个参数点必须记录：

- 自由场和颅内/切片位置的峰负压或峰值压力定义及校准方法。
- 载频、PRF、脉冲宽度、占空比、train 时长、train 间隔和总刺激时长。
- 换能器型号、孔径、焦距、耦合介质、入射方向、焦点位置和水听器校准日期。
- I_SPPA、I_SPTA、MI、温升及其计算或测量方法。
- 波形原始文件、声场文件和全部文件 SHA-256。

## 最小实验设计

- 每类细胞至少三个独立动物；每个方向候选参数点至少十个可分析细胞。
- 同一细胞优先采用随机化、配对的 sham 与 active 条件，并记录 washout。
- 至少包含：sham、DN-focus、off-focus、机械匹配/听觉控制和温度匹配控制。
- 刺激前基线不少于 5 s；刺激期覆盖完整 train；刺激后记录直至返回基线带，最短不少于 10 s。
- 原始膜电位、电流、spike timestamps 和采样时钟必须保存，不只保存汇总均值。
- 增强与抑制参数点独立获得，不允许通过电流变号或同一响应曲线外推构造另一方向。

## 输出指标

- pre/during/post firing rate。
- spike locking、ISI CV、burst fraction、pause depth 和 adaptation index。
- rebound peak、rebound latency 和 recovery time。
- 输入电阻、膜时间常数、基线状态和记录质量指标。
- 单细胞数据、动物级聚合、silent cells 和排除记录。

## 数据质控

- 预注册细胞排除标准；不得因方向不符而删除细胞。
- 保留所有失败记录和协议偏差。
- 声学参数超出校准域、温升超过预设安全界限或细胞身份不确定时，该记录不得进入正式响应面。
- 每个正式参数点需要独立重复，并要求方向一致；只有实验凸包内允许插值，禁止外推。
