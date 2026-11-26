from scripts.research.analyze_open_dcn_synchrony_trends import decode_derived_id


def test_decode_derived_synchrony_identifier():
    assert decode_derived_id(-23004) == (23, 4)
    assert decode_derived_id(-23000) is None
    assert decode_derived_id(-31) is None
