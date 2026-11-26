import numpy as np

from scripts.research.build_direct_sensory_disambiguation_pack import auditory_projection_fraction


def test_auditory_projection_separates_template_and_residual():
    templates = np.asarray([[1.0, 0.0], [0.0, 1.0]])
    explained, residual, index = auditory_projection_fraction(
        np.asarray([2.0, 2.0]), templates
    )
    assert index in {0, 1}
    assert explained == 0.5
    assert residual == 0.5
