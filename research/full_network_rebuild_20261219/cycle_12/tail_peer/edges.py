from peer12 import *
for i in [3750,3755,3760,3765]:
    a=gate(i,100,tau=.5,real_schedule=True)
    print('gate half',i,a['rounded_right'],a['injected']['value'],a['gate_ref']['value'],a['checked'])
for i in [3780,3785,3790,3795]:
    a=projection(i,100,tau=.5)
    print('MP half',i,a['rounded_right'],a['native']['value'],a['analytical_right']['value'],a['checked'])
print('MR sample')
for i in [710000,720000,725000]:
    a=projection(i,100,mode='MR')
    print(i,a['rounded_right'],a['native']['value'],a['analytical_right']['value'],a['checked'])
print('queue', (2**31-1)//(2576*4),13/(((2**31-1)//(2576*4))-2),math.exp(-13/(((2**31-1)//(2576*4))-2)/100))
