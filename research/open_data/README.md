# Open-data synchronization

This directory stores reproducible manifests and local synchronization fixtures.
The bundled fixture is synthetic, is classified as `tier_c`, and must not be used
as biological evidence or to promote a DN-TUS candidate model.

Run the offline fixture synchronization with:

```bash
python scripts/research/sync_open_data.py \
  --manifest research/open_data/local_fixture_manifest.json \
  --output-dir outputs/open_data_fixture
```

Network sources are disabled by default. A manifest must declare an approved
license, redistribution permission, an expected SHA-256 digest, and a safe
relative destination before any file is synchronized.
