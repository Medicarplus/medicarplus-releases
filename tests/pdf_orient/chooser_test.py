import asyncio, sys
sys.path.insert(0, '/app/tests/pdf_orient')
from playwright.async_api import async_playwright
import run_pdfs as R
# Orientation chooser modal behaviour: cancel / Escape / backdrop -> no download; Enter -> recommended
async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path=R.CHROME)
        ctx = await b.new_context(viewport={'width': 1920, 'height': 1080}, accept_downloads=True)
        pg = await ctx.new_page()
        downloads = []
        pg.on('download', lambda d: downloads.append(d))
        await pg.goto(R.BASE + '/v2.html'); await pg.wait_for_timeout(1500)
        await pg.evaluate(R.SEED); await pg.evaluate(R.STATS_SEED)
        await pg.reload(); await pg.wait_for_timeout(2500)
        await pg.evaluate("""()=>{[...document.querySelectorAll('body *')].forEach(e=>{const s=getComputedStyle(e); if(s.position==='fixed' && +s.zIndex>=99999 && e.offsetWidth>500) e.remove();});}""")
        await pg.evaluate("()=>openStats('autos')"); await pg.wait_for_timeout(800)
        await pg.evaluate(R.SCREENS[1][3]); await pg.wait_for_timeout(800)  # annual
        res = {}
        async def openm():
            await pg.click('#stPrint', force=True)
            await pg.wait_for_selector('[data-testid=pdf-orient-modal]', timeout=5000)
        # cancel
        await openm()
        await pg.screenshot(path='/tmp/pdfo/chooser.png')
        txt = await pg.inner_text('[data-testid=pdf-orient-modal]')
        res['modal_text'] = txt.replace('\n', ' | ')
        res['rec_annual'] = await pg.evaluate("()=>document.querySelector('[data-testid=pdf-orient-horizontal]').textContent.includes('recomendado')")
        await pg.click('[data-testid=pdf-orient-cancel]')
        await pg.wait_for_timeout(4000)
        res['after_cancel_modal'] = await pg.locator('[data-testid=pdf-orient-modal]').count()
        res['after_cancel_dl'] = len(downloads)
        # escape
        await openm(); await pg.keyboard.press('Escape'); await pg.wait_for_timeout(4000)
        res['after_esc_modal'] = await pg.locator('[data-testid=pdf-orient-modal]').count()
        res['after_esc_dl'] = len(downloads)
        res['stats_modal_still_open_after_esc'] = await pg.locator('.stats-modal').count()
        # backdrop click
        await openm(); await pg.mouse.click(20, 20); await pg.wait_for_timeout(4000)
        res['after_backdrop_modal'] = await pg.locator('[data-testid=pdf-orient-modal]').count()
        res['after_backdrop_dl'] = len(downloads)
        # Enter -> recommended (horizontal)
        await openm()
        async with pg.expect_download(timeout=45000) as dl:
            await pg.keyboard.press('Enter')
        d = await dl.value; await d.save_as('/tmp/pdfo/enter.pdf')
        import subprocess
        res['enter_size'] = [l for l in subprocess.run(['pdfinfo', '/tmp/pdfo/enter.pdf'], capture_output=True, text=True).stdout.splitlines() if 'Page size' in l]
        # double click on print -> how many modals
        await pg.wait_for_timeout(1500)
        await pg.evaluate("()=>{const b=document.querySelector('#stPrint'); b.click(); b.click();}")
        await pg.wait_for_timeout(800)
        res['double_click_modals'] = await pg.locator('[data-testid=pdf-orient-modal]').count()
        for r in res.items(): print(r)
        await b.close()
asyncio.run(main())
