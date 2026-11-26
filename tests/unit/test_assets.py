from dn_sca_tus.assets import verify_assets


def test_asset_manifest_is_complete_and_valid():
    checks = verify_assets()
    assert checks
    assert all(row.exists and row.hash_matches for row in checks)

