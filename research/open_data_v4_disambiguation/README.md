# Direct–sensory route disambiguation data

This evidence pack separates three non-equivalent evidence classes:

- `direct_cellular`: ultrasound responses with molecular or pharmacological intervention;
- `auditory_masking`: TUS, acoustic-control, masking and sham conditions in humans;
- `somatosensory_target_and_auditory_control`: S1/VPL evoked responses compared with independent auditory templates.

The pack is intentionally cross-region and hypothesis-only. It cannot identify `DN_E`,
`DN_I_local` or `DN_I_NO`, and it cannot be used to fit absolute DN conductance amplitudes.

Run:

```bash
.venv/bin/python scripts/research/build_direct_sensory_disambiguation_pack.py
```

Primary output:

`research/open_data_v4_disambiguation/derived/direct_sensory_disambiguation_gate.json`

The gate remains fail-closed until DN-focus, auditory-matched, peripheral
somatosensory-matched and off-focus controls are available in the same animal-level design.
