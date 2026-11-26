# -*- coding: utf-8 -*-
"""
DCN Interneuron (Inhibitory) neuron model based on Steuber et al. (2011).
"""

import numpy as np
from ..core import PointNeuron, addSonicFeatures

@addSonicFeatures
class DCNInterneuron(PointNeuron):
    ''' DCN Interneuron (Inhibitory) neuron model based on Steuber et al. (2011).
    '''

    # Neuron name
    name = 'DCN_Int'

    # ------------------------------ Biophysical parameters ------------------------------

    # Resting parameters
    Cm0 = 1e-2   # Membrane capacitance (F/m2)
    Vm0 = -65.0  # Membrane potential (mV)

    # Reversal potentials (mV)
    ENa = 55.0
    EK = -90.0
    EH = -35.0
    ELeak = -65.0
    ECa = 120.0

    # Maximal channel conductances (S/m2)
    gNabar  = 2000.0  # Slightly lower Na
    gNapbar = 0.5     # Lower Persistent Sodium
    gKdbar  = 400.0   # Lower Potassium
    gHbar   = 0.1     # Low H-current (Weak Pacemaking)
    gCaTbar = 2.0     # Low T-type Calcium (Weak/No Rebound)
    gLeak   = 0.8     # Lower Leakage

    # ------------------------------ States names & descriptions ------------------------------
    states = {
        'm': 'iNa activation gate',
        'h': 'iNa inactivation gate',
        'n': 'iKd gate',
        'y': 'iH activation gate',
        's': 'iCaT activation gate',
        'u': 'iCaT inactivation gate'
    }

    # ------------------------------ Gating states kinetics ------------------------------
    
    @staticmethod
    def _xinf(Vm, theta, k):
        return 1.0 / (1.0 + np.exp(-(Vm - theta) / k))

    # Fast Sodium (Na)
    @classmethod
    def minf(cls, Vm): return cls._xinf(Vm, -40.0, 7.0)
    @classmethod
    def hinf(cls, Vm): return cls._xinf(Vm, -45.0, -5.0)
    @classmethod
    def taum(cls, Vm): return 0.1e-3
    @classmethod
    def tauh(cls, Vm): return 0.5e-3

    # Potassium (Kd)
    @classmethod
    def ninf(cls, Vm): return cls._xinf(Vm, -30.0, 10.0)
    @classmethod
    def taun(cls, Vm): return 2.0e-3

    # H-current (H)
    @classmethod
    def yinf(cls, Vm): return cls._xinf(Vm, -75.0, -10.0)
    @classmethod
    def tauy(cls, Vm): return 150e-3

    # T-type Calcium (CaT)
    @classmethod
    def sinf(cls, Vm): return cls._xinf(Vm, -57.0, 6.2)
    @classmethod
    def uinf(cls, Vm): return cls._xinf(Vm, -81.0, -4.0)
    @classmethod
    def taus(cls, Vm): return 5e-3
    @classmethod
    def tauu(cls, Vm): return 50e-3

    # ------------------------------ States derivatives ------------------------------

    @classmethod
    def derStates(cls):
        return {
            'm': lambda Vm, x: (cls.minf(Vm) - x['m']) / cls.taum(Vm),
            'h': lambda Vm, x: (cls.hinf(Vm) - x['h']) / cls.tauh(Vm),
            'n': lambda Vm, x: (cls.ninf(Vm) - x['n']) / cls.taun(Vm),
            'y': lambda Vm, x: (cls.yinf(Vm) - x['y']) / cls.tauy(Vm),
            's': lambda Vm, x: (cls.sinf(Vm) - x['s']) / cls.taus(Vm),
            'u': lambda Vm, x: (cls.uinf(Vm) - x['u']) / cls.tauu(Vm)
        }

    @classmethod
    def steadyStates(cls):
        return {
            'm': lambda Vm: cls.minf(Vm),
            'h': lambda Vm: cls.hinf(Vm),
            'n': lambda Vm: cls.ninf(Vm),
            'y': lambda Vm: cls.yinf(Vm),
            's': lambda Vm: cls.sinf(Vm),
            'u': lambda Vm: cls.uinf(Vm)
        }
    
    @property
    def Qbounds(self):
        ''' Expanded charge bounds for spiking. '''
        return np.array([self.Vm0 - 45.0, 85.0]) * self.Cm0 * 1e-3

    # ------------------------------ Membrane currents ------------------------------

    @classmethod
    def iNa(cls, m, h, Vm):
        return cls.gNabar * m**3 * h * (Vm - cls.ENa)

    @classmethod
    def iNap(cls, Vm):
        m_inf = 1.0 / (1.0 + np.exp(-(Vm + 50.0) / 5.0))
        return cls.gNapbar * m_inf * (Vm - cls.ENa)

    @classmethod
    def iKd(cls, n, Vm):
        return cls.gKdbar * n**4 * (Vm - cls.EK)

    @classmethod
    def iH(cls, y, Vm):
        return cls.gHbar * y * (Vm - cls.EH)

    @classmethod
    def iCaT(cls, s, u, Vm):
        return cls.gCaTbar * s**2 * u * (Vm - cls.ECa)

    @classmethod
    def iLeak(cls, Vm):
        return cls.gLeak * (Vm - cls.ELeak)

    @classmethod
    def currents(cls):
        return {
            'iNa': lambda Vm, x: cls.iNa(x['m'], x['h'], Vm),
            'iNap': lambda Vm, _: cls.iNap(Vm),
            'iKd': lambda Vm, x: cls.iKd(x['n'], Vm),
            'iH': lambda Vm, x: cls.iH(x['y'], Vm),
            'iCaT': lambda Vm, x: cls.iCaT(x['s'], x['u'], Vm),
            'iLeak': lambda Vm, _: cls.iLeak(Vm)
        }
