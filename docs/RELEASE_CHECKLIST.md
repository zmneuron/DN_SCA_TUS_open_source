# Release Checklist

- [ ] 项目 `LICENSE` 已确定；`LICENSE-PENDING.md` 已移除。
- [ ] Purkinje morphology 来源和再分发许可已确认。
- [ ] `cerebellar_models` 上游与许可已确认或已 clean-room 重写。
- [ ] canonical scaffold 派生资产可公开发布。
- [ ] `THIRD_PARTY.yml` 所有 blocking 项已关闭。
- [ ] Docker 中 NEST 3.9.0 和 `cerebmodule.so` 接口通过。
- [x] Conda smoke 通过（2026-07-11，独立解包环境）。
- [x] 四状态 clean-room `n=1` 通过（2026-07-11，内部 RC）。
- [x] DN58/DN59 合同与 CLI 回归通过（19 tests；全套 38 tests passed）。
- [ ] 主线 `n=10` 复验完成，结论强度按统计结果记录。
- [x] `python scripts/check_dependency_closure.py` 为 0 findings。
- [x] `SHA256SUMS` 与内部 RC 源码文件一致；archive 另附 `.sha256`。

以上勾选项仅适用于内部 release candidate，不解除许可证、第三方资产、Docker 和 `n=10` 的公开发布门。
