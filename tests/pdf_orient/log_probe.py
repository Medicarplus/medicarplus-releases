import asyncio, sys
sys.path.insert(0, '/app/tests/pdf_orient')
from playwright.async_api import async_playwright
import run_pdfs as R
# Ledger full-year: capture printHtml logs to see capture size (canvas limit hypothesis)
async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path=R.CHROME)
        ctx = await b.new_context(viewport={'width': 1920, 'height': 1080}, accept_downloads=True)
        pg = await ctx.new_page()
        pg.on('console', lambda m: print('C:', m.text[:200]) if 'printHtml' in m.text else None)
        await pg.goto(R.BASE + '/v2.html'); await pg.wait_for_timeout(1500)
        await pg.evaluate(R.SEED); await pg.evaluate(R.STATS_SEED)
        await pg.reload(); await pg.wait_for_timeout(2500)
        await pg.evaluate("""()=>{[...document.querySelectorAll('body *')].forEach(e=>{const s=getComputedStyle(e); if(s.position==='fixed' && +s.zIndex>=99999 && e.offsetWidth>500) e.remove();});}""")
        sc = [s for s in R.SCREENS if s[0] == sys.argv[1]][0]
        await pg.evaluate(f"()=>{{ {sc[2]}; }}"); await pg.wait_for_timeout(1000)
        await pg.evaluate(f"()=>{sc[3]}"); await pg.wait_for_timeout(1500)
        print('rows on screen:', await pg.evaluate("()=>document.querySelectorAll('.modal-back:last-of-type tr').length"))
        await pg.screenshot(path=f'/tmp/pdfo/{sys.argv[1]}_screen.png')
        await pg.click(sc[4], force=True)
        await pg.wait_for_selector('[data-testid=pdf-orient-modal]')
        async with pg.expect_download(timeout=60000) as dl:
            await pg.click('[data-testid=pdf-orient-vertical]', force=True)
        d = await dl.value
        await b.close()
asyncio.run(main())
