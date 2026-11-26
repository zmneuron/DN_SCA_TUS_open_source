# -*- coding: utf-8 -*-
"""
Purkinje Cell (PC) model for PySONIC simulation.
Refined Version with pacemaking capabilities and robust calcium dynamics.
"""

import numpy as np
from ..core import PointNeuron, addSonicFeatures
from ..constants import FARADAY, Z_Ca, Rg

@addSonicFeatures
class PurkinjePC(PointNeuron):
    ''' Purkinje Cell (PC) model based on Khaliq et al. (2003) and project requirements.
        Refined for autonomous pacemaking and realistic Calcium-AHP balance.
    '''

    # Neuron name
    name = 'PurkinjePC'

    # ------------------------------ Biophysical parameters ------------------------------

    # Resting parameters
    Cm0 = 1e-2     # Membrane capacitance (F/m2)
    Vm0 = -60.0    # Membrane potential (mV)
    Cai0 = 1e-7    # Intracellular Calcium concentration (M) - 100 nM

    # Reversal potentials (mV)
    ENa = 50.0
    EK = -90.0
    ECa = 120.0
    EH = -30.0     # H-current reversal
    ELeak = -65.0

    # Maximal channel conductances (S/m2)
    gNabar = 300.0   # Sodium
    gKdbar = 100.0   # Delayed-rectifier Potassium
    gCaPbar = 5.0    # P-type Calcium
    gAHPbar = 10.0   # Calcium-activated K+ (AHP)
    gHbar = 2.0      # H-current for pacemaking
    gLeak = 1.0      # Leakage

    # Calcium dynamics
    taur_Ca = 20e-3  # Calcium decay time constant (s)
    deff = 1e-7      # Effective diffusion shell depth (m)
    Kd_AHP = 1e-6    # Half-activation of AHP current (M) - 1 uM

    # ------------------------------ States names & descriptions ------------------------------
    states = {
        'm': 'iNa activation gate',
        'h': 'iNa inactivation gate',
        'n': 'iKd gate',
        'q': 'iCaP activation gate',
        'y': 'iH activation gate',
        'Cai': 'intracellular Calcium concentration (M)'
    }

    def __new__(cls):
        # Current to concentration rate: 1e-6 / (z * depth * F) to yield M/s from mA/m2
        cls.current_to_molar_rate_Ca = cls.currentToConcentrationRate(Z_Ca, cls.deff)
        return super(PurkinjePC, cls).__new__(cls)

    @property
    def pltScheme(self):
        pltscheme = super().pltScheme
        # Filter out empty lists to avoid IndexError in GroupedTimeSeries
        pltscheme = {k: v for k, v in pltscheme.items() if len(v) > 0}
        pltscheme['[Ca^{2+}]_i'] = ['Cai']
        return pltscheme

    @classmethod
    def getPltVars(cls, wrapleft='df["', wrapright='"]'):
        pltvars = super().getPltVars(wrapleft, wrapright)
        pltvars['Cai'] = {
            'desc': 'intracellular Ca2+ concentration',
            'label': '[Ca^{2+}]_i',
            'unit': 'uM',
            'factor': 1e6
        }
        return pltvars

    # ------------------------------ Gating states kinetics ------------------------------

    @staticmethod
    def _xinf(Vm, theta, k):
        return 1.0 / (1.0 + np.exp(-(Vm - theta) / k))

    @classmethod
    def minf(cls, Vm): return cls._xinf(Vm, -35.0, 5.0)
    @classmethod
    def hinf(cls, Vm): return cls._xinf(Vm, -45.0, -5.0)
    @classmethod
    def ninf(cls, Vm): return cls._xinf(Vm, -30.0, 10.0)
    @classmethod
    def qinf(cls, Vm): return cls._xinf(Vm, -40.0, 5.0)
    @classmethod
    def yinf(cls, Vm): return cls._xinf(Vm, -75.0, -10.0)

    @classmethod
    def taum(cls, Vm): return 0.1e-3
    @classmethod
    def tauh(cls, Vm): return 1.0e-3
    @classmethod
    def taun(cls, Vm): return 2.0e-3
    @classmethod
    def tauq(cls, Vm): return 5.0e-3
    @classmethod
    def tauy(cls, Vm): return 50.0e-3

    # ------------------------------ States derivatives ------------------------------

    @classmethod
    def derStates(cls):
        return {
            'm': lambda Vm, x: (cls.minf(Vm) - x['m']) / cls.taum(Vm),
            'h': lambda Vm, x: (cls.hinf(Vm) - x['h']) / cls.tauh(Vm),
            'n': lambda Vm, x: (cls.ninf(Vm) - x['n']) / cls.taun(Vm),
            'q': lambda Vm, x: (cls.qinf(Vm) - x['q']) / cls.tauq(Vm),
            'y': lambda Vm, x: (cls.yinf(Vm) - x['y']) / cls.tauy(Vm),
            'Cai': lambda Vm, x: -cls.current_to_molar_rate_Ca * cls.iCaP(x['q'], Vm) - (x['Cai'] - cls.Cai0) / cls.taur_Ca
        }

    @classmethod
    def steadyStates(cls):
        return {
            'm': lambda Vm: cls.minf(Vm),
            'h': lambda Vm: cls.hinf(Vm),
            'n': lambda Vm: cls.ninf(Vm),
            'q': lambda Vm: cls.qinf(Vm),
            'y': lambda Vm: cls.yinf(Vm),
            'Cai': lambda Vm: cls.Cai0 - cls.taur_Ca * cls.current_to_molar_rate_Ca * cls.iCaP(cls.qinf(Vm), Vm)
        }

    # ------------------------------ Membrane currents ------------------------------

    @classmethod
    def iNa(cls, m, h, Vm):
        ''' Sodium current '''
        return cls.gNabar * m**3 * h * (Vm - cls.ENa)

    @classmethod
    def iKd(cls, n, Vm):
        ''' delayed-rectifier Potassium current '''
        return cls.gKdbar * n**4 * (Vm - cls.EK)

    @classmethod
    def iCaP(cls, q, Vm):
        ''' P-type Calcium current '''
        return cls.gCaPbar * q**2 * (Vm - cls.ECa)

    @classmethod
    def iAHP(cls, Cai, Vm):
        ''' Calcium-activated Potassium current (AHP) '''
        # Hill equation for Calcium activation
        m_ahp = Cai**2 / (Cai**2 + cls.Kd_AHP**2)
        return cls.gAHPbar * m_ahp * (Vm - cls.EK)

    @classmethod
    def iH(cls, y, Vm):
        ''' H-current (Hyperpolarization-activated) '''
        return cls.gHbar * y * (Vm - cls.EH)

    @classmethod
    def iLeak(cls, Vm):
        ''' non-specific leakage current '''
        return cls.gLeak * (Vm - cls.ELeak)

    @classmethod
    def currents(cls):
        ''' Dictionary of ionic currents '''
        return {
            'iNa': lambda Vm, x: cls.iNa(x['m'], x['h'], Vm),
            'iKd': lambda Vm, x: cls.iKd(x['n'], Vm),
            'iCaP': lambda Vm, x: cls.iCaP(x['q'], Vm),
            'iAHP': lambda Vm, x: cls.iAHP(x['Cai'], Vm),
            'iH': lambda Vm, x: cls.iH(x['y'], Vm),
            'iLeak': lambda Vm, _: cls.iLeak(Vm)
        }
