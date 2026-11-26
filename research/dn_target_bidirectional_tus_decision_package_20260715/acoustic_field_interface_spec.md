# 深部DN声场接口规范

## 支持格式

首选HDF5，允许NPZ作为开发回退。必须包含：

- `coordinates`: `N×3`，单位必须声明。
- `pressure_peak_kpa`: `N`或三维网格。
- `phase_rad`: 与压力同形；没有相位时必须显式标记缺失。
- `carrier_freq_hz`。
- `coordinate_system`、`origin`、`axis_order`和仿射变换。
- `source_tool`、版本、commit、求解器和材料参数。
- skull、CSF和脑组织声学参数及来源。
- 网格间距、边界条件、焦点、换能器几何和驱动方式。
- 温升、MI、I_SPPA和I_SPTA估算；缺失时不得通过安全门。

## 采样流程

1. 将scaffold坐标转换到压力图坐标系。
2. 对所有DN_E、DN_I_local、DN_I_NO和PC坐标进行三线性采样。
3. 拒绝超出压力图包围盒的细胞；禁止静默裁剪。
4. 输出每类细胞压力、相位、离焦比例和插值距离。
5. 所有DN细胞均暴露于物理场；不能按细胞类型人为改变压力。
6. 只有响应面阶段可产生细胞类型差异。

## 解析回退

- `field_evidence_level=analytic_proxy`。
- 必须记录横向/轴向FWHM、焦点和坐标尺度来源。
- 禁止用于安全、临床、真实颅骨传输或焦点偏移声明。
- 当前scaffold上的500/100参数只用于接口测试，不是推荐换能器参数。

## Fail-closed规则

- 坐标系、单位、仿射或载频缺失时拒绝运行。
- 压力图与scaffold未重叠时拒绝运行。
- PC的P95压力超过DN P50的25%时，不能标记为DN-selective。
- 超出声场仿真声压、频率或材料参数范围时拒绝外推。
- 没有sham和偏离焦点配置时不能进入网络因果验收。
