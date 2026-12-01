import unittest

import numpy as np

from analysis.receiver_probe import replay
from model.neural import NeuralCircuit


class TestNeural(unittest.TestCase):
    def test_resolved_fast_and_slow_use_separate_conductances(self):
        fast="mossy_fibers_to_dn_excitatory_glutamatergic"
        slow=fast+"_slow"
        measurements=[]
        for f,s in ((0.,0.),(1.25,0.),(0.,1.75),(1.25,1.75)):
            n=NeuralCircuit(seed=101,overrides={fast:f,slow:s})
            for _ in range(102):
                n.advance(np.zeros(4),.5,np.full((4,4),.35),np.full(4,.4))
            states=[n.state(gid) for gid in range(n.starts[2],n.starts[3])]
            measurements.append([sum(cell[k] for cell in states) for k in ("g_ex_nS","g_mf_slow_nS")])
            paths={row["name"]:row for row in n.pathways}
            self.assertEqual((paths[fast]["n_edges"],paths[slow]["n_edges"]),(1125,1125))
            self.assertEqual((paths[fast]["receptor"],paths[slow]["receptor"]),("EX","SLOW"))
            n.close()
        base,f,s,both=measurements
        self.assertGreater(f[0],base[0]+1.)
        self.assertGreater(s[1],base[1]+1.)
        np.testing.assert_allclose([s[0],f[1]],base,atol=1e-11)
        np.testing.assert_allclose(both,[f[0],s[1]],atol=1e-11)

    def test_native_dose_and_event_identity(self):
        n=NeuralCircuit(seed=11)
        total=np.zeros((4,4),np.int64)
        for _ in range(1200):
            k=n.advance(np.zeros(4),.2,np.full((4,4),.2),np.full(4,.1))
            np.testing.assert_array_equal(k,n.recent_motor_unit_counts.sum(axis=2))
            total+=k
        t,g=n.spikes()
        self.assertEqual(len(t),sum(n.population_counts))
        self.assertEqual(total.sum(),n.population_counts[n.population_names.index("MN")])
        self.assertTrue(np.all((t>0)&(t<=n.time_ms)))
        self.assertTrue(np.all(np.diff(t)>=0))
        self.assertEqual(len(set(zip(t,g))),len(t))
        dose=n.terminal_dose()
        self.assertEqual(dose["native_arrived_peak_sum_nS"],dose["delivered_peak_sum_nS"])
        self.assertGreater(dose["delivered_alpha_area_nS_ms"],0)
        with self.assertRaises(ValueError):n.advance(0.,.1,np.zeros((4,4)),np.zeros(4))
        n.close()

    def test_same_count_packet_read_by_same_compiled_vl(self):
        sync=replay(.1,20.,-56.,"MP","synchronous")
        dispersed=replay(.1,20.,-56.,"MP","dispersed")
        self.assertEqual(sync["source_ids"],dispersed["source_ids"])
        self.assertEqual(sync["coincidences_within_0p1ms"],66)
        self.assertEqual(dispersed["coincidences_within_0p1ms"],0)
        self.assertAlmostEqual(sync["delivered_alpha_area_nS_ms"],dispersed["delivered_alpha_area_nS_ms"],places=3)
        self.assertEqual(len(sync["response_spike_times_ms"]),1)
        self.assertEqual(dispersed["response_spike_times_ms"],[])
