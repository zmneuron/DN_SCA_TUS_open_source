# Literature and code search strategy

## Scope terms

- `deep cerebellar nuclei`, `cerebellar nuclei`, `dentate nucleus`, `lateral cerebellar nucleus`
- `Purkinje`, `pause`, `synchrony`, `time coding`, `rate coding`, `rebound`
- `glycinergic`, `GABAergic`, `glutamatergic`, `mossy fiber`, `climbing fiber`, `inferior olive`
- `computational model`, `data-driven model`, `EGLIF`, `NEST`, `BSB`, `NEURON`, `GENESIS`, `ModelDB`

## Database routing

- PubMed: primary biomedical search and PMIDs for the core inventory.
- CrossRef: DOI metadata and citation verification.
- OpenAlex: broad discovery and related-paper expansion.
- GitHub: source repositories, commit hashes, licenses and runnable examples.
- ModelDB/Open Source Brain: legacy detailed neuron models and protocol files.

## Query families

1. `("cerebellar nuclei" OR "deep cerebellar nuclei") AND (cell type OR glutamatergic OR GABAergic OR glycinergic OR projection neuron)`
2. `("cerebellar nuclei" OR "deep cerebellar nuclear") AND (electrophysiology OR firing OR rebound OR burst OR intrinsic)`
3. `(Purkinje AND ("cerebellar nuclei" OR "cerebellar nuclear")) AND (synchrony OR pause OR timing OR convergence OR coding)`
4. `(Purkinje AND ("cerebellar nuclei" OR "cerebellar nuclear")) AND (synaptic depression OR short-term plasticity OR inhibition)`
5. `("cerebellar nuclei" OR "deep cerebellar nuclei") AND (microzone OR connectivity OR mossy fiber OR inferior olive OR local circuit)`
6. `("deep cerebellar nucleus" OR "cerebellar nuclear neuron") AND (computational model OR simulation OR conductance-based OR data-driven model)`

## Selection rules

- Include normal rodent physiology, data-driven models and runnable open-source models.
- Prefer primary experiments and model papers with explicit protocols, equations, parameters,
  connectivity or source data.
- Keep human and disease papers as contextual evidence only; they do not set current parameters.
- Deduplicate by normalized DOI, then by title and first author.
- Every P0/P1 proposal requires at least two independent evidence records, including one primary source.
