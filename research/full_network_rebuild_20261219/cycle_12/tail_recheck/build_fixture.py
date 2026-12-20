"""Adapt only the prior self-written fixture; original git modules are loaded from the new commit."""
import os,pathlib
P=pathlib.Path
old=P(os.environ.get('OLD','/tmp/dn_tail_peer12.I2QC0X6R'))
s=(old/'peer12.py').read_text().split("if __name__")[0]
s=s.replace('77baf93995926c904c2b8641d818e73e2714c765','14423066868be8e1cf04868b848f771f1e956544')
s=s.replace("sources=load('audit.source_ports','source_ports.py')\nterm=load('audit.terminal','terminal.py')","term=load('audit.terminal','terminal.py')\nsources=load('audit.source_ports','source_ports.py')")
s=s.replace("linear=attempt(lambda:sources._match(st[:,:,1:3],src['delivered'].sum(0)[:,:,1:3],'merged peak or area'))","linear=attempt(lambda:sources._check_areas(nt,st[:,:,2],src['delivered'][:,:,:,2],start))\n    guard=nt._area_guards(start)[:,1,0]")
s=s.replace("r,s=term._alpha_weights(np.array([1]),dt,tau,start,stop)","r,s=term._alpha_weights(np.array([1]),dt,tau,start,stop,extended=True)")
s=s.replace("source_sum=metrics(sum(obs),a+g)","rounded_source_sum_only=float(sum(obs)),guards=guard.tolist(),combined_ref=float(a+g)")
s=s.replace("r[0]*w","r[0]*np.longdouble(w)").replace("s[0]*w","s[0]*np.longdouble(w)")
s=s.replace("terms=term._sources(mass,w*60/1000,mode,dt,100.,start)","terms=term._sources(mass,np.longdouble(w)*60/1000,mode,dt,100.,start)")
s=s.replace('measured=term._measure(terms,dt,tau,start,stop)','measured=term._measure(terms,dt,tau,start,stop,extended=True)')
s=s.replace("return math.fsum(part[key] for part in measured.values())","return float(sum(part[key] for part in measured.values()))")
s=s.replace("native=metrics(win[term._FIELDS[2]],a)","source_read=metrics(src['delivered'][0 if mode=='MP' else 2,1,0,2],a),native=metrics(win[term._FIELDS[2]],a)")
s=s.replace('check=attempt(lambda:p.evaluate(events,start,stop,full,win))',"records=[]\n    check=attempt(lambda:records.append(p.evaluate(events,start,stop,full,win)))")
s=s.replace("full=full,window=win,active_peaks=", "projection_reports=records,full=full,window=win,active_peaks=")
aux=(old/'audit.py').read_text()
s+=aux[aux.index("def graph_only"):aux.index("def rounding")]
s=s.replace("wide_right=metrics(safe(dt,tau,start,stop,31,1.)[0],ref)","case='graph_only'")
s=s.replace("wide_right=metrics(safe(dt,tau,start,stop,stop-1,1.)[0],true)","case='late',merged=metrics(stats[1,0,2],true)")
P('fixture.py').write_text(s)
