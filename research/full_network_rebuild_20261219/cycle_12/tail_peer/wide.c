/* Independent prototype. Only an alpha observer, optionally driven by
   exponential decay of an initial rate. No network trajectories. */
#include <math.h>
#include <float.h>
int profile(int *out) {
    out[0]=LDBL_MANT_DIG;
    out[1]=LDBL_MIN_EXP;
    out[2]=LDBL_MAX_EXP;
    return LDBL_MANT_DIG >= 64 && LDBL_MIN_EXP < -4096 && LDBL_MAX_EXP>4096;
}
static long double integral_x(long double z){
    if (z>.125L) return -expm1l(-z)-z*expl(-z);
    /* integral from 0 to z of t exp(-t) dt */
    long double term=z*z*.5L,sum=term;
    for (int k=1;k<=30;k++) {
        term*= -z*(k+1)/((long double)k*(k+2));sum+=term;
    }
    return sum;
}
void measure(double step,double tau,int start,int stop,int tick1,double weight1,
             int tick2,double weight2,double rate_weight,double *out){
    const long double h=step,t=tau,z=h/t,q=expl(-z),p=-expm1l(-z),b=integral_x(z);
    const long double d=expl(-h/100.L),e=expl(1.L);
    long double rate=(long double)rate_weight*60.L/1000.L;
    long double a=0,g=0,right=0,exact=0,sum=0;
    for(int k=0;k<stop;k++){
        rate*=d;
        long double peak=(k==tick1 ? (long double)weight1:0.L)
                        +(k==tick2 ? (long double)weight2:0.L)+h*rate;
        a+=e*peak;
        if(k>=start){exact+=t*(g*p+a*b);sum+=peak;}
        g=q*(g+z*a);
        a*=q;
        if(k>=start) right+=h*g;
    }
    out[0]=right;out[1]=exact;out[2]=sum;
}
