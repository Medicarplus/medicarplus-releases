"""PDF orientation chooser + content completeness harness for /v2.html statistics PDFs.
Run: python3 /app/tests/pdf_orient/run_pdfs.py [filter]
Outputs PDFs + PNG pages to /tmp/pdfo/ and prints pdfinfo summary.
"""
import asyncio, os, sys, json, subprocess, re
from playwright.async_api import async_playwright
BASE = open('/app/frontend/.env').read().split('REACT_APP_BACKEND_URL=')[1].split()[0].rstrip('/')
CHROME = '/pw-browsers/chromium_headless_shell-1259/chrome-headless-shell-linux-arm64/chrome-headless-shell'
OUT = '/tmp/pdfo'
os.makedirs(OUT, exist_ok=True)
SEED = open('/app/tests/pdf_seed.js').read()
FILT = sys.argv[1] if len(sys.argv) > 1 else ''

STATS_SEED = """() => {
  const names=['A.E.DAINA','A.E.M-2 (CENTELLES)','A.E.MABEL','ROSSELL/VIC','CARRERA','CLAPERA','FERRER','CONNECT','MOLIST CALLDETENES','MOLIST','MONTSENY','OSONA','PARTICULAR','ROSANAS','A.E.TONA','SARRIÓ','TARADELL','TRÀFIC','TUNEU','CANJE','LLUÇANÈS','HOY-VOY','MANLLEU','MUNELL','RECUPERACIÓ','AVANÇA','TERÇOL','TEST_AUTOESCOLA LLARGA DE NOM','TEST_SANT JULIÀ','TEST_RODA DE TER','TEST_GURB'];
  const data={}; let s=7;
  for(let m=1;m<=12;m++){ const k='2026-'+String(m).padStart(2,'0'); data[k]={};
    names.forEach((n,i)=>{ s=(s*9301+49297)%233280; data[k][n]= n==='TRÀFIC'? 250+(s%60) : (s%45); }); }
  localStorage.setItem('caja.stats.v1', JSON.stringify({autoescoles:names,data}));
  return names.length;
}"""

# name -> (company, js to open screen, js to click print)
SCREENS = [
  ('autos_month', 'trafic', "openStats('autos')", "(()=>{const b=document.querySelector('.stats-modal');b.querySelector('#stYear').value='2026';b.querySelector('#stMode').value='month';b.querySelector('#stMode').dispatchEvent(new Event('change'));b.querySelector('#stMonth').value='12';b.querySelector('#stMonth').dispatchEvent(new Event('change'));return 1})()", '#stPrint'),
  ('autos_year', 'trafic', "openStats('autos')", "(()=>{const b=document.querySelector('.stats-modal');b.querySelector('#stYear').value='2026';b.querySelector('#stMode').value='year';b.querySelector('#stMode').dispatchEvent(new Event('change'));return 1})()", '#stPrint'),
  ('autos_month_c2', 'cempla', "openStats('autos')", "(()=>{const b=document.querySelector('.stats-modal');b.querySelector('#stYear').value='2026';b.querySelector('#stMode').value='month';b.querySelector('#stMode').dispatchEvent(new Event('change'));b.querySelector('#stMonth').value='12';b.querySelector('#stMonth').dispatchEvent(new Event('change'));return 1})()", '#stPrint'),
  ('autos_year_c2', 'cempla', "openStats('autos')", "(()=>{const b=document.querySelector('.stats-modal');b.querySelector('#stYear').value='2026';b.querySelector('#stMode').value='year';b.querySelector('#stMode').dispatchEvent(new Event('change'));return 1})()", '#stPrint'),
  ('autos_chart', 'trafic', "openStats('autos')", "(()=>{document.querySelector('#stChart').click();return 1})()", '#_ch_print'),
  ('traf_month', 'trafic', "openStats('traffic')", "(()=>{const b=document.querySelector('.stats-modal');b.querySelector('#stYear').value='2026';b.querySelector('#stYear').dispatchEvent(new Event('change'));b.querySelector('#stMode').value='month';b.querySelector('#stMode').dispatchEvent(new Event('change'));b.querySelector('#stMonth').value='12';b.querySelector('#stMonth').dispatchEvent(new Event('change'));return 1})()", '#stPrint'),
  ('traf_year', 'trafic', "openStats('traffic')", "(()=>{const b=document.querySelector('.stats-modal');b.querySelector('#stYear').value='2026';b.querySelector('#stYear').dispatchEvent(new Event('change'));b.querySelector('#stMode').value='year';b.querySelector('#stMode').dispatchEvent(new Event('change'));return 1})()", '#stPrint'),
  ('e2_stats', 'cempla', "openStatsEmpresa2()", "1", '#stE2Print'),
  ('annual_e1', 'trafic', "openAnnualReport()", "1", '#arPrint'),
  ('annual_e2', 'cempla', "openAnnualReport()", "1", '#arPrint'),
  ('annualfull_e1', 'trafic', "openAnnualReport()", "(()=>{const s=document.querySelector('#arMonth');s.value='-1';s.dispatchEvent(new Event('change'));return 1})()", '#arPrint'),
  ('annualfull_e2', 'cempla', "openAnnualReport()", "(()=>{const s=document.querySelector('#arMonth');s.value='-1';s.dispatchEvent(new Event('change'));return 1})()", '#arPrint'),
  ('yearcmp', 'trafic', "openYearComparison()", "1", '#ycPrint'),
  ('libro', 'trafic', "openLibroRegistro()", "(()=>{const a=document.querySelector('#lrFrom'),b=document.querySelector('#lrTo');a.value='2026-12-01';b.value='2026-12-31';a.dispatchEvent(new Event('change'));b.dispatchEvent(new Event('change'));return 1})()", '#lrPrint'),
  ('libro_year', 'trafic', "openLibroRegistro()", "(()=>{const a=document.querySelector('#lrFrom'),b=document.querySelector('#lrTo');a.value='2026-01-01';b.value='2026-12-31';a.dispatchEvent(new Event('change'));b.dispatchEvent(new Event('change'));return 1})()", '#lrPrint'),
  ('ledger', 'trafic', "openLedger()", "(()=>{const a=document.querySelector('#ldFrom'),b=document.querySelector('#ldTo');a.value='2026-01-01';b.value='2026-12-31';a.dispatchEvent(new Event('change'));b.dispatchEvent(new Event('change'));return 1})()", '#ldPrint'),
  ('cuadre', 'trafic', "openCuadreCaja()", "1", '#ccPrint'),
  ('irpf', 'trafic', "(()=>{const e=[];for(let i=0;i<8;i++)e.push({nom:'TEST_PERSONA NOMBRE LARGO '+i,cert:20+i,certPrice:25,brut:500+i*10,ss:30,netSS:470+i*10});localStorage.setItem('caja.irpf.v1',JSON.stringify({trafic:{months:{'2026-12':{entries:e}},quarters:{}},cempla:{months:{},quarters:{}}}));openIRPF();})()", "1", '#irpfPrint'),
  ('gastos', 'trafic', "openGastosPanel()", "1", '#_gs_print'),
  ('honorarios', 'trafic', "openHonorariosPanel()", "1", '#_hn_print'),
  ('daily', 'trafic', "1", "1", '#btnPrint'),
]

async def run_one(b, name, comp, open_js, prep_js, btn, orient, results):
    ctx = await b.new_context(viewport={'width': 1920, 'height': 1080}, accept_downloads=True, locale='es-ES')
    pg = await ctx.new_page()
    errs = []
    pg.on('pageerror', lambda e: errs.append(str(e)))
    pg.on('console', lambda m: errs.append('CONSOLE:'+m.text) if ('[printHtml]' in m.text and ('fail' in m.text or 'Fatal' in m.text or 'fallback' in m.text)) else None)
    r = {'screen': name, 'orient': orient}
    try:
        await pg.goto(BASE + '/v2.html')
        await pg.wait_for_timeout(1500)
        await pg.evaluate(SEED)
        await pg.evaluate(STATS_SEED)
        await pg.evaluate(f"()=>localStorage.setItem('caja.company','{comp}')")
        await pg.reload(); await pg.wait_for_timeout(2500)
        await pg.evaluate("""()=>{ window.isPremiumLicense=()=>true; [...document.querySelectorAll('body *')].forEach(e=>{const s=getComputedStyle(e); if(s.position==='fixed' && +s.zIndex>=99999 && e.offsetWidth>500) e.remove();}); }""")
        await pg.evaluate(f"()=>{{ if(typeof setDate==='function') setDate('2026-12-01'); }}")
        await pg.evaluate(f"()=>{{ {open_js}; }}")
        await pg.wait_for_timeout(1200)
        await pg.evaluate(f"()=>{prep_js}")
        await pg.wait_for_timeout(1200)
        if name == 'autos_month':
            await pg.screenshot(path=f'{OUT}/{name}_screen.png')
        loc = pg.locator(btn).last
        await loc.click(force=True)
        await pg.wait_for_selector('[data-testid=pdf-orient-modal]', timeout=8000)
        rec = await pg.evaluate("""()=>{const m=document.querySelector('[data-testid=pdf-orient-modal]');return [...m.querySelectorAll('button')].filter(b=>/recomend/.test(b.textContent)).map(b=>b.dataset.testid).join(',')}""")
        r['recommended'] = rec
        async with pg.expect_download(timeout=45000) as dl:
            await pg.click(f'[data-testid=pdf-orient-{orient}]', force=True)
        d = await dl.value
        path = f'{OUT}/{name}_{orient}.pdf'
        await d.save_as(path)
        info = subprocess.run(['pdfinfo', path], capture_output=True, text=True).stdout
        r['pages'] = int(re.search(r'Pages:\s+(\d+)', info).group(1))
        r['size'] = re.search(r'Page size:\s+([^\n]+)', info).group(1).strip()
        r['file'] = d.suggested_filename
        subprocess.run(['pdftoppm', '-r', '60', '-png', path, f'{OUT}/{name}_{orient}'])
        # wrapper must be cleaned up
        r['wrapper_left'] = await pg.evaluate("()=>document.querySelectorAll('[data-html2pdf-wrapper]').length")
    except Exception as e:
        r['error'] = str(e)[:300]
    r['errs'] = errs[:5]
    results.append(r); print(json.dumps(r, ensure_ascii=False), flush=True)
    await ctx.close()

async def main():
    results = []
    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path=CHROME)
        for s in SCREENS:
            if FILT and not re.search(FILT, s[0]): continue
            for o in ('vertical', 'horizontal'):
                await run_one(b, *s, o, results)
        await b.close()
    json.dump(results, open(f'{OUT}/results.json', 'w'), indent=1, ensure_ascii=False)
if __name__ == '__main__':
    asyncio.run(main())
