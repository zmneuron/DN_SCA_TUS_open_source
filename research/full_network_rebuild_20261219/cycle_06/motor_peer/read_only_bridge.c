#include "../src/dn_sca_tus/full_network/backend/neural_kernel.c"
void storage(const Net *c,uintptr_t *v){
 const void *p[9]={c->ip,c->fp,c->offset,c->edges,c->path,c->counts,c->input,c->motor_counts,c->unit_counts};
 for(int i=0;i<9;i++) v[i]=(uintptr_t)p[i];
}
void globals_native(const Net *c,double *v){
 v[0]=c->n;v[1]=c->npath;v[2]=c->tick;v[3]=c->nslots;v[4]=c->dt;
 v[5]=c->stance_fraction;v[6]=c->swing_burst;v[7]=c->slow_decay;v[8]=c->io_lambda;v[9]=c->io_slope;
}
void snapshot_native(const Net *c,double *s,double *d){
 memcpy(s,c->state,sizeof(double)*7*c->n);
 memcpy(d,c->dec,sizeof(double)*6*c->n);
}
