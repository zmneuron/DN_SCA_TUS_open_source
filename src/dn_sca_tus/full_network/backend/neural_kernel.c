/* Conductance LIF with projection-specific release and a strictly future event queue.
 * All times ms, potentials mV, peak conductances nS, currents pA, capacitance pF. */
#include <math.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>

enum {MF,GRANULE,GOLGI,BASKET,STELLATE,PC,LAT,LOCAL,NO,IO,IPN,RF,VL,TRN,C23,C5,C6,CI,SPIN,MN,IA,SKIN};
enum {EX,IN,SLOW,LATIN}; /* LATIN = labeled excitatory Lat to VL */
enum {NFP=13,NIP=4,NEI=4,NPP=5};
typedef struct {int tick, gid;} Event;
/* Shadow queues count graph contacts and injected calls before any merging.
 * They never drive the membrane. Each alpha history starts at simulation t=0. */
typedef struct {double peak[2]; uint32_t count[2];} Origin;
/* Rare low-range values use an extra 256 binary exponent positions. The
 * physical state remains readable in nS and is used by the membrane. */
typedef struct {double x,g,area;} Tail;
typedef struct {double x, g, moments[7]; Tail tail;} SourceAlpha;
#define UP 0x1p256
#define DOWN 0x1p-256
#define SMALL 0x1p-480
#define TAIL_SCALE_SWITCH 0x1p-64
/* 750 time constants times binary64 roundoff divided by 0.001 is
 * already 8.3e-11. Never iterate rounded q near one across that range. */
#define FINE_DECAY 0.999000499833375 /* exp(-0.001) */
typedef struct {
    int n, npath, tick, nslots, mode, first_vl, last_vl;
    int mixed_mode, window_start;
    uint64_t window_resets, io_seed;
    double stance_fraction;
    int swing_burst;
    double dt, slow_decay, impulse_in, impulse_out, g_lat_area, lat_x, lat_g;
    const int *ip,*offset,*edges;
    const double *fp,*path;
    int64_t *counts;
    double io_lambda, io_slope, *io_threshold;
    uint64_t *io_rng;
    double *state,*dec,*queue,*rate,*frozen,*input,*motor_counts,*unit_counts;
    int *refr,*last;
    double *res,*use;
    Event *events;
    size_t count, cap;
    /* Values of the most recent synchronous call, checked on return. */
    int interval_start, wave_gid;
    double engagement, commands[28];
    const double *dc, *wave, *stats, *charge;
    int solver, q_tick, q_gid;
    double *half, max_q, updates, over_one;
    double window_in, window_out, window_area;
    double wave_sum[4], wave_correction[4];
    int audit_gid, audit_ticks;
    double *received;
    uint8_t *excluded;
    uint64_t injections;
    int injected_gid, injected_receptor, injected_tick;
    double injected_peak;
    int source_start;
    Origin *origins;
    SourceAlpha *source_alpha;
    double *source_contacts;
    Tail *tails, lat_tail;
    double lat_full_area;
    double *rate_low,*frozen_low,*loss,slow_rise,low_out,low_window_out;
    /* Optional per-GID continuous conductance transport.  This is an
     * isolated ABI used only by the explicit mechanistic entry point.  The
     * legacy neural_advance() path never populates these fields. */
    int tus_channels, tus_steps;
    int *tus_index;
    const int *tus_gids;
    const double *tus_fast, *tus_k, *tus_gaba;
    const double *tus_e_fast, *tus_e_k, *tus_e_gaba;
    uint8_t *tus_refractory;
    /* Optional per-GID paired EPSC/IPSC current transport.  This ABI is
     * separate from both the legacy single waveform and TUS conductance
     * paths.  Currents are inward-positive pA on a common clock. */
    int syn_channels, syn_steps;
    int *syn_index;
    const int *syn_gids;
    const double *syn_epsc, *syn_ipsc;
    double *syn_charge;
    uint8_t *syn_refractory;
} Net;

void neural_free(Net *c) {
    if(!c) return;
    free(c->origins); free(c->source_alpha); free(c->source_contacts); free(c->tails);
    free(c->rate_low); free(c->frozen_low); free(c->loss);
    free(c->tus_index);
    free(c->syn_index);
    free(c->state); free(c->dec); free(c->half); free(c->io_threshold);free(c->io_rng);free(c->queue); free(c->rate); free(c->frozen);
    free(c->refr); free(c->last); free(c->res); free(c->use); free(c->events); free(c);
}

int neural_track_sources(Net *c,int start){
    if(!c || c->origins || c->tick || c->injections || start<0)return 0;
    c->origins=calloc((size_t)c->n*c->nslots*4,sizeof(Origin));
    c->source_alpha=calloc((size_t)c->n*3*3,sizeof(SourceAlpha));
    c->source_contacts=calloc((size_t)c->n*2*4*2,sizeof(double));
    if(!c->origins || !c->source_alpha || !c->source_contacts){
        free(c->origins); free(c->source_alpha); free(c->source_contacts);
        c->origins=NULL; c->source_alpha=NULL; c->source_contacts=NULL;
        return 0;
    }
    c->source_start=start;
    return 1;
}

int neural_source_stats(const Net *c,int n,int start,int stop,double *out,double *raw){
    if(!c || !c->origins || !out || !raw || n!=c->n ||
       c->source_start!=start || c->tick!=stop || stop<=start)return 0;
    for(size_t k=0;k<(size_t)n*3*3;k++)
        memcpy(out+k*7,c->source_alpha[k].moments,7*sizeof(double));
    memcpy(raw,c->source_contacts,(size_t)n*2*4*2*sizeof(double));
    return 1;
}

static inline int track_peak(Net *c,size_t idx,int src,double value){
    if(!c->origins || value==0.)return 1;
    Origin *o=c->origins+idx;
    if(!(value>0.) || o->count[src]==UINT32_MAX || !isfinite(o->peak[src]+value))return 0;
    o->peak[src]+=value;
    o->count[src]++;
    return 1;
}
Net *neural_new(int n,int np,int nslots,double dt,double rate_tau,double initial_rate_hz,
                const int *ip,const double *fp,const int *offset,const int *edges,const double *path,
                int64_t *counts,double *input,double *motor,double *units) {
    Net *c=calloc(1,sizeof(*c)); if(!c) return NULL;
    c->n=n; c->npath=np; c->nslots=nslots; c->dt=dt; c->slow_decay=exp(-dt/rate_tau);
    c->slow_rise=-expm1(-dt/rate_tau);
    if(!(c->slow_decay>0. && c->slow_decay<1.)){neural_free(c);return NULL;}
    c->rate_low=calloc(n,sizeof(double)); c->frozen_low=calloc(n,sizeof(double));
    c->loss=malloc((size_t)n*3*sizeof(double));
    if(!c->rate_low||!c->frozen_low||!c->loss){neural_free(c);return NULL;}
    c->ip=ip; c->fp=fp; c->path=path; c->offset=offset; c->edges=edges;
    c->counts=counts; c->input=input; c->motor_counts=motor; c->unit_counts=units;
    c->state=calloc((size_t)n*7,sizeof(double)); c->dec=malloc((size_t)n*6*sizeof(double));
    c->tus_index=malloc((size_t)n*sizeof(int));
    c->syn_index=malloc((size_t)n*sizeof(int));
    c->tails=calloc((size_t)n*3,sizeof(Tail));
    c->queue=calloc((size_t)n*nslots*4,sizeof(double)); c->rate=calloc(n,sizeof(double));
    c->frozen=calloc(n,sizeof(double)); c->refr=calloc(n,sizeof(int));
    c->last=malloc((size_t)n*np*sizeof(int)); c->res=calloc((size_t)n*np,sizeof(double));
    c->use=calloc((size_t)n*np,sizeof(double)); c->cap=4096; c->events=malloc(c->cap*sizeof(Event));
    if(!c->state||!c->tails||!c->dec||!c->queue||!c->rate||!c->frozen||!c->refr||!c->last||!c->res||!c->use||!c->events||!c->tus_index||!c->syn_index){neural_free(c);return NULL;}
    for(int j=0;j<n*np;j++) c->last[j]=-1;
    for(int i=0;i<n;i++) c->tus_index[i]=-1;
    for(int i=0;i<n;i++) c->syn_index[i]=-1;
    for(int i=0;i<n;i++){
        const double *p=&fp[i*NFP]; c->state[7*i]=p[10];
        for(int k=0;k<3;k++){
            double u=dt/p[7+k];
            c->dec[6*i+2*k]=exp(-u);
            c->dec[6*i+2*k+1]=u*exp(-u);
            c->loss[3*i+k]=-expm1(-u);
        }
        if(ip[4*i]==VL){if(c->last_vl==0)c->first_vl=i;c->last_vl=i+1;}
    }
    for(int i=0;i<offset[n];i++){
        const int *e=edges+i*NEI;
        if(e[3]==LATIN){
            double w=path[e[1]*NPP];
            c->rate[e[0]]+=w*initial_rate_hz/1000.;
            if(w<SMALL)c->rate_low[e[0]]+=(w*UP)*initial_rate_hz/1000.;
        }
    }
    c->mode=2; return c;
}
/* Integrated escape hazard gives a common exponential innovation sequence per IO/GID
 * at all integration steps. NEST uses independent Bernoulli draws per step with
 * exactly the same conditional survival law for piecewise-constant voltage. */
static double next_exponential(uint64_t *state) {
    uint64_t z=(*state+=UINT64_C(0x9e3779b97f4a7c15));
    z=(z^(z>>30))*UINT64_C(0xbf58476d1ce4e5b9);
    z=(z^(z>>27))*UINT64_C(0x94d049bb133111eb);
    z^=z>>31;
    return -log(((double)(z>>12)+0.5)*0x1p-52);
}
int neural_set_io_escape(Net *c,uint64_t seed,double lambda_ms,double slope_mV) {
    if(!c || c->tick || c->io_rng || !(lambda_ms>0) || !(slope_mV>0))return 0;
    c->io_threshold=calloc(c->n,sizeof(double));c->io_rng=calloc(c->n,sizeof(uint64_t));
    if(!c->io_threshold||!c->io_rng)return 0;
    c->io_seed=seed;c->io_lambda=lambda_ms;c->io_slope=slope_mV;
    for(int i=0;i<c->n;i++){
        if(c->ip[i*NIP]!=IO)continue;
        c->io_rng[i]=seed^(UINT64_C(0xd1b54a32d192ed03)*(uint64_t)(i+1));
        c->io_threshold[i]=next_exponential(&c->io_rng[i]);
    }
    return 1;
}
static int emit(Net *c,int tick,int gid) {
    if(c->count==c->cap){
        size_t cap=2*c->cap;Event *p=realloc(c->events,cap*sizeof(*p));
        if(!p)return 0;
        c->events=p;
        c->cap=cap;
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
        if(!track_peak(c,slot+4*target+receptor,0,w))return 0;
        c->queue[slot+4*target+receptor]+=w;
    }
    return 1;
}
static inline double clip(double x,double lo,double hi){return fmax(lo,fmin(hi,x));}
void neural_set_stance(Net *c,double duty,int burst){c->stance_fraction=duty;c->swing_burst=burst;}

/* All cells use the same predeclared membrane scheme for the entire run.
 * The right-edge conductance observations are common to both schemes. */
int neural_set_membrane(Net *c,int solver){
    if(!c || c->tick || c->half || (solver!=0 && solver!=1))return 0;
    if(solver==1){
        c->half=malloc((size_t)c->n*6*sizeof(double));
        if(!c->half)return 0;
        for(int i=0;i<c->n;i++){
            for(int j=0;j<3;j++){
                double u=(.5*c->dt)/c->fp[i*NFP+7+j];
                int k=i*6+2*j;
                c->half[k]=exp(-u);
                c->half[k+1]=u*c->half[k];
            }
        }
    }
    c->solver=solver;
    return 1;
}

void neural_numerics(const Net *c,double *out){
    out[0]=c->solver; out[1]=c->max_q; out[2]=c->q_tick; out[3]=c->q_gid;
    out[4]=c->updates; out[5]=c->over_one;
}

/* Read back the C-owned state. The caller independently reconstructed the
 * decay, IO and rate arrays from the declared parameter and identity tables. */
int neural_check_initial(const Net *c,int n,int np,int slots,const uintptr_t *buffers,
                         const double *controls,const double *decay,const double *rate,
                         const uint64_t *rng,const double *threshold,const double *half){
    if(!c || c->n!=n || c->npath!=np || c->nslots!=slots || c->tick!=0 ||
       c->mode!=2 || c->count || !c->io_threshold || !c->io_rng)return 1;
    const void *held[]={c->ip,c->fp,c->offset,c->edges,c->path,c->counts,c->input,
                        c->motor_counts,c->unit_counts};
    for(int k=0;k<9;k++)if((uintptr_t)held[k]!=buffers[k])return 2;
    const double actual[]={c->dt,c->stance_fraction,c->swing_burst,c->slow_decay,
                           c->io_lambda,c->io_slope,c->first_vl,c->last_vl};
    for(int k=0;k<8;k++)if(actual[k]!=controls[k])return 3;
    if(c->solver!=(half!=NULL) || (c->half!=NULL)!=(half!=NULL))return 3;
    if(c->impulse_in || c->impulse_out || c->g_lat_area || c->lat_x || c->lat_g ||
       c->window_in || c->window_out || c->window_area || c->updates || c->over_one)return 4;
    for(int k=0;k<=SKIN;k++)if(c->counts[k])return 4;
    for(int k=0;k<16;k++)if(c->motor_counts[k])return 4;
    for(int k=0;k<128;k++)if(c->unit_counts[k])return 4;
    for(int i=0;i<n;i++){
        if(c->state[i*7]!=c->fp[i*NFP+10] || c->refr[i])return 5;
        for(int j=1;j<7;j++)if(c->state[7*i+j]!=0.)return 5;
        for(int j=6*i;j<6*i+6;j++){
            if(c->dec[j]!=decay[j] || (half && c->half[j]!=half[j]))return 6;
        }
        if(c->rate[i]!=rate[i] || c->frozen[i]!=0.)return 7;
        if(c->io_rng[i]!=rng[i] || c->io_threshold[i]!=threshold[i])return 8;
    }
    for(size_t k=0;k<(size_t)n*np;k++){
        if(c->last[k]!=-1 || c->res[k]!=0. || c->use[k]!=0.)return 9;
    }
    for(size_t k=0;k<(size_t)n*slots*4;k++)if(c->queue[k]!=0.)return 10;
    return 0;
}

int neural_check_loss(const Net *c,int n,double rate_loss,const double *loss,const double *rate_low){
    if(!c || c->tick || n!=c->n || !loss || !rate_low || c->slow_rise!=rate_loss)return 0;
    for(int i=0;i<n;i++){
        if(c->rate_low[i]!=rate_low[i] || c->frozen_low[i])return 0;
        for(int k=3*i;k<3*i+3;k++){
            if(c->loss[k]!=loss[k] || c->tails[k].x || c->tails[k].g || c->tails[k].area)return 0;
        }
    }
    return 1;
}

int neural_check_interval(const Net *c,int start,int stop,int mode,double engagement,
                          const double *input,const double *dc,int wave_gid,
                          const double *wave,const double *stats,const double *charge,int solver){
    return c && c->interval_start==start && c->tick==stop && c->mode==mode && c->solver==solver &&
           c->engagement==engagement && c->input==input &&
           !memcmp(c->commands,input,sizeof(c->commands)) &&
           c->dc==dc && c->wave_gid==wave_gid && c->wave==wave &&
           c->stats==stats && c->charge==charge;
}

/* FullNetworkRunner promises a single mode and a single terminal reset.
 * Other lower-level protocols may still deliberately switch modes. */
int neural_check_run(const Net *c,uint64_t seed,double dt,int mode,int solver,int start,int stop){
    return c && c->io_seed==seed && c->dt==dt && c->mode==mode && !c->mixed_mode &&
           c->solver==solver && c->window_resets==1 && c->window_start==start && c->tick==stop;
}

int neural_check_events(const Net *c,size_t n,const int32_t *events){
    if(!c || c->count!=n)return 0;
    for(size_t k=0;k<n;k++){
        if(events[2*k]!=c->events[k].tick || events[2*k+1]!=c->events[k].gid)return 0;
    }
    return 1;
}

int neural_watch_waveform(Net *c,int gid,int ticks,double *received,uint8_t *excluded){
    if(!c || c->tick || c->received || !received || !excluded || ticks<1 ||
       gid<0 || gid>=c->n || c->ip[gid*NIP]>=IA)return 0;
    c->audit_gid=gid;
    c->audit_ticks=ticks;
    c->received=received;
    c->excluded=excluded;
    return 1;
}

/* Neumaier compensation in pA, converted once using the fixed step in ms. */
static inline void accumulate_current(Net *c,int k,double value,double *charge){
    double s=c->wave_sum[k], next=s+value;
    c->wave_correction[k]+=fabs(s)>=fabs(value) ? ((s-next)+value) : ((value-next)+s);
    c->wave_sum[k]=next;
    /* Observation only. Preserve both parts through the units conversion.
     * Use a picosecond clock only if it round-trips to the original step.
     * The replay verifier still checks every exported binary64 charge. */
    long double ps=roundl((long double)c->dt*1.e9L);
    long double total=(long double)next+(long double)c->wave_correction[k];
    charge[k]=(double)((double)(ps/1.e9L)==c->dt ? (total*ps)/1.e9L : total*c->dt);
}

/* A long quiet interval can leave both coordinates stuck at a few units of
 * 2^-1074. Save a scaled copy before that happens. The factor is exact, and
 * the physical copy is never fed back into a continuing scaled history.
 * Even 2^31 accumulated samples of a scaled residue with a 2^53 decay
 * time (the largest resolvable one-step decay below 1) cannot round up
 * to a physical binary64 area at this scale. */
static inline void decay_pair(double *x,double *g,const double *d,double loss,int fine){
    if(fine){
        *g+=d[1]*(*x)-loss*(*g);
        *x-=loss*(*x);
    }else{
        *g=d[0]*(*g)+d[1]*(*x);
        *x*=d[0];
    }
}

static inline double alpha_step(double *x,double *g,Tail *t,const double *d,double loss,
                                const double *half,double peak,double scaled_peak){
    const double ep=2.718281828459045;
    if(!peak && !scaled_peak && !*x && !*g && !t->x && !t->g)return 0.;
    if((peak<TAIL_SCALE_SWITCH && *x<TAIL_SCALE_SWITCH && *g<TAIL_SCALE_SWITCH) ||
       (d[0]<SMALL && peak<0x1p600 && *x<0x1p600 && *g<0x1p600)){
        if(!t->x && !t->g){t->x=*x*UP; t->g=*g*UP;}
        t->x+=ep*(scaled_peak ? scaled_peak : peak*UP);
        double mid=half ? half[0]*t->g+half[1]*t->x : 0.;
        decay_pair(&t->x,&t->g,d,loss,d[0]>.5);
        *x=t->x*DOWN; *g=t->g*DOWN;
        return mid*DOWN;
    }
    t->x=t->g=0.;
    *x+=ep*peak;
    double mid=half ? half[0]*(*g)+half[1]*(*x) : 0.;
    decay_pair(x,g,d,loss,d[0]>FINE_DECAY);
    return mid;
}

static inline void area_add(double *total,double *wide,double g,double scaled_g,double dt){
    if(scaled_g && *total<SMALL){
        if(!*wide)*wide=*total*UP;
        *wide+=scaled_g*dt;
        *total=*wide*DOWN;
    }else if(g){
        *wide=0.;
        *total+=g*dt;
    }
}

void neural_reset_port_area(Net *c){
    for(int j=0;j<c->n*3;j++)c->tails[j].area=0.;
}

/* Expose the retained sums, not reconstructed values from rounded exports.
 * Index 0 is the merged port, 1..3 are graph, injected and rate sources. */
int neural_area_guards(const Net *c,int n,int start,int stop,const double *stats,double *out){
    if(!c || !c->source_alpha || !stats || !out || c->stats!=stats ||
       c->n!=n || start!=c->source_start || stop!=c->tick || stop<=start)return 0;
    size_t m=(size_t)n*3;
    for(size_t j=0;j<m;j++)out[j]=c->tails[j].area;
    for(size_t j=0;j<3*m;j++)out[m+j]=c->source_alpha[j].tail.area;
    return 1;
}

/* Optional non-intervening observation of consumed port peaks and alpha state.
 * A non-empty bin can contain several simultaneous presynaptic events. */
enum { BIN_COUNT, PEAK_SUM, G_AREA, LAST_TICK, GAP_SUM, GAP_SQUARE_SUM, MAX_PEAK, NSTAT };
static inline void observe(double *s,int tick,double peak,double g,double dt,Tail *tail) {
    area_add(s+G_AREA,&tail->area,g,tail->g,dt);
    if(peak<=0.)return;
    if(s[BIN_COUNT]>0.){
        double gap=tick-s[LAST_TICK];
        s[GAP_SUM]+=gap;
        s[GAP_SQUARE_SUM]+=gap*gap;
    }
    s[BIN_COUNT]+=1.;
    s[PEAK_SUM]+=peak;
    s[LAST_TICK]=tick;
    if(peak>s[MAX_PEAK])s[MAX_PEAK]=peak;
}

static inline void shadow_alpha(Net *c,int src,int i,int channel,int tick,double peak,double scaled_peak){
    SourceAlpha *a=c->source_alpha+((size_t)src*c->n+i)*3+channel;
    if(!peak && !scaled_peak && !a->x && !a->g && !a->tail.x && !a->tail.g)return;
    const double *dec=c->dec+6*i+2*channel;
    alpha_step(&a->x,&a->g,&a->tail,dec,c->loss[3*i+channel],NULL,peak,scaled_peak);
    if(tick>=c->source_start)observe(a->moments,tick,peak,a->g,c->dt,&a->tail);
}

static inline void observe_sources(Net *c,Origin *o,int i,int kind,int tick,double surrogate,double low){
    for(int src=0;src<2;src++){
        if(tick>=c->source_start){
            double *row=c->source_contacts+((size_t)src*c->n+i)*8;
            for(int k=0;k<4;k++)if(o[k].count[src]){
                row[2*k]+=o[k].count[src];
                row[2*k+1]+=o[k].peak[src];
            }
        }
        double ex=o[EX].peak[src];
        if(kind==VL && c->mode==2)ex+=o[LATIN].peak[src];
        shadow_alpha(c,src,i,EX,tick,ex,0.);
        shadow_alpha(c,src,i,IN,tick,o[IN].peak[src],0.);
        if(kind==LAT)shadow_alpha(c,src,i,SLOW,tick,o[SLOW].peak[src],0.);
    }
    if(kind==VL)shadow_alpha(c,2,i,EX,tick,surrogate,low);
}

/* Rate samples and frozen snapshots need the same exponent range as alpha
 * states. A low surrogate carries the unrounded sample until accumulation.
 * Port bins, unlike the aggregate projection, count resolved grid peaks. */
static inline double rate_delivery(Net *c,int i,int mode,double arrived,double *low){
    if(c->rate[i]<SMALL && arrived<SMALL){
        double r=c->rate_low[i] ? c->rate_low[i] : c->rate[i]*UP;
        double input=arrived*UP/c->dt;
        c->rate_low[i]=c->slow_decay>=.5 ? r+c->slow_rise*(input-r) :
                       c->slow_decay*r+c->slow_rise*input;
        c->rate[i]=c->rate_low[i]*DOWN;
    }else{
        c->rate_low[i]=0.;
        if(c->slow_decay>FINE_DECAY)c->rate[i]+=c->slow_rise*(arrived/c->dt-c->rate[i]);
        else c->rate[i]=c->slow_decay*c->rate[i]+(1.-c->slow_decay)*arrived/c->dt;
    }
    if(mode==2)return arrived;
    *low=c->dt*(mode==1?c->rate_low[i]:c->frozen_low[i]);
    return *low ? *low*DOWN : c->dt*(mode==1?c->rate[i]:c->frozen[i]);
}

int neural_advance(Net *c,int nsteps,int mode,double engagement,
                   const double *dc,int wave_gid,const double *wave,double *stats,double *wave_charge) {
    if(c->received && (wave_gid!=c->audit_gid || !wave || !wave_charge ||
                       nsteps>c->audit_ticks-c->tick))return -3;
    c->interval_start=c->tick;
    c->engagement=engagement;
    memcpy(c->commands,c->input,sizeof(c->commands));
    c->dc=dc; c->wave_gid=wave_gid; c->wave=wave;
    c->stats=stats; c->charge=wave_charge;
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
                x=c->swing_burst ? 1. : -cos(3.141592653589793*swing);
                z=c->swing_burst ? -1. : -sin(3.141592653589793*swing);
            }
        }
        rhythm[4*k]=fmax(0,x)*engagement;rhythm[4*k+1]=fmax(0,-x)*engagement;
        rhythm[4*k+2]=fmax(0,-z)*engagement;rhythm[4*k+3]=fmax(0,z)*engagement;
        for(int j=0;j<4;j++)afferent[4*k+j]=clip(c->input[4+4*k+j],0.,1.);
        double load=clip(c->input[20+k],0.,1.), shear=clip(c->input[24+k],-1.,1.);
        afferent[16+2*k]=clip(load+.5*shear,0.,1.);
        afferent[17+2*k]=clip(load-.5*shear,0.,1.);
    }
    if(c->tick && mode!=c->mode)c->mixed_mode=1;
    if(mode!=c->mode && mode==0){
        memcpy(c->frozen,c->rate,c->n*sizeof(double));
        memcpy(c->frozen_low,c->rate_low,c->n*sizeof(double));
    }
    c->mode=mode;
    memset(c->motor_counts,0,16*sizeof(double)); memset(c->unit_counts,0,128*sizeof(double));
    const double dt=c->dt;
    for(int s=0;s<nsteps;s++){
        int start=c->tick++,end=c->tick;
        double *arrival=c->queue+((size_t)(start%c->nslots)*c->n*4);
        Origin *origins=c->origins ? c->origins+(arrival-c->queue) : NULL;
        double latent_impulse=0.,low_impulse=0.;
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
            double surrogate=0.,low=0.,low_ex=0.;
            if(kind==VL){
                /* slow and constant surrogates are driven by past, arrived, weighted Lat spikes;
                 * normalization preserves stationary expected alpha-conductance area. */
                double delivered=rate_delivery(c,i,mode,a[3],&low);
                if(mode!=2)surrogate=delivered;
                if(low){
                    low_impulse+=low;
                    if(a[0]<SMALL)low_ex=a[0]*UP+low;
                }else latent_impulse+=delivered;
                a[0]+=delivered; c->impulse_in+=a[3]; c->window_in+=a[3];
            }
            if(origins)observe_sources(c,origins+4*i,i,kind,start,surrogate,low);
            const double *dec=c->dec+6*i;
            Tail *tails=c->tails+3*i;
            const double *loss=c->loss+3*i;
            const double *h=c->solver==1 ? c->half+6*i : NULL;
            double midpoint_ex=alpha_step(v+1,v+2,tails,dec,loss[0],h,a[0],low_ex);
            double midpoint_in=alpha_step(v+3,v+4,tails+1,dec+2,loss[1],h?h+2:NULL,a[1],0.);
            double ge=v[2];
            if(kind==LAT){
                midpoint_ex+=alpha_step(v+5,v+6,tails+2,dec+4,loss[2],h?h+4:NULL,a[2],0.);
                ge+=v[6];
            }
            if(!isfinite(ge) || !isfinite(v[4]))return -1;
            if(stats){
                double *s0=stats+i*3*NSTAT;
                observe(s0,start,a[EX],v[2],dt,tails);
                observe(s0+NSTAT,start,a[IN],v[4],dt,tails+1);
                if(kind==LAT)observe(s0+2*NSTAT,start,a[SLOW],v[6],dt,tails+2);
            }
            int tus_channel = c->tus_index ? c->tus_index[i] : -1;
            double tus_fast = 0., tus_k = 0., tus_gaba = 0., tus_current = 0., tus_total = 0.;
            if(tus_channel >= 0){
                size_t tus_offset=(size_t)tus_channel*(size_t)c->tus_steps+(size_t)s;
                tus_fast=c->tus_fast[tus_offset];
                tus_k=c->tus_k[tus_offset];
                tus_gaba=c->tus_gaba[tus_offset];
                tus_total=tus_fast+tus_k+tus_gaba;
                tus_current=tus_fast*c->tus_e_fast[tus_channel]
                           +tus_k*c->tus_e_k[tus_channel]
                           +tus_gaba*c->tus_e_gaba[tus_channel];
                if(c->tus_refractory)
                    c->tus_refractory[tus_offset]=(uint8_t)(c->refr[i] ? 1 : 0);
            }
            int syn_channel = c->syn_index ? c->syn_index[i] : -1;
            double syn_current = 0.;
            int syn_excluded = c->refr[i] ? 1 : 0;
            if(syn_channel >= 0){
                size_t syn_offset=(size_t)syn_channel*(size_t)c->syn_steps+(size_t)s;
                double epsc=c->syn_epsc[syn_offset], ipsc=c->syn_ipsc[syn_offset];
                syn_current=epsc+ipsc;
                if(c->syn_refractory)
                    c->syn_refractory[syn_offset]=(uint8_t)syn_excluded;
                /* Four values per channel: applied signed, refractory-excluded
                 * signed, applied absolute and refractory-excluded absolute. */
                if(c->syn_charge){
                    size_t charge_offset=(size_t)syn_channel*4u;
                    c->syn_charge[charge_offset]+=syn_current*dt;
                    c->syn_charge[charge_offset+2]+=fabs(syn_current)*dt;
                    if(!syn_excluded){
                        c->syn_charge[charge_offset+1]+=syn_current*dt;
                        c->syn_charge[charge_offset+3]+=fabs(syn_current)*dt;
                    }
                }
            }
            if(i==wave_gid && wave && wave_charge){
                int excluded=c->refr[i] ? 1 : 0;
                if(c->received){
                    c->received[start]=wave[s];
                    c->excluded[start]=(uint8_t)excluded;
                }
                accumulate_current(c,excluded,wave[s],wave_charge);
                accumulate_current(c,2+excluded,fabs(wave[s]),wave_charge);
            }
            if(c->refr[i]){c->refr[i]--;continue;}
            double current=p[6];
            if(dc)current+=dc[i];
            if(i==wave_gid && wave)current+=wave[s];
            if(syn_channel>=0)current+=syn_current;
            if(kind==MN||kind==SPIN||kind==MF)current+=p[11]*rhythm[4*limb+muscle];
            double old=v[0];
            double total=p[1]+(c->solver==1?midpoint_ex:ge)+(c->solver==1?midpoint_in:v[4])+tus_total;
            double q=dt*total/p[0];
            if(!(q>0.) || !isfinite(q))return -1;
            c->updates+=1.;
            if(q>c->max_q){c->max_q=q; c->q_tick=end; c->q_gid=i;}
            if(q>1.){
                c->over_one+=1.;
                if(c->solver==0)return -2;
            }
            if(c->solver==0){
                v[0]+=dt/p[0]*(p[1]*(p[2]-old)+current-ge*old+v[4]*(-80.-old)
                                +tus_current-tus_total*old);
            }else{
                double equilibrium=(p[1]*p[2]+current-80.*midpoint_in+tus_current)/total;
                v[0]=old+(-expm1(-q))*(equilibrium-old);
            }
            if(!isfinite(v[0]))return -1;
            int fire=v[0]>=p[3];
            if(kind==IO && c->io_rng){
                double lambda=c->io_lambda*exp((v[0]-p[3])/c->io_slope);
                c->io_threshold[i]-=lambda*dt;
                fire=c->io_threshold[i]<=0.;
                if(fire)c->io_threshold[i]=next_exponential(&c->io_rng[i]);
            }
            if(fire){v[0]=p[4];c->refr[i]=(int)llround(p[5]/dt);if(!emit(c,end,i))return 0;}
        }
        if(low_impulse){
            if(latent_impulse<SMALL){
                low_impulse+=latent_impulse*UP;
                latent_impulse=low_impulse*DOWN;
            }else{
                latent_impulse+=low_impulse*DOWN;
                low_impulse=0.;
            }
        }
        area_add(&c->impulse_out,&c->low_out,latent_impulse,low_impulse,1.);
        area_add(&c->window_out,&c->low_window_out,latent_impulse,low_impulse,1.);
        if(c->last_vl>c->first_vl){
            const double *dec=c->dec+6*c->first_vl;
            alpha_step(&c->lat_x,&c->lat_g,&c->lat_tail,dec,c->loss[3*c->first_vl],
                       NULL,latent_impulse,low_impulse);
            area_add(&c->g_lat_area,&c->lat_full_area,c->lat_g,c->lat_tail.g,dt);
            area_add(&c->window_area,&c->lat_tail.area,c->lat_g,c->lat_tail.g,dt);
        }
        memset(arrival,0,(size_t)c->n*4*sizeof(double));
        if(origins)memset(origins,0,(size_t)c->n*4*sizeof(Origin));
    }
    return 1;
}

/* Explicit per-GID continuous-conductance ABI.  This entry point is kept
 * separate from neural_advance so the legacy signed-current contract remains
 * byte-for-byte addressable by its existing caller.  All validation happens
 * before neural_advance changes the clock or membrane state. */
int neural_advance_conductance(Net *c,int nsteps,int mode,double engagement,
                               const double *dc,int n_channels,const int *gids,
                               const double *g_fast,const double *g_k,
                               const double *g_gaba,const double *e_fast,
                               const double *e_k,const double *e_gaba,
                               double *stats,double *wave_charge,
                               uint8_t *channel_refractory){
    if(!c || c->tus_channels || c->syn_channels || nsteps<1 || n_channels<1 || mode<0 || mode>2 ||
       !gids || !g_fast || !g_k || !g_gaba || !e_fast || !e_k || !e_gaba ||
       !channel_refractory || !isfinite(engagement) || engagement<0. || engagement>1.)return 0;
    if(nsteps>INT32_MAX || n_channels>c->n || c->tick > INT32_MAX-nsteps-c->nslots)return 0;
    for(int ch=0;ch<n_channels;ch++){
        int gid=gids[ch];
        if(gid<0 || gid>=c->n || (ch && gid<=gids[ch-1]) || c->ip[gid*NIP]>=IA)return 0;
        if(!isfinite(e_fast[ch]) || !isfinite(e_k[ch]) || !isfinite(e_gaba[ch]))return 0;
        for(int s=0;s<nsteps;s++){
            size_t k=(size_t)ch*(size_t)nsteps+(size_t)s;
            if(!isfinite(g_fast[k]) || !isfinite(g_k[k]) || !isfinite(g_gaba[k]) ||
               g_fast[k]<0. || g_k[k]<0. || g_gaba[k]<0.)return 0;
        }
    }
    if(dc){
        for(int i=0;i<c->n;i++)if(!isfinite(dc[i]))return 0;
    }
    memset(c->tus_index,0xff,(size_t)c->n*sizeof(int));
    for(int ch=0;ch<n_channels;ch++)c->tus_index[gids[ch]]=ch;
    c->tus_channels=n_channels; c->tus_steps=nsteps;
    c->tus_gids=gids; c->tus_fast=g_fast; c->tus_k=g_k; c->tus_gaba=g_gaba;
    c->tus_e_fast=e_fast; c->tus_e_k=e_k; c->tus_e_gaba=e_gaba;
    c->tus_refractory=channel_refractory;
    int ok=neural_advance(c,nsteps,mode,engagement,dc,-1,NULL,stats,wave_charge);
    return ok;
}

/* Independent native multi-channel EPSC/IPSC current ABI.  The two arrays are
 * inward-positive pA and remain separate until the membrane update adds them.
 * All packet validation occurs before the clock or membrane state changes. */
int neural_advance_multi(Net *c,int nsteps,int mode,double engagement,
                         const double *dc,int n_channels,const int *gids,
                         const double *epsc_inward_pA,const double *ipsc_inward_pA,
                         double *stats,double *channel_charge,
                         uint8_t *channel_refractory){
    if(!c || c->tus_channels || c->syn_channels || nsteps<1 || n_channels<1 ||
       mode<0 || mode>2 || !gids || !epsc_inward_pA || !ipsc_inward_pA ||
       !channel_charge || !channel_refractory || !isfinite(engagement) ||
       engagement<0. || engagement>1.)return 0;
    if(nsteps>INT32_MAX || n_channels>c->n || c->tick > INT32_MAX-nsteps-c->nslots)return 0;
    for(int ch=0;ch<n_channels;ch++){
        int gid=gids[ch];
        if(gid<0 || gid>=c->n || (ch && gid<=gids[ch-1]) || c->ip[gid*NIP]>=IA)return 0;
        for(int s=0;s<nsteps;s++){
            size_t k=(size_t)ch*(size_t)nsteps+(size_t)s;
            if(!isfinite(epsc_inward_pA[k]) || !isfinite(ipsc_inward_pA[k]))return 0;
        }
    }
    if(dc){
        for(int i=0;i<c->n;i++)if(!isfinite(dc[i]))return 0;
    }
    for(int ch=0;ch<n_channels;ch++){
        if(!isfinite(channel_charge[4*ch]) || !isfinite(channel_charge[4*ch+1]) ||
           !isfinite(channel_charge[4*ch+2]) || !isfinite(channel_charge[4*ch+3]))return 0;
    }
    memset(channel_charge,0,(size_t)n_channels*4u*sizeof(double));
    memset(c->syn_index,0xff,(size_t)c->n*sizeof(int));
    for(int ch=0;ch<n_channels;ch++)c->syn_index[gids[ch]]=ch;
    c->syn_channels=n_channels; c->syn_steps=nsteps;
    c->syn_gids=gids; c->syn_epsc=epsc_inward_pA; c->syn_ipsc=ipsc_inward_pA;
    c->syn_charge=channel_charge; c->syn_refractory=channel_refractory;
    return neural_advance(c,nsteps,mode,engagement,dc,-1,NULL,stats,NULL);
}

int neural_check_multi_interval(const Net *c,int start,int stop,int mode,
                                double engagement,const double *input,
                                const double *dc,int nsteps,int n_channels,
                                const int *gids,const double *epsc_inward_pA,
                                const double *ipsc_inward_pA,const double *channel_charge,
                                const uint8_t *channel_refractory,const double *stats,
                                int solver){
    return c && c->syn_channels==n_channels && c->syn_steps==nsteps &&
           c->interval_start==start && c->tick==stop && c->mode==mode &&
           c->solver==solver && c->engagement==engagement && c->input==input &&
           c->dc==dc && c->syn_gids==gids && c->syn_epsc==epsc_inward_pA &&
           c->syn_ipsc==ipsc_inward_pA && c->syn_charge==channel_charge &&
           c->syn_refractory==channel_refractory && c->stats==stats;
}

void neural_clear_multi(Net *c){
    if(!c)return;
    if(c->syn_index)memset(c->syn_index,0xff,(size_t)c->n*sizeof(int));
    c->syn_channels=0; c->syn_steps=0; c->syn_gids=NULL;
    c->syn_epsc=NULL; c->syn_ipsc=NULL; c->syn_charge=NULL;
    c->syn_refractory=NULL;
}

int neural_check_conductance_interval(const Net *c,int start,int stop,int mode,
                                      double engagement,const double *input,
                                      const double *dc,int nsteps,int n_channels,
                                      const int *gids,const double *g_fast,
                                      const double *g_k,const double *g_gaba,
                                      const double *e_fast,const double *e_k,
                                      const double *e_gaba,const double *stats,
                                      const double *wave_charge,int solver){
    return c && c->tus_channels==n_channels && c->tus_steps==nsteps &&
           c->interval_start==start && c->tick==stop && c->mode==mode &&
           c->solver==solver && c->engagement==engagement && c->input==input &&
           c->dc==dc && c->tus_gids==gids && c->tus_fast==g_fast &&
           c->tus_k==g_k && c->tus_gaba==g_gaba && c->tus_e_fast==e_fast &&
           c->tus_e_k==e_k && c->tus_e_gaba==e_gaba && c->stats==stats &&
           c->charge==wave_charge;
}

void neural_clear_conductance(Net *c){
    if(!c)return;
    if(c->tus_index)memset(c->tus_index,0xff,(size_t)c->n*sizeof(int));
    c->tus_channels=0; c->tus_steps=0; c->tus_gids=NULL;
    c->tus_fast=NULL; c->tus_k=NULL; c->tus_gaba=NULL;
    c->tus_e_fast=NULL; c->tus_e_k=NULL; c->tus_e_gaba=NULL;
    c->tus_refractory=NULL;
}

size_t neural_nevents(Net *c){return c->count;}
void neural_events(Net *c,int *tick,int *gid){
    for(size_t k=0;k<c->count;k++){tick[k]=c->events[k].tick;gid[k]=c->events[k].gid;}
}
void neural_state(Net *c,int gid,double *out){memcpy(out,c->state+7*gid,7*sizeof(double));}

void neural_dose(Net *c,double *out){out[0]=c->impulse_in;out[1]=c->impulse_out;out[2]=c->g_lat_area;}
void neural_reset_window(Net *c){
    c->window_start=c->tick; c->window_resets++;
    c->window_in=c->window_out=c->window_area=0.;
    c->lat_tail.area=c->low_window_out=0.;
}
void neural_window(const Net *c,double *out){
    out[0]=c->window_in; out[1]=c->window_out; out[2]=c->window_area;
}
/* Isolated receiver assay entry point; the closed-loop runner only calls advance(). */
int neural_inject(Net *c,int gid,int ticks_ahead,int receptor,double weight){
    if(!c||gid<0||gid>=c->n||ticks_ahead<1||ticks_ahead>=c->nslots||receptor<0||receptor>3||!isfinite(weight)||weight<0)return 0;
    int kind=c->ip[NIP*gid];
    if(kind==IA||kind==SKIN||(receptor==SLOW&&kind!=LAT)||(receptor==LATIN&&kind!=VL))return 0;
    size_t slot=(((size_t)c->tick+ticks_ahead)%c->nslots)*c->n*4;
    double *value=c->queue+slot+4*gid+receptor;
    if(!isfinite(*value+weight) || c->tick>INT32_MAX-ticks_ahead || c->injections==UINT64_MAX)return 0;
    if(!track_peak(c,slot+4*gid+receptor,1,weight))return 0;
    *value+=weight;
    c->injections++;
    c->injected_gid=gid;
    c->injected_receptor=receptor;
    c->injected_tick=c->tick+ticks_ahead;
    c->injected_peak=weight;
    return 1;
}

uint64_t neural_injections(const Net *c){return c->injections;}
int neural_check_injection(const Net *c,uint64_t serial,int gid,int tick,int receptor,double peak){
    return c && serial>0 && c->injections==serial && c->injected_gid==gid &&
           c->injected_tick==tick && c->injected_receptor==receptor && c->injected_peak==peak;
}
