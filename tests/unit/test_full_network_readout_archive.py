"""Read nested state means separately from sibling effect fields."""
from fractions import Fraction
from collections import Counter
import math

from scripts.research.check_network_cell_reductions import compare_row, exact_results, STATES


def test_nested_and_flat_aggregate_and_critical_drift():
    values = dict(DD=1.,UD=1.,DU=1.,UU=1.+math.ulp(1.))
    exact = exact_results({k:Fraction(x) for k,x in values.items()})
    nested = {k:v for k,v in exact.items() if k not in STATES}
    nested["readouts"] = values
    book,critical = {},[]
    current = compare_row(nested,exact,"case",{},book,critical,exact)
    assert current["new_interaction"]==current["old_interaction"]==math.ulp(1.)
    assert not critical and book["case"]["rows"]==1
    compare_row(exact,dict(nested,interaction=0.),"case",{},book,critical,exact)
    assert len(critical)==1 and critical[0]["direction"]
    assert critical[0]["key"]=="interaction" and critical[0]["scaled"]<1.e-10
