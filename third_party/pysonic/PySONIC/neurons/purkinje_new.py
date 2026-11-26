# -*- coding: utf-8 -*-
"""
New Purkinje Cell (PC) model based on De Schutter & Bower (1994) parameters.
Strictly compliant with PySONIC naming conventions.
"""

import numpy as np
from ..core import PointNeuron, addSonicFeatures
from ..constants import FARADAY, Z_Ca

@addSonicFeatures
class PurkinjePCNew(PointNeuron):
    ''' Purkinje Cell (PC) model based on De Schutter & Bower (1994) parameters.
    '''

    # Neuron name
    name = 'PurkinjeNew'

    # ------------------------------ Biophysical parameters ------------------------------

    # Resting parameters
    Cm0 = 1.16e-2  # Membrane capacitance (F/m2)
    Vm0 = -68.0    # Membrane potential (mV)
    Cai0 = 1e-7    # Intracellular Calcium concentration (M)

    # Reversal potentials (mV)
    ENa = 50.0
    EK = -90.0
    ECa = 120.0
    ELeak = -70.0

    # Maximal channel conductances (S/m2)
    gNabar  = 75000.0  # Transient Sodium (Soma)
    gNapbar = 10.0     # Persistent Sodium (Soma)
    gKdbar  = 6000.0   # Delayed-rectifier Potassium
    gKabar  = 1500.0   # A-type Potassium
    gCaPbar = 40.0     # P-type Calcium
    gCaTbar = 5.0      # T-type Calcium
    gKcabar = 800.0    # Calcium-activated K+ (SK)
    gLeak   = 1.0      # Leakage

    # Calcium dynamics
    taur_Ca = 20e-3    # Calcium decay time constant (s)
    deff = 1e-7        # Effective diffusion shell depth (m)
    Kd_KCa = 1e-6      # Half-activation of SK current (M)

    # ------------------------------ States names & descriptions ------------------------------
    states = {
        'm': 'iNa activation gate',
        'h': 'iNa inactivation gate',
        'n': 'iKd gate',
        'ma': 'iKA activation gate',
        'ha': 'iKA inactivation gate',
        'mp': 'iCaP activation gate',
        'mt': 'iCaT activation gate',
        'ht': 'iCaT inactivation gate',
        'Cai': 'intracellular Calcium concentration (M)'
    }

    def __new__(cls):
        cls.current_to_molar_rate_Ca = cls.currentToConcentrationRate(Z_Ca, cls.deff)
        return super(PurkinjePCNew, cls).__new__(cls)

    # ------------------------------ Gating states kinetics ------------------------------
    
    @staticmethod
    def _xinf(Vm, theta, k):
        return 1.0 / (1.0 + np.exp(-(Vm - theta) / k))

    # Sodium (Na)
    @classmethod
    def minf(cls, Vm): return cls._xinf(Vm, -40.0, 10.0)
    @classmethod
    def hinf(cls, Vm): return cls._xinf(Vm, -65.0, -5.0)
    @classmethod
    def taum(cls, Vm): return 0.1e-3
    @classmethod
    def tauh(cls, Vm): return 1.0e-3

    # Potassium (Kd)
    @classmethod
    def ninf(cls, Vm): return cls._xinf(Vm, -30.0, 10.0)
    @classmethod
    def taun(cls, Vm): return 2.0e-3

    # A-type Potassium (KA)
    @classmethod
    def mainf(cls, Vm): return cls._xinf(Vm, -30.0, 10.0)
    @classmethod
    def hainf(cls, Vm): return cls._xinf(Vm, -60.0, -10.0)
    @classmethod
    def tauma(cls, Vm): return 1.0e-3
    @classmethod
    def tauha(cls, Vm): return 20.0e-3

    # P-type Calcium (CaP)
    @classmethod
    def mpinf(cls, Vm): return cls._xinf(Vm, -40.0, 5.0)
    @classmethod
    def taump(cls, Vm): return 5.0e-3

    # T-type Calcium (CaT)
    @classmethod
    def mtinf(cls, Vm): return cls._xinf(Vm, -57.0, 6.2)
    @classmethod
    def htinf(cls, Vm): return cls._xinf(Vm, -81.0, -4.0)
    @classmethod
    def taumt(cls, Vm): return 1e-3
    @classmethod
    def tauht(cls, Vm): return 20e-3

    # Cai
    @classmethod
    def Caiinf(cls, Vm): return cls.Cai0 # Simplified steady state for transformation
    @classmethod
    def tauCai(cls, Vm): return cls.taur_Ca

    # ------------------------------ States derivatives ------------------------------

    @classmethod
    def derStates(cls):
        return {
            'm': lambda Vm, x: (cls.minf(Vm) - x['m']) / cls.taum(Vm),
            'h': lambda Vm, x: (cls.hinf(Vm) - x['h']) / cls.tauh(Vm),
            'n': lambda Vm, x: (cls.ninf(Vm) - x['n']) / cls.taun(Vm),
            'ma': lambda Vm, x: (cls.mainf(Vm) - x['ma']) / cls.tauma(Vm),
            'ha': lambda Vm, x: (cls.hainf(Vm) - x['ha']) / cls.tauha(Vm),
            'mp': lambda Vm, x: (cls.mpinf(Vm) - x['mp']) / cls.taump(Vm),
            'mt': lambda Vm, x: (cls.mtinf(Vm) - x['mt']) / cls.taumt(Vm),
            'ht': lambda Vm, x: (cls.htinf(Vm) - x['ht']) / cls.tauht(Vm),
            'Cai': lambda Vm, x: -cls.current_to_molar_rate_Ca * (cls.iCaP(x['mp'], Vm) + cls.iCaT(x['mt'], x['ht'], Vm)) - (x['Cai'] - cls.Cai0) / cls.taur_Ca
        }

    @classmethod
    def steadyStates(cls):
        return {
            'm': lambda Vm: cls.minf(Vm),
            'h': lambda Vm: cls.hinf(Vm),
            'n': lambda Vm: cls.ninf(Vm),
            'ma': lambda Vm: cls.mainf(Vm),
            'ha': lambda Vm: cls.hainf(Vm),
            'mp': lambda Vm: cls.mpinf(Vm),
            'mt': lambda Vm: cls.mtinf(Vm),
            'ht': lambda Vm: cls.htinf(Vm),
            'Cai': lambda Vm: cls.Cai0 - cls.taur_Ca * cls.current_to_molar_rate_Ca * (cls.iCaP(cls.mpinf(Vm), Vm) + cls.iCaT(cls.mtinf(Vm), cls.htinf(Vm), Vm))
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
        minf_nap = 1.0 / (1.0 + np.exp(-(Vm + 50.0) / 5.0))
        return cls.gNapbar * minf_nap * (Vm - cls.ENa)

    @classmethod
    def iKd(cls, n, Vm):
        return cls.gKdbar * n**4 * (Vm - cls.EK)

    @classmethod
    def iKA(cls, ma, ha, Vm):
        return cls.gKabar * ma**4 * ha * (Vm - cls.EK)

    @classmethod
    def iCaP(cls, mp, Vm):
        return cls.gCaPbar * mp * (Vm - cls.ECa)

    @classmethod
    def iCaT(cls, mt, ht, Vm):
        return cls.gCaTbar * mt**2 * ht * (Vm - cls.ECa)

    @classmethod
    def iKCa(cls, Cai, Vm):
        mkca = Cai**2 / (Cai**2 + cls.Kd_KCa**2)
        return cls.gKcabar * mkca * (Vm - cls.EK)

    @classmethod
    def iLeak(cls, Vm):
        return cls.gLeak * (Vm - cls.ELeak)

    @classmethod
    def currents(cls):
        return {
            'iNa': lambda Vm, x: cls.iNa(x['m'], x['h'], Vm),
            'iNap': lambda Vm, _: cls.iNap(Vm),
            'iKd': lambda Vm, x: cls.iKd(x['n'], Vm),
            'iKA': lambda Vm, x: cls.iKA(x['ma'], x['ha'], Vm),
            'iCaP': lambda Vm, x: cls.iCaP(x['mp'], Vm),
            'iCaT': lambda Vm, x: cls.iCaT(x['mt'], x['ht'], Vm),
            'iKCa': lambda Vm, x: cls.iKCa(x['Cai'], Vm),
            'iLeak': lambda Vm, _: cls.iLeak(Vm)
        }
