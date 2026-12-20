from peer12 import *
for p in ['Lat_E_L','Lat_I_local_L','Lat_I_NO_L','MF_L','IO_L','PC_L','CFA_L23E_R']:
    print('tau',p,par['populations'][p][8])
for tau in [.2,.5,.75,1,1.1,1.2,2.,3.]:
    for dt in [.1,.05,.025]:
        for a in [750.,751.,752.,752.5,753.,754.]:
            start=1+round(tau*a/dt)
            case=gate(start,100,dt=dt,tau=tau)
            if not case['rounded_right'] or case['checked']!='pass':continue
            if not case['injected']['same_rounded']:
                print('PASS BUT FALSE',tau,dt,a,start,'ref',case['rounded_right'],'native',case['injected']['value'],'gate',case['gate_ref']['value'],'g_end',case['g_end_nS'])
for w in [1.,1e15]:
    for start in [8650,8750,8950,9000,9600]:
        a=gate(start,real_schedule=True,w=w)
        print('real',w,start,a['rounded_right'],a['injected']['value'],a['gate_ref']['value'],a['checked'])
for start in [8600,8750,8950,9000,9100,9600]:
    a=gate(start,graph=True)
    print('two',start,a['rounded_right'],a['injected']['value'],a['graph_read']['value'],a['source_sum']['value'],a['combined']['value'],a['linearity'])
for s in [1,2,3]:
    a=gate(s,tau=.1/380,w=1e30)
    print('fast',s,a['rounded_right'],a['injected']['value'],a['gate_ref']['value'],a['checked'])
