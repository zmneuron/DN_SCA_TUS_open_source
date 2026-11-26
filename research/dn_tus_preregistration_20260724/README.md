# DN-TUS real-mechanism preregistration

This package freezes the research model and the three sentinel protocols before
formal acoustic or Tier-A DN subtype data are imported.

Verify the frozen assets with:

```bash
dnsca research verify-dn-tus-freeze \
  --manifest research/dn_tus_preregistration_20260724/freeze_manifest.json
```

The freeze is intentionally fail-closed. A successful hash audit prevents
pre-data parameter drift but does not establish acoustic targeting, biological
mechanism, SCA efficacy, safety, or candidate readiness.
