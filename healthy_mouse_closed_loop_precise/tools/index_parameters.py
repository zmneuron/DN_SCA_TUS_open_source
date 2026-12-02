"""Regenerate the audit table from values used in the standalone solver."""
import argparse
import csv
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE = "docs/research/sources.md"
LEGACY = "docs/research/legacy_readback.json"
NEURAL = "model/neural_parameters.json"
BODY = "model/body_parameters.json"
PROTOCOL = "model/config/model.json"
FIELDS = ["parameter_id","element_id","target","config_path","source_ref","source_value","source_unit","source_context","method","model_value","model_unit","derivation_ref","code_ref","rationale","lower_bound","upper_bound","integer","rtol","atol","consumer_status","definition_ref","evidence_class"]
CELLS = dict(MF_L="mossy_fibers",PC_L="purkinje_cell",Lat_E_L="dn_excitatory_glutamatergic",
             Lat_I_local_L="dn_inhibitory_local",Lat_I_NO_L="dn_inhibitory_nucleo_olivary",IO_L="io")
MEM = dict(C_pF="C_m",gL_nS="derived",EL_mV="E_L",Vth_mV="V_th",Vreset_mV="V_reset",refractory_ms="t_ref",bias_pA="I_e",tau_ex_ms="tau_syn1",tau_in_ms="tau_syn2",tau_mf_slow_ms="tau_syn3")
SUFFIX = {"slope_Hz_per_normalized_unit":"Hz/1","per_normalized_unit":"Hz/1","per_m":"1/m","s_m":"s/m","Ns_m":"N s/m","Nm_rad":"N m/rad","Nms_rad":"N m s/rad","kg_m2":"kg m²","m_s2":"m/s²","m_s":"m/s","mm_s":"mm/s","N_m":"N/m","per_s":"1/s","lengths_s":"optimal lengths/s","fraction":"1","count":"count","indegree":"sources/target","bias_relative_spread":"1","min":"1","Hz":"Hz","rad":"rad","ms":"ms","pA":"pA","mV":"mV","nS":"nS","pF":"pF","kg":"kg","mm":"mm","m":"m","N":"N","s":"s","cycles":"cycles"}
def unit(k):
    return next((u for s,u in SUFFIX.items() if k==s or k.endswith("_"+s)),"1")
def read(k):return json.loads((ROOT/k).read_text())
def num(hist):return float(next(iter(hist))) if len(hist)==1 else None
def render(v):
    return json.dumps(v,ensure_ascii=False,separators=(',',':')) if isinstance(v,(list,dict)) else v

def build():
    n,b,c,old=map(read,(NEURAL,BODY,PROTOCOL,LEGACY))
    rows=[]
    def add(name,target,path,ref,sv,mv,u,why,method="engineering",code="model/neural_kernel.c",context="项目工程夹具",status="consumed",srcunit=None):
        rows.append(dict.fromkeys(FIELDS,""))
        rows[-1].update(parameter_id=name,element_id="06.01",target=target,config_path=path,
            source_ref=ref,source_value=render(sv),source_unit=u if sv!="" and srcunit is None else srcunit or "",
            source_context=context,method=method,model_value=render(mv),model_unit=u,code_ref=code,
            rationale=why,integer=str(isinstance(mv,int)).lower(),consumer_status=status)
    for g,values in n['populations'].items():
        for i,(k,v) in enumerate(zip(n['membrane_columns'],values)):
            ref=SOURCE; sv=""; context="新群开发配置"; u=unit(k)
            if k=='count' and g in CELLS:
                ref=LEGACY;sv=old['populations'][CELLS[g]];context="BSB 原模型规模"
            elif g in CELLS and CELLS[g] in old['parameters'] and k in MEM:
                ref=LEGACY; r=old['parameters'][CELLS[g]];prop=MEM[k]
                sv=num(r['C_m'])/num(r['tau_m']) if prop=='derived' else num(r[prop])
                sv='' if sv is None else sv
                context='主线 NEST 实例；gL 按 C_m/τ_m 推算' if prop=='derived' else f'主线 NEST 实例 {CELLS[g]}.{prop}'
            unused=(g in ('Ia','Skin') and k!='count' or k=='tau_mf_slow_ms' and g!='Lat_E_L' or k=='oscillator_gain_pA' and g not in ('MF_L','MN','SpIN'))
            status='unused_template_field' if unused else 'consumed'
            inherited=sv!="" and abs(v-sv)<=1e-7*max(1,abs(v))
            method='unused' if unused else 'software_reference' if inherited else 'engineering'
            add(f'{g}.{k}',g,f'{NEURAL}#/populations/{g}/{i}',ref,sv,v,u,
                '占位列，不参与该群体更新。' if unused else '原实例同值；细胞动力学已简化，需配对验证。' if inherited else '简化网络开发取值，需实测辨别；记录偏流异质性及未调参状态。',method,context=context,status=status)
    kw=dict(delay_ms='delay',weight_nS='weight',U='U',recovery_ms='tau_rec',facilitation_ms='tau_fac',initial_x='x')
    for part,cols in [('scaffold_paths','imported_path_columns'),('new_paths','new_path_columns')]:
        for target,record in n[part].items():
            for i,(k,v) in enumerate(zip(n[cols],record)):
                if not isinstance(v,(float,int)):continue
                u=unit(k);ref=SOURCE;sv='';context='拟建投射固定入度工程配置'
                if part=='scaffold_paths' and k in kw:
                    ref=LEGACY;raw=old['connections'][target][kw[k]];sv=num(raw)
                    context='原图逐受体回读；抑制性峰值取绝对值，以E_in给出符号'
                inherited=sv is not None and sv!='' and abs(abs(sv)-v)<1.e-7
                add(f'{target}.{k}',target,f'{NEURAL}#/{part}/{target}/{i}',ref,'' if sv is None else sv,v,u,
                    '同权重意义的折算见受体、转运和初始资源说明。' if inherited else '工程配置，时延与权重尚待同投射条件约束。',
                    'software_reference' if inherited else 'engineering',context=context)
    for target,enc in n['afferent_encoder'].items():
        for k,v in enc.items():
            add(f'{target}.{k}',target,f'{NEURAL}#/afferent_encoder/{target}/{k}',SOURCE,'',v,unit(k),'强度输入→传入率转化；需牵伸及负载记录。')
    for k,v in n.items():
        if isinstance(v,(int,float)):
            add(k,'neural',f'{NEURAL}#/{k}',SOURCE,'',v,unit(k),'用于种子异质性、相位或M0/MR因果滤波；未作生理定标。')
    for k,v in b['values'].items():
        ref=SOURCE; sv='';context='简化四足与带载轮面，待实测'; method='engineering'
        if k in ('bar_radius_m','pitch_m'):
            sv=3 if k=='bar_radius_m' else 16.5
            context='Andrianarivelo 等 Fig. 1/Methods 装置名义直径、杆距';method='derived'
        if k=='gravity_m_s2':context='地表近似';method='physical_constant';sv=9.81
        u='units/pool' if k=='units_per_pool' else unit(k)
        add(k,'body',f'{BODY}#/values/{k}',ref,sv,v,u,context,method,code='model/body_kernel.c',context=context,srcunit='mm' if k in ('bar_radius_m','pitch_m') else None)
    for k,v in c.items():
        if isinstance(v,str):continue
        if isinstance(v,dict):
            for name,grid in v.items():
                add(k+'.'+name,'task',f'{PROTOCOL}#/{k}/{name}',SOURCE,'',grid,'ms',
                    '依次为神经、力学与交换步长。','protocol',code='model/run.py;model/protocol.py')
            continue
        u=unit(k)
        if k in ('development_seeds','confirmation_seeds'):u='seed'
        if k in ('mode_names',):u='label'
        if k in ('target_stride_rungs','cadence_rungs'):u='rungs'
        add(k,'task',f'{PROTOCOL}#/{k}',SOURCE,'',v,u,
            '配置含比较条件、数值网格或任务阈值；开发期定值。','protocol',code='model/run.py;model/protocol.py')
    for row in rows:
        definition,pointer=row['config_path'].split('#')
        row['definition_ref']=row['config_path']
        if definition==NEURAL:
            row['config_path']='/neural'+pointer
        elif definition==BODY:
            row['config_path']='/body'+pointer.removeprefix('/values')
        else:
            row['config_path']='/protocol'+pointer
    used=read('results/s101_MP_pos2_base/config_used.json')
    for k in ('seed','amplitude_mm','neural_ms','physics_ms','exchange_ms','duration_s'):
        label='actual.'+k;v=used[k]
        add(label,'adopted_run','/'+k,SOURCE,'',v,'seed' if k=='seed' else unit(k),'主运行已解析条件，与默认配置分别核对。','protocol',code='model/run.py')
        rows[-1]['definition_ref']='results/s101_MP_pos2_base/config_used.json#/'+k
    for row in rows:
        old=row['method'];row['evidence_class']=old
        if old=='software_reference':
            is_derived=('.gL_nS' in row['parameter_id'] or isinstance(row['source_value'],(float,int)) and row['source_value']!=row['model_value'])
            row['method']='derived' if is_derived else 'direct'
        elif old=='physical_constant': row['method']='direct'
        elif old=='derived':row['method']='unit_conversion' if row['parameter_id']=='pitch_m' else 'derived'
        else: row['method']='numerical_setting' if old=='protocol' else 'assumption'
        if row['method']=='derived':row['derivation_ref']='tools/index_parameters.py'
        row['code_ref']=row['code_ref'].split(';')[0]
    return rows

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('output',type=Path);a=p.parse_args()
    rows=build()
    assert len({r['parameter_id'] for r in rows})==len(rows)
    with a.output.open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=FIELDS);w.writeheader();w.writerows(rows)
