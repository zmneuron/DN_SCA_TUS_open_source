"""Posthoc strengthening with binary-exact pA levels and exact decimal dt=1/10."""
from probe import split_example,ABS_TOL,Q
import math,json
def find():
    for n in range(844, 1000, 5):
        for t in range(1,1000,2):
            a=99999.+t*2**-29
            qa=Q(a)
            def exact(count): return qa*count/10
            def total(count): return float(qa*count)*.1
            def split(count): return math.fsum([total(count+(6 if count<0 else -6)),total(6 if count>0 else -6)])
            if abs(total(2-n)-split(2-n))<=ABS_TOL:continue
            if max(abs(Q(total(k))-exact(k)) for k in [2-n,n,8-n,n-6,6])>ABS_TOL:continue
            if max(abs(Q(split(k))-exact(k)) for k in [2-n,n])>ABS_TOL:continue
            return n,a,t
if __name__=='__main__':
    n,a,t=find()
    result=split_example(n,a)
    for key, sign_count in [('signed',2-n),('absolute',n)]:
        d=result[key]
        exact=Q(a)*sign_count/10
        d['exact_pA_ms']=str(exact)
        d['direct_error']=float(Q(d['direct'])-exact)
        d['regrouped_error']=float(Q(d['regrouped'])-exact)
    result['binary_exact_amplitude_pA']=str(Q(a))
    result['exact_decimal_amplitude_pA']=format(a,'.29f')
    result['t']=t
    result['group_errors']={k:float(Q(result['charges'][k])-count*Q(a)/10) for k,count in [
       ('applied_inward_pA_ms',8-n),('applied_absolute_pA_ms',n-6),
       ('refractory_excluded_inward_pA_ms',-6),('refractory_excluded_absolute_pA_ms',6)]}
    assert result['exception']['class']=='ArithmeticError'
    assert max(abs(x) for x in result['group_errors'].values())<ABS_TOL
    assert max(abs(result[key][k]) for key in ('signed','absolute') for k in ('direct_error','regrouped_error'))<ABS_TOL
    print(json.dumps(result,indent=2))
