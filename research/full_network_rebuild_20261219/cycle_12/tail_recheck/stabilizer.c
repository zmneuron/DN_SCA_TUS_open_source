/* Isolated single-impulse alpha recurrence with one optional cancellation-safe update.
   This diagnostic is independent of all network state and does not replace the tested code. */
#include <math.h>
double demonstrator(double dt, double tau, double w, int at, int start, int stop, int kind){
    double z=dt/tau,d=exp(-z),p=-expm1(-z),k=z*d;
    double a=exp(1.)*w,g=0,sum=0;
    for (int j=at;j<stop;j++) {
        if (kind==0){
            g=d*g+k*a;
            a=d*a;
        } else {
            g+=k*a-p*g;
            a-=p*a;
        }
        if (j>=start) sum+=dt*g;
    }
    return sum;
}
