from pathlib import Path
import numpy as np
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch
from .style import COLORS,BLUE,DARK,save

def pick(rows,seed=101,mode='MP',amp=2,grid='base',control='live'):
    return next(r for r in rows if (r['seed'],r['mode'],r['amp'],r['grid'],r['control'])==(seed,mode,amp,grid,control))

def overview(root,out,rows):
    fig,ax=plt.subplots(figsize=(11,5.2))
    ax.set(xlim=(0,11),ylim=(0,5));ax.axis('off')
    def box(x,y,w,title,small,color):
        ax.add_patch(FancyBboxPatch((x,y),w,.88,boxstyle='round,pad=0.04',facecolor=color,edgecolor='#8ca7aa',lw=.8))
        ax.text(x+w/2,y+.57,title,ha='center',weight='bold',fontsize=12,color=DARK)
        ax.text(x+w/2,y+.25,small,ha='center',fontsize=9,color=DARK)
    def arrow(a,b):
        ax.annotate('',xy=b,xytext=a,arrowprops=dict(arrowstyle='->',color='#455e67',lw=1.6))
    box(.15,3.15,2.25,'目标及轮面扰动','速度指令、带符号位移','#fcf0e3')
    box(2.98,3.15,2.15,'四肢与横档','肌力、杆位、支撑与滑移','#e1f0ee')
    box(5.75,3.15,2.15,'本体与皮肤传入','肌长、肌速、接触载荷','#e1f0ee')
    box(8.55,3.15,2.15,'小脑与平行旁路','苔藓纤维、浦肯野、外侧核','#e5edf8')
    box(8.55,1.4,2.15,'右丘脑与皮层','VL、CFA 分层与抑制反馈','#e5edf8')
    box(5.75,1.4,2.15,'脊髓与运动单位','节律、反射、屈伸肌募集','#e8eef4')
    box(2.98,1.4,2.15,'肌力与肌电','同一运动单位事件驱动','#e1f0ee')
    box(.15,1.4,2.25,'离线评分','下一次左前足落点误差','#fcf0e3')
    for a,b in [((2.46,3.59),(2.91,3.59)),((5.2,3.59),(5.68,3.59)),((7.97,3.59),(8.48,3.59)),((9.63,3.1),(9.63,2.35)),((8.46,1.85),(7.99,1.85)),((5.67,1.85),(5.2,1.85)),((4.05,2.35),(4.05,3.08)),((6.84,3.07),(6.84,2.35)),((3.04,3.13),(2.11,2.31))]:arrow(a,b)
    ax.text(7.02,2.7,'脊髓／脑干',va='center',fontsize=9)
    ax.text(.15,4.58,'健康小鼠精确落足的闭环模型',fontsize=19,weight='bold',color=DARK)
    ax.text(.15,.58,'模型比较固定同一身体和扰动，分别送入基础传入、逐源慢率或实际放电时序。',fontsize=12,color=DARK)
    ax.text(.15,.22,'当下杆号用于确认同杆持续承重，目标杆号与落点误差仅用于评分。',fontsize=10,color='#466772')
    save(fig,out/'00_model.png')

def gait(root,out,rows):
    r=pick(rows)
    with np.load(r['directory']/'raw/signals.npz') as z:
        t=z['t_ms']; mask=(t>=13600)&(t<=15000)
        fig,a=plt.subplots(3,1,figsize=(9,6),gridspec_kw={'height_ratios':[.72,1,1]},layout='constrained')
        a[0].plot(t[::20]/1000,-z['wheel_v_mm_s'][::20],c=BLUE,lw=1)
        a[0].axvspan(13.6,15,color='#e3a85b',alpha=.5);a[0].set(xlabel='试次时间（s）',ylabel='向尾轮速（mm/s）',title='60 s 试次中的轮速与稳速行走片段')
        colors=['#19796d','#cf713d','#45689d','#755796']
        for i,paw in enumerate(('左前','右前','左后','右后')):
            a[1].plot(t[mask]/1000,z['x_mm'][mask,i]-z['x_mm'][mask,i].mean(),color=colors[i],label=paw,lw=1.25)
            a[2].plot(t[mask]/1000,z['load_N'][mask,i]*1000,color=colors[i],lw=1.15)
        a[1].set(ylabel='足端切向位移\n（相对均值，mm）')
        a[1].legend(ncol=4,loc='upper right')
        a[2].set(xlabel='试次时间（s）',ylabel='横档垂向载荷（mN）')
        save(fig,out/'01_gait.png')

def delivery(root,out,rows):
    seed=101; base=pick(rows,seed,amp=0)['window']
    fig,axs=plt.subplots(3,1,figsize=(8.2,6.9),sharex=True,layout='constrained')
    labels=['轮面位移差（mm）','左前垂向载荷差（mN）','肌电包络差（模型单位）']
    for amp,c in [(-2,BLUE),(2,COLORS['MR'])]:
        r=pick(rows,seed,amp=amp);w=r['window'];t=w['t']
        axs[0].plot(t,w['wheel']-base['wheel'],c=c,label=f'{amp:+d} mm')
        axs[1].plot(t,(w['load']-base['load'])*1000,c=c)
        for i,ls in enumerate(('-','--')):
            axs[2].plot(t,w['emg'][:,i]-base['emg'][:,i],color=c,ls=ls,label=f'{amp:+d} mm '+('屈肌','伸肌')[i])
    for ax,l in zip(axs,labels):
        ax.axhline(0,c='#8d9a9e',lw=.6);ax.set_ylabel(l)
    axs[0].legend();axs[0].set_title('相对同种子零位移的机械与肌电响应')
    axs[2].set_xlabel('左前足持续承重确认后（ms）');axs[2].legend(ncol=2)
    save(fig,out/'04_delivery.png')

def modes(root,out,rows):
    fig,axs=plt.subplots(1,3,figsize=(11.4,3.6),layout='constrained')
    keys=['delta_vl_fraction','late_emg_rms','delta_error_mm']
    for ax,k,lab in zip(axs,keys,['VL 响应比例差（百分点）','双肌包络差 RMS（模型单位）','落点误差差值（mm）']):
        for j,m in enumerate(('M0','MR','MP')):
            for ai,amp in enumerate((-2,2)):
                matches=[r for r in rows if r['seed']<700 and r['grid']=='base' and r['control']=='live' and r['mode']==m and r['amp']==amp and r[k] is not None]
                values=np.array([r[k] for r in matches])*(100 if k=='delta_vl_fraction' else 1.)
                x=ai+(j-1)*.20
                ax.scatter(x+np.linspace(-.032,.032,len(values)),values,color=COLORS[m],s=28,alpha=.8,label=m if ai==0 else None)
                if len(values):ax.plot([x-.05,x+.05],[np.mean(values)]*2,c=COLORS[m],lw=2)
        ax.axhline(0,c='#8d9a9e',lw=.6);ax.set(xticks=[0,1],xticklabels=['−2','+2'],xlabel='开发扰动（mm）',ylabel=lab,xlim=(-.45,1.45))
    axs[0].legend(ncol=3,loc='best',fontsize=8)
    fig.suptitle('相同身体与扰动下三种通路模型的配对响应',fontsize=14)
    save(fig,out/'05_mechanisms.png')

def confirmation(root,out,rows):
    fig,axs=plt.subplots(1,2,figsize=(9.6,3.8),layout='constrained')
    arms=[-3,-2,0,2,3]
    for j,seed in enumerate(sorted({r['seed'] for r in rows if r['seed']>=900})):
        v=[pick(rows,seed,amp=a) for a in arms];c=['#4479a3','#d18547','#268579','#765789'][j]
        axs[0].plot(arms,[r['error_mm'] for r in v],marker='o',lw=1,c=c,label=str(seed))
        axs[1].plot(arms,[r['within_mm'] for r in v],marker='o',lw=1,c=c)
    axs[0].set_ylabel('相对预登记目标杆（mm）');axs[1].set_ylabel('相对实际触及杆（mm）')
    for ax in axs:
        ax.axhline(0,c='#78868a',lw=.6);ax.set_xticks(arms);ax.set_xlabel('扰动位移（mm）')
    axs[0].legend(title='新种子',ncol=3,fontsize=8)
    fig.suptitle('冻结后新种子的目标杆误差与杆内误差',fontsize=14)
    save(fig,out/'06_confirmation.png')

def checks(root,out,rows):
    fig,axs=plt.subplots(1,2,figsize=(10.3,3.9),layout='constrained')
    paths=['base','neural','physics','exchange_ref','exchange_fine']
    vv=[pick(rows,grid=g) for g in paths]
    axs[0].bar(range(5),[r['delta_error_mm'] if r['delta_error_mm'] is not None else np.nan for r in vv],color=[BLUE,'#71a7a4','#71a7a4','#cc995f','#cc995f'])
    axs[0].set(xticks=range(5),xticklabels=['基准','神经细化','力学细化','交换参照','交换细化'],ylabel='配对零位移后的落点差（mm）',title='三个时钟分别细化')
    for j,r in enumerate(vv):
        if r['delta_error_mm'] is None:
            axs[0].text(j,.52,'窗内\n无承重',ha='center',va='center',fontsize=9,transform=axs[0].get_xaxis_transform(),color='#82553e')
    axs[0].tick_params(axis='x',rotation=20)
    v=[pick(rows,control=c) for c in ['live','sensory_off','motor_replay']]
    axs[1].bar(range(3),[np.nan if r['delta_error_mm'] is None else r['delta_error_mm'] for r in v],color=['#187b76','#8f7da0','#7c9298'])
    axs[1].set(xticks=range(3),xticklabels=['完整','切断感觉','固定运动输出'],ylabel='相对完整零位移的落点差（mm）',title='同一外部扰动的对照')
    for ax in axs:ax.axhline(0,c='#64757c',lw=.6)
    save(fig,out/'07_checks.png')

def task_timing(root,out,rows):
    from .metrics import load_json
    cases=load_json(root/'results/timing_replay.json')['cases']
    fig,axs=plt.subplots(1,3,figsize=(11,3.8),layout='constrained')
    for j,seed in enumerate((101,102,103)):
        arms=[next(r for r in cases if r['seed']==seed and r['condition']==k) for k in ('packet','common_delay','disperse')]
        x=np.array([0,1,2])+(j-1)*.045
        color=[BLUE,'#d18547','#268579'][j]
        vl=[sum(r['vl_5ms_counts']) for r in arms]
        axs[0].plot(x,np.array(vl)-vl[0],'o-',c=color,label=str(seed),ms=4)
        e=np.array([r['emg_window'] for r in arms])
        axs[1].plot(x,np.sqrt(np.mean((e-e[:1])**2,axis=(1,2))),'o-',c=color,ms=4)
        err=[r['error_mm'] if r['error_mm'] is not None else np.nan for r in arms]
        axs[2].plot(x,err,'o-',c=color,ms=4)
    for ax in axs:
        ax.set_xticks([0,1,2],['原脉冲包','整体晚移','窗内重排']);ax.set_xlim(-.25,2.25);ax.axhline(0,color='#9da5a9',lw=.5)
    axs[0].legend(title='开发种子',fontsize=8)
    axs[0].set_ylabel('150 ms 丘脑尖峰数差（次）')
    axs[1].set_ylabel('双肌包络差 RMS（模型单位）')
    axs[2].set_ylabel('下次承重误差（mm）')
    axs[2].set_title('缺点代表窗内无承重',fontsize=10)
    fig.suptitle('同一组外侧核源细胞、相同脉冲数的整环回放',fontsize=14)
    save(fig,out/'09_timing_task.png')
