/* Reduced planar fore/hind limbs and moving cylindrical rungs. Units within this
 * file: s, m, N, kg, rad. Bindings and parameter names are in body.py. */
#include <math.h>
#include <string.h>

enum { PITCH, BAR_R, PAD_R, H, SEP, L0, ELBOW_RADIAL, I1, I2, K1, K2, B1, B2,
       MASS, GRAV, ARM1, ARM2, FMAX1, FMAX2, LOPT, WIDTH, VMAX,
       KN, BN, MU, VFRIC, MWHEEL, SERVO, REF_HZ, UNITS, LATENCY,
       TAU_E, TAU_A, TAU_EF, TAU_ES, TAU_ENV, DETECT, FNORM, SNORM,
       SP_REST, SP_LENGTH, SP_SPEED, MAX_Q, PAD_HALF_FLAT };
enum { Q1, Q2, U1, U2, EXC=4, ACT=8, EMG_FAST=12, EMG_SLOW=16, ENV=20, STATE_N=24 };
/* Output columns. */
enum { X, Z, RUNG, LOAD, SHEAR, SUPPORT, LENGTH=6, SPEED=10, FORCE=14,
       EMG_ENV=18, SPINDLE=22, EMG_RAW=26, NORMAL=30, SLIP=31, TANGENT=32, OUT_N=33 };
static double clamp(double x, double lo, double hi) { return fmin(hi,fmax(lo,x)); }

static void measure_limb(const double *s, const double *wheel, const double *p, int limb, double *o,
                         double *torque1, double *torque2, double kick_dt, int single_joint) {
    const double c=cos(s[Q1]), sn=sin(s[Q1]), length=p[L0]-p[ELBOW_RADIAL]*s[Q2];
    const double xr=length*sn, zr=-length*c;
    const double x=xr+(limb<2 ? 0.0 : -p[SEP]), z=p[H]+zr;
    const double j11=length*c,j12=-p[ELBOW_RADIAL]*sn,j21=xr,j22=p[ELBOW_RADIAL]*c;
    const double vx=j11*s[U1]+j12*s[U2], vz=j21*s[U1]+j22*s[U2];
    const int rung=(int)floor((x-wheel[0])/p[PITCH]+0.5);
    /* Nearest point of a horizontal heel-to-toe segment to the cylinder axis.
     * At h=0 this analytically recovers the original circular paw. */
    const double center_dx=x-(rung*p[PITCH]+wheel[0]);
    const double dx=center_dx-clamp(center_dx,-p[PAD_HALF_FLAT],p[PAD_HALF_FLAT]);
    const double dist=hypot(dx,z);
    const double depth=p[BAR_R]+p[PAD_R]-dist;
    double fx=0, fz=0, normal=0, tangent=0, slip=0;
    if (depth>0 && dist>1e-12) {
        double nx=dx/dist, nz=z/dist, rvx=vx-wheel[1];
        double vn=rvx*nx+vz*nz, vt=rvx*nz-vz*nx;
        slip=vt;
        normal=fmax(0,p[KN]*depth-p[BN]*vn);
        /* Backward local friction impulse: high contact load makes explicit
         * tanh friction much stiffer than the joint motion. Bound the force
         * and use a stick-to-slip linear regularization with known slope. */
        const double jt1=j11*nz-j21*nx, jt2=j12*nz-j22*nx;
        const double inv_tangent=(single_joint?0:jt1*jt1/p[I1])+jt2*jt2/p[I2]+nz*nz/p[MWHEEL];
        const double limit=p[MU]*normal;
        tangent=-limit*clamp(vt/(p[VFRIC]+kick_dt*inv_tangent*limit),-1.,1.);
        fx=normal*nx+tangent*nz; fz=normal*nz-tangent*nx;
    }
    o[X]=1000*x; o[Z]=1000*z; o[RUNG]=rung;
    o[LOAD]=fmax(fz,0); o[SHEAR]=fx; o[SUPPORT]=(fz>=p[DETECT] && z>=0); o[NORMAL]=normal; o[SLIP]=1000*slip; o[TANGENT]=tangent;
    *torque1=fx*j11+(fz-p[MASS]*p[GRAV])*j21-p[K1]*s[Q1]-p[B1]*s[U1];
    *torque2=fx*j12+(fz-p[MASS]*p[GRAV])*j22-p[K2]*s[Q2]-p[B2]*s[U2];
    for(int m=0;m<4;m++){
        const double arm=(m<2?p[ARM1]:p[ARM2])*((m%2)==0?1:-1);
        const double l=p[LOPT]-arm*s[m<2?Q1:Q2], v=-arm*s[m<2?U1:U2];
        const double dv=v/(p[VMAX]*p[LOPT]), dl=(l-p[LOPT])/(p[WIDTH]*p[LOPT]);
        const double fl=exp(-dl*dl), fv=dv<0 ? fmax(0,(1+dv)/(1-2*dv)) : 1+0.4*dv/(0.25+dv);
        const double force=(m<2?p[FMAX1]:p[FMAX2])*s[ACT+m]*fl*fv;
        if(m<2) *torque1+=arm*force; else *torque2+=arm*force;
        o[LENGTH+m]=1000*l; o[SPEED+m]=1000*v; o[FORCE+m]=force;
        o[EMG_ENV+m]=s[ENV+m]; o[EMG_RAW+m]=s[EMG_FAST+m]-s[EMG_SLOW+m];
        o[SPINDLE+m]=clamp(p[SP_REST]+p[SP_LENGTH]*(l-p[LOPT])+p[SP_SPEED]*fmax(v,0),0,1);
    }
}

void body_observe(const double *state,const double *wheel,const double *p,double *out,int single_joint){
    if(single_joint) memset(out,0,4*OUT_N*sizeof(double));
    for(int i=0;i<(single_joint?1:4);i++){
        double t1,t2;
        measure_limb(state+i*STATE_N,wheel,p,i,out+i*OUT_N,&t1,&t2,0.,single_joint);
    }
}

/* Exact response for da/dt=(min(e,1)-a)/tau_a and an exponentially
 * decaying excitation, including the instant excitation falls below 1. */
static double activation_end(double e0,double a0,double dt,double te,double ta){
    if(e0>1.){
        double held=fmin(dt,te*log(e0));
        a0=1.+(a0-1.)*exp(-held/ta);
        e0=1.; dt-=held;
    }
    double ra=exp(-dt/ta), re=exp(-dt/te);
    return ra*a0+e0*(fabs(te-ta)<1e-12?ra*dt/ta : te/(te-ta)*(re-ra));
}

static void kick(double *state,double *wheel,const double *p,double *out,double h,
                 double target,int single_joint){
    double fx_sum=0;
    for(int i=0;i<(single_joint?1:4);i++){
        double *s=state+i*STATE_N, *o=out+i*OUT_N;
        double t1,t2;
        measure_limb(s,wheel,p,i,o,&t1,&t2,h,single_joint);
        fx_sum+=o[SHEAR];
        if(!single_joint) s[U1]+=h*t1/p[I1];
        s[U2]+=h*t2/p[I2];
    }
    wheel[1]+=h*((target-wheel[1])/p[SERVO]-fx_sum/p[MWHEEL]);
}

void body_step(double *state,double *wheel,const double *p,const double *counts,double *out,
               double dt,int steps,double surface_target_m_s,int single_joint){
    const double ee=exp(-dt/p[TAU_E]),ef=exp(-dt/p[TAU_EF]),es=exp(-dt/p[TAU_ES]),ev=exp(-dt/p[TAU_ENV]);
    for(int k=0;k<steps;k++){
        kick(state,wheel,p,out,.5*dt,surface_target_m_s,single_joint);
        for(int i=0;i<(single_joint?1:4);i++){
            double *s=state+i*STATE_N;
            for(int m=0;m<4;m++){
                double event=k==0 ? counts[4*i+m]/p[UNITS] : 0.;
                double e0=s[EXC+m]+event/(p[REF_HZ]*p[TAU_E]);
                s[ACT+m]=activation_end(e0,s[ACT+m],dt,p[TAU_E],p[TAU_A]);
                s[EXC+m]=e0*ee;
                double fast=s[EMG_FAST+m]+event,slow=s[EMG_SLOW+m]+event*p[TAU_EF]/p[TAU_ES];
                s[EMG_FAST+m]=fast*ef; s[EMG_SLOW+m]=slow*es;
                double mean_abs=.5*(fabs(fast-slow)+fabs(s[EMG_FAST+m]-s[EMG_SLOW+m]));
                s[ENV+m]=ev*s[ENV+m]+(1-ev)*mean_abs;
            }
            for(int j=0;j<2;j++){
                s[j]+=dt*s[2+j];
                if(fabs(s[j])>p[MAX_Q]){s[j]=copysign(p[MAX_Q],s[j]);s[2+j]=0.;}
            }
        }
        wheel[0]+=dt*wheel[1];
        kick(state,wheel,p,out,.5*dt,surface_target_m_s,single_joint);
    }
    body_observe(state,wheel,p,out,single_joint);
}
