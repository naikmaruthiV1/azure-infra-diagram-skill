#!/usr/bin/env python3
"""Extract readable text (and embedded diagrams) from source documents.

Usage:
    python extract_docs.py FILE [FILE ...] --out work/docs

For each input writes work/docs/<name>.txt. Supports .docx (text + tables, embedded images saved to
work/docs/<name>_media/ – EMF/WMF converted to PNG when LibreOffice is installed), .pdf (needs
pdftotext or pypdf), .xlsx/.xls/.csv (every sheet dumped as rows), .vsdx (shape text), .txt/.md/.vtt.
Prints line counts so you can read each file completely afterwards.
"""
import argparse, os, shutil, subprocess, sys, zipfile, re


def docx_text(path):
    try:
        import docx  # python-docx
    except ImportError:
        if shutil.which('pandoc'):
            return subprocess.run(['pandoc', path, '-t', 'plain', '--wrap=none'], capture_output=True, text=True).stdout
        sys.exit('Install python-docx (pip install python-docx) or pandoc')
    d = docx.Document(path); out = []
    body = d.element.body
    for child in body.iterchildren():
        tag = child.tag.split('}')[-1]
        if tag == 'p':
            t = ''.join(n.text or '' for n in child.iter() if n.tag.endswith('}t'))
            if t.strip(): out.append(t)
        elif tag == 'tbl':
            for row in child.iter():
                if row.tag.endswith('}tr'):
                    cells = []
                    for c in row:
                        if c.tag.endswith('}tc'):
                            cells.append(' '.join(''.join(n.text or '' for n in p.iter() if n.tag.endswith('}t')) for p in c.iter() if p.tag.endswith('}p')).strip())
                    out.append(' | '.join(cells))
            out.append('')
    return '\n'.join(out)


def docx_media(path, dest):
    n = 0
    with zipfile.ZipFile(path) as z:
        for m in z.namelist():
            if m.startswith('word/media/'):
                os.makedirs(dest, exist_ok=True)
                fn = os.path.join(dest, os.path.basename(m))
                open(fn, 'wb').write(z.read(m)); n += 1
    soffice = shutil.which('soffice') or shutil.which('libreoffice')
    if n and soffice:
        emfs = [f for f in os.listdir(dest) if f.lower().endswith(('.emf', '.wmf'))]
        if emfs:
            subprocess.run([soffice, '--headless', '--convert-to', 'png', '--outdir', dest] + [os.path.join(dest, f) for f in emfs],
                           capture_output=True, timeout=300)
    return n


def pdf_text(path):
    if shutil.which('pdftotext'):
        return subprocess.run(['pdftotext', '-layout', path, '-'], capture_output=True, text=True).stdout
    from pypdf import PdfReader
    return '\n'.join(p.extract_text() or '' for p in PdfReader(path).pages)


def sheet_text(path):
    import pandas as pd
    if path.lower().endswith('.csv'):
        return pd.read_csv(path).to_csv(index=False)
    out = []
    for name, df in pd.read_excel(path, sheet_name=None, header=None).items():
        out.append(f'=== sheet: {name} ({df.shape[0]} rows)')
        out.append(df.dropna(how='all').to_csv(index=False, header=False))
    return '\n'.join(out)


def vsdx_text(path):
    out = []
    with zipfile.ZipFile(path) as z:
        for m in sorted(z.namelist()):
            if m.startswith('visio/pages/page') and m.endswith('.xml'):
                out.append(f'=== {m}')
                out += [t for t in re.findall(r'<Text>(.*?)</Text>', z.read(m).decode('utf-8', 'ignore'), re.S)]
    return '\n'.join(re.sub(r'<[^>]+>', '', t).strip() for t in out)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('files', nargs='+'); ap.add_argument('--out', default='work/docs')
    a = ap.parse_args(); os.makedirs(a.out, exist_ok=True)
    for f in a.files:
        base, ext = os.path.splitext(os.path.basename(f)); ext = ext.lower()
        if ext == '.docx':
            txt = docx_text(f); n = docx_media(f, os.path.join(a.out, base + '_media'))
            extra = f', {n} embedded images' if n else ''
        elif ext == '.pdf': txt, extra = pdf_text(f), ''
        elif ext in ('.xlsx', '.xls', '.csv'): txt, extra = sheet_text(f), ''
        elif ext == '.vsdx': txt, extra = vsdx_text(f), ''
        else: txt, extra = open(f, encoding='utf-8', errors='ignore').read(), ''
        out = os.path.join(a.out, base + '.txt')
        open(out, 'w', encoding='utf-8').write(txt)
        print(f'{out}: {txt.count(chr(10)) + 1} lines{extra}')


if __name__ == '__main__':
    main()
