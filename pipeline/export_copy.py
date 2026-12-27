#!/usr/bin/env python3
"""Copy site/ to a folder with file-style links (about.html instead of /about), for the artifact and the Desktop copy,
which have no web server to resolve the clean addresses.   python3 pipeline/export_copy.py <folder>"""
import sys, re, shutil, pathlib
src = pathlib.Path(__file__).resolve().parent.parent/'site'; out = pathlib.Path(sys.argv[1])
shutil.rmtree(out, ignore_errors=True); shutil.copytree(src, out)
for f in out.rglob('*.html'):
    up = '../' * (len(f.relative_to(out).parts) - 1)
    def fix(m):
        p = m[1]
        return f'href="{up}' + ('index.html' if p == '' else p if '.' in p else p + '.html') + '"'
    f.write_text(re.sub(r'href="/([^"/][^"]*|)"', fix, f.read_text(encoding='utf-8')), encoding='utf-8')
print('exported to', out)
