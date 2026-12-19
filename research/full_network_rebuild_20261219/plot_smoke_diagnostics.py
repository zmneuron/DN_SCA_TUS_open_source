from pathlib import Path
import json
import matplotlib.pyplot as plt

ROOT = Path(__file__).resolve().parent
payload = json.loads((ROOT / 'smoke_receipts.json').read_text())
if isinstance(payload, dict):
    rows = payload.get('receipts', [])
else:
    rows = payload
if not isinstance(rows, list) or not rows:
    raise ValueError('smoke_receipts.json contains no receipt rows')
required = {'dt_ms', 'condition', 'n_spikes', 'terminal_dose'}
missing = required - set(rows[0])
if missing:
    raise ValueError(f'smoke receipt rows are missing fields: {sorted(missing)}')
dts = sorted({row['dt_ms'] for row in rows})
conditions = ['H_sham', 'D_sham', 'H_TUS', 'D_TUS']
colors = {'H_sham': '#6B7280', 'D_sham': '#C2410C', 'H_TUS': '#2563EB', 'D_TUS': '#7C3AED'}
labels = {'H_sham': 'H sham', 'D_sham': 'D sham', 'H_TUS': 'H TUS', 'D_TUS': 'D TUS'}
fig, axes = plt.subplots(1, 2, figsize=(8.4, 3.5), constrained_layout=True)
for condition in conditions:
    subset = [row for row in rows if row['condition'] == condition]
    subset.sort(key=lambda row: row['dt_ms'])
    axes[0].plot([r['dt_ms'] for r in subset], [r['n_spikes'] for r in subset], marker='o', lw=2,
                 color=colors[condition], label=labels[condition])
    axes[1].plot([r['dt_ms'] for r in subset],
                 [r['terminal_dose']['delivered_alpha_area_nS_ms'] for r in subset],
                 marker='o', lw=2, color=colors[condition], label=labels[condition])
axes[0].set_xlabel('Integration step (ms)')
axes[0].set_ylabel('Spikes in 20 ms smoke run')
axes[1].set_xlabel('Integration step (ms)')
axes[1].set_ylabel('Delivered alpha area (nS ms)')
for ax in axes:
    ax.set_xticks(dts)
    ax.grid(True, alpha=0.25)
    ax.spines[['top', 'right']].set_visible(False)
axes[0].legend(frameon=False, fontsize=8, loc='best')
fig.suptitle('Full-network engineering smoke diagnostics', fontsize=12)
fig.text(0.5, -0.03, 'Not biological validation. SCA and TUS parameters are engineering placeholders.', ha='center', fontsize=8)
fig.savefig(ROOT / 'smoke_diagnostics.png', dpi=300, bbox_inches='tight')
fig.savefig(ROOT / 'smoke_diagnostics.svg', bbox_inches='tight')
