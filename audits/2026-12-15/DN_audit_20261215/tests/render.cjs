// Local print layout, browser interaction checks and evidence reader checks. Treat input as local only.
const fs = require('node:fs'), path=require('node:path'),{pathToFileURL}=require('node:url');
const assert=require('node:assert/strict');
const pw=process.env.AUDIT_PLAYWRIGHT || '/root/.cache/uv/archive-v0/xNX3U8AehuqV8M9RRQc1N/playwright/driver/package';
const { chromium }=require(pw);
const root=path.join(__dirname,'..');
const brief=path.join(root,'独立科研审查报告.html'), full=path.join(root,'全篇与证据.html');
const errors=[],remote=[];
(async()=>{
 const b = await chromium.launch({executablePath:process.env.CHROMIUM || '/root/.cache/ms-playwright/chromium-1223/chrome-linux/chrome',headless:true,args:['--disable-background-networking','--disable-gpu','--no-sandbox','--disable-component-update']});
 try{
  const ctx=await b.newContext({viewport:{width:1440,height:1060},locale:'zh-CN',offline:true,serviceWorkers:'block'});
  await ctx.route(/^https?:\/\//i,r=>{remote.push(r.request().url());return r.abort()});
  const p=await ctx.newPage();
  p.on('pageerror',e=>errors.push(e.toString()));
  p.on('console',msg=>{if(msg.type()==='error')errors.push(msg.text())});
  await p.emulateMedia({media:'print'});
  await p.goto(pathToFileURL(brief).href);
  await p.evaluate(()=>document.fonts.ready);
  const metrics=await p.evaluate(()=>{
    return [...document.querySelectorAll('.page')].map((pg,i)=>{
      const el=pg.querySelector('.story'),parent=el.parentElement;
      const style=getComputedStyle(parent), max=parent.clientHeight-parseFloat(style.paddingTop)-parseFloat(style.paddingBottom);
      let size=12.40;
      for(;size>=9.2;size-=.05){
        el.style.fontSize=size.toFixed(2)+'pt';
        if(el.getBoundingClientRect().height<=max-2)break;
      }
      const h=el.getBoundingClientRect().height;
      return {page:i+1,pt:+size.toFixed(2),available:max,height:h,slack:max-h,overW:el.scrollWidth-el.clientWidth,header:pg.querySelector('header').innerText,body:el.innerText,bottom:el.getBoundingClientRect().bottom,foot:pg.querySelector('footer').getBoundingClientRect().top};
    });
  });
  console.log(metrics.map(({page,pt,available,height,slack,overW})=>({page,pt,available,height,slack,overW})));
  for(const a of metrics){assert.ok(a.slack>=1&&a.overW<=1&&a.pt>=9.2&&a.bottom<a.foot); }
  const old=fs.readFileSync(brief,'utf8').replace(/<style id="fit">.*?<\/style>/g,'');
  const style=metrics.map(m=>'#p'+m.page+' .story{font-size:'+m.pt+'pt}').join('');
  fs.writeFileSync(brief,old.replace('</head>','<style id="fit">'+style+'</style></head>'));
  await p.reload();await p.evaluate(()=>document.fonts.ready);
  const heights = await p.locator('.story').evaluateAll(els=>els.map(el=>el.getBoundingClientRect().height));
  assert.deepEqual(heights,metrics.map(m=>m.height));
  await p.pdf({path:path.join(root,'独立科研审查报告.pdf'),format:'A4',preferCSSPageSize:true,printBackground:true,displayHeaderFooter:false,tagged:true,outline:true});
  await p.emulateMedia({media:'screen'});
  await p.goto(pathToFileURL(full).href);await p.evaluate(()=>document.fonts.ready);
  assert.equal(await p.locator('article').count(),6);
  assert.equal(await p.locator('svg').count(),1);
  const checks=await p.evaluate(()=>{
    const a=[...document.querySelectorAll('a[href^="#"]')],id=[...document.querySelectorAll('[id]')].map(t=>t.id);
    const miss=a.filter(t=>!document.getElementById(decodeURIComponent(t.hash.slice(1)))).map(t=>t.href);
    return {dup:id.length-new Set(id).size,anchors:a.length,miss:miss,inlineLinks:document.querySelectorAll('a[data-src]').length,
      views:document.querySelectorAll('#pick option').length,ext:document.querySelectorAll('a[href^="https://"]').length};
  });
  assert.equal(checks.dup,0);assert.equal(checks.miss.length,0);assert.equal(checks.views,126);
  const widths=[];
  for(const w of [1440,1024,768,390,320]){
    await p.setViewportSize({width:w,height:925});
    const m=await p.evaluate(()=>({width:innerWidth,excess:document.documentElement.scrollWidth-innerWidth,
     outside:[...document.querySelectorAll('article p,article li,article h1,article h2,article h3,article .tframe,article pre')].filter(el=>el.getBoundingClientRect().right>innerWidth+1).length}));
    assert.equal(m.excess,0);assert.equal(m.outside,0);
    await p.locator('#open').click();
    assert.ok(await p.locator('#desk').isVisible());
    assert.equal(await p.locator('#rows tbody tr').count(),24);
    await p.locator('#q').fill('18042');assert.equal(await p.locator('#rows tbody tr').count(),12);
    m.dialogWidth=await p.locator('#desk').evaluate(d=>d.scrollWidth-d.clientWidth);
    assert.ok(m.dialogWidth<2);
    await p.locator('#dismiss').click();widths.push(m);
  }
  await p.setViewportSize({width:1440,height:1060});
  const cross=await p.evaluate(()=>{
    let ok=0,failures=[];
    const p=document.getElementById('pick'),data=JSON.parse(document.getElementById('source').textContent);
    document.getElementById('open').click();
    for(const [file,x] of Object.entries(data)){
      p.value=file;p.dispatchEvent(new Event('change'));
      const view=document.querySelector('#rows');
      if(x.rows && view.querySelectorAll('tbody tr').length===Math.min(x.rows.length,100) && view.querySelectorAll('th').length===x.columns.length+1)ok++;
      else if(x.text!==undefined&&view.querySelector('pre').textContent===x.text)ok++;
      else failures.push(file);
    }
    document.getElementById('dismiss').click();
    return {ok,failures};
  });
  assert.equal(cross.ok,126);
  await p.locator('a[data-src="tests/disease/derived/gene30_all.csv"]').first().click();
  await p.locator('#q').fill('Gabra4');
  assert.equal(await p.locator('#rows tbody tr').count(),1);
  assert.ok((await p.locator('#rows tbody tr').innerText()).includes('-0.2581'));
  await p.locator('#pick').selectOption('tests/main/results/sca_cells.csv');
  await p.locator('#next').click();assert.equal(await p.locator('#rows tbody tr:first-child td:first-child').innerText(),'101');
  await p.locator('#prev').click();assert.equal(await p.locator('#rows tbody tr:first-child td:first-child').innerText(),'1');
  await p.keyboard.press('Escape');
  await p.locator('nav .section[href="#decisions"]').click();
  assert.ok((await p.url()).endsWith('#decisions'));
  assert.equal(remote.length,0);assert.equal(errors.length,0);
  console.log({checks,widths,cross,remote,errors});
  fs.writeFileSync(path.join(root,'record','browser_qa.json'),JSON.stringify({chromium:b.version(),checks,widths,cross,remote,errors,metrics},null,2)+'\n');
 }finally{await b.close()}
})().catch(e=>{console.error(e,errors,remote);process.exitCode=1});
