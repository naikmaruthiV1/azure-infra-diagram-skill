#!/usr/bin/env python3
"""Export diagram.svg to PNG and PDF, or render crops for visual checking.

Usage:
    python export.py OUTDIR/diagram.svg --name Azure_Infrastructure      # PNG (<=7900 px) + single-page PDF
    python export.py OUTDIR/diagram.svg --crop 0,400,2000,700 --to check.png   # zoomed crop to inspect
    python export.py OUTDIR/diagram.svg --overview --to overview.png       # whole diagram at 1/3 scale

Needs: pip install playwright pillow && python -m playwright install chromium
(or set CHROME_PATH to an installed Chrome/Edge executable).
"""
import argparse, asyncio, os, re


async def run(a):
    from playwright.async_api import async_playwright
    svg = open(a.svg, encoding='utf-8').read()
    W, H = map(int, re.search(r'width="(\d+)" height="(\d+)"', svg).groups())
    outdir = os.path.dirname(os.path.abspath(a.svg))
    async with async_playwright() as p:
        kw = {'executable_path': os.environ['CHROME_PATH']} if os.environ.get('CHROME_PATH') else {}
        b = await p.chromium.launch(**kw)
        scale = 1 if (a.crop or a.overview) else 2
        pg = await b.new_page(viewport={'width': W, 'height': H}, device_scale_factor=scale)
        await pg.set_content(f'<html><body style="margin:0">{svg}</body></html>')
        if a.crop:
            x, y, w, h = map(int, a.crop.split(','))
            await pg.screenshot(path=a.to or 'crop.png', clip={'x': x, 'y': y, 'width': w, 'height': h})
        elif a.overview:
            tmp = (a.to or 'overview.png')
            await pg.screenshot(path=tmp, full_page=True)
            from PIL import Image
            im = Image.open(tmp); im.thumbnail((W // 3, H // 3)); im.save(tmp)
        else:
            png = os.path.join(outdir, a.name + '.png')
            await pg.screenshot(path=png, full_page=True)
            from PIL import Image
            im = Image.open(png)
            if max(im.size) > 7900:          # many chat/upload tools reject >8000 px images
                im.thumbnail((7900, 7900)); im.save(png, optimize=True)
            await pg.pdf(path=os.path.join(outdir, a.name + '.pdf'), width=f'{W}px', height=f'{H + 2}px',
                         print_background=True, margin={'top': '0', 'bottom': '0', 'left': '0', 'right': '0'}, page_ranges='1')
            print('Wrote', png, 'and', os.path.join(outdir, a.name + '.pdf'))
        await b.close()


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('svg'); ap.add_argument('--name', default='Azure_Infrastructure')
    ap.add_argument('--crop'); ap.add_argument('--overview', action='store_true'); ap.add_argument('--to')
    asyncio.run(run(ap.parse_args()))
