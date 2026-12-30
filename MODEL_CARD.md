# Model Card

## Current independent full-network rebuild

The canonical model for branch `codex/full-network-rebuild-20261219` is the fixed
reduced scaffold with model id `sca_lcn_tus_full_network`. It contains 22 reduced
populations and 2,576 simulated units, 50 dynamic pathways with 70,876 generated
edges, and 20 registered core pathways with 46,540 registered core edges. The
nominal neural time step is 0.1 ms. Population counts are engineering reduction
counts and are explicitly not biological cell counts. Every pathway in the
manifest is tagged `engineering`, and `biological_validation=false` remains
required.

The active populations and engineering counts are:

| Region | Population | Count | Representation |
|---|---|---:|---|
| Mossy-fiber input | `MF_L` | 100 | conductance LIF |
| Cerebellar cortex | `Granule_L`, `Golgi_L`, `Basket_L`, `Stellate_L`, `PC_L` | 1000, 50, 36, 36, 360 | conductance LIF |
| Lateral nucleus | `Lat_E_L`, `Lat_I_local_L`, `Lat_I_NO_L` | 225, 37, 112 | conductance LIF |
| Inferior olive | `IO_L` | 112 | conductance escape-IO |
| Interposed nucleus | `IPN_L` | 12 | conductance LIF |
| Brainstem | `RF_BS` | 16 | conductance LIF |
| Motor thalamus | `VL_R` | 64 | conductance LIF |
| Thalamic reticular nucleus | `TRN_R` | 16 | conductance LIF |
| Motor cortex | `CFA_L23E_R`, `CFA_L5ET_R`, `CFA_L6CT_R`, `CFA_I_R` | 64, 32, 32, 32 | conductance LIF |
| Spinal cord | `SpIN`, `MN` | 64, 128 | conductance LIF |
| Sensory encoders | `Ia`, `Skin` | 32, 16 | phase encoder |

The implemented engineering flow is

```text
Ia/Skin and MF inputs
  -> cerebellar cortex (Granule, Golgi, Basket, Stellate, PC)
  -> lateral nucleus (Lat_E, Lat_I_local, Lat_I_NO)
  -> IO, IPN, VL/TRN, motor cortex, brainstem, spinal interneurons and MN
  -> Ia/Skin feedback interfaces
```

The fixed graph includes MF, granule, Golgi, Purkinje, local inhibitory and
nucleo-olivary populations, plus the thalamic, cortical, brainstem, spinal and
sensory interface populations. `Golgi_L` has no declared MF-to-Golgi or
Granule-to-Golgi upstream pathway in the current manifest. This is a recorded
structural gap. It is not evidence that the biological cerebellar network lacks
those connections, and no unsupported edge is added while address, weight,
delay and EPSC/IPSC constraints are absent.

`PC_DN_E` has a historical backend alias containing
`purkinje_to_dn_excitatory_glutamatergic`. The manifest and runtime semantics
take precedence. Its source and target are `PC_L -> Lat_E_L`, its sign is
`inhibitory`, and its port is `IN`. The alias must not be used to infer a
transmitter identity.

## Conditions and ultrasound routes

The fixed conditions are `H_sham`, `H_TUS`, `D_sham` and `D_TUS`. The disease
profile for the D conditions is `SCA_unspecified` and has no activated subtype
parameters. All four conditions are `engineering_only`.

The five scientific competitor routes are `sham`, `direct_lcn`, `sensory_auditory`,
`off_focus` and `thermal`. The manifest records only the first four executable
engineering routes. `thermal` is an isolated blocked contract and never enters
the runner while temperature traces, calibration provenance and cell-specific
thermal response surfaces are absent. The manifest records a 480 kHz carrier prior for the non-sham routes, while pressure,
PRF and duty cycle remain unset. `direct_lcn` currently uses representative
lateral-nucleus targets, `sensory_auditory` uses a mossy-fiber/IO proxy, and
`off_focus` uses PC/IO/cortical proxy targets. These are route interfaces and
hypotheses, not evidence that the corresponding cells are directly stimulated.

The machine-readable route catalog is
`src/dn_sca_tus/full_network/tus_route_catalog.py`. Its independent audit is
`research/full_network_rebuild_20261219/cycle_127/tus_route_catalog_02/receipt.json`.

The route-control API requires explicit `synthetic_opt_in=True` before any
synthetic pressure or gain is used. Historical `500 Pa` and `1e-5 nS/Pa` values
are engineering fixtures only. There is no intracranial pressure calibration,
temperature record, or cell-type-specific transfer function. The TUS layer is a
single-cell engineering surrogate and cannot support treatment-dose or efficacy
claims.

Each signed transfer row now carries independent carrier-frequency, PRF and
duty-cycle ranges. A request outside a row's calibrated range produces zero
current for that target. The current 480 kHz value comes from the measured
frequency prior and does not establish a cellular transfer calibration.

The transfer request layer now enforces route-specific target sets. `direct_lcn`
accepts only `Lat_E_L`, `Lat_I_local_L` and `Lat_I_NO_L`, `sensory_auditory`
accepts only `MF_L` and `IO_L`, and `off_focus` accepts only `PC_L`, `IO_L` and
`CFA_L23E_R`. A cross-route target fails before current evaluation.

`run_bidirectional_route_control()` adds signed-current route controls. Each
requested population needs an independent transfer row, and the active route is
paired with sham on the same fixed scaffold. It supports positive and negative
current for `direct_lcn`, `sensory_auditory` and `off_focus`, while biphasic
requests require an explicit waveform. The route probe remains synthetic until
pressure, temperature and cell-response measurements are available.

`sensory_auditory` and `off_focus` may run only with an explicit
representative-only synthetic opt-in when a declared target lacks a population
field map. This keeps `IO_L` and other uncovered targets visible in the receipt
instead of treating them as measured exposure. `thermal` remains fail-closed.

The `synaptic_replay.py` layer binds one EPSC stream and one IPSC stream to a
common animal/cell/recording clock while retaining separate signed pA arrays.
Only an explicit `superpose()` call produces a synthetic engineering current for
runner insertion. The implementation does not assign EPSC to mossy fibers or
IPSC to Purkinje or local inhibitory sources. Real waveform calibration and
animal-level held-out prediction remain open requirements.

`truth_recovery.py` adds a synthetic-only calibration check. It fits PC
short-term release probability and recovery time using train animals, evaluates
on disjoint held-out animals, and checks exact EPSC/IPSC component charge on the
declared clock. The current receipt recovers the generated `U=0.48` and
`tau=55 ms` truth. These values are test fixtures, not SCA estimates. The
module does not activate a disease profile or a TUS transfer.

An additional fixed-seed counterexample found that a profile with local
inhibitory compensation and a profile without that compensation can produce
nearly identical Lat_E rate, CV2, ISI-CV and pause readouts. Under those
declared engineering tolerances the mechanism is non-identifiable. PC-evoked
IPSC measurements, local inhibitory evoked currents, common PC/MF event timing
and animal-level held-out spike trains are required before mechanism
attribution.

`clamp_quality.py` is the pre-calibration quality gate for future real
voltage-clamp files. It requires holding potential, liquid-junction potential,
series resistance, compensation fraction and temperature. Non-synthetic paired
EPSC/IPSC axes cannot be constructed without a passing quality receipt for
both components. The gate records the declared correction convention and does
not silently alter the pA waveform.

## Evidence boundary

The current branch has engineering tests, synthetic receipts, event-timing
checks, four-state mechanism exchange, EPSC/IPSC replay interfaces, animal-level
holdout contracts, and behavior data interfaces. It has no real animal samples,
no age-matched SCA subtype profile, no calibrated intracranial acoustic field,
and no closed neural-to-body behavior model. Therefore the scaffold can be
reproduced and audited, but it cannot establish SCA physiology, ultrasound
mechanism or treatment efficacy, or behavioral improvement.

- `validated` means software and the current abstraction layer passed their
  engineering checks. It does not mean animal or clinical efficacy is confirmed.
- `candidate` means a partial construction or repeatability gate has passed.
- `proxy` means a mechanism hypothesis interface only.
- `blocked` means required real input or an upstream gate is missing. It cannot
  produce an accepted biological conclusion.

## Historical mainline model

The older mainline model is retained for regression and provenance only. It
represents Purkinje cell, DN excitatory projection proxy, DN inhibitory proxy,
inferior olive and mossy-fiber input populations in a reduced PC-DN-IO network.
NEST uses enhanced-EGLIF point neurons. SWC files participate in spatial
placement, labels and connection constraints, not in a multicompartment
cable/HH solve. Its historical reference populations were PC 360, DN_E 225 and
IO 112, with condition-specific DN_I counts. It must not be conflated with the
current 22-population full-network rebuild.

Historical TUS in that model was a pressure/PRF/duty-to-`I_stim` single-cell
engineering surrogate. It did not solve skull acoustics, sonophore cavitation
or real DN mechanosensitive-channel dynamics. Historical
`mainline.sca_tus_overlay` also combined a PC-targeted surrogate current with
network calibration terms, so it cannot be used as a pure TUS causal effect.

TUS transfer rows marked `pending` are now blocked before route execution. A nonzero signed
current requires an explicit synthetic, cell-response, or animal evidence label, and synthetic
rows still require opt-in. This is an admission rule and does not calibrate pressure, temperature,
or target-cell response.

Non-synthetic TUS transfer rows require a source SHA-256 and one request cannot mix evidence
labels. The runner preserves `animal` and `cell_response` labels instead of reclassifying them as
synthetic. This provenance rule does not calibrate the acoustic field or establish efficacy.

The cycle-28 `AcousticCalibration` gate adds route-matched pressure, frequency, PRF and duty ranges,
pressure/field/temperature/protocol evidence hashes, and a temperature evidence method for every
non-synthetic transfer request. Missing calibration returns zero current and an explicit pending
status. Requests outside the declared calibration range are rejected. Synthetic transfers remain
available only through explicit opt-in. This is an engineering fail-closed rule and does not add
acoustic, disease or treatment evidence.

Cycle-32 closes the lower-level runner bypass. A direct `FullNetworkRunner.run_raw()` call using
`cell_response` or `animal` signed current must provide the matching `AcousticCalibration` object.
The runner rechecks route, pressure, carrier frequency, PRF, duty cycle, acoustic target and signed-current target coverage, and
stores the calibration record in `RunReceipt.tus_acoustic_provenance`. A label without that
provenance is rejected. This adds no acoustic data and does not change the synthetic-only or
biological-validation boundaries.

The common EPSC/IPSC time-axis object repeats the condition, split and evidence checks from the
underlying recording and rejects direct construction for protected `D_TUS` outcomes during
prospective development. A post-unblinding release must use a separate custody-bound entry point.
This prevents a manually assembled axis from bypassing the animal-level holdout contract.

The latest isolated engineering audit is recorded in `research/full_network_rebuild_20261219/cycle_17/`.
The historical cycle-16 target suite rerun after the access-gate repair produced 2,660 passed tests.
The current full `tests/unit` run is recorded as 3,232 passed, 43 failed and 14 errors, with the
failures concentrated in historical SCA1/WHS assets, old freeze hashes and fail-closed audits.
These are software and provenance checks. They do not add real animals or biological validation,
and the historical target-suite result must not be presented as a current full-suite pass.

Cycle-17 also contains a three-seed PC-loss versus intrinsic competitor comparison and a paired
direct-LCN synthetic TUS matrix across those profiles. The comparison shows that PC-loss-only and
intrinsic-only perturbations produce opposite Lat_E/Lat_I rate directions, while the signed TUS
inhibit/excite arithmetic remains an engineering transfer probe. These receipts do not select an
SCA mechanism, calibrate a TUS dose, or establish a recovery effect.

Read-only bridges to the open-source PC-DN source-silencing result, common-input controls and normal
CN inhibitory identity matrix are also recorded in cycle-17. They constrain the sign, negative-control
design and identity language used by this model. They do not provide SCA parameters, functional
projection labels or TUS transfer functions.

The cycle-17 normal PC-DCN short-latency bridge additionally checks 24 normal anesthetized rat pairs,
including 18 negative pairs within a source-defined 0-5 ms window. It supports the current inhibitory
sign and millisecond timing prior only. Species, anesthesia, nucleus and disease extrapolation remain
explicitly limited, and the bridge does not enter SCA or TUS fitting.

The cycle-17 TUS minimum plan keeps direct, sensory, off-focus and thermal explanations as competing
routes. Signed synthetic transfer is an engineering interface only. A cell-response or animal label
requires target-specific calibration, active sensory controls and animal-level held-out prediction.

## Cycle-30 provenance and identity gates

The canonical clean-environment wrapper was independently rerun with Python 3.10.12 in
`cycle_30/reproduction_smoke_02/`. The run checked the manifest architecture, the Golgi intake
contract and the projection-identity sidecar contract without running a network simulation. The
manifest digest remained
`0536abced8a5ff499f079da120ae83ad2424e79970848011656ccaf1b804e9f5`.

`projection_identity.py` is a metadata-only, fail-closed intake gate. It requires cell identity,
pre- and postsynaptic class where a synaptic component is recorded, projection target and identity
method for PC, MF and DN_I_NO records, source SHA-256, preparation, age, nucleus, animal-level split
and non-overlapping training/holdout animals. EPSC or IPSC labels alone never infer MF, PC, local
inhibition or nucleo-olivary identity. The gate can report `ready_for_coordinator_review`, but
`parameter_admission_allowed=false`, `automatic_activation=false`, and
`biological_validation=false` remain unconditional.

The cycle-30 integration audit and final machine check passed their engineering and provenance
checks. The first receipt-field assembly failure is retained in
`cycle_30/reproduction_smoke_01/FAILED_ATTEMPT_receipt_field_check.md`. These clean-environment
results verify entrypoint and metadata contracts only. They do not provide real animals, a disease
profile, a TUS transfer function or a behavioral validation.

`population_field_map.py` now provides a metadata-only intake contract for future multi-target
acoustic maps. It requires one record for every declared route target, source hashes, timing,
spatial coverage and individual registration. The gate never grants parameter admission or runner
integration. Until a population-wise field map is supplied, non-synthetic multi-target TUS requests
remain fail-closed at both route-control and runner layers.

## 2026-12-29 审查补充：PC 内在起搏边界

当前 `PC_L` 仍是确定性 conductance-LIF。模型可改变 PC→齿状核通路的工程权重，不能表示 PC 自身的 intrinsic pacemaking irregularity、适应或 spike-time noise。Mayoral-Palarz et al. 2022（DOI 10.1242/dmm.049514）报告 SCA3 中 PC 不规则放电同时具有内在与突触贡献，因此 PC 内在起搏模块标记为 **Rebuild / blocked pending PC spike data**。任何 SCA profile 或 TUS 结论都不得把 PC 通路权重变化解释为完整的 PC 病理机制。

## 2026-12-29 审查补充：DN rebound 边界

canonical full-network 的 `Lat_E_L`、`Lat_I_local_L` 和 `Lat_I_NO_L` 使用确定性 conductance-LIF。它们没有 AHP、Ca²⁺、适应或 rebound 状态。仓库旧 NEST/AdEx rebound 接口属于独立骨架，尚未集成到当前 scaffold。PC 抑制暂停后的 rebound 机制因此标记为 **Rebuild / blocked pending same-age DN physiology and integration validation**。

## 2026-12-29 审查补充：突触受体与共同时间轴

canonical pathway 使用通用 `EX/IN/SLOW/LATIN` 端口和合成释放动力学。EPSC/IPSC replay 与 common-time-axis 接口已经存在，受体特异性的 AMPA/NMDA/GABA/Gly 动力学尚未进入默认路径。PC、MF 和局部抑制机制拆分需要同一记录窗口的实测 EPSC/IPSC 后才能升级。

## 2026-12-29 当前 provenance 审查补充

cycle-81 的全网络时间步结果仍是数值敏感性诊断。未来工程收敛门和可执行入口位于
`research/full_network_rebuild_20261219/cycle_82/full_network_convergence_gate_v1/` 和
`cycle_82/future_convergence_runner/`。该门不追溯适用于 cycle-81。

旧的 Euler / exponential-midpoint integrator receipt 通过了旧版本自身的工程检查，但其
manifest 和 runner 哈希与当前版本不一致。当前 solver 验证因此保持
**Revise / blocked by source lineage mismatch**。未来入口位于
`cycle_83/future_solver_validation_runner/`，当前只完成 dry-run。

当前模块证据矩阵见
`research/full_network_rebuild_20261219/cycle_85/current_evidence_matrix_05/matrix.json`。
全局递归边界审查已区分顶层运行状态和公开数据、故障注入 fixture 的嵌套上下文。当前仍为
`SCA_unspecified`、`real_samples=0`、`animal_count=0`、`biological_validation=false`，且
`scientific_completion=false`。
