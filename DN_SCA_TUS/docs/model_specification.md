# Model specification

## Scope

The project asks how reducing effective PC inhibition changes a dentate circuit and how a local acoustic proxy coupled to competing mechanosensitive cation and K2P currents changes that response. The first implementation excludes thalamus, motor cortex, spinal cord, muscle, behaviour, and unvalidated granular-layer reconstruction.

## M0 and M1

The healthy reference has MF, PC, DN_E, DN_I_local, DN_I_NO, and IO populations with counts 100, 360, 225, 37, 112, and 112. These are engineering scaffold counts. Healthy and SCA share all inputs, intrinsic parameters, and topology. SCA changes only

`g_PC→DN^SCA(t) = alpha * g_PC→DN^healthy(t)`

with `0 <= alpha <= 1`. The first experiment uses `alpha=0.5` as a hypothesis setting and does not call it a clinical stage.

## M2

The acoustic field stores pressure, carrier frequency, PRF, pulse width, duty cycle, and train timing. The dimensionless proxy is `q=B(t)(p_amp/p_ref)^2`. It is not membrane tension. Two dynamic gates use a Hill steady state and separate on/off time constants. Currents use the outward-positive convention

`I_TUS = g_cat*x_cat*(V-E_cat) + g_K*x_K*(V-E_K)`.

The reference implementation updates gate states at the pulse-envelope timescale. It does not discretise the MHz carrier.

## M3 and contrasts

The formal run executes Healthy_sham, Healthy_TUS, SCA_sham, and SCA_TUS with one matched input replay. It reports disease, healthy-TUS, SCA-TUS, and delta-delta contrasts. No TUS parameter is fitted to Healthy_sham and no output is labelled recovery or efficacy.
