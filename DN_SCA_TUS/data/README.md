# Data boundary

`raw/` and `processed/` are empty in the initial isolated project. No target DN-TUS recordings or animal-level SCA data were available at construction time. The data manifest therefore fixes `real_samples: 0`, `animal_count: 0`, and `biological_validation: false`.

Open datasets and literature are recorded as provenance and conditional priors in `evidence/parameters.csv`. Transcriptomic expression is used only for candidate prioritisation and is never converted to conductance or synaptic weight.
