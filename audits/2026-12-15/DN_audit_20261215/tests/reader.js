'use strict';
(() => {
 const root=document, byId=k=>root.getElementById(k);
 const data=JSON.parse(byId('source').textContent);
 const dialog=byId('desk'),pick=byId('pick'),query=byId('q'),pane=byId('rows'),open=byId('open');
 const items=Object.keys(data), group={};
 const text=(tag,txt)=>{const el=root.createElement(tag);el.textContent=txt;return el};
 let page=0;
 const per=100;
 for (const key of items){
    const item=data[key];
    if(!group[item.section]){
      const box=root.createElement('optgroup');
      box.label=({main:'主审结果',disease:'疾病样本',acoustic:'声场',prehistory:'动作历史',legacy:'历史图件',robustness:'敏感性检验',pc_calibration:'PC 标定'})[item.section]||item.section;
      group[item.section]=box;pick.appendChild(box);
    }
    const option=text('option',item.key);option.value=key;group[item.section].appendChild(option);
 }
 function update(){
    const key=pick.value,d=data[key];pane.replaceChildren();
    byId('foot').textContent=key+'　·　原文件 SHA-256　'+d.digest;
    query.disabled=!!d.text;
    if(d.text!==undefined){
      pane.appendChild(text('pre',d.text));byId('counter').textContent='完整文本';
      byId('prev').disabled=byId('next').disabled=true;
    }else{
      const needle=query.value.trim().toLowerCase();
      const rows=d.rows.map((row,i)=>[i+1,...row]).filter(arr=>!needle||arr.slice(1).some(c=>c.toLowerCase().includes(needle)));
      const total=rows.length;
      const start=page*per,end=Math.min(total,(page+1)*per);
      byId('counter').textContent='共 '+d.rows.length+' 行　匹配 '+total+(total?'　显示 '+(start+1)+'–'+end:'');
      byId('prev').disabled=(page===0);byId('next').disabled=end>=total;
      const table=root.createElement('table'),head=table.createTHead(),hdr=head.insertRow();
      for(let col of ['原序',...d.columns])hdr.appendChild(text('th',col));
      const body=table.createTBody();
      for(const r of rows.slice(start,end)){
        const tr=body.insertRow();
        for(const item of r)tr.insertCell().textContent=String(item);
      }
      pane.appendChild(table);
      if(!total)pane.appendChild(text('p',d.rows.length?'　没有匹配行，请修改筛选词。':'　此结果表仅有表头，保留空结果。'));
    }
    pane.scrollTo(0,0);
 }
 const reload=()=>{query.value='';page=0;update()};
 const show=key=>{pick.value=key;reload();dialog.showModal();pick.focus()};
 for(const a of root.querySelectorAll('a[data-src]')){
   a.addEventListener('click',e=>{if(e.ctrlKey||e.metaKey||e.shiftKey)return;e.preventDefault();show(a.dataset.src)});
 }
 byId('dismiss').onclick=()=>dialog.close();
 byId('prev').onclick=()=>{page--;update()};
 byId('next').onclick=()=>{page++;update()};
 pick.addEventListener('change',reload);query.addEventListener('input',()=>{page=0;update()});
 open.onclick=()=>show('tests/main/results/landing.csv');open.disabled=false;
 const observe=new IntersectionObserver(entries=>{
    for(const item of entries)if(item.isIntersecting)for(const a of root.querySelectorAll('.section'))a.classList.toggle('current',a.hash==='#'+item.target.id);
 },{rootMargin:'-10% 0px -74% 0px'});
 for(const art of root.querySelectorAll('article'))observe.observe(art);
})();
