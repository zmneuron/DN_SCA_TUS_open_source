# cycle-143 数据解锁清单

本清单把当前 strict readiness 的阻断项转换为真实数据接入条件。它不填充代理参数，也不把公开邻近数据升级为小鼠外侧核数据。

## 1. 声学靶向

必须提供：

- 设备和换能器型号
- 水中和经颅后的绝对压力标定，包含正峰、负峰、RMS、峰峰值和单位
- 载频、PRF、pulse width、duty cycle、train duration
- 三维声场坐标、网格间距、坐标系定义和 skull/brain 参数
- 独立水听器或等效标定设备的原始文件
- LCN、PC、IO、相邻核团的配准坐标
- 网格收敛和空间裁切往返测试

通过条件：声场 receipt 可复算，目标覆盖和邻近暴露均有独立空间证据。未通过前不得做剂量优化。

## 2. 三类 LCN 细胞响应

对 `Lat_E`、`Lat_I_local`、`Lat_I_NO` 分别记录：

- 物种、亚型、年龄、病程和性别
- 细胞身份标记和记录后鉴定
- 记录温度、脑片制备、whole-cell/current-clamp 模式
- TUS 前后膜电位、放电率、ISI、CV、CV2、暂停负担
- EPSC/IPSC 事件频率、幅度、上升/衰减时间和积分电荷
- 刺激参数和 sham/off-focus/sensory controls
- 动物 ID、脑片 ID、细胞 ID 和记录批次

通过条件：按独立动物分层，三类 response surface 各有合格点，训练与留出动物不重叠。细胞身份缺失时只能使用未分型 DN 结论。

## 3. SCA 病理 profile

必须先确定：

- SCA 亚型和具体动物模型
- 年龄、病程和疾病严重度
- 健康与 SCA 动物的匹配规则
- PC→LCN、MF→LCN、IO 侧枝和局部抑制的实测或可追溯证据
- 内在兴奋性和突触输入是否分开测量

通过条件：参数来源可追溯到原始动物数据或满足物种/脑区/细胞类型条件的原始文献。不得把转录组比例直接变成电导比例。

## 4. direct/sensory/off-focus 可辨识性

至少需要：

- direct-LCN 目标刺激
- auditory/sensory control
- off-focus 空间控制
- sham
- 上覆皮层和邻近核团的神经响应记录
- 刺激后恢复时间序列

通过条件：竞争路线对关键终点给出可区分预测，不能只凭 direct 与 sham 差异归因于直接细胞作用。

## 5. thermal route

必须获得：

- 实际温升记录或经过标定的温度场
- 温度传感器位置、时间分辨率和校准证书
- 温度对 LCN 神经元和突触传递的独立响应

在此之前 thermal 保持 Stop/blocked，不设置零温升。

## 6. 独立验证和行为

必须预先冻结：

- 动物级 train/validation/holdout 划分
- 主要终点、等效范围和排除规则
- 细胞聚合到动物的规则
- 平衡木事件定义和有效步数规则
- 预测后才揭盲的 TUS 组自发放电数据

通过条件：独立动物留出完成且无数据泄漏。行为数据缺失时保持 `incomplete=true`，不能填零。

## 7. 恢复正式校准的最小顺序

```text
声学标定
→ 细胞身份和三类 LCN response
→ SCA subtype profile
→ direct/sensory/off-focus controls
→ frozen animal-level holdout
→ mechanism exchange
→ 行为关联
```

任一关键门失败时，暂停依赖该门的参数优化，保留工程和描述性结论。
