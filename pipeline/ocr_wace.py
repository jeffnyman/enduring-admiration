#!/usr/bin/env python3
"""ocr_wace.py: OCR the page images of Wace (ed.), *Apocrypha* vol. 2 (1888) with Tesseract.

The OCR archive.org made of volume 2 has no Greek letters at all (Greek comes out as Latin-letter
junk), so curate_wace.py reads this OCR instead. Each page is read twice:
  - English only ("eng"): the layout, the English, numbers and verse references;
  - English and Ancient Greek ("eng+grc"): the Greek.
The two are merged word by word (words at the same place on the page): a word is taken from the
English+Greek reading where that reading is Greek and the English-only reading is not a word,
number, roman numeral or reference ("@@pwmos" -> "ἄνθρωπος"), and along a run of such words
("6" -> "ὁ" before it). With Greek loaded, Tesseract reads some numbers and the italic "v." of
verse references as Greek ("16;" -> "τό"), which is why the English-only reading is the base.

usage: .venv/bin/python -I pipeline/ocr_wace.py --tesseract PATH --tessdata DIR [--jobs N]
         (defaults: --cache data/cache/wace, leaves 11-724: Ecclesiasticus to 2 Maccabees)

Needs Tesseract 5 and the tessdata_best models eng and grc (their sha256 are pinned below).
The output, data/cache/wace/holybibleaccordi02waceuoft_tess.leavesA-B.hocr, is one hOCR file
with every page in leaf order; curate_wace.py --volume 2 pins its sha256. Page images are
cached in data/cache/wace/vol2-jp2/ and the two readings of each page in vol2-ocr/.
"""
import argparse, concurrent.futures as cf, hashlib, html, json, os, re, subprocess, sys, urllib.request

ARCHIVE_ID = 'holybibleaccordi02waceuoft'
IA = f'https://archive.org/download/{ARCHIVE_ID}/{ARCHIVE_ID}'
USER_AGENT = 'curate-wace/1.0 (public-domain text pipeline)'
LEAVES = (11, 724)
# Three runs of pages were photographed twice. The first capture of each is uncropped and skewed
# (the scanner bed shows around the page) and is skipped; the second is the clean one:
# pp. 172-199 (leaves 182-209 = 210-237), pp. 260-279 (300-319 = 320-339), pp. 526-541 (586-601 = 602-617).
SKIP = (range(182, 210), range(300, 320), range(586, 602))
MODELS = {   # tesseract-ocr/tessdata_best
    'eng.traineddata': '8280aed0782fe27257a68ea10fe7ef324ca0f8d85bd2fd145d1c2b560bcb66ba',
    'grc.traineddata': 'dfc9bda286cd9d8755b1832e5731a5425d1cf0803393a5fa6dee078466178cf1',
}
GREEK = re.compile('[Ͱ-Ͽἀ-῿]')
WORD_RE = re.compile(r"(<span class='ocrx_word'[^>]*title='bbox (\d+) (\d+) (\d+) (\d+); x_wconf (\d+)'[^>]*>)(.*?)(</span>)", re.S)
WORDS = set()


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for chunk in iter(lambda: f.read(1 << 20), b''):
            h.update(chunk)
    return h.hexdigest()


def fetch_leaf(cache, leaf):
    path = os.path.join(cache, f'{leaf:04d}.jp2')
    if not os.path.exists(path):
        url = f'{IA}_jp2.zip/{ARCHIVE_ID}_jp2%2F{ARCHIVE_ID}_{leaf:04d}.jp2'
        req = urllib.request.Request(url, headers={'User-Agent': USER_AGENT})
        with urllib.request.urlopen(req, timeout=300) as r, open(path + '.part', 'wb') as f:
            f.write(r.read())
        os.replace(path + '.part', path)
    return path


def ocr(tesseract, tessdata, img, base, langs):
    if not os.path.exists(base + '.hocr'):
        env = dict(os.environ, OMP_THREAD_LIMIT='1')        # deterministic, and parallel by page instead
        subprocess.run([tesseract, img, base + '.part', '--tessdata-dir', tessdata, '-l', langs, '--psm', '1',
                        '-c', 'tessedit_create_hocr=1'], check=True, env=env, stderr=subprocess.DEVNULL)
        os.replace(base + '.part.hocr', base + '.hocr')
    return open(base + '.hocr', encoding='utf-8').read()


def words(s):
    return [{'m': m, 'b': tuple(map(int, m.groups()[1:5])), 'c': int(m.group(6)),
             't': html.unescape(re.sub('<[^>]+>', '', m.group(7)))} for m in WORD_RE.finditer(s)]


def iou(a, b):
    w = max(0, min(a[2], b[2]) - max(a[0], b[0]))
    h = max(0, min(a[3], b[3]) - max(a[1], b[1]))
    i = w * h
    u = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - i
    return i / u if u else 0


def english_ok(t):
    """A plausible English-only reading: a word, number, roman numeral, abbreviation or the italic
    "v." of a reference (read v, w, vy...)."""
    core = re.sub(r'^[\W_]+|[\W_]+$', '', t)
    if not core:
        return True
    if re.fullmatch(r'[\d.,;:—–-]+[ab]?', core) or re.fullmatch(r'[ivxlc]+', core, re.I) or re.fullmatch(r'[vwy]{1,2}', core):
        return True
    return all(p.lower() in WORDS or (p.isupper() and len(p) <= 4) for p in re.split(r"[-—–'’]", core) if p)


def merge(s_e, s_eg):
    """The English-only page with Greek words taken from the English+Greek reading."""
    E, G = words(s_e), words(s_eg)
    pick = []
    for w in E:
        best, score = None, 0.5
        for g in G:
            if g['b'][3] < w['b'][1] or g['b'][1] > w['b'][3] or g['b'][2] < w['b'][0] or g['b'][0] > w['b'][2]:
                continue
            s = iou(w['b'], g['b'])
            if s >= score:
                best, score = g, s
        pick.append(best)
    take = [bool(g and GREEK.search(g['t']) and not english_ok(w['t']) and (len(GREEK.findall(g['t'])) >= 2 or g['c'] >= 80))
            for w, g in zip(E, pick)]
    strong = sum(take)
    changed = True
    while changed:                       # along a run of Greek words
        changed = False
        for i, (w, g) in enumerate(zip(E, pick)):
            if take[i] or not g or not GREEK.search(g['t']) or g['c'] < 70 or re.fullmatch(r'[A-Za-z]{3,}[.,;:]?', w['t']):
                continue
            if any(0 <= j < len(E) and take[j] and abs(E[j]['b'][1] - w['b'][1]) < 30 for j in (i - 1, i + 1)):
                take[i] = changed = True
    out, last = [], 0
    for w, g, t in zip(E, pick, take):
        if t:
            m = w['m']
            out += [s_e[last:m.start(7)], html.escape(g['t'], quote=False)]
            last = m.end(7)
    out.append(s_e[last:])
    return ''.join(out), {'words': len(E), 'greek_words': sum(take), 'greek_by_run': sum(take) - strong}


def page_div(s, leaf):
    """The page's ocr_page div, its image named as archive.org names the leaf."""
    a = s.index("<div class='ocr_page'")
    b = s.rindex('</body>')
    div = s[a:b].rstrip()
    return re.sub(r'image "[^"]*"', f'image "{ARCHIVE_ID}_{leaf:04d}.jp2"', div, count=1)


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    ap.add_argument('--cache', default=os.path.join(root, 'data', 'cache', 'wace'))
    ap.add_argument('--tesseract', default='tesseract')
    ap.add_argument('--tessdata', required=True, help='directory holding eng.traineddata and grc.traineddata (tessdata_best)')
    ap.add_argument('--words', default='/usr/share/dict/words')
    ap.add_argument('--jobs', type=int, default=os.cpu_count() or 4)
    ap.add_argument('--leaves', default=f'{LEAVES[0]}-{LEAVES[1]}')
    a = ap.parse_args()
    lo, hi = map(int, a.leaves.split('-'))
    for name, digest in MODELS.items():
        got = sha256_file(os.path.join(a.tessdata, name))
        if got != digest:
            raise SystemExit(f'{name}: sha256 {got} is not the pinned tessdata_best model {digest}')
    version = subprocess.run([a.tesseract, '--version'], capture_output=True, text=True).stdout.splitlines()[0]
    WORDS.update(w.strip().lower() for w in open(a.words, encoding='utf-8', errors='replace') if w.strip())
    jp2 = os.path.join(a.cache, 'vol2-jp2')
    ocrd = os.path.join(a.cache, 'vol2-ocr')
    os.makedirs(jp2, exist_ok=True)
    os.makedirs(ocrd, exist_ok=True)

    def one(leaf):
        img = fetch_leaf(jp2, leaf)
        e = ocr(a.tesseract, a.tessdata, img, os.path.join(ocrd, f'{leaf:04d}_eng'), 'eng')
        eg = ocr(a.tesseract, a.tessdata, img, os.path.join(ocrd, f'{leaf:04d}_eng+grc'), 'eng+grc')
        merged, st = merge(e, eg)
        return leaf, page_div(merged, leaf), st, sha256_file(img)

    with cf.ThreadPoolExecutor(a.jobs) as ex:
        res = sorted(ex.map(one, [x for x in range(lo, hi + 1) if not any(x in r for r in SKIP)]))
    images = hashlib.sha256()
    for leaf, _, _, d in res:
        images.update(f'{leaf:04d} {d}\n'.encode())
    meta = {'archive_id': ARCHIVE_ID, 'leaves': [lo, hi], 'skipped': [[r.start, r.stop - 1] for r in SKIP], 'tesseract': version, 'models': MODELS,
            'images_sha256': images.hexdigest(), 'words': sum(r[2]['words'] for r in res),
            'greek_words': sum(r[2]['greek_words'] for r in res), 'greek_by_run': sum(r[2]['greek_by_run'] for r in res)}
    out = os.path.join(a.cache, f'{ARCHIVE_ID}_tess.leaves{lo}-{hi}.hocr')
    with open(out, 'w', encoding='utf-8') as f:
        f.write('<!DOCTYPE html>\n<html><head><meta charset="utf-8"/>\n<meta name="ocr-system" content="'
                + html.escape(version) + ' (eng | eng+grc merged by pipeline/ocr_wace.py)"/>\n'
                + '<script type="application/json" id="ocr-meta">' + json.dumps(meta) + '</script>\n</head><body>\n')
        for _, div, _, _ in res:
            f.write(div + '\n')
        f.write('</body></html>\n')
    print(json.dumps(meta, indent=1))
    print(f'{out}: sha256 {sha256_file(out)}', file=sys.stderr)


if __name__ == '__main__':
    main()
