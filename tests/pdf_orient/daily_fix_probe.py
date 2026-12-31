import asyncio, sys
sys.path.insert(0, '/app/tests/pdf_orient')
from playwright.async_api import async_playwright
import run_pdfs as R
# Daily 'Cierre diario' vertical: why RESUMEN POR CONCEPTO / HISTÓRICO missing from the PDF
async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path=R.CHROME)
        ctx = await b.new_context(viewport={'width': 1920, 'height': 1080}, accept_downloads=True)
        pg = await ctx.new_page()
        pg.on('console', lambda m: print('C:', m.text[:300]) if ('printHtml' in m.text or 'DBG' in m.text) else None)
        await pg.goto(R.BASE + '/v2.html'); await pg.wait_for_timeout(1500)
        await pg.evaluate(R.SEED); await pg.evaluate(R.STATS_SEED)
        await pg.reload(); await pg.wait_for_timeout(2500)
        await pg.evaluate("""()=>{[...document.querySelectorAll('body *')].forEach(e=>{const s=getComputedStyle(e); if(s.position==='fixed' && +s.zIndex>=99999 && e.offsetWidth>500) e.remove();});
          setDate('2026-12-01'); if(location.hash!=='x'){const oh=window.html2pdf; window.html2pdf=function(){const w=oh(); const st=w.set; w.set=function(o){ if(o&&o.html2canvas){o.html2canvas.windowWidth=document.documentElement.clientWidth; console.log('DBG patched windowWidth');} return st.call(this,o)}; return w};}
          const orig=window._pdfSmartBreaks; window._pdfSmartBreaks=function(root,ph,log){ const r0=root.getBoundingClientRect();
            const el=[...root.querySelectorAll('*')].find(e=>/RESUMEN POR CONCEPTO/i.test(e.textContent)&&e.children.length===0);
            let info='none'; if(el){const r=el.getBoundingClientRect(); info='top='+(r.top-r0.top)+' left='+(r.left-r0.left)+' w='+r.width; let a=el; const chain=[]; while(a&&a!==root){const cs=getComputedStyle(a); if(cs.overflow!=='visible'||cs.position!=='static'||cs.display==='none'||cs.maxHeight!=='none') chain.push(a.tagName+'.'+a.className+' ov='+cs.overflow+' pos='+cs.position+' mh='+cs.maxHeight+' h='+a.getBoundingClientRect().height); a=a.parentElement;} info+=' | '+chain.join(' || ');}
            console.log('DBG scrollH='+root.scrollHeight+' rectH='+r0.height+' scrollW='+root.scrollWidth+' resumen: '+info);
            return orig(root,ph,log); };}""")
        await pg.click('#btnPrint', force=True)
        await pg.wait_for_selector('[data-testid=pdf-orient-modal]')
        async with pg.expect_download(timeout=60000) as dl:
            await pg.click('[data-testid=pdf-orient-' + sys.argv[1] + ']', force=True)
        d=await dl.value; await d.save_as('/tmp/pdfo/daily_fix_'+sys.argv[1]+'.pdf')
        await b.close()
asyncio.run(main())
