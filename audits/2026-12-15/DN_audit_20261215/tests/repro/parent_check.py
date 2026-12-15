from util import *
out=[]
for path in [B,R,N/'landing_audit',N/'clock_audit',M/'record',M/'review',M/'split_record']:
    receipt=read(path/'run.json')
    for ref in receipt['parents']:
        f=S/ref['record'];h=sha(f);ok=h==ref['sha256'] and read(f)['run_id']==ref['run_id']
        out.append(dict(child=str(path),parent=str(f),hash=h,ok=ok))
h=sha(P('elapsed_parent.json'))
out.append(dict(child=str(B),parent='elapsed_parent.json',hash=h,ok=h==read(B/'run.json')['environment']['parent_run_sha256']))
write('parents.csv',out);print('parents',len(out),'failures',sum(not x['ok'] for x in out))
