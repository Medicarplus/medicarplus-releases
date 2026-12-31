import asyncio, sys, subprocess
sys.path.insert(0, '/app/tests/pdf_orient')
from playwright.async_api import async_playwright
import run_pdfs as R
# Hypothesis test: chart PDF cropped because <svg> has only viewBox (no width/height attrs) when html2canvas rasterizes it.
async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path=R.CHROME)
        ctx = await b.new_context(viewport={'width': 1920, 'height': 1080}, accept_downloads=True)
        pg = await ctx.new_page()
        await pg.goto(R.BASE + '/v2.html'); await pg.wait_for_timeout(1500)
        await pg.evaluate(R.SEED); await pg.evaluate(R.STATS_SEED)
        await pg.reload(); await pg.wait_for_timeout(2500)
        await pg.evaluate("""()=>{[...document.querySelectorAll('body *')].forEach(e=>{const s=getComputedStyle(e); if(s.position==='fixed' && +s.zIndex>=99999 && e.offsetWidth>500) e.remove();});
          const orig=window._pdfSmartBreaks; window._pdfSmartBreaks=function(root,ph,log){ root.querySelectorAll('svg').forEach(s=>{const r=s.getBoundingClientRect(); if(r.width>0){s.setAttribute('width',Math.round(r.width)); s.setAttribute('height',Math.round(r.height));}}); return orig(root,ph,log); };}""")
        sc=[x for x in R.SCREENS if x[0]==(sys.argv[1] if len(sys.argv)>1 else 'autos_chart')][0]
        await pg.evaluate(f"()=>{{ {sc[2]}; }}"); await pg.wait_for_timeout(1000)
        await pg.evaluate(f"()=>{sc[3]}"); await pg.wait_for_timeout(1500)
        print('svg attrs:', await pg.evaluate("()=>[...document.querySelectorAll('.modal-back svg')].filter(s=>s.getBoundingClientRect().width>300).map(s=>[s.getAttribute('viewBox'),s.getAttribute('width'),s.getAttribute('height')])"))
        await pg.click(sc[4], force=True)
        await pg.wait_for_selector('[data-testid=pdf-orient-modal]')
        async with pg.expect_download(timeout=45000) as dl:
            await pg.click('[data-testid=pdf-orient-horizontal]', force=True)
        d = await dl.value; await d.save_as('/tmp/pdfo/'+(sys.argv[1] if len(sys.argv)>1 else 'autos_chart')+'_fix_h.pdf')
        subprocess.run(['pdftoppm', '-r', '60', '-png', '/tmp/pdfo/'+(sys.argv[1] if len(sys.argv)>1 else 'autos_chart')+'_fix_h.pdf', '/tmp/pdfo/'+(sys.argv[1] if len(sys.argv)>1 else 'autos_chart')+'_fix_h'])
        await b.close()
asyncio.run(main())
