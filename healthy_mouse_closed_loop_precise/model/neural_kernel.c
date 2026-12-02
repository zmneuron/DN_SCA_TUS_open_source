/* Conductance LIF with projection-specific release and a strictly future event queue.
 * All times ms, potentials mV, peak conductances nS, currents pA, capacitance pF. */
#include <math.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>

enum {MF,PC,LAT,LOCAL,NO,IO,IPN,RF,VL,TRN,C23,C5,C6,CI,SPIN,MN,IA,SKIN};
enum {EX,IN,SLOW,LATIN}; /* LATIN = labeled excitatory Lat to VL */
enum {NFP=13,NIP=4,NEI=4,NPP=5};
typedef struct {int tick, gid;} Event;
typedef struct {
    int n, npath, tick, nslots, mode, first_vl, last_vl;
    double stance_fraction;
    double dt, slow_decay, impulse_in, impulse_out, g_lat_area, lat_x, lat_g;
    const int *ip,*offset,*edges;
    const double *fp,*path;
    int64_t *counts;
    double *state,*dec,*queue,*rate,*frozen,*input,*motor_counts,*unit_counts;
    int *refr,*last;
    double *res,*use;
    Event *events;
    size_t count, cap;
} Net;

void neural_free(Net *c) {
    if(!c) return;
    free(c->state); free(c->dec); free(c->queue); free(c->rate); free(c->frozen);
    free(c->refr); free(c->last); free(c->res); free(c->use); free(c->events); free(c);
}
Net *neural_new(int n,int np,int nslots,double dt,double rate_tau,double initial_rate_hz,
                const int *ip,const double *fp,const int *offset,const int *edges,const double *path,
                int64_t *counts,double *input,double *motor,double *units) {
    Net *c=calloc(1,sizeof(*c)); if(!c) return NULL;
    c->n=n; c->npath=np; c->nslots=nslots; c->dt=dt; c->slow_decay=exp(-dt/rate_tau);
    c->ip=ip; c->fp=fp; c->path=path; c->offset=offset; c->edges=edges;
    c->counts=counts; c->input=input; c->motor_counts=motor; c->unit_counts=units;
    c->state=calloc((size_t)n*7,sizeof(double)); c->dec=malloc((size_t)n*6*sizeof(double));
    c->queue=calloc((size_t)n*nslots*4,sizeof(double)); c->rate=calloc(n,sizeof(double));
    c->frozen=calloc(n,sizeof(double)); c->refr=calloc(n,sizeof(int));
    c->last=malloc((size_t)n*np*sizeof(int)); c->res=calloc((size_t)n*np,sizeof(double));
    c->use=calloc((size_t)n*np,sizeof(double)); c->cap=4096; c->events=malloc(c->cap*sizeof(Event));
    if(!c->state||!c->dec||!c->queue||!c->rate||!c->frozen||!c->refr||!c->last||!c->res||!c->use||!c->events){neural_free(c);return NULL;}
    for(int j=0;j<n*np;j++) c->last[j]=-1;
    for(int i=0;i<n;i++){
        const double *p=&fp[i*NFP]; c->state[7*i]=p[10];
        for(int k=0;k<3;k++){double u=dt/p[7+k];c->dec[6*i+2*k]=exp(-u);c->dec[6*i+2*k+1]=u*exp(-u);}
        if(ip[4*i]==VL){if(c->last_vl==0)c->first_vl=i;c->last_vl=i+1;}
    }
    for(int i=0;i<offset[n];i++){
        const int *e=edges+i*NEI;
        if(e[3]==LATIN)c->rate[e[0]]+=path[e[1]*NPP]*initial_rate_hz/1000.;
    }
    c->mode=2; return c;
}
static int emit(Net *c,int tick,int gid) {
    if(c->count==c->cap){
        size_t cap=2*c->cap;Event *p=realloc(c->events,cap*sizeof(*p));
        if(!p)return 0;c->events=p;c->cap=cap;
    }
    c->events[c->count++]=(Event){tick,gid};
    const int *d=&c->ip[gid*NIP]; c->counts[d[0]]++;
    if(d[0]==MN){int pool=4*d[1]+d[2];c->motor_counts[pool]++; c->unit_counts[8*pool+d[3]%8]++;}
    int previous_path=-1;
    double w=0;
    /* Rows are sorted by (source, projection) so identical axonal histories update once. */
    for(int j=c->offset[gid];j<c->offset[gid+1];j++){
        const int *e=c->edges+j*NEI;
        int target=e[0], pid=e[1], delay=e[2], receptor=e[3];
        if(previous_path!=pid){
            const double *p=&c->path[pid*NPP]; w=p[0]; previous_path=pid;
            if(p[2]>0){
                int idx=gid*c->npath+pid,old=c->last[idx];
                double x=p[4],u=.5;
                if(old>=0){
                    double h=(tick-old)*c->dt;
                    x=1.+(c->res[idx]*(1.-c->use[idx])-1.)*exp(-h/p[2]);
                    u=p[1];if(p[3]>0)u+=c->use[idx]*(1.-u)*exp(-h/p[3]);
                }
                c->last[idx]=tick; c->res[idx]=x;c->use[idx]=u;w*=x*u;
            }
        }
        size_t slot=(size_t)((tick+delay)%c->nslots)*c->n*4;
        c->queue[slot+4*target+receptor]+=w;
    }
    return 1;
}
static inline double clip(double x,double lo,double hi){return fmax(lo,fmin(hi,x));}
void neural_set_stance(Net *c,double duty){c->stance_fraction=duty;}

int neural_advance(Net *c,int nsteps,int mode,double engagement) {
    double rhythm[16],afferent[24];
    for(int k=0;k<4;k++){
        double phase=c->input[k]+c->fp[12];
        double x=cos(phase),z=sin(phase);
        if(c->stance_fraction>0.){
            /* Asymmetric muscle recruitment: gradual retraction during stance,
             * rapid protraction in swing, with sustained extensor recruitment. */
            const double cycle=phase/6.283185307179586;
            double u=cycle-floor(cycle),duty=c->stance_fraction;
            if(u<duty){
                x=1.-2.*u/duty;
                z=1.;
            }else{
                double swing=(u-duty)/(1.-duty);
                x=-cos(3.141592653589793*swing);
                z=-sin(3.141592653589793*swing);
            }
        }
        rhythm[4*k]=fmax(0,x)*engagement;rhythm[4*k+1]=fmax(0,-x)*engagement;
        rhythm[4*k+2]=fmax(0,-z)*engagement;rhythm[4*k+3]=fmax(0,z)*engagement;
        for(int j=0;j<4;j++)afferent[4*k+j]=clip(c->input[4+4*k+j],0.,1.);
        double load=clip(c->input[20+k],0.,1.), shear=clip(c->input[24+k],-1.,1.);
        afferent[16+2*k]=clip(load+.5*shear,0.,1.);
        afferent[17+2*k]=clip(load-.5*shear,0.,1.);
    }
    if(mode!=c->mode && mode==0)memcpy(c->frozen,c->rate,c->n*sizeof(double));
    c->mode=mode;
    memset(c->motor_counts,0,16*sizeof(double)); memset(c->unit_counts,0,128*sizeof(double));
    const double ep=2.718281828459045,dt=c->dt;
    for(int s=0;s<nsteps;s++){
        int start=c->tick++,end=c->tick;
        double *arrival=c->queue+((size_t)(start%c->nslots)*c->n*4);
        double latent_impulse=0.;
        for(int i=0;i<c->n;i++){
            const int *d=c->ip+i*NIP;const double *p=c->fp+i*NFP;
            int kind=d[0],limb=d[1],muscle=d[2];
            double *v=c->state+7*i,*a=arrival+4*i;
            if(kind==IA||kind==SKIN){
                double signal=afferent[(kind==IA?4*limb+muscle:16+2*limb+muscle)];
                v[0]+=(p[6]+p[11]*signal)*dt/1000.;
                if(v[0]>=1){v[0]-=1;if(!emit(c,end,i))return 0;}
                continue;
            }
            if(kind==VL){
                /* slow and constant surrogates are driven by past, arrived, weighted Lat spikes;
                 * normalization preserves stationary expected alpha-conductance area. */
                c->rate[i]=c->slow_decay*c->rate[i]+(1.-c->slow_decay)*a[3]/dt;
                double delivered=(mode==2?a[3]:dt*(mode==1?c->rate[i]:c->frozen[i]));
                a[0]+=delivered; c->impulse_in+=a[3]; latent_impulse+=delivered;
            }
            const double *dec=c->dec+6*i;
            v[1]+=ep*a[0];v[3]+=ep*a[1];
            v[2]=dec[0]*v[2]+dec[1]*v[1];v[1]*=dec[0];
            v[4]=dec[2]*v[4]+dec[3]*v[3];v[3]*=dec[2];
            double ge=v[2];
            if(kind==LAT){v[5]+=ep*a[2];v[6]=dec[4]*v[6]+dec[5]*v[5];v[5]*=dec[4];ge+=v[6];}
            if(c->refr[i]){c->refr[i]--;continue;}
            double current=p[6];
            if(kind==MN||kind==SPIN||kind==MF)current+=p[11]*rhythm[4*limb+muscle];
            double old=v[0];
            v[0]+=dt/p[0]*(p[1]*(p[2]-old)+current-ge*old+v[4]*(-80.-old));
            if(v[0]>=p[3]){v[0]=p[4];c->refr[i]=(int)llround(p[5]/dt);if(!emit(c,end,i))return 0;}
        }
        c->impulse_out+=latent_impulse;
        if(c->last_vl>c->first_vl){
            const double *dec=c->dec+6*c->first_vl;
            c->lat_x+=ep*latent_impulse;
            c->lat_g=dec[0]*c->lat_g+dec[1]*c->lat_x; c->lat_x*=dec[0];
            c->g_lat_area+=c->lat_g*dt;
        }
        memset(arrival,0,(size_t)c->n*4*sizeof(double));
    }
    return 1;
}
size_t neural_nevents(Net *c){return c->count;}
void neural_events(Net *c,int *tick,int *gid){
    for(size_t k=0;k<c->count;k++){tick[k]=c->events[k].tick;gid[k]=c->events[k].gid;}
}
void neural_state(Net *c,int gid,double *out){memcpy(out,c->state+7*gid,7*sizeof(double));}

void neural_dose(Net *c,double *out){out[0]=c->impulse_in;out[1]=c->impulse_out;out[2]=c->g_lat_area;}
/* Isolated receiver assay entry point; the closed-loop runner only calls advance(). */
int neural_inject(Net *c,int gid,int ticks_ahead,int receptor,double weight){
    if(gid<0||gid>=c->n||ticks_ahead<1||ticks_ahead>=c->nslots||receptor<0||receptor>3||!isfinite(weight)||weight<0)return 0;
    size_t slot=(size_t)((c->tick+ticks_ahead)%c->nslots)*c->n*4;
    c->queue[slot+4*gid+receptor]+=weight;return 1;
}
