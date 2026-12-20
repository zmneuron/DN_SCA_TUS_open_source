# 外部行为和轨迹的实际接入边界

2026-12-20。原版文件及摘要见 [history](cycle_09/history)。试次和保管端协议见 [平衡木接入说明](../../models/full_network/animal_data_templates/BEAM.md)，合成例见 [第九轮](cycle_09/protocol.md)。

**登记入口**　完整的动物名单、预排表和预定参数先冻结。保管端用 `beam_intake.assemble_forms` 复核脱敏片段标注和原始时钟，形成 `beam-trial/2`，每个试次同时容纳步、事件和帧。全体样本再次登记后，经 `beam.evaluate_beam` 核对签收和顺序才能计分。观察员不接触保管端文件。

**轨迹**　帧标识有 animal_id、sample_id、unit_id、phase 和 ordinal，另含 frame、time_s、limb、position_cm、velocity_cm_s、contact、missing_reason。按足分别核对。覆盖相对释放至终止的观察时长。采用相邻可见、连续且未超最大间隔的帧，左端持有接触与有符号速度。未覆盖不补。可比较帧数为 0 时无法判断步与帧是否一致。过梁速率另按起线至终线的距离和时差计算。

**兼容入口**　原六列 `animal_id,time_s,limb,position_cm,velocity_cm_s,contact` 只作单鼠诊断。它不记录试次或帧号，不能识别跳帧、注册留出或确证来源。`load_body_trace` 接受 pending 或 synthetic，`split_body_trace` 仅能依照已登记合成开发名单索引单鼠，禁止 D_TUS 及留出访问。`model_status=unregistered_trace_diagnostic`。

**生成边界**　行为汇总不驱动神经网络。未接入实际身体时不能声称模拟足落点或平衡。参见 [机体设计与否定条件](cycle_09/body_design.md)。
