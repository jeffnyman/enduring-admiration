#!/usr/bin/env python3
"""ocr_wace.py: OCR the page images of Wace (ed.), *Apocrypha* (1888) with Tesseract.

The OCR archive.org made of volume 2 has no Greek letters at all (Greek comes out as Latin-letter
junk), so curate_wace.py reads this OCR instead. Each page is read twice:
  - English only ("eng"): the layout, the English, numbers and verse references;
  - English and Ancient Greek ("eng+grc"): the Greek.
The two are merged word by word (words at the same place on the page): a word is taken from the
English+Greek reading where that reading is Greek and the English-only reading is not a word,
number, roman numeral or reference ("@@pwmos" -> "ἄνθρωπος"), and along a run of such words
("6" -> "ὁ" before it). With Greek loaded, Tesseract reads some numbers and the italic "v." of
verse references as Greek ("16;" -> "τό"), which is why the English-only reading is the base.

Hebrew, in both volumes, comes out of an English reading as capital-letter clusters ("DIDLN").
Each page is also read in English and Hebrew ("eng+heb"), and every word of the base reading
(this OCR for volume 2, archive.org's for volume 1) that is not an English word but whose place
holds Hebrew in that reading is listed with the Hebrew, its letters only, and Tesseract's
confidence. curate_wace.py decides which of them are Hebrew (the places it would otherwise mark
[Hebrew]) and uses the listed Hebrew there.

usage: .venv/bin/python -I pipeline/ocr_wace.py --tesseract PATH --tessdata DIR [--volume 1|2] [--jobs N]
         (defaults: --volume 2, --cache data/cache/wace; volume 2's leaves 11-724, Ecclesiasticus to
          2 Maccabees; volume 1's 53-588, 1 Esdras to Wisdom)

Needs Tesseract 5 and the tessdata_best models eng, grc and heb (their sha256 are pinned below).
Volume 2's output, data/cache/wace/holybibleaccordi02waceuoft_tess.leavesA-B.hocr, is one hOCR
file with every page in leaf order. The Hebrew readings go in ARCHIVE_ID_heb.leavesA-B.tsv
(volume 1's only output). curate_wace.py pins the sha256 of each. Page images are cached in
data/cache/wace/volN-jp2/ and the readings of each page in volN-ocr/.
"""
import argparse, concurrent.futures as cf, hashlib, html, json, os, re, subprocess, sys, urllib.request

USER_AGENT = 'curate-wace/1.0 (public-domain text pipeline)'
VOLUMES = {1: {'archive_id': 'holybibleaccordi01waceuoft', 'leaves': (53, 588), 'skip': ()},
           2: {'archive_id': 'holybibleaccordi02waceuoft', 'leaves': (11, 724)}}
# Three runs of pages were photographed twice. The first capture of each is uncropped and skewed
# (the scanner bed shows around the page) and is skipped; the second is the clean one:
# pp. 172-199 (leaves 182-209 = 210-237), pp. 260-279 (300-319 = 320-339), pp. 526-541 (586-601 = 602-617).
VOLUMES[2]['skip'] = (range(182, 210), range(300, 320), range(586, 602))
MODELS = {   # tesseract-ocr/tessdata_best
    'eng.traineddata': '8280aed0782fe27257a68ea10fe7ef324ca0f8d85bd2fd145d1c2b560bcb66ba',
    'grc.traineddata': 'dfc9bda286cd9d8755b1832e5731a5425d1cf0803393a5fa6dee078466178cf1',
    'heb.traineddata': 'dbaa827aea6bc21215638447f17783a1004987c2d0bf5573d111fee397abdae5',
}
GREEK = re.compile('[Ͱ-Ͽἀ-῿]')
WORD_RE = re.compile(r"""(<span class=['"]ocrx_word['"][^>]*title=['"]bbox (\d+) (\d+) (\d+) (\d+); x_wconf (\d+)[^>]*>)(.*?)(</span>)""", re.S)
HEBREW = re.compile('[\u05d0-\u05ea]')
WORDS = set()


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for chunk in iter(lambda: f.read(1 << 20), b''):
            h.update(chunk)
    return h.hexdigest()


def fetch_leaf(cache, archive_id, leaf):
    path = os.path.join(cache, f'{leaf:04d}.jp2')
    if not os.path.exists(path):
        ia = f'https://archive.org/download/{archive_id}/{archive_id}'
        url = f'{ia}_jp2.zip/{archive_id}_jp2%2F{archive_id}_{leaf:04d}.jp2'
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


def hebrew_readings(base, s_eh):
    """(bbox, base text, Hebrew, confidence) for each word of the base reading that is not English
    but whose place holds Hebrew in the English+Hebrew reading. The Hebrew is its letters only
    (Tesseract's Hebrew model reads no vowel points; punctuation is the base reading's)."""
    H = [h for h in words(s_eh) if HEBREW.search(h['t'])]
    out = []
    for w in base:
        core = re.sub(r'^[\W_]+|[\W_]+$', '', w['t'])
        if core and core.lower() in WORDS and not core.isupper() and not core[1:].isupper():
            continue                     # an English word
        best, score = None, 0.5
        for h in H:
            s = iou(w['b'], h['b'])
            if s >= score:
                best, score = h, s
        if best:
            out.append((w['b'], w['t'], ''.join(HEBREW.findall(best['t'])), best['c']))
    return out


def page_div(s, archive_id, leaf):
    """The page's ocr_page div, its image named as archive.org names the leaf."""
    a = s.index("<div class='ocr_page'")
    b = s.rindex('</body>')
    div = s[a:b].rstrip()
    return re.sub(r'image "[^"]*"', f'image "{archive_id}_{leaf:04d}.jp2"', div, count=1)


def archive_pages(path):
    """leaf -> the page's hOCR in archive.org's OCR (volume 1)."""
    s = open(path, encoding='utf-8').read()
    starts = [(m.start(), int(m.group(1))) for m in re.finditer(r'<div class="ocr_page" id="page_(\d+)"', s)]
    return {leaf: s[a:(starts[k + 1][0] if k + 1 < len(starts) else len(s))] for k, (a, leaf) in enumerate(starts)}


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    ap.add_argument('--volume', type=int, choices=(1, 2), default=2)
    ap.add_argument('--cache', default=os.path.join(root, 'data', 'cache', 'wace'))
    ap.add_argument('--tesseract', default='tesseract')
    ap.add_argument('--tessdata', required=True, help='directory holding eng, grc and heb .traineddata (tessdata_best)')
    ap.add_argument('--words', default='/usr/share/dict/words')
    ap.add_argument('--jobs', type=int, default=os.cpu_count() or 4)
    ap.add_argument('--leaves')
    a = ap.parse_args()
    vol = VOLUMES[a.volume]
    archive_id = vol['archive_id']
    lo, hi = map(int, a.leaves.split('-')) if a.leaves else vol['leaves']
    for name, digest in MODELS.items():
        got = sha256_file(os.path.join(a.tessdata, name))
        if got != digest:
            raise SystemExit(f'{name}: sha256 {got} is not the pinned tessdata_best model {digest}')
    version = subprocess.run([a.tesseract, '--version'], capture_output=True, text=True).stdout.splitlines()[0]
    WORDS.update(w.strip().lower() for w in open(a.words, encoding='utf-8', errors='replace') if w.strip())
    jp2 = os.path.join(a.cache, f'vol{a.volume}-jp2')
    ocrd = os.path.join(a.cache, f'vol{a.volume}-ocr')
    os.makedirs(jp2, exist_ok=True)
    os.makedirs(ocrd, exist_ok=True)
    if a.volume == 1:
        archive = archive_pages(os.path.join(a.cache, f'{archive_id}_hocr.leaves{vol["leaves"][0]}-{vol["leaves"][1]}.html'))

    def one(leaf):
        img = fetch_leaf(jp2, archive_id, leaf)
        if a.volume == 1:
            base, div, st = words(archive[leaf]), None, None
        else:
            e = ocr(a.tesseract, a.tessdata, img, os.path.join(ocrd, f'{leaf:04d}_eng'), 'eng')
            eg = ocr(a.tesseract, a.tessdata, img, os.path.join(ocrd, f'{leaf:04d}_eng+grc'), 'eng+grc')
            merged, st = merge(e, eg)
            base, div = words(e), page_div(merged, archive_id, leaf)
        eh = ocr(a.tesseract, a.tessdata, img, os.path.join(ocrd, f'{leaf:04d}_eng+heb'), 'eng+heb')
        return leaf, div, st, sha256_file(img), hebrew_readings(base, eh)

    with cf.ThreadPoolExecutor(a.jobs) as ex:
        res = sorted(ex.map(one, [x for x in range(lo, hi + 1) if not any(x in r for r in vol['skip'])]), key=lambda r: r[0])
    images = hashlib.sha256()
    for r in res:
        images.update(f'{r[0]:04d} {r[3]}\n'.encode())
    meta = {'archive_id': archive_id, 'leaves': [lo, hi], 'skipped': [[r.start, r.stop - 1] for r in vol['skip']], 'tesseract': version,
            'models': MODELS, 'images_sha256': images.hexdigest()}
    outs = []
    if a.volume == 2:
        meta2 = dict(meta, models={k: v for k, v in MODELS.items() if k != 'heb.traineddata'},
                     words=sum(r[2]['words'] for r in res), greek_words=sum(r[2]['greek_words'] for r in res),
                     greek_by_run=sum(r[2]['greek_by_run'] for r in res))
        out = os.path.join(a.cache, f'{archive_id}_tess.leaves{lo}-{hi}.hocr')
        with open(out, 'w', encoding='utf-8') as f:
            f.write('<!DOCTYPE html>\n<html><head><meta charset="utf-8"/>\n<meta name="ocr-system" content="'
                    + html.escape(version) + ' (eng | eng+grc merged by pipeline/ocr_wace.py)"/>\n'
                    + '<script type="application/json" id="ocr-meta">' + json.dumps(meta2) + '</script>\n</head><body>\n')
            for r in res:
                f.write(r[1] + '\n')
            f.write('</body></html>\n')
        print(json.dumps(meta2, indent=1))
        outs.append(out)
    out = os.path.join(a.cache, f'{archive_id}_heb.leaves{lo}-{hi}.tsv')
    rows = [(r[0], *h) for r in res for h in r[4]]
    with open(out, 'w', encoding='utf-8') as f:
        f.write('# ' + json.dumps(dict(meta, base='archive.org hOCR' if a.volume == 1 else 'eng', hebrew='eng+heb', rows=len(rows))) + '\n')
        f.write('leaf\tbbox\tbase\thebrew\tconf\n')
        for leaf, b, t, heb, c in rows:
            f.write(f"{leaf}\t{' '.join(map(str, b))}\t{t.replace(chr(9), ' ')}\t{heb}\t{c}\n")
    print(f'{len(rows)} Hebrew readings', file=sys.stderr)
    outs.append(out)
    for o in outs:
        print(f'{o}: sha256 {sha256_file(o)}', file=sys.stderr)


if __name__ == '__main__':
    main()
