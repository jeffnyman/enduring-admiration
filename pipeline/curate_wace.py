#!/usr/bin/env python3
"""curate_wace.py: Wace (ed.), *The Holy Bible ... Apocrypha* (London: Murray, 1888; the
"Speaker's Commentary") -> verse-keyed commentary JSON: vol. 1 for 1ES, 2ES, TOB, JDT, ESG, WIS;
vol. 2 (--volume 2) for SIR, BAR (with the Epistle of Jeremy, BAR 6), S3Y, SUS, BEL, MAN, 1MA, 2MA.

Source: University of Toronto scans on archive.org, `holybibleaccordi01waceuoft` and
`holybibleaccordi02waceuoft` (NOT_IN_COPYRIGHT). Volume 1: only the hOCR byte range for the six
books is downloaded (via the item's hOCR page index). Volume 2: archive.org's OCR of it has no
Greek, so it is read from the OCR made by pipeline/ocr_wace.py (Tesseract), pinned below; its
lines are told apart (KJV text or notes) by line pitch, since Tesseract's x_size is noisy.
Hebrew, in both volumes, comes from ocr_wace.py's English+Hebrew reading of the page images
(ARCHIVE_ID_heb.leavesA-B.tsv, pinned): where the parser finds Hebrew (OCR junk it would
otherwise mark [Hebrew]), it uses the Hebrew read at that place, if Tesseract was confident of it.

usage: .venv/bin/python -I pipeline/curate_wace.py [--volume 2]
         (defaults: --cache data/cache/wace, --out pipeline/wace/wace_volN.json, --review
          pipeline/wace/review_volN.tsv, --metrics pipeline/wace/metrics_volN.json)

The output is committed; the build (build_bible.py) only reads it. Re-run this only to change the
parsing, and review the diff. pipeline/wace/review_vol1.tsv lists every place a person should
check against the page images (OCR damage, [Greek]/[Hebrew] markers, uncertain verse keys);
likewise review_vol2.tsv.

Deterministic: same inputs (verified by sha256) -> byte-identical outputs. Stdlib only.
Inputs: the downloaded files (pinned sha256 below), the LXX morphology forms used to validate
Greek words (--lxx-morph, the project's data/cache/qf-lxx-morph) and a word list used for
de-hyphenation and OCR-error estimates (--words, default /usr/share/dict/words). The sha256
of every input is recorded in the output's "source".

KJV verse numbering is kept exactly as printed (King James Apocrypha); no NRSV conversion.
"""
import argparse, collections, difflib, gzip, hashlib, io, json, os, re, statistics as st, sys
import unicodedata, urllib.request, zipfile
from html.parser import HTMLParser

ARCHIVE_ID = 'holybibleaccordi01waceuoft'
IA = f'https://archive.org/download/{ARCHIVE_ID}/{ARCHIVE_ID}'
KJV_URL = 'https://ebible.org/Scriptures/eng-kjv_usfm.zip'
USER_AGENT = 'curate-wace/1.0 (public-domain text pipeline)'

# leaf = scan page number (hOCR ocr_page index). Ranges read from the volume's table of contents.
BOOKS = [
    {'book': '1ES', 'notes_page': 16, 'title': '1 Esdras', 'contributor': 'J. H. Lupton', 'usfm': '54-1ESeng-kjv.usfm', 'leaves': (53, 121)},
    {'book': '2ES', 'notes_page': 82, 'title': '2 Esdras', 'contributor': 'J. H. Lupton', 'usfm': '58-2ESeng-kjv.usfm', 'leaves': (123, 200)},
    {'book': 'TOB', 'notes_page': 184, 'title': 'Tobit', 'contributor': 'J. M. Fuller', 'usfm': '41-TOBeng-kjv.usfm', 'leaves': (201, 292)},
    {'book': 'JDT', 'notes_page': 262, 'title': 'Judith', 'contributor': 'C. J. Ball', 'usfm': '42-JDTeng-kjv.usfm', 'leaves': (293, 414)},
    {'book': 'ESG', 'notes_page': 370, 'title': 'The Rest of Esther', 'contributor': 'J. M. Fuller', 'usfm': '43-ESGeng-kjv.usfm', 'leaves': (415, 456)},
    {'book': 'WIS', 'notes_page': 424, 'title': 'Wisdom of Solomon', 'contributor': 'F. W. Farrar', 'usfm': '45-WISeng-kjv.usfm', 'leaves': (457, 588)},
]
LEAF_FIRST, LEAF_LAST = 53, 588

# sha256 of the cached inputs; a re-run refuses to continue if a cached/downloaded file differs.
PINNED = {
    f'{ARCHIVE_ID}_hocr_pageindex.json.gz': '965883d8a7c0151c369b3a1e372b9e22989de23714d00edbe990c982ee14d720',
    f'{ARCHIVE_ID}_hocr.leaves{LEAF_FIRST}-{LEAF_LAST}.html': '8f4f18d7c8ca5f9d78f6337ad1f7bf38d47748aebe753ec929f0064683f11f7a',
    'eng-kjv_usfm.zip': '9d37aa78180ceefd5e4aeeaedceccf16f21484e5eb17d5662e8beff31bc3d8a5',
    f'{ARCHIVE_ID}_heb.leaves{LEAF_FIRST}-{LEAF_LAST}.tsv': 'd2e7a351514e25f47f80560ae773b171a1fa1919182838df0a99d3d274b93f9f',
}
# archive.org metadata for the full hOCR file (the range is a slice of it)
HOCR_FULL = {'name': f'{ARCHIVE_ID}_hocr.html', 'bytes': 70794056, 'sha1': '573dc0d7991dd4dd7c19877ab1b40ee05ecc106b'}
OCR = 'archive'                    # 'archive': archive.org's hOCR; 'tesseract': pipeline/ocr_wace.py
PAGE_OFFSET = (-60, -40, -52)      # printed page - leaf: plausible range, default

# Volume 2 (--volume 2). archive.org's OCR of it has no Greek, so it is read from the OCR made by
# pipeline/ocr_wace.py (Tesseract, English + Ancient Greek), pinned here.
VOLUME2 = {
    'archive_id': 'holybibleaccordi02waceuoft',
    'books': [
        {'book': 'SIR', 'notes_page': 37, 'title': 'Ecclesiasticus', 'contributor': 'A. Edersheim', 'usfm': '46-SIReng-kjv.usfm', 'leaves': (11, 279),
         # the notes open with the translator's Prologue, which the KJV prints before 1:1 unnumbered
         'prologue': True,
         # the KJV's other preface, "A Prologue made by an uncertain Author", is printed in brackets
         # in small type above the notes, where the layout takes it for one
         'drop': [(r'^\W{0,3}\S{0,2}\s?Prologue made by an uncertain Author', 'the KJV preface "A Prologue made by an uncertain Author"')]},
        {'book': 'BAR', 'notes_page': 254, 'title': 'Baruch', 'contributor': 'E. H. Gifford', 'usfm': '47-BAReng-kjv.usfm', 'leaves': (281, 346),
         'chapters': (1, 5)},
        {'book': 'BAR', 'id': 'LJE', 'notes_page': 292, 'title': 'The Epistle of Jeremy', 'contributor': 'E. H. Gifford', 'usfm': '47-BAReng-kjv.usfm',
         'leaves': (347, 363), 'chapters': (6, 6),
         # the OCR read this heading (p. 291) as "3 V1 Text" run into the paragraph below it
         'missing_headings': [('§ VI. Text.', r'^\S{0,2}\s?V[1Il]\s+Text\s+(?=The Epistle of Jeremy is found)')]},
        {'book': 'S3Y', 'notes_page': 310, 'title': 'The Song of the Three Holy Children', 'contributor': 'C. J. Ball', 'usfm': '49-S3Yeng-kjv.usfm', 'leaves': (365, 382)},
        {'book': 'SUS', 'notes_page': 332, 'title': 'The History of Susanna', 'contributor': 'C. J. Ball', 'usfm': '50-SUSeng-kjv.usfm', 'leaves': (383, 403)},
        {'book': 'BEL', 'notes_page': 351, 'title': 'Bel and the Dragon', 'contributor': 'C. J. Ball', 'usfm': '51-BELeng-kjv.usfm', 'leaves': (404, 420)},
        {'book': 'MAN', 'notes_page': 366, 'title': 'The Prayer of Manasses', 'contributor': 'C. J. Ball', 'usfm': '55-MANeng-kjv.usfm', 'leaves': (421, 431),
         # printed without verse numbers: the notes quote their phrase only
         'key_by_lemma': True},
        {'book': '1MA', 'notes_page': 382, 'title': '1 Maccabees', 'contributor': 'G. Rawlinson', 'usfm': '52-1MAeng-kjv.usfm', 'leaves': (433, 613)},
        {'book': '2MA', 'notes_page': 547, 'title': '2 Maccabees', 'contributor': 'G. Rawlinson', 'usfm': '53-2MAeng-kjv.usfm', 'leaves': (615, 724)},
    ],
    'leaves': (11, 724),
    'page_offset': (-80, -5, -10),
    'work': "The Holy Bible according to the Authorized Version (A.D. 1611) ... Apocrypha, ed. Henry Wace, vol. 2 (London: John Murray, 1888)",
    'pinned': {'holybibleaccordi02waceuoft_tess.leaves11-724.hocr': 'e87bb165a06cbd7a4e121c81ef36ac6d0e96b7bc678ec86551934754d1459cbc',
               'holybibleaccordi02waceuoft_heb.leaves11-724.tsv': 'a3a80a1977fc2cd871512f3313111d5b39092e003894ba29d7b33cb230f17dd7'},
}


# ============================================================================ download / verify

def sha256_file(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for chunk in iter(lambda: f.read(1 << 20), b''):
            h.update(chunk)
    return h.hexdigest()


def fetch(url, path, rng=None):
    if not os.path.exists(path):
        req = urllib.request.Request(url, headers={'User-Agent': USER_AGENT})
        if rng:
            req.add_header('Range', f'bytes={rng[0]}-{rng[1]}')
        tmp = path + '.part'
        with urllib.request.urlopen(req, timeout=300) as r, open(tmp, 'wb') as f:
            if rng and r.status != 206:
                raise SystemExit(f'server ignored Range request for {url}')
            while True:
                b = r.read(1 << 20)
                if not b:
                    break
                f.write(b)
        os.replace(tmp, path)
    digest = sha256_file(path)
    name = os.path.basename(path)
    if PINNED.get(name) and PINNED[name] != digest:
        raise SystemExit(f'{name}: sha256 {digest} does not match pinned {PINNED[name]}; delete it from the cache to re-download, '
                         f'or the upstream file has changed and the pins must be reviewed.')
    return {'name': name, 'bytes': os.path.getsize(path), 'sha256': digest, 'url': url}


# ============================================================================ hOCR

def _bbox(title):
    m = re.search(r'bbox (\d+) (\d+) (\d+) (\d+)', title)
    return tuple(int(x) for x in m.groups()) if m else None


def _prop(title, name, cast=float):
    m = re.search(name + r' ([-\d.]+)', title)
    return cast(m.group(1)) if m else None


class HocrParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.pages, self.stack, self.word, self.par = [], [], None, None

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        cls, t = a.get('class', ''), a.get('title', '')
        self.stack.append(cls)
        if cls == 'ocr_page':
            m = re.search(r'_(\d{4})\.jp2', t)
            self.pages.append({'leaf': int(m.group(1)), 'bbox': _bbox(t), 'lines': [], 'pars': 0})
        elif cls == 'ocr_par':
            self.pages[-1]['pars'] += 1
            self.par = {'id': self.pages[-1]['pars'], 'lang': a.get('lang')}
        elif cls in ('ocr_line', 'ocr_header', 'ocr_caption', 'ocr_textfloat'):
            bb = _bbox(t)
            line = {'cls': cls, 'bbox': bb, 'xsize': _prop(t, 'x_size') or 0, 'par': self.par['id'] if self.par else 0, 'words': []}
            m = re.search(r'baseline ([-\d.]+) ([-\d.]+)', t)
            if m and bb:
                line['base'] = bb[3] + float(m.group(2))
            self.pages[-1]['lines'].append(line)
        elif cls == 'ocrx_word':
            self.word = {'bbox': _bbox(t), 'conf': _prop(t, 'x_wconf', int), 'text': ''}

    def handle_endtag(self, tag):
        cls = self.stack.pop() if self.stack else ''
        if cls == 'ocrx_word' and self.word is not None:
            if self.pages and self.pages[-1]['lines']:
                self.pages[-1]['lines'][-1]['words'].append(self.word)
            self.word = None

    def handle_data(self, d):
        if self.word is not None:
            self.word['text'] += d


def load_pages(hocr_path, index, base_offset):
    """Parse the hOCR slice page by page (the page index gives byte offsets)."""
    pages = []
    with open(hocr_path, 'rb') as f:
        data = f.read()
    for leaf in range(LEAF_FIRST, LEAF_LAST + 1):
        a, b = index[leaf][2] - base_offset, index[leaf][3] - base_offset
        p = HocrParser()
        p.feed(data[a:b].decode('utf-8'))
        p.close()
        for pg in p.pages:
            for ln in pg['lines']:
                ln['text'] = ' '.join(w['text'] for w in ln['words'])
            pages.append(pg)
    return pages


# ============================================================================ KJV

def load_kjv(zip_path):
    out = {}
    with zipfile.ZipFile(zip_path) as z:
        for b in BOOKS:
            verses, ch = {}, 0
            for line in z.read(b['usfm']).decode('utf-8').splitlines():
                m = re.match(r'\\c (\d+)', line)
                if m:
                    ch = int(m.group(1)); continue
                m = re.match(r'\\v (\d+) (.*)', line)
                if m:
                    verses[(ch, int(m.group(1)))] = re.sub(r'\\\S+\*?', '', m.group(2)).strip()
            out[b['book']] = verses
    return out


# ============================================================================ layout

HEAD_RE = re.compile(r'(INTRO|ESDRAS|TOBIT|TOB|JUDITH|ESTHER|WISDOM|SOLOMON|ADDITION|ECCLESIAS|BARUCH|JEREMY|SONG|CHILDREN|SUSANNA|DRAGON|MANASSES|MACCABEES|\[?v\.|^\[?[vνV]+\.?\s*[\dIl]|\b\d{1,3}\b)', re.I)
CHAP_RE = re.compile(r'^\s*(CHAP[A-Z ]*\b|CHAPTER)')
SIG_RE = re.compile(r'^\s*A\s?poc\.?\s*[-—–]', re.I)      # printer's signature at the page foot
KJV_H = 48.5        # KJV text x_size ~50-58 px; notes ~42-46
GAP = 60


def head_lines(pg):
    ys = [l['bbox'][1] for l in pg['lines'] if l['words']]
    if not ys:
        return set()
    top = min(ys)
    return {i for i, l in enumerate(pg['lines'])
            if l['bbox'][1] < top + 75 and len(l['text']) < 45
            and (HEAD_RE.search(l['text']) or len(l['text']) < 8 or l['cls'] in ('ocr_textfloat', 'ocr_header'))}


def columns(pg):
    mid = pg['bbox'][2] / 2
    cols = ([], [])
    heads = head_lines(pg)
    for i, l in enumerate(pg['lines']):
        if i in heads or not l['words']:
            continue
        b = l['bbox']
        if b[0] < mid - 150 and b[2] > mid + 150 and len(l['words']) >= 2:
            # OCR sometimes runs a line across the column gutter: split it at a wide gap near the middle
            ws = sorted(l['words'], key=lambda w: w['bbox'][0])
            cut = None
            for k in range(1, len(ws)):
                g0, g1 = ws[k - 1]['bbox'][2], ws[k]['bbox'][0]
                if g1 - g0 >= 35 and g0 < mid + 150 and g1 > mid - 150:
                    cut = k
                    break
            if cut is not None:
                for part in (ws[:cut], ws[cut:]):
                    bb = (min(w['bbox'][0] for w in part), min(w['bbox'][1] for w in part),
                          max(w['bbox'][2] for w in part), max(w['bbox'][3] for w in part))
                    piece = dict(l, bbox=bb, words=part, text=' '.join(w['text'] for w in part))
                    cols[0 if (bb[0] + bb[2]) / 2 < mid else 1].append(piece)
                continue
        cols[0 if (b[0] + b[2]) / 2 < mid else 1].append(l)
    for c in cols:
        c.sort(key=lambda l: (l['bbox'][1], l['bbox'][0]))
    return cols, [pg['lines'][i] for i in sorted(heads)]


KJV_PITCH = (54, 61)   # Tesseract: KJV baselines 56-58 px apart; notes 44-49, 61-70 between paragraphs


def pitch_labels(col, lab):
    """Tesseract pages (volume 2). Tesseract's x_size is too noisy to tell the KJV type from the
    notes in running text (KJV 45-57, notes 37-46), but the line pitch is exact: KJV baselines are
    56-58 px apart, the notes' 44-49. KJV lines are found as chains of full-width lines KJV_PITCH
    apart (marginal references sit between them), as a short block in the larger type at the head
    of the column, and as the chapter heading (set larger than the notes' own headings) with its
    summary."""
    n = len(col)
    base = [l.get('base', l['bbox'][3]) for l in col]
    wide = [i for i in range(n) if col[i]['bbox'][2] - col[i]['bbox'][0] >= 300 and not SIG_RE.search(col[i]['text'])]
    k = 0
    while k < len(wide):
        m = k
        while m + 1 < len(wide) and KJV_PITCH[0] <= base[wide[m + 1]] - base[wide[m]] <= KJV_PITCH[1]:
            m += 1
        if m > k and (m - k >= 2 or min(col[wide[x]]['xsize'] for x in range(k, m + 1)) >= 47):
            for i in range(wide[k], wide[m] + 1):
                lab[i] = True
        k = m + 1
    # a short KJV block at the head of the column (one to three lines, no chain to follow): the
    # lines above the first wide gap, if set in the larger type
    top = next((k for k in range(len(wide) - 1) if base[wide[k + 1]] - base[wide[k]] > 90), None)
    if top is not None and st.median([col[wide[k]]['xsize'] for k in range(top + 1)]) >= 48:
        for i in range(wide[top] + 1):
            lab[i] = True if lab[i] is None else lab[i]

    def heading_and_summary(i):
        """the heading, then the chapter summary below it: small type set tighter than the notes
        (42-44 px against 46-47), at most six lines; specks and marginal scraps are passed over"""
        lab[i] = True
        last, count = base[i], 0
        for j in range(i + 1, n):
            if col[j]['bbox'][2] - col[j]['bbox'][0] < 300:
                continue
            if base[j] - last > (80 if count == 0 else 44.5) or count == 6 or lab[j] is not None:
                break
            lab[j] = True
            last, count = base[j], count + 1

    def summary_follows(i):         # "1 Of the slothful man, 3 and ...": a verse number, no full stop
        j = next((j for j in range(i + 1, n) if col[j]['bbox'][2] - col[j]['bbox'][0] >= 300), None)
        return j is not None and base[j] - base[i] < 80 and bool(re.match(r'^[1Il|]\s+[A-Za-z]', col[j]['text']))

    for i in range(n):              # the KJV's chapter heading: x_size 47-55, the notes' 40-46
        if CHAP_RE.match(col[i]['text']) and lab[i] is None and \
                (col[i]['xsize'] >= 50 or (col[i]['xsize'] >= 46.5 and summary_follows(i))):
            heading_and_summary(i)
    for i in range(n):              # ... or just above the KJV text
        if lab[i] is None and CHAP_RE.match(col[i]['text']):
            nxt = next((j for j in range(i + 1, n) if lab[j] is not None), None)
            if nxt is not None and lab[nxt] and base[nxt] - base[i] < 500 and nxt - i <= 8:
                for j in range(i, nxt):
                    lab[j] = True
    for i in range(n):
        if lab[i] is None:
            lab[i] = False


def neighbour_pitch(col):
    """baseline distance from each line to the previous and next full-width line of its column"""
    base = [l.get('base', l['bbox'][3]) for l in col]
    wide = [i for i in range(len(col)) if col[i]['bbox'][2] - col[i]['bbox'][0] >= 300]
    out = []
    for i in range(len(col)):
        p = max((j for j in wide if j < i), default=None)
        q = min((j for j in wide if j > i), default=None)
        out.append((base[i] - base[p] if p is not None else None, base[q] - base[i] if q is not None else None))
    return out


def kjv_labels(col):
    """True = line belongs to the KJV text block (larger type, wider line pitch), its chapter
    heading/summary or marginal references; False = commentary."""
    n = len(col)
    lab = [None] * n
    full = [i for i, l in enumerate(col) if l['bbox'][2] - l['bbox'][0] >= 380]
    if OCR == 'tesseract':
        pitch_labels(col, lab)
    for i, l in enumerate(col):
        if CHAP_RE.match(l['text']) and lab[i] is None:
            lab[i] = l['xsize'] >= KJV_H
    for k, i in enumerate(full):
        l = col[i]
        pp = l['bbox'][1] - col[full[k - 1]]['bbox'][1] if k > 0 else 0
        pn = col[full[k + 1]]['bbox'][1] - l['bbox'][1] if k + 1 < len(full) else 0
        ok = lambda d: d == 0 or 52 <= d <= 125
        pitch_kjv = l['xsize'] >= 46.5 and ok(pp) and ok(pn) and bool(pp or pn)
        if lab[i] is None:
            lab[i] = bool(l['xsize'] >= KJV_H or pitch_kjv)
    for i in range(n):
        if lab[i] is None:
            j = i - 1
            while j >= 0 and lab[j] is None:
                j -= 1
            lab[i] = lab[j] if j >= 0 else None
    for i in range(n):
        if lab[i] is None:
            j = i + 1
            while j < n and lab[j] is None:
                j += 1
            lab[i] = lab[j] if j < n else False
    runs, i = [], 0
    while i < n:
        j = i
        while j + 1 < n and lab[j + 1] == lab[i]:
            j += 1
        runs.append([i, j, lab[i]])
        i = j + 1
    gap_before = lambda i: i == 0 or col[i]['bbox'][1] - col[i - 1]['bbox'][3] > GAP
    gap_after = lambda j: j == n - 1 or col[j + 1]['bbox'][1] - col[j]['bbox'][3] > GAP
    for r in runs:
        if r[2] and r[1] == r[0] and not (r[0] == 0 or gap_before(r[0]) or gap_after(r[1])):
            r[2] = False
    kj = [k for k, r in enumerate(runs) if r[2]]
    for k in (range(kj[0] + 1, kj[-1]) if kj else []):
        a, b, v = runs[k]
        if not v and b - a + 1 <= 6 and col[b]['bbox'][3] - col[a]['bbox'][1] <= 350:
            runs[k][2] = True          # short small-type run between KJV runs: summary / marginal refs
    out = [False] * n
    for a, b, v in runs:
        for k in range(a, b + 1):
            out[k] = v
    for i, l in enumerate(col):        # chapter summary in small italics after the KJV chapter heading
        if out[i] and CHAP_RE.match(l['text']):
            j = i + 1
            while j < n and j <= i + 8 and not out[j] and col[j]['xsize'] < 43.5 and col[j]['bbox'][1] - col[j - 1]['bbox'][3] < 40:
                out[j] = True
                j += 1
    for i, l in enumerate(col):        # KJV verse line shrunk by OCR: KJV verse numbers have no full stop
        if not out[i] and re.match(r'^\d{1,2} (And|Then|But|Now|So|For|Which|When|After|If|O|Who|I|Wherefore|Thou|Ye|Let|Go|Be|My|In|The)\b', l['text']) \
                and ((i > 0 and out[i - 1]) or (i + 1 < n and out[i + 1]) or l['xsize'] >= 46):
            out[i] = True
    for i, l in enumerate(col):
        if SIG_RE.search(l['text']):
            out[i] = True
    return out


def page_numbers(pages):
    """printed page per leaf, from numbers in the running heads (smoothed offset page - leaf)."""
    found = {}
    for pg in pages:
        nums = []
        for i in sorted(head_lines(pg)):
            for m in re.finditer(r'(?<![\dA-Za-z])(\d{1,3})(?![\dA-Za-z])', pg['lines'][i]['text']):
                nums.append(int(m.group(1)))
        if nums:
            found[pg['leaf']] = [n - pg['leaf'] for n in nums]
    out = {}
    for pg in pages:
        c = collections.Counter()
        for leaf in range(pg['leaf'] - 6, pg['leaf'] + 7):
            for off in found.get(leaf, []):
                if PAGE_OFFSET[0] <= off <= PAGE_OFFSET[1]:
                    c[off] += 1
        off = sorted(c.items(), key=lambda kv: (-kv[1], kv[0]))[0][0] if c else PAGE_OFFSET[2]
        out[pg['leaf']] = pg['leaf'] + off
    return out


def first_notes_leaf(pages, lo, hi):
    """First leaf of the commentary: the first page carrying a KJV-size chapter heading."""
    for pg in pages:
        if lo <= pg['leaf'] <= hi:
            for l in pg['lines']:
                if CHAP_RE.match(l['text']) and l['xsize'] >= KJV_H and len(l['text']) < 30:
                    return pg['leaf']
    raise SystemExit(f'no chapter heading found in leaves {lo}-{hi}')


def layout(pages, notes_from, diag):
    stream = []
    first_leaf = pages[0]['leaf']
    for pg in pages:
        cols, heads = columns(pg)
        diag['head_lines'] += len(heads)
        kind = 'intro' if pg['leaf'] < notes_from else 'notes'
        mid = pg['bbox'][2] / 2
        bands = sorted(l['bbox'][1] for c in cols for l in c
                       if re.match(r'^\s*ADDITI', l['text']) and l['bbox'][0] < mid - 80 and l['bbox'][2] > mid + 80)
        labels = [kjv_labels(c) if (c and kind == 'notes') else [False] * len(c) for c in cols]
        if kind == 'notes':
            for col, lab in zip(cols, labels):
                i = 0
                while i < len(col):
                    if lab[i]:
                        j = i
                        while j + 1 < len(col) and lab[j + 1]:
                            j += 1
                        if any(not k for k in lab[:i]) and col[j]['bbox'][3] - col[i]['bbox'][1] > 100:
                            bands.append(col[i]['bbox'][1])
                        i = j + 1
                    else:
                        i += 1
            merged = []
            for y in sorted(bands):
                if not merged or y - merged[-1] > 400:
                    merged.append(y)
            bands = merged
        page_lines = []
        for ci, (col, lab) in enumerate(zip(cols, labels)):
            if not col:
                continue
            if kind == 'notes':
                body = [l for l, k in zip(col, lab) if not k]
                diag['kjv_lines'] += sum(lab)
                npitch = neighbour_pitch(col) if OCR == 'tesseract' else None
                for li, (l, k) in enumerate(zip(col, lab)):
                    w = l['bbox'][2] - l['bbox'][0]
                    if OCR == 'tesseract':
                        # a KJV line set at the notes' pitch on both sides
                        if k and w >= 600 and all(d is not None and 44.5 <= d <= 50 for d in npitch[li]) and not CHAP_RE.match(l['text']):
                            diag['maybe_dropped'].append((pg['leaf'], l['text']))
                    elif k and l['xsize'] < 45 and w >= 600 and re.search(r'[a-z]{3}', l['text']) and not CHAP_RE.match(l['text']) \
                            and not re.search(r'\w(eth|doth|est)\b|(^|\s)[\dil]{1,2} [A-Za-z]', l['text']):
                        diag['maybe_dropped'].append((pg['leaf'], l['text']))
            else:
                body = [l for l in col if not SIG_RE.search(l['text'])]
                if pg['leaf'] == first_leaf:
                    # the book's first page opens with title + table of contents (small type), sometimes
                    # epigraphs: the introduction proper starts at the first body-size line on the page
                    starts = [l['bbox'][1] for c in cols for l in c if 44 <= l['xsize'] <= 62
                              and (len(l['text']) >= 20 or re.match(r'^\s*(§|[IVXL]+\.\s)', l['text']))
                              and not re.search(r'INTRODUC|\d{1,3}\s*$|(\.\s?){3,}|:\s?:|^Which are found', l['text'])]
                    if starts:
                        keep = [l for l in body if l['bbox'][1] >= min(starts) - 5]
                        diag['toc_lines'] += len(body) - len(keep)
                        body = keep
            if not body:
                continue
            left = st.median([l['bbox'][0] for l in body])
            right = st.median([l['bbox'][2] for l in body])
            npitch = dict(zip(map(id, col), neighbour_pitch(col))) if OCR == 'tesseract' else {}
            for l in body:
                b = l['bbox']
                letters = sum(c.isalpha() for c in l['text'])
                rule_line = bool(re.search(r'(-\s*){3,}|(—\s*){3,}|_{3,}', l['text'])) and letters < 0.45 * len(l['text'].replace(' ', ''))
                if b[0] > right - 60 or b[2] < left + 60 or rule_line or (b[2] - b[0] < 140 and not re.search(r'[A-Za-z]{3}', l['text'])):
                    diag['margin_lines'] += 1
                    continue
                if kind == 'notes' and b[2] - b[0] >= 500 and (
                        all(d is None or KJV_PITCH[0] <= d <= KJV_PITCH[1] for d in npitch[id(l)]) and any(npitch[id(l)]) if OCR == 'tesseract'
                        else l['xsize'] >= 49):
                    diag['maybe_kjv_leak'].append((pg['leaf'], l['text']))
                band = sum(1 for y in bands if y <= b[1])
                spanning = bool(re.match(r'^\s*ADDITI', l['text'])) and b[0] < mid - 80 and b[2] > mid + 80
                page_lines.append({'leaf': pg['leaf'], 'col': -1 if spanning else ci, 'band': band, 'kind': kind,
                                   'y0': b[1], 'indent': b[0] - left, 'h': l['xsize'], 'text': l['text']})
        page_lines.sort(key=lambda l: (l['band'], l['col'], l['y0']))
        for l in page_lines:
            l['col'] = max(l['col'], 0) + 2 * l['band']
        stream.extend(page_lines)
    return stream


# ============================================================================ paragraphs

FN_START = re.compile(r'^\s*([\*°¹²³⁴⁵⁶⁷⁸⁹†‡=]|[1-9]\s|[‘\']\s?[A-Z])')
HEADING = re.compile(r'^\s*(CHAP(?:TER|[A-Z ]{0,5})?(?=[\s.:,;]|$)(?!MAN)|ADDIT[A-Z]+(?:\s+NOTES?)?|EXCURSUS|APPENDIX|[§$]\s*[IVXLlT1]+\.?|[IVXL]{1,4}\.\s+(?=[A-Z]))\b')
INDENT = 25
WORDS = set()


def join_lines(lines):
    out = ''
    for t in lines:
        t = t.strip()
        if not out:
            out = t
            continue
        m = re.search(r'([A-Za-zÀ-ɏ]+)[-¬]$', out)
        n = re.match(r'([a-zß-ɏ]+)(.*)', t)
        gm = re.search('[Ͱ-Ͽἀ-῿][̀-ͯ]*[-¬]$', out)
        gn = re.match('[Ͱ-Ͽἀ-῿]', t)
        if gm and gn:
            out = out[:-1] + t
        elif m and n:
            a, b = m.group(1), n.group(1)
            if (a + b).lower() not in WORDS and a.lower() in WORDS and b.lower() in WORDS:
                out = out + t                  # keep a real hyphen: hiding-place
            else:
                out = out[:-1] + t             # ingeni- ous -> ingenious
        elif out.endswith(('—', '-')) and not out.endswith(' -'):
            out = out + t
        else:
            out = out + ' ' + t
    return re.sub(r'\s+', ' ', out)


def footnote_start(col_lines, page_h=3400):
    if len(col_lines) < 3:
        return None
    body_h = st.median([l['h'] for l in col_lines])
    for i, l in enumerate(col_lines):
        if l['y0'] < page_h * 0.45:
            continue
        rest = col_lines[i:]
        if FN_START.match(l['text']) and l['h'] <= min(41.8, body_h - 2) and st.median([r['h'] for r in rest]) <= min(42, body_h - 1.5):
            if HEADING.match(l['text']):
                continue
            return i
    return None


def footnote_start_intro(col_lines, page_h=3400):
    """Introduction pages: footnotes are set 4-8 px smaller than the column's body type, sit at the
    column foot and start with a numeral or reference mark."""
    if len(col_lines) < 3:
        return None
    body_h = st.median([l['h'] for l in col_lines])
    for i, l in enumerate(col_lines):
        if l['y0'] < page_h * 0.45 or not FN_START.match(l['text']) or HEADING.match(l['text']):
            continue
        rest = st.median([r['h'] for r in col_lines[i:]])
        if (l['h'] <= body_h - 4 and rest <= body_h - 4.5) or (l['h'] <= body_h - 3 and rest <= body_h - 7):
            return i
    return None


def paragraphs(stream):
    groups = []
    for l in stream:
        if not groups or (groups[-1][0]['leaf'], groups[-1][0]['col']) != (l['leaf'], l['col']):
            groups.append([])
        groups[-1].append(l)
    paras = []
    for g in groups:
        if g[0]['kind'] == 'intro':
            cand = [x for x in (footnote_start(g), footnote_start_intro(g)) if x is not None]
            fs = min(cand) if cand else None
        else:
            fs = footnote_start(g)
        for i, l in enumerate(g):
            fn = fs is not None and i >= fs
            heading = bool(HEADING.match(l['text'])) and len(l['text']) < 70
            if heading and re.match(r'^\s*CHAP', l['text']) and len(l['text']) > 26:
                heading = False
            if heading and re.match(r'^\s*[IVXL]{1,4}\.\s', l['text']) and l['kind'] != 'intro':
                heading = False
            if heading and re.match(r'^\s*([§$]|APPENDIX|EXCURSUS|[IVXL]{1,4}\.\s)', l['text']):
                letters = [c for c in l['text'] if c.isalpha()]
                heading = (l['indent'] >= 60 and OCR != 'tesseract') or sum(c.isupper() for c in letters) >= 0.4 * len(letters)
            gap = OCR == 'tesseract' and i > 0 and (l['y0'] - g[i - 1]['y0'] > 100     # a wide gap, as after a block set apart
                                                    or (l['indent'] >= 10 and l['indent'] - g[i - 1]['indent'] >= 30))  # indented past the line above
            new = (l['indent'] >= INDENT or heading or gap or (fn and FN_START.match(l['text']) and l['indent'] >= -5)
                   or not paras or paras[-1]['heading'] or paras[-1]['fn'] != fn or paras[-1]['kind'] != l['kind'])
            if fn and paras and paras[-1]['fn'] and not FN_START.match(l['text']):
                new = False
            if new:
                paras.append({'kind': l['kind'], 'leaf': l['leaf'], 'fn': fn, 'heading': heading, 'lines': []})
                if gap:
                    paras[-1]['gap'] = True
            paras[-1]['lines'].append(l)
            if heading:
                paras[-1]['heading'] = True
    for p in paras:
        p['text'] = join_lines([l['text'] for l in p['lines']])
        p['indent0'] = p['lines'][0]['indent']
        p['h'] = st.median([l['h'] for l in p['lines']])
    # a heading set on two lines ("§ II. ORIGINAL LANGUAGE AND" / "VERSIONS."; "ADDITIONAL" / "NOTE ON IV. 52.")
    out = []
    for p in paras:
        prev = out[-1] if out else None
        if prev and prev['heading'] and not p['fn'] and len(p['lines']) == 1 and len(p['text']) < 45 and p['indent0'] >= 40 \
                and not re.match(r'^\s*CHAP', prev['text']) and not re.search(r'[.:]$', prev['text']) and not HEADING.match(p['text']):
            prev['text'] = join_lines([prev['text'], p['text']])
            prev['lines'].extend(p['lines'])
            continue
        if prev and prev['heading'] and re.fullmatch(r'\s*ADDIT[A-Z]+\s*', prev['text']) and re.match(r'^\s*NOTES?\b', p['text'], re.I) and len(p['text']) < 60:
            prev['text'] = prev['text'].strip() + ' ' + p['text']
            continue
        out.append(p)
    return out


# ============================================================================ segmentation

DIGIT_MAP = str.maketrans({'Q': '2', 'I': '1', 'l': '1', '|': '1', 'Ι': '1', 'i': '1', '!': '1', 'O': '0', 'o': '0', 'Ο': '0', 'ο': '0',
                           'g': '9', 'S': '5', 's': '5', 'z': '2', 'Z': '2', 'B': '8', 'τ': '7'})
VTOK = r'[0-9IlΙΟOoοgSrz|!Q]{1,3}'
VERSE_START = re.compile(r'^(?P<nums>' + VTOK + r'(?P<star>[*%"”]?)(?P<part>[ab]?)(?:\s?[,\-–—]\s?' + VTOK + r'[*%"”]?[ab]?)*)\s?[.,]\s+(?P<rest>.*)$')
LEMMA_END = re.compile(r'[\]|}]')
ROMAN_VAL = {'I': 1, 'V': 5, 'X': 10, 'L': 50}


def roman_to_int(s):
    s = s.translate(str.maketrans({'1': 'I', 'l': 'I', '|': 'I', ']': 'I', 'Ι': 'I', 'Χ': 'X', 'Υ': 'V', 'Π': 'II', 'Ⅰ': 'I', 'i': 'I', 'v': 'V', 'x': 'X'}))
    s = re.sub(r'[^IVXL]', '', s)
    if not s or not re.fullmatch(r'(XL|L?X{0,3})(IX|IV|V?I{0,3})', s):
        return None
    tot, prev = 0, 0
    for c in reversed(s):
        v = ROMAN_VAL[c]
        tot = tot - v if v < prev else tot + v
        prev = max(prev, v)
    return tot or None


def to_int(tok):
    raw = tok
    t = tok.replace('r', '').translate(DIGIT_MAP)
    if not t.isdigit():
        return None, False
    return int(t), t != raw


def parse_nums(s):
    s = re.sub(r'[*%"”]|(?<=\d)[ab]\b', '', s)
    parts = re.split(r'\s?([,\-–—])\s?', s)
    vals, bad, sep = [], False, None
    for p in parts:
        if p in (',', '-', '–', '—'):
            sep = p; continue
        v, b = to_int(p)
        if v is None:
            return None, True
        bad |= b
        if sep and sep != ',' and vals and v > vals[-1]:
            vals.extend(range(vals[-1] + 1, v + 1))
        else:
            vals.append(v)
        sep = None
    return vals, bad


def split_lemma(text):
    m = LEMMA_END.search(text[:130])
    cand_end = m.start() if m else None
    mp = re.search(r'\)', text[:130])
    if mp and '(' not in text[:mp.start()] and (cand_end is None or mp.start() < cand_end):
        cand_end = mp.start()
    m4 = re.search(r'\s4\d{0,2}\s?\.{0,2}\)?\s+(?=[A-Z“‘(]|Gk|i\.e)', text[:130])       # ']' read as 4, 45, 497
    if m4 and (cand_end is None or m4.start() < cand_end) and not re.search(r'\d', text[:m4.start()]):
        lemma = text[:m4.start()].strip()
        if 1 <= len(lemma.split()) <= 16 and re.search('[A-Za-z]', lemma):
            return lemma, text[m4.end():].strip()
    if cand_end is None:
        return None, text
    lemma = text[:cand_end].strip()
    if lemma.endswith('-') or (lemma[:1].isupper() and len(lemma.split()) > 5 and ',' in lemma):
        return None, text
    if '[' in lemma or len(lemma.split()) > 16 or not re.search(r'[A-Za-z]', lemma) or len(lemma) < 2:
        return None, text
    return lemma, text[cand_end + 1:].strip()


def heading_verses(t):
    m = re.search(r'VERSES?\s+(.*)', t, re.I)
    out = []
    if m:
        for tok in re.findall(VTOK, m.group(1)):
            v, _ = to_int(tok)
            if v:
                out.append(v)
    return out


def heading_ref(t, chapter):
    """'ADDITIONAL NOTE ON IV. 52.' -> (4, [52]); 'TO CHAP. VII.' -> (7, []); 'TO VERSES 12, 15' -> (chapter, [12, 15])"""
    m = re.search(r'\b(?:ON|TO)\s+(?:CHAP\.?\s*)?([IVXLivxl1]+)\.?(?:\s*([\d,\s\-–]+))?\s*\.?\s*$', t, re.I)
    if m and not re.search(r'VERSE', t, re.I):
        c = roman_to_int(m.group(1).upper())
        vs = [int(x) for x in re.findall(r'\d+', m.group(2) or '')]
        if c:
            return c, vs
    return chapter, heading_verses(t)


def heading_chapter(t):
    m = re.search(r'CHAP[A-Z.]*\s+([^\s]+)', t)
    return roman_to_int(m.group(1)) if m else None


def segment(paras, counts, first_ch, pageno, diag):
    intro, entries = [], []
    verse, mode, cur = 0, 'notes', None
    since_heading = 0
    max_ch = max(counts)
    # chapter plan: trust a printed numeral when it moves forward by 1-2; an unreadable one is the
    # next chapter unless the following readable heading is exactly that chapter (then it is a
    # duplicate, e.g. the KJV heading of the same chapter that leaked into the notes column).
    heads = [p for p in paras if p['kind'] == 'notes' and p['heading'] and not p['fn'] and re.match(r'^\s*CHAP', p['text'])]
    plan, cur_ch = {}, first_ch - 1
    notes_paras = [p for p in paras if p['kind'] == 'notes' and not p['fn']]
    pre = []
    for p in notes_paras:
        if p['heading'] and re.match(r'^\s*CHAP', p['text']):
            break
        if not p['heading']:
            pre.append(p)
    for p in pre:          # leaked KJV chapter summary ("5 Nabuchodonosor maketh war ...")
        if re.search(r'\w(eth|doth)\b', p['text']) and re.search(r'(^|\s)[\dil]{1,2} [A-Za-z]', p['text']) and len(p['text']) < 400:
            p['kjv_summary'] = True
    if any(not p.get('kjv_summary') for p in pre):
        cur_ch = first_ch          # commentary starts before any chapter heading (Rest of Esther 10:4)
        chapter_start = first_ch
    else:
        chapter_start = None
    for k, p in enumerate(heads):
        n = heading_chapter(p['text'])
        if OCR == 'tesseract' and not plan and chapter_start is not None and n == chapter_start:
            plan[id(p)] = n         # the opening chapter's own heading, after notes that precede it
            continue
        if n is not None and n in counts and cur_ch < n <= cur_ch + 2:
            plan[id(p)] = cur_ch = n
        elif n is None or n <= cur_ch or n > cur_ch + 2 or n not in counts:
            nxt = next((heading_chapter(q['text']) for q in heads[k + 1:] if heading_chapter(q['text']) is not None), None)
            if nxt != cur_ch + 1 and cur_ch + 1 in counts:
                plan[id(p)] = cur_ch = cur_ch + 1
            if plan.get(id(p)) != n:
                diag['chapter_heading_mismatch'].append({'page': pageno[p['leaf']], 'heading': p['text'][:40], 'parsed': n, 'used': plan.get(id(p))})
    chapter = chapter_start
    headed = False
    for p in paras:
        page = pageno[p['leaf']]
        t = p['text'].strip()
        if not t or p.get('kjv_summary'):
            continue
        if p['kind'] == 'intro':
            intro.append({'page': page, 'heading': p['heading'], 'fn': p['fn'], 'text': t, 'h': p['h'], 'nlines': len(p['lines'])})
            continue
        if p['fn']:
            if cur:
                cur['footnotes'].append(t)
            else:
                diag['unplaced'].append({'page': page, 'text': t[:120], 'why': 'footnote before first note'})
            continue
        if p['heading']:
            if re.match(r'^\s*CHAP', t):
                use = plan.get(id(p))
                diag.setdefault('chapter_headings', []).append([page, t[:30], heading_chapter(t), use])
                if use is None:
                    continue                  # duplicate / leaked KJV heading
                chapter = use
                headed = True
                verse, mode, cur, since_heading = 0, 'notes', None, 0
            elif re.match(r'^\s*ADDIT', t) and chapter is not None:
                mode = 'additional'
                hc, hv = heading_ref(t.translate(LOOKALIKE_CAPS), chapter)
                if not hv and hc == chapter and verse:
                    hv = [verse]          # untitled additional note: belongs to the verse just discussed
                cur = {'kind': 'additional', 'chapter': hc, 'verses': hv, 'lemma': None, 'title': t,
                       'paragraphs': [], 'footnotes': [], 'pages': [page], 'flags': [], 'explicit': False}
                entries.append(cur)
                since_heading += 1
            elif chapter is not None and cur is not None:
                cur['paragraphs'].append(t)    # other headings inside the notes (APPENDIX, EXCURSUS)
            continue
        if chapter is None:
            diag['unplaced'].append({'page': page, 'text': t[:120], 'why': 'before first chapter heading'})
            continue
        since_heading += 1
        m = VERSE_START.match(t)
        if not m:
            m2 = re.match(r'^(?P<nums>\d{1,2})\s+(?P<rest>[a-z].*)$', t)
            if m2 and verse < int(m2.group('nums')) <= verse + 3 and split_lemma(m2.group('rest'))[0]:
                m = m2
        nums, bad, lemma, body = None, False, None, t
        if m:
            nums, bad = parse_nums(m.group('nums'))
            if nums is not None:
                body = m.group('rest')
        flags = []
        star = bool(m and nums and m.groupdict().get('star'))
        if m and nums and m.groupdict().get('part'):
            flags.append(f"verse-part:{m.group('nums')}")
        if star:
            flags.append('missing-fragment-verse')
        elif nums:
            mx = counts.get(chapter, 0)
            if bad:
                flags.append(f"verse-number-ocr:{m.group('nums')}→{','.join(map(str, nums))}")
            if any(v < 1 or v > mx for v in nums):
                nxt_mx = counts.get(chapter + 1, 0)
                fits = [x for x in variants(nums[0]) if verse <= x <= min(mx, verse + 6)] if len(nums) == 1 else []
                if len(fits) == 1:
                    flags.append(f'verse-recovered:{nums[0]}→{fits[0]} (range)')
                    nums = fits
                elif all(1 <= v <= nxt_mx for v in nums):
                    flags.append('pending-out-of-range')      # maybe the next chapter's heading was missed
                else:
                    diag['out_of_range'].append({'ch': chapter, 'raw': m.group('nums'), 'page': page, 'text': t[:80]})
                    nums, body, flags = None, t, []
        explicit = bool(nums)
        is_new = False
        if nums:
            lemma, body = split_lemma(body)
            if mode == 'notes' and not star and 'pending-out-of-range' not in flags:
                verse = max(verse, nums[-1])
            is_new = True
        else:
            lemma, body2 = split_lemma(t)
            if lemma and (p['indent0'] >= INDENT or p.get('gap')):
                body = body2
                nums = [verse] if (mode == 'notes' and verse) else (list(cur['verses'][:1]) if cur and cur['verses'] else ([verse] if verse else []))
                is_new = True
            else:
                lemma = None
        if is_new:
            cur = {'kind': 'note' if mode == 'notes' else 'additional', 'chapter': chapter, 'verses': nums or [], 'pre_heading': not headed,
                   'explicit': explicit, 'star': star, 'lemma': lemma, 'paragraphs': [body], 'footnotes': [], 'pages': [page], 'flags': flags,
                   'title': None}
            entries.append(cur)
        else:
            if cur is None:
                cur = {'kind': 'chapter-note', 'chapter': chapter, 'verses': [], 'explicit': False, 'lemma': None, 'pre_heading': not headed,
                       'paragraphs': [], 'footnotes': [], 'pages': [page], 'flags': [], 'title': None}
                entries.append(cur)
            cur['paragraphs'].append(t)
            if page not in cur['pages']:
                cur['pages'].append(page)
    for e in entries:
        merged = []
        for para in e['paragraphs']:
            if merged and para and (para[0].islower() or merged[-1].endswith('-')) and not merged[-1].endswith(('.', ':', '”', '"')):
                merged[-1] = merged[-1][:-1] + para if merged[-1].endswith('-') else merged[-1] + ' ' + para
            else:
                merged.append(para)
        e['paragraphs'] = merged
    return intro, entries


# ============================================================================ KJV lemma matching

def norm(s):
    s = s.lower().replace('ſ', 's')
    s = re.sub(r"[’'‘`]", '', s)
    s = re.sub(r'[^a-z0-9 ]+', ' ', s)
    return re.sub(r'\s+', ' ', s).strip()


def lemma_segments(lemma):
    l = re.sub(r'\s\S{0,3}[°\'’]?c\.?\s*$|\s(gre|Gc|ὅς|ἅς|ἄς)\.?\s*$', ' ', lemma)
    l = re.sub(r'\b(\d+)\.?\s*$', '', l)
    l = re.sub(r'^1\b', 'I', l)
    segs = [norm(x) for x in re.split(r'\.\s?\.(?:\s?\.)*|…|\.\.\.', l)]
    return [s for s in segs if s]


class Matcher:
    def __init__(self, verses):
        self.kn = {k: ' ' + norm(v) + ' ' for k, v in verses.items()}

    def level(self, lemma, key):
        v = self.kn.get(key)
        segs = lemma_segments(lemma) if v else None
        if not segs:
            return None
        pos, ok = 0, True
        for sg in segs:
            i = v.find(' ' + sg + ' ', pos)
            if i < 0:
                ok = False; break
            pos = i + len(sg)
        if ok:
            return 'exact'
        words = [w for sg in segs for w in sg.split()]
        vw = sorted(set(v.split()))
        close = lambda w: w in vw or any(difflib.SequenceMatcher(None, w, x).ratio() >= 0.75 for x in vw if abs(len(x) - len(w)) <= 2)
        if words and sum(close(w) for w in words) / len(words) >= 0.75:
            return 'fuzzy'
        flat, vflat = ''.join(words), v.replace(' ', '')
        if len(flat) >= 5 and difflib.SequenceMatcher(None, flat, vflat, autojunk=False).find_longest_match(0, len(flat), 0, len(vflat)).size >= 0.8 * len(flat):
            return 'fuzzy'
        return None


CONFUSE = {3: [8], 8: [3, 6], 6: [8, 5], 5: [6, 3], 1: [7, 4], 7: [1], 4: [1], 9: [2, 3, 8], 0: [9, 8, 6], 2: [9]}


def variants(v):
    s, out = str(v), set()
    for i, c in enumerate(s):
        for alt in CONFUSE.get(int(c), []):
            out.add(int(s[:i] + str(alt) + s[i + 1:]))
    if len(s) == 2:
        out.add(int(s[1])); out.add(int('1' + s))
    else:
        out.add(int('1' + s))
    return sorted(x for x in out if x > 0)


def recover(entries, counts, M):
    """verse-number repair, inheritance, re-keying by lemma, orphan merge (in this order)."""
    for c in sorted(counts):
        if c + 1 not in counts or any(e['chapter'] == c + 1 for e in entries):
            continue
        run, split = 0, None
        for i, e in enumerate(entries):
            if e['chapter'] != c or not e['explicit'] or e.get('star') or e['kind'] != 'note':
                continue
            v = e['verses'][0]
            if 'pending-out-of-range' not in e['flags'] and run >= 10 and v <= 3 and v < run - 8:
                split = i
                break
            if 'pending-out-of-range' not in e['flags']:
                run = max(run, e['verses'][-1])
        if split is not None:
            for e in entries[split:]:
                if e['chapter'] == c:
                    e['chapter'] = c + 1
                    e['flags'].append(f'chapter-inferred:{c + 1}')
    for e in entries:
        if 'pending-out-of-range' in e['flags']:
            e['flags'].remove('pending-out-of-range')
            if any(v > counts.get(e['chapter'], 0) for v in e['verses']):
                e['flags'].append('verse-number-out-of-range:' + ','.join(map(str, e['verses'])))
                e['explicit'], e['verses'] = False, []
    chapters = sorted({e['chapter'] for e in entries})
    for chn in chapters:
        idxs = [i for i, e in enumerate(entries) if e['chapter'] == chn and e['kind'] == 'note' and e['explicit'] and not e.get('star')]
        for k, i in enumerate(idxs):
            e = entries[i]
            v = e['verses'][0]
            prev = entries[idxs[k - 1]]['verses'][-1] if k > 0 else 1
            nxt = entries[idxs[k + 1]]['verses'][0] if k + 1 < len(idxs) else counts.get(chn, v)
            if prev <= v <= max(nxt, prev) or (k + 1 < len(idxs) and nxt < prev):
                continue
            good = [x for x in variants(v) if prev <= x <= nxt and x <= counts.get(chn, 0)]
            lem_ok = [x for x in good if e['lemma'] and M.level(e['lemma'], (chn, x))]
            pick = lem_ok[0] if lem_ok else (good[0] if len(good) == 1 else None)
            if pick:
                delta = pick - v
                e['flags'].append(f'verse-recovered:{v}→{pick}' + (' (lemma+order)' if lem_ok else ' (order)'))
                e['verses'] = [x + delta for x in e['verses']]
            elif not (prev <= v):
                e['flags'].append(f'verse-out-of-sequence:{prev}>{v}')
    for e in entries:      # number printed without its full stop, swallowed into the lemma
        if e['kind'] == 'note' and not e['explicit'] and e['lemma']:
            m = re.match(r'^(\d{1,2})\s+(?=[a-z])', e['lemma'])
            if m and 1 <= int(m.group(1)) <= counts.get(e['chapter'], 0):
                e['verses'], e['explicit'] = [int(m.group(1))], True
                e['lemma'] = e['lemma'][m.end():]
                e['flags'].append('verse-number-without-stop')
    for chn in chapters:   # notes inside the asterisked 2 Esdras fragment whose '*' the OCR lost
        idx = [i for i, e in enumerate(entries) if e['chapter'] == chn and e.get('star')]
        if len(idx) >= 2:
            lo_v = entries[idx[0]]['verses'][0]
            for i in range(idx[0] + 1, idx[-1]):
                e = entries[i]
                if e['chapter'] != chn or e.get('star') or e['kind'] != 'note':
                    continue
                if e['explicit'] and e['verses'] and e['verses'][0] >= lo_v:
                    e['star'] = True
                    e['flags'].append('missing-fragment-verse')
                    e['flags'].append('fragment-asterisk-inferred')
                elif not e['explicit']:
                    prev = next(entries[j] for j in range(i - 1, -1, -1) if entries[j].get('star') or entries[j]['explicit'])
                    if prev.get('star'):
                        e['star'], e['explicit'] = True, True
                        e['verses'] = [prev['verses'][-1]]
                        e['flags'].append('missing-fragment-verse')
                        e['flags'].append('verse-inherited')
    for chn in chapters:   # inherit
        cur = None
        for e in entries:
            if e['chapter'] != chn or e['kind'] != 'note':
                continue
            if e.get('star'):
                continue
            if e['explicit']:
                cur = e['verses']
            else:
                e['verses'] = [cur[-1]] if cur else []
                e['flags'].append('verse-inherited' if cur else 'verse-unknown')
    for e in entries:      # re-key un-numbered lemma notes to the next verse when the lemma is there
        if e['kind'] == 'note' and not e['explicit'] and e['lemma'] and e['verses']:
            k = (e['chapter'], e['verses'][0])
            if M.level(e['lemma'], k):
                continue
            for d in (1, -1, 2, -2):
                kk = (k[0], k[1] + d)
                if M.level(e['lemma'], kk) == 'exact':
                    e['flags'].append(f'verse-rekeyed:{k[1]}→{kk[1]}')
                    e['verses'] = [kk[1]]
                    break
    keep = []
    for e in entries:      # page-break fragment polluted by a KJV line -> back into the previous note
        body0 = e['paragraphs'][0] if e['paragraphs'] else ''
        if keep and e['kind'] == 'note' and e['lemma'] and re.match(r'^[;,:a-z]', body0) \
                and not any(M.level(e['lemma'], (e['chapter'], v)) for v in e['verses']):
            prev = keep[-1]
            if prev['paragraphs']:
                prev['paragraphs'][-1] = prev['paragraphs'][-1].rstrip() + ' ' + body0.lstrip()
            else:
                prev['paragraphs'].append(body0)
            prev['paragraphs'].extend(e['paragraphs'][1:])
            prev['flags'].append(f"absorbed-fragment:{e['lemma'][:40]}")
            continue
        keep.append(e)
    return keep


# ============================================================================ text cleanup (Greek / Hebrew / OCR)

GREEK_RE = re.compile('[Ͱ-Ͽἀ-῿]')
GREEK_LETTERS = re.compile('^[Ͱ-Ͽἀ-῿̀-ͯ᾽’\'-]+$')
GVOWELS = set('αεηιουωΑΕΗΙΟΥΩ')
GVOCAB = set()
ABBR = set('''e.g i.e heb chald vulg gk syr itala cp marg ref reff ver vers comp cod codd sinait vat alex ib ibid ff ii iii iv vi vii
viii ix xi xii xiii xiv xv xvi xvii xviii xix xx xxi xxii xxiii xxiv xxv xxvi xxvii xxviii xxix xxx xl l li lii liii lx lxx lxxx xc
ps pss isa jer ezek dan hos amos mic hab zech mal gen exod lev num deut josh judg sam kings chron neh esth eccles ecclus wisd
macc matt luke rom cor gal eph phil col thess tim tit pet rev esd bar jud tob st op cit al etc acc sc viz ie eg resp cf seq sqq
comm pp loc art n nn vol vols p ch chap ed edd lat targ talm aeth arab ms mss lxx'''.split())
BOOK_ABBR = re.compile(r'^(Gen|Ex|Exod|Lev|Num|Deut|Josh|Judg|Ruth|Sam|Kings|K|Chron|Ezra|Neh|Esth|Esther|Job|Ps|Pss|Prov|Eccles|Isa|Jer|Lam|Ezek|Dan|Hos|Joel|Amos|Obad|Jon|Mic|Nah|Hab|Zeph|Hag|Zech|Mal|Matt|Mark|Luke|John|Acts|Rom|Cor|Gal|Eph|Phil|Col|Thess|Tim|Tit|Heb|Jas|Pet|Jude|Rev|Macc|Ecclus|Wisd|Judith|Tob|Esd|Bar|ch|chap|cp|Cp|xiv|to)\.?,?$')
ROMAN_MAP = str.maketrans({'Χ': 'x', 'Ι': 'i', 'Π': 'ii', 'Υ': 'v', 'Ν': 'iv', 'Η': 'ii', 'Ε': 'i', 'Ἢ': 'ii'})
LOOKALIKE_GREEK = {'pe': 'με', 'pov': 'μου', 'cov': 'σου', 'cou': 'σου', 'Kal': 'καὶ', 'kal': 'καὶ', 'Tov': 'τὸν',
                   'vids': 'υἱὸς', 'ov': 'οὐ', 'Ta': 'τὰ', 'péya': 'μέγα', 'pou': 'μου', 'ev': 'ἐν'}
ROMAN_OK = re.compile(r'^(xc|xl|l?x{0,3})(ix|iv|v?i{0,3})$')
CAPS_OK = set('''I A O LXX MS MSS AV RV EV AD BC CHAP CHAPTER NOTE NOTES VERSE VERSES TO OF THE AND ADDITIONAL INTRODUCTION
TOBIT JUDITH ESDRAS WISDOM ESTHER SOLOMON ECCLESIASTICUS SIRACH BARUCH JEREMY SUSANNA DRAGON MANASSES MACCABEES BOOK BOOKS OT NT II III IV V VI VII VIII IX X XI XII XIII XIV XV XVI XVII XVIII XIX XX
XXI XXII XXIII XXIV XXV XXX XL L LORD GOD IN ON AT BY IS OR AS BE IT HE WE NO SO UP UK US OUR HIS HER ALL ART ORE'''.split())
HEB_CONTEXT = re.compile(r'^\(?(Heb|Hebrew|Chald|Chaldee|Aram|Aramaic|Syr|Syriac|Targ|Talm|Rabb|root|word|words|written|reads?|form|Midrash|Megillath)\b', re.I)
HEB_CORE = '.,;:!?()[]{}“”"‘’\'|'
HEB_MIN_CONF = 60       # Tesseract's confidence below which a Hebrew reading is not used
HEBREW = {}             # junk word as read in English -> [(page, Hebrew, confidence)], from ocr_wace.py's eng+heb reading
HEB_PAGES = None        # the pages of the note being cleaned: a Hebrew reading is used only from them
LATIN_FUNC = set('et est in ad quod qui quae que enim sed autem non cum ut ab de ex eum eius ejus sunt esse tibi mihi nos vos sicut super quia illi ille hoc haec me te se'.split())


def strip_acc(s):
    s = ''.join(c for c in unicodedata.normalize('NFD', s) if unicodedata.category(c) != 'Mn')
    return unicodedata.normalize('NFC', s).lower().replace('ς', 'σ')


def tok_class(t):
    core = t.strip('.,;:!?()[]{}“”"‘’\'«»—–-|*°')
    if not core:
        return 'punct'
    if core in ('[Greek]', 'Greek', '[Hebrew]', 'Hebrew', '?'):
        return 'marker'
    if GREEK_RE.search(core):
        return 'mixed' if re.search(r'[A-Za-z]', core) else 'greek'
    if re.fullmatch(r'[\d.,:;\-–—&]+[a-z]?', core):
        return 'eng'
    low = re.sub(r"'s$", '', core.lower().replace('’', "'"))
    if low in WORDS or low in ABBR or low.rstrip('s') in WORDS or low.rstrip('.') in ABBR or re.fullmatch(r'[ivxlc]+', low):
        return 'eng'
    return 'cap' if core[0].isupper() else 'junk'


def is_hebrew_junk(t):
    """Tesseract renders unpointed Hebrew as capital-letter/digit clusters: 'MNS', 'NIT', '5JN', 'IDS', 'ΠῚ'."""
    core = t.strip('.,;:!?()[]{}“”"‘’\'|')
    if not core or core.upper() in CAPS_OK:
        return False
    low = core.lower()
    if low.isalpha() and (low in WORDS or CORPUS_FREQ[low] >= 3 or re.sub(r'(es|s)$', '', low) in WORDS):
        return False                     # an English (small-caps) word or a name used elsewhere
    if re.fullmatch(r'[A-Z0-9\'"]{2,7}', core) and sum(c.isalpha() for c in core) >= 2 and not re.fullmatch(r'[IVXL]+', core):
        return True
    if re.fullmatch(r'\d[A-Z]{1,5}|[A-Z]{1,5}\d+[A-Z]*', core):
        return True
    if re.fullmatch('[Α-ΩἈ-ὯᾸ-Ὼͅ-ͯ]{1,6}', core) and strip_acc(core) not in GVOCAB:
        return True        # Greek capitals only, not a Greek word
    return False


def load_hebrew(path, pageno):
    """ocr_wace.py's Hebrew readings: leaf, bbox, word as read in English, Hebrew, confidence."""
    out = collections.defaultdict(list)
    for line in open(path, encoding='utf-8'):
        if line.startswith('#') or line.startswith('leaf\t'):
            continue
        leaf, _, base, heb, conf = line.rstrip('\n').split('\t')
        core = base.strip(HEB_CORE)
        if core and heb and int(leaf) in pageno:
            out[core].append((pageno[int(leaf)], heb, int(conf)))
    return dict(out)


def hebrew_for(tok):
    """The Hebrew read at this word's place, if every reading of it on the note's pages agrees and
    Tesseract was confident of it; otherwise None."""
    core = tok.strip(HEB_CORE)
    if GREEK_RE.search(core) and not any(c.isupper() for c in core):
        return None                      # a Greek word as read (volume 1's OCR reads Greek), not Hebrew read as
                                         # Greek capitals ("ΔἽΠ")
    got = {(h, c >= HEB_MIN_CONF) for pg, h, c in HEBREW.get(core, ()) if HEB_PAGES is None or pg in HEB_PAGES}
    return next(iter(got))[0] if len(got) == 1 and next(iter(got))[1] else None


def hebrew_text(span, stats, before=''):
    """A run of tokens marked Hebrew: the Hebrew read at each place, English words kept, and
    [Hebrew] where no Hebrew was read. Hebrew words with only a space between them are one
    right-to-left phrase, so their left-to-right order on the page is reversed. A ")" or "]" at
    a Hebrew word is the OCR's reading of a letter (vav, a final letter), not a bracket, unless
    one is open in the text before it."""
    groups = []
    depth = {')': before.count('(') - before.count(')'), ']': before.count('[') - before.count(']')}
    for t in span:
        lead = re.match(r'^[(“‘"\[]*', t).group(0)
        trail = re.search(r'[)”’",;:.\]]*$', t[len(lead):]).group(0)
        core = t[len(lead):len(t) - len(trail)]
        heb = hebrew_for(t)
        if heb:
            for c in '([':
                depth[')]'['(['.index(c)]] += lead.count(c)
            kept = ''
            for c in trail:
                if c in depth:
                    if depth[c] <= 0:
                        continue
                    depth[c] -= 1
                kept += c
            trail = kept
        else:
            for o, c in (('(', ')'), ('[', ']')):
                depth[c] += t.count(o) - t.count(c)
            lead = re.match(r'^[(“‘"]*', t).group(0)          # as for [Greek]: brackets stay with the junk
            trail = re.search(r'[)”’",;:.]*$', t[len(lead):]).group(0)
            core = t[len(lead):len(t) - len(trail)]
        kind = 'E' if not heb and core and tok_class(core) == 'eng' else 'R'
        g = groups[-1] if groups else None
        if g and g['kind'] == kind == 'R' and not g['trail'] and not lead:
            g['items'].append(heb)
            g['trail'] = trail
        else:
            groups.append({'kind': kind, 'lead': lead, 'items': [heb if kind == 'R' else core], 'trail': trail})
    out = []
    for g in groups:
        if g['kind'] == 'R':         # one right-to-left run: its words in reading order, [Hebrew] where none was read
            words = []
            for h in reversed(g['items']):
                if h:
                    words.append(h)
                    stats['hebrew read'] += 1
                elif not words or words[-1] != '[Hebrew]':
                    words.append('[Hebrew]')
                    stats['hebrew replaced'] += 1
            text = ' '.join(words)
        else:
            text = g['items'][0]
        out.append(g['lead'] + text + g['trail'])
    return ' '.join(out)


def fix_false_greek(toks, stats):
    out = []
    for i, t in enumerate(toks):
        core = t.strip('.,;:!?()[]{}“”"‘’|')
        prev = toks[i - 1] if i else ''
        nxt = toks[i + 1] if i + 1 < len(toks) else ''
        if not GREEK_RE.search(core):
            out.append(t); continue
        if re.fullmatch(r'\(?[ὉὍΌὈ]\.', t) and re.match(r'\d', nxt):
            out.append(t.replace(core, 'v')); stats['false-greek fixed'] += 1; continue
        if re.fullmatch(r'[ἄἅὅἃὃ]ς\.?[,;)]?', t):
            out.append('&c.' + t.split('.')[-1] if '.' in t else '&c.'); stats['false-greek fixed'] += 1; continue
        if core in ('το', 'τὸ', 'τό', 'τι', 'τ') and (re.match(r'^\d|^[).;,]', nxt) or re.search(r'[ivxl]+\.$|\d[,;]$', prev)):
            out.append(t.replace(core, {'το': '10', 'τὸ': '10', 'τό': '10', 'τι': '11', 'τ': '1'}[core])); stats['false-greek fixed'] += 1; continue
        if re.fullmatch(r'[ΧΙΠΥΝΗΕἪ]{1,5}', core) and (BOOK_ABBR.match(prev) or re.match(r'^\d', nxt)):
            out.append(t.replace(core, core.translate(ROMAN_MAP))); stats['false-greek fixed'] += 1; continue
        if len(re.sub('[̀-ͯ᾽]', '', core)) <= 2 and tok_class(prev) in ('eng', 'cap') and tok_class(nxt) in ('eng', 'cap') \
                and not re.search(r'(Gk|Greek|LXX)\.?$', prev):
            out.append(t.replace(core, '[?]')); stats['uncertain'] += 1; continue
        out.append(t)
    return out


def fix_lookalike(toks, stats):
    out = list(toks)
    for i, t in enumerate(toks):
        core = t.strip('.,;:!?()[]{}“”"‘’|—')
        if core in LOOKALIKE_GREEK:
            near = [toks[k] for k in (i - 1, i + 1) if 0 <= k < len(toks)]
            if any(GREEK_RE.search(x) for x in near) or (i > 0 and re.search(r'(Gk|Greek)\.?,?$', toks[i - 1])):
                out[i] = t.replace(core, LOOKALIKE_GREEK[core]); stats['lookalike greek fixed'] += 1
    return out


def greek_word_ok(t):
    core = t.strip('.,;:!?()[]{}“”"‘’|·')
    if not core or strip_acc(core) in GVOCAB:
        return True
    base = re.sub('[̀-ͯ]', '', unicodedata.normalize('NFD', core))
    if not GREEK_LETTERS.match(core) or '-' in core:
        return False
    if len(base) >= 3 and not (set(base) & GVOWELS or set(base.lower()) & GVOWELS):
        return False
    marks = sum(1 for c in unicodedata.normalize('NFD', core) if unicodedata.category(c) == 'Mn')
    return marks <= max(2, len(base) // 3)


def latin_junk_greek(t):
    core = t.strip('.,;:!?()[]{}“”"‘’|=')
    if not re.search('[A-Za-z]', core) or re.fullmatch(r'([a-z]\.){1,3}[a-z]?', core.lower() + '.'):
        return False
    return tok_class(t) in ('junk', 'mixed') and len(core) <= 8


def greek_spans(toks):
    n = len(toks)
    isg = [bool(GREEK_RE.search(t)) and '[?]' not in t for t in toks]
    spans, i = [], 0
    while i < n:
        start_gk = i > 0 and re.search(r'^(Gk|Greek)\.?,?$', toks[i - 1]) and not isg[i] and latin_junk_greek(toks[i])
        if isg[i] or start_gk:
            j = i
            while j + 1 < n and (isg[j + 1] or (latin_junk_greek(toks[j + 1]) and ((j + 2 < n and isg[j + 2]) or isg[j]))):
                j += 1
            spans.append((i, j))
            i = j + 1
        else:
            i += 1
    out = []
    for a, b in spans:
        seg = toks[a:b + 1]
        bad = [t for k, t in enumerate(seg) if (isg[a + k] and not greek_word_ok(t)) or not isg[a + k]]
        letters = [re.sub('[^Ͱ-Ͽἀ-῿]', '', unicodedata.normalize('NFC', x)) for x in seg]
        if all(len(x) <= 2 for x in letters) and not (a > 0 and re.search(r'(Gk|Greek)\.?,?$', toks[a - 1])):
            bad = bad or seg
        caps = any(re.fullmatch('[Α-Ω]{2,}', x) and strip_acc(x) not in GVOCAB for x in letters)
        if caps:
            bad = bad or seg
        out.append({'a': a, 'b': b, 'clean': not bad, 'caps': caps})
    return out


def hebrew_spans(toks):
    """runs of Hebrew-junk tokens; kept if >=2 tokens, or 1 token in a Hebrew context."""
    out, i, n = [], 0, len(toks)
    while i < n:
        if is_hebrew_junk(toks[i]):
            j = i
            while j + 1 < n and (is_hebrew_junk(toks[j + 1]) or (j + 2 < n and is_hebrew_junk(toks[j + 2]) and len(toks[j + 1].strip('.,;:()')) <= 3)):
                j += 1
            ctx = any(HEB_CONTEXT.match(toks[k]) for k in range(max(0, i - 4), i))
            followed = j + 1 < n and toks[j + 1].startswith('(')
            if j > i or ctx or followed:
                out.append((i, j))
            i = j + 1
        else:
            i += 1
    return out


def fix_roman(toks, stats):
    out = list(toks)
    for i, t in enumerate(toks):
        m = re.fullmatch(r'(\(?(?:\d+[—–-])?)([xvil1]{1,6})([.,])', t)
        if not m or i + 1 >= len(toks) or not re.match(r'^\d', toks[i + 1]):
            continue
        core = m.group(2)
        if ROMAN_OK.match(core) and '1' not in core:
            stats['roman ok'] += 1
            continue
        prev = toks[i - 1] if i else ''
        if core.isdigit() and not (BOOK_ABBR.match(prev) or re.search(r'[;]$|^(Cp|cp|see|See)\.?$', prev)):
            continue

        def after_i(c):
            c = c.replace('1', 'i')
            while True:
                n2 = re.sub(r'(?<=i)l', 'i', c, count=1)
                if n2 == c:
                    return c
                c = n2
        for cand in (after_i(core), re.sub(r'l$', 'i', core.replace('1', 'i')), re.sub(r'[l1]', 'i', core)):
            if cand != core and ROMAN_OK.match(cand):
                out[i] = m.group(1) + cand + m.group(3)
                stats['roman fixed'] += 1
                break
        else:
            stats['roman bad'] += 1
    return out


GARBLED_REF = re.compile(r'[%/\\]\S*\d|\d[,.]{2,}\d|\)\d|[:;]{2,}|\b[xvil]+:\s?/')


def cleanup(text, stats):
    t = text
    for a, b in [(r'\bds°c\.|\bG\'c\.|@\'c\.|\bd&c\.|\b&c c\.|\bGcc\.|\b&cc\.|\b[dq©Q][°\'’]c\.', '&c.'),
                 (r'\|(?=\s)', ']'), (r'\s+([,;:.])', r'\1'), (r'“\s+', '“'), (r'\s+”', '”'), (r'‘\s+', '‘'),
                 (r'\b2\.6\.', 'i.e.'), (r'\bze\.', 'i.e.'), (r'\bwv\. ', 'vv. '), (r'(?<=\s)Ὁ\. (?=\d)', 'v. '),
                 (r'\bE\. V\.', 'E.V.'), (r'‘‘|’’', '“'), (r'(?<=[a-z])1(?=[a-z])', 'l')]:
        t = re.sub(a, b, t)
    t = re.sub(r'(^|(?<=[\s(]))‘(?=T[a-z])(?![^’]{0,80}’)', '', t)
    t = re.sub(r'(^|(?<=\s))1(?= [a-z])', 'I', t)
    toks = fix_roman(fix_lookalike(fix_false_greek(t.split(' '), stats), stats), stats)
    marks = [None] * len(toks)
    for a, b in hebrew_spans(toks):
        for k in range(a, b + 1):
            marks[k] = 'H'
    for k, t in enumerate(toks):     # junk right after "Heb." / "Chald." etc. is the Hebrew word itself
        if re.match(r'^\(?(Heb|Hebrew|Chald|Aram|Syr|Targ)\.?,?$', t):
            j = k + 1
            while j < len(toks) and j <= k + 4 and (is_hebrew_junk(toks[j]) or (tok_class(toks[j]) in ('junk', 'mixed') and toks[j].strip('.,;:()“”').lower() not in LATIN_FUNC)):
                marks[j] = 'H'
                if re.search(r'[,.;:)]$', toks[j]):
                    break
                j += 1
    for s in greek_spans(toks):
        if s['clean']:
            stats['greek kept'] += 1
            continue
        heb = s['caps'] and any(HEB_CONTEXT.match(toks[k]) for k in range(max(0, s['a'] - 5), s['a']))
        heb = heb or any(marks[k] == 'H' for k in range(max(0, s['a'] - 1), min(len(toks), s['b'] + 2)))
        for k in range(s['a'], s['b'] + 1):
            marks[k] = marks[k] or ('H' if heb else 'G')
    out, k = [], 0
    while k < len(toks):
        if marks[k]:
            j = k
            while j + 1 < len(toks) and marks[j + 1] == marks[k]:
                j += 1
            if marks[k] == 'H':
                out.append(hebrew_text(toks[k:j + 1], stats, ' '.join(out)))
            else:
                lead = re.match(r'^[(“‘"]*', toks[k]).group(0)
                trail = re.search(r'[)”’",;:.]*$', toks[j]).group(0)
                out.append(lead + '[Greek]' + trail)
                stats['greek replaced'] += 1
            k = j + 1
        else:
            out.append(toks[k]); k += 1
    t = ' '.join(out)
    if GARBLED_REF.search(t):
        stats['garbled refs'] += len(GARBLED_REF.findall(t))
    toks2, lat = latin_mask(t)
    run = 0
    for x, l_ in zip(toks2, lat):
        run = run + 1 if (tok_class(x) in ('junk', 'mixed') and not l_) else 0
        if run == 3:
            stats['garbled text'] += 1
    return t


LOOKALIKE_CAPS = str.maketrans('ΑΒΕΖΗΙΚΜΝΟΡΤΥΧὸοό', 'ABEZHIKMNOPTYXooo')
SMALL = {'of', 'the', 'and', 'in', 'to', 'on', 'a', 'its', 'with', 'from', 'by', 'for'}


CORPUS_FREQ = collections.Counter()
_BUCKETS = {}


def fix_heading_word(w):
    """Small-caps headings OCR badly ('Oricinal Lancuage'): replace an unknown word by the closest
    dictionary word (ties broken by frequency in this volume's own text, then alphabetically)."""
    m = re.fullmatch(r'([‘“(]*)([A-Za-z]{4,})([’\'s.,:;)”?]*)', w)
    core = m.group(2).lower() if m else ''
    if not m or core in WORDS or CORPUS_FREQ[core] >= 3 or re.sub(r'(es|s)$', '', core) in WORDS:
        return w
    key = (core[0], len(core))
    cands = []
    for L in range(len(core) - 1, len(core) + 2):
        b = _BUCKETS.get((core[0], L))
        if b is None:
            pool = set(x for x in WORDS if x.isalpha()) | {x for x, n in CORPUS_FREQ.items() if n >= 3}
            b = _BUCKETS[(core[0], L)] = sorted(x for x in pool if len(x) == L and x[:1] == core[0])
        cands.extend(b)
    best = None
    for c in cands:
        r = difflib.SequenceMatcher(None, core, c).ratio()
        if r >= 0.72:
            k = (round(r + 0.05 * min(3, len(str(CORPUS_FREQ[c] + 1)) - 1), 6), CORPUS_FREQ[c], c)
            if best is None or k > best:
                best = k
    if not best:
        return w
    rep = best[2]
    rep = rep.capitalize() if m.group(2)[0].isupper() else rep
    return m.group(1) + rep + m.group(3)


def clean_heading(t):
    t = t.translate(LOOKALIKE_CAPS)
    t = re.sub('[οόὸὀὁὂὃὄὅ]', 'o', t)
    if re.fullmatch(r'\s*ADDIT[A-Z]+\s*', t):
        t = 'ADDITIONAL NOTE'
    t = ' '.join(fix_heading_word(w) for w in t.split())
    t = re.sub(r'\bIL\b', 'II', t)
    t = re.sub(r'^\$\s*', '§ ', t)
    t = re.sub(r'^(§\s*)([IVXLl1Π]+)[,.]?', lambda m: m.group(1) + (m.group(2).replace('l', 'I').replace('1', 'I').replace('Π', 'II')) + '.', t)
    t = re.sub(r'^(EXCURSUS|APPENDIX)\s+1\b', r'\1 I', t, flags=re.I)
    words = []
    for i, w in enumerate(t.split()):
        if re.fullmatch(r'[IVXL]+\.?|§', w):
            words.append(w)
        elif i > 0 and re.fullmatch(r'[IVXLivxl]{2,5}[.,]?', w) and re.fullmatch(r'(XL|L?X{0,3})(IX|IV|V?I{0,3})', w.upper().strip('.,')):
            words.append(w.upper())
        else:
            lw = w.lower()
            words.append(lw if lw.strip('.,') in SMALL and i > 2 else lw[:1].upper() + lw[1:])
    return ' '.join(words)


def latin_mask(text):
    """True per token if it sits in a Latin quotation (>=2 Latin function words in its clause)."""
    toks = text.split(' ')
    mask = [False] * len(toks)
    start = 0
    for i, t in enumerate(toks + ['.']):
        if i == len(toks) or re.search(r'[.;:!?)”]$', t):
            seg = toks[start:i + 1]
            if sum(1 for x in seg if x.strip('.,;:()“”').lower() in LATIN_FUNC) >= 2:
                for k in range(start, min(i + 1, len(toks))):
                    mask[k] = True
            start = i + 1
    return toks, mask


# ============================================================================ introduction repair

CORPUS_BIGRAM = collections.Counter()
SENT_END = re.compile(r'[.!?:;”"’)\]]$')
FUNC_END = re.compile(r'\b(of|the|and|to|in|on|its|or|with|from|OF|THE|AND|TO|IN|ON|OR)$')


def drop_cap(text):
    """Restore a drop-cap initial lost by the OCR: 'N the Middle Ages' -> 'IN the', 'HESE' -> 'THESE'.
    The first word is set in small caps after the initial; try each initial A-Z in front of it and
    keep the one whose (word, next word) pair is most frequent in this volume's own text."""
    m = re.match(r'^([A-Z]{1,6})(?=[\s,;:’\'])(\s+)(\S+)', text)
    if not m:
        return text, None
    tok, nxt = m.group(1), re.sub(r'[^a-z]', '', m.group(3).lower())
    def score(w):
        return CORPUS_BIGRAM[(w.lower(), nxt)] if w.lower() in WORDS or w.lower() in ('a', 'i') else -1
    keep = score(tok) if len(tok) > 1 else -1
    if len(tok) > 1 and tok.lower() not in WORDS:
        # the small-caps word alone is not a word ('HESE'): take the most frequent completion
        cands = sorted(((CORPUS_FREQ[(L + tok).lower()], L + tok) for L in 'ABCDEFGHIJKLMNOPQRSTUVWXYZ'
                        if (L + tok).lower() in WORDS and CORPUS_FREQ[(L + tok).lower()] >= 5), reverse=True)
        if cands:
            return cands[0][1] + text[len(tok):], f'{tok}→{cands[0][1]}'
    best = None
    for L in 'ABCDEFGHIJKLMNOPQRSTUVWXYZ':
        sc = score(L + tok)
        if sc >= 3 and sc > 3 * max(keep, 0) and (best is None or sc > best[0]):
            best = (sc, L + tok)
    if best is None:
        return text, None
    return best[1] + text[len(tok):], f'{tok}→{best[1]}'


def repair_intro(raw, diag):
    """Introductions only: move heading continuations into the heading, rejoin paragraphs split at
    column/page breaks (skipping footnotes set between the two halves), keep short verse-like lines
    inside their paragraph, and restore drop-cap initials at the start of the book and of sections."""
    c = diag.setdefault('intro_repairs', collections.Counter())
    # footnotes the column-foot test missed: a paragraph opening with a note marker, set in
    # smaller type than the body text of its page
    body_h = {}
    for p in raw:
        if not p['heading'] and not p['fn'] and p['nlines'] >= 3:
            body_h.setdefault(p['page'], []).append(p['h'])
    raw = [dict(p) for p in raw]
    for p in raw:
        bh = st.median(body_h[p['page']]) if p['page'] in body_h else None
        if not p['heading'] and not p['fn'] and bh and p['h'] <= bh - 2.5 \
                and re.match(r'^\s*(\d{1,2}|[*†‡°=])\s+[A-Z‘“(]', p['text']):
            p['fn'] = True
            c['footnotes moved'] += 1
    out = []
    for p in raw:
        p = dict(p)
        prev_h = next((q for q in reversed(out) if not q['fn']), None)
        if not p['heading'] and not p['fn'] and prev_h is not None and prev_h['heading'] and not re.search(r'[.:]$', prev_h['text']):
            # heading continued in small caps on the next line(s): "…OF THE BOOK" / "TO ANCIENT HISTORY."
            m = re.match(r'^((?:\S+\s+){0,6}?\S+\.)(?=\s|$)', p['text'])
            letters = [ch for ch in (m.group(1) if m else '') if ch.isalpha()]
            if m and letters and sum(ch.isupper() for ch in letters) >= 0.6 * len(letters):
                prev_h['text'] = prev_h['text'].rstrip() + ' ' + m.group(1)
                p['text'] = p['text'][m.end():].lstrip()
                c['heading continuation moved'] += 1
            elif FUNC_END.search(prev_h['text']):
                m = re.match(r'^([A-Z][a-z]+[.,]?)(?=\s)', p['text'])
                if m:
                    prev_h['text'] = prev_h['text'].rstrip() + ' ' + m.group(1)
                    p['text'] = p['text'][m.end():].lstrip()
                    c['heading continuation moved'] += 1
            if not p['text']:
                continue
        # rejoin with the previous body paragraph (only footnotes may stand between them)
        j = len(out) - 1
        while j >= 0 and out[j]['fn'] and not p['fn']:
            j -= 1
        q = out[j] if j >= 0 else None
        if q is not None and not p['heading'] and not p['fn'] and not q['heading'] and not q['fn']:
            a, b = q['text'].rstrip(), p['text'].lstrip()
            joined = None
            if re.search(r'[A-Za-z][-¬]$', a) and re.match(r'[a-z]', b):
                joined = join_lines([a, b])
                c['hyphenated paragraphs joined'] += 1
            elif (not SENT_END.search(a) and re.match(r'^[a-z(\[]', b)) \
                    or (re.search(r'[A-Za-z]$', a) and re.match(r'^[‘“]?[a-z]', b)) \
                    or (re.search(r'\s[‘“]\s?[A-Z][a-z]+$', a) and not SENT_END.search(a)):
                joined = a + ' ' + b
                c['paragraphs joined'] += 1
            elif not re.search(r'[.!?]$', a) and (len(b) < 70 or len(a) < 70) and not re.match(r'^(\d+|[*†‡])\s', b):
                joined = a + ' ' + b          # short verse-like lines stay inside their paragraph
                c['short lines joined'] += 1
            if joined is not None:
                q['text'] = joined
                continue
        out.append(p)
    # Farrar's run-in sub-headings ("FIRST SECTION. A. CHAPTERS I.—V.— Wisdom the Guide ...") get
    # their own paragraph instead of trailing the previous one
    split = []
    for p in out:
        if p['heading'] or p['fn']:
            split.append(p); continue
        m = re.search(r'\s((?:First|Second|Third|Fourth|FIRST|SECOND|THIRD|FOURTH)\s+SECTION\.\s.*|[A-D]\.\s+CHAPTERS?\s+[IVXL].*)$', p['text'])
        if m and m.start() > 0:
            split.append(dict(p, text=p['text'][:m.start()].rstrip()))
            split.append(dict(p, text=m.group(1).strip()))
            c['sub-headings split off'] += 1
        else:
            split.append(p)
    out = split
    # drop caps: first body paragraph of the book and of each section
    first = True
    for i, p in enumerate(out):
        if p['heading']:
            first = True
            continue
        if p['fn']:
            continue
        if first:
            new, how = drop_cap(p['text'])
            if how:
                p['text'] = new
                c['drop caps restored'] += 1
                diag.setdefault('drop_caps', []).append((p['page'], how))
            elif re.match(r'^\W{0,2}[a-z]{0,2}\W*\s', p['text']) or re.match(r'^(?![AI]\s)[A-Z]{1,2}\s+[a-z]', p['text']):
                diag.setdefault('drop_caps_unresolved', []).append((p['page'], p['text'][:60]))
        first = False
    return out


# ============================================================================ book assembly

def build_book(cfg, pages, pageno, kjv, diag_all):
    global HEB_PAGES
    bid = cfg.get('id', cfg['book'])      # notes are numbered by this (BAR-0001, LJE-0001)
    lo, hi = cfg['leaves']
    bpages = [p for p in pages if lo <= p['leaf'] <= hi]
    # first leaf of the commentary, from the printed page in the volume's table of contents
    notes_from = min(p['leaf'] for p in bpages if pageno[p['leaf']] >= cfg['notes_page'])
    diag = {'head_lines': 0, 'kjv_lines': 0, 'margin_lines': 0, 'toc_lines': 0, 'maybe_dropped': [], 'maybe_kjv_leak': [],
            'unplaced': [], 'out_of_range': [], 'chapter_heading_mismatch': [], 'notes_from_leaf': notes_from}
    stream = layout(bpages, notes_from, diag)
    paras = paragraphs(stream)
    verses = kjv[cfg['book']]
    if cfg.get('chapters'):     # a work printed as part of a KJV book (the Epistle of Jeremy = Baruch 6)
        verses = {k: v for k, v in verses.items() if cfg['chapters'][0] <= k[0] <= cfg['chapters'][1]}
    counts = collections.Counter()
    for (c, v) in verses:
        counts[c] = max(counts[c], v)
    first_ch = min(c for c, _ in verses)
    intro_raw, entries = segment(paras, counts, first_ch, pageno, diag)
    M = Matcher(verses)
    entries = recover(entries, counts, M)
    review_pre = []
    if cfg.get('key_by_lemma'):
        # no verse numbers in the text: find each note's phrase in the KJV, reading forward
        order = sorted(verses)
        pos = 0
        for e in entries:
            if e['kind'] != 'note' or e['explicit']:
                continue
            hit = None
            if e['lemma']:
                for k in order[pos:] + order[:pos]:
                    if M.level(e['lemma'], k) in ('exact', 'fuzzy'):
                        hit = k
                        break
            if hit:
                pos = order.index(hit)
                e['chapter'], e['verses'] = hit[0], [hit[1]]
                e['flags'] = [f for f in e['flags'] if f not in ('verse-unknown', 'verse-inherited')] + ['verse-from-phrase']
            elif e['lemma'] or e['kind'] == 'note':
                e['chapter'], e['verses'] = order[pos][0], [order[pos][1]]
                e['flags'] = [f for f in e['flags'] if f != 'verse-unknown'] + (['verse-inherited'] if 'verse-inherited' not in e['flags'] else [])
    for rx, why in cfg.get('drop', []):
        for e in [e for e in entries if e['paragraphs'] and re.search(rx, e['paragraphs'][0])]:
            entries.remove(e)
            review_pre.append([bid, '', str(e['pages'][0]), '', 'dropped-not-commentary:' + why, e['paragraphs'][0][:90]])
    if cfg.get('prologue'):
        # notes before chapter 1's heading and its first numbered note are on the Prologue
        for e in entries:
            if e['chapter'] != first_ch or e['explicit'] or not e.get('pre_heading'):
                break
            e['prologue'] = True
            e['verses'] = []
            e['flags'] = [f for f in e['flags'] if f not in ('verse-unknown', 'chapter-level')]

    # ---- introduction: sections
    intro_raw = repair_intro(intro_raw, diag)
    sections, intro_review = [], []
    for p in intro_raw:
        if p['heading'] and not p['fn']:
            sections.append({'heading': clean_heading(p['text']), 'paragraphs': [], 'footnotes': [], 'page': p['page']})
            continue
        if not sections:
            sections.append({'heading': None, 'paragraphs': [], 'footnotes': [], 'page': p['page']})
        st_ = collections.Counter()
        HEB_PAGES = {p['page'], p['page'] + 1}     # a paragraph may run onto the next page
        txt = cleanup(p['text'], st_)
        probs = [k for k in ('greek replaced', 'hebrew replaced', 'uncertain', 'garbled text', 'garbled refs') if st_[k]]
        if probs:
            intro_review.append([bid, f"{bid}-intro", str(p['page']), '', 'intro:' + ','.join(x.replace(' ', '-') for x in probs), txt[:90]])
        (sections[-1]['footnotes'] if p['fn'] else sections[-1]['paragraphs']).append(txt)
        if not p['fn'] and re.match(r'^(\d{1,2}|[*†‡])\s+[A-Z‘“(]', txt) and not re.match(r'^\*\s\*', txt):
            intro_review.append([bid, f"{bid}-intro", str(p['page']), '', 'intro:possible-footnote-in-text', txt[:90]])
        for k in ('greek replaced', 'hebrew replaced'):
            diag_all[bid][k] += st_[k]

    for heading, rx in cfg.get('missing_headings', []):     # a heading the OCR ran into the text
        for k, sec in enumerate(sections):
            j = next((j for j, t in enumerate(sec['paragraphs']) if re.search(rx, t)), None)
            if j is not None:
                rest = [re.sub(rx, '', sec['paragraphs'][j], count=1)] + sec['paragraphs'][j + 1:]
                sections.insert(k + 1, {'heading': heading, 'paragraphs': rest, 'footnotes': [], 'page': sec['page']})
                sec['paragraphs'] = sec['paragraphs'][:j]
                intro_review.append([bid, f"{bid}-intro", '', '', 'intro:heading-restored', heading])
                break
        else:
            raise SystemExit(f'{bid}: no paragraph for the missing heading {heading!r}')

    # ---- notes
    stats = collections.Counter()
    lemma_res = collections.Counter()
    notes_out, addl_out, review = [], [], review_pre  # review rows
    ocr = collections.Counter()
    nnote = nadd = 0
    covered = set()
    section_title = None
    seen_inferred = set()
    kept = []
    for i, e in enumerate(entries):       # "ADDITIONAL NOTES ON VERSES ..." headers title their sub-notes
        if e['kind'] != 'additional':
            section_title = None
            kept.append(e)
            continue
        if e.get('title'):
            section_title = e['title']
            nxt = entries[i + 1] if i + 1 < len(entries) else None
            if not e['paragraphs'] and nxt is not None and nxt['kind'] == 'additional' and not nxt.get('title'):
                continue
        elif section_title:
            e['title'] = section_title
        kept.append(e)
    entries = kept
    for e in entries:
        if not any(x.strip() for x in e['paragraphs'] + e['footnotes']):
            review.append([bid, '', str(e['pages'][0]), str(e['chapter']), 'dropped-empty-note', (e['lemma'] or '')[:90]])
            continue
        s = collections.Counter()
        HEB_PAGES = set(e['pages'])
        paras_clean = [cleanup(x, s) for x in e['paragraphs']]
        foot_clean = [cleanup(x, s) for x in e['footnotes']]
        lemma = None
        if e['lemma']:
            lemma = re.sub(r'\s+(4\d{0,2}|\d{2,3})\s?\.{0,2}$|\s\S{0,2}[°\'’]c\.$', lambda m: ' &c.' if 'c.' in m.group(0) else '',
                           cleanup(e['lemma'], collections.Counter())).strip()
        stats.update(s)
        flags = list(e['flags'])
        if s['greek replaced']:
            flags.append('greek-replaced')
        if s['hebrew replaced']:
            flags.append('hebrew-replaced')
        if s['uncertain']:
            flags.append('uncertain-word')
        if s['garbled refs'] or s['roman bad']:
            flags.append('garbled-reference')
        if s['garbled text']:
            flags.append('garbled-text')
        vs = e['verses'] if not e.get('star') else []
        ch = e['chapter']
        kjvref = [ch, vs[0], ch, vs[-1]] if vs else [ch, None, ch, None]
        fragment = [ch, e['verses'][0], ch, e['verses'][-1]] if e.get('star') else None
        if vs and vs != list(range(vs[0], vs[-1] + 1)):
            flags.append('verse-list:' + ','.join(map(str, vs)))
        if e['kind'] == 'chapter-note' and not e.get('prologue'):
            flags.append('chapter-level')
        # lemma cross-check
        res = None
        if e['lemma'] and vs:
            keyed = [(ch, v) for v in vs]
            lv = [M.level(e['lemma'], k) for k in keyed]
            if 'exact' in lv:
                res = 'exact'
            elif 'fuzzy' in lv:
                res = 'fuzzy'; flags.append('lemma-fuzzy')
            else:
                near = None
                for d in (1, -1, 2, -2, 3, -3):
                    for k in keyed:
                        if M.level(e['lemma'], (k[0], k[1] + d)):
                            near = (k[0], k[1] + d); break
                    if near:
                        break
                if near:
                    res = 'neighbour'; flags.append(f'lemma-in-neighbour:{near[0]}:{near[1]}')
                else:
                    res = 'not-found'; flags.append('lemma-not-found')
            lemma_res[res] += 1
        elif e['kind'] == 'note':
            lemma_res['no-lemma'] += 1
        for x in paras_clean:
            toks, mask = latin_mask(x)
            for t, lat in zip(toks, mask):
                c = tok_class(t)
                ocr['latin' if lat and c in ('junk', 'eng', 'cap') else c] += 1
        page = e['pages'][0]
        if e['kind'] == 'additional':
            nadd += 1
            oid = f"{bid}-A{nadd:03d}"
            addl_out.append({'id': oid, 'title': clean_heading(e['title']) if e.get('title') else None,
                             'kjv': kjvref if (vs or ch) else None, 'lemma': lemma, 'paragraphs': paras_clean + foot_clean, 'page': page, 'flags': flags})
        else:
            nnote += 1
            oid = f"{bid}-{nnote:04d}"
            for v in vs:
                covered.add((ch, v))
            rec = {'id': oid, 'kjv': kjvref, 'lemma': lemma, 'paragraphs': paras_clean + foot_clean, 'page': page, 'flags': flags}
            if fragment:
                rec['fragment'] = fragment      # 2 Esdras 7:36*-105* as printed (not in the KJV)
            if e.get('prologue'):
                rec['prologue'] = True          # Sirach: on the translator's Prologue (before 1:1)
                rec['kjv'] = None
            notes_out.append(rec)
        for f in flags:
            if f.startswith(('verse-inherited', 'verse-list', 'lemma-fuzzy')):
                continue
            if f.startswith('chapter-inferred'):
                if f in seen_inferred:
                    continue
                seen_inferred.add(f)
            snippet = (lemma or (paras_clean[0] if paras_clean else ''))[:90]
            review.append([bid, oid, str(page), f"{kjvref[0]}:{kjvref[1]}" if kjvref[1] else str(kjvref[0]), f, snippet])
    review.extend(intro_review)
    for pg_, how in diag.get('drop_caps', []):
        review.append([bid, f"{bid}-intro", str(pg_), '', f'intro:drop-cap-restored:{how}', ''])
    for pg_, txt in diag.get('drop_caps_unresolved', []):
        review.append([bid, f"{bid}-intro", str(pg_), '', 'intro:possible-lost-drop-cap', txt])
    for leaf, text in diag['maybe_dropped']:
        review.append([bid, '', str(pageno[leaf]), '', 'possible-dropped-line', text[:90]])
    for leaf, text in diag['maybe_kjv_leak']:
        review.append([bid, '', str(pageno[leaf]), '', 'possible-kjv-text-in-notes', text[:90]])
    for u in diag['unplaced']:
        review.append([bid, '', str(u['page']), '', 'unplaced-text:' + u['why'], u['text'][:90]])
    for u in diag['out_of_range']:
        review.append([bid, '', str(u['page']), str(u['ch']), f"verse-number-out-of-range:{u['raw']}", u['text'][:90]])
    for u in diag['chapter_heading_mismatch']:
        review.append([bid, '', str(u['page']), str(u['used']), f"chapter-heading-read-as:{u['parsed']}", u['heading'][:90]])

    total_verses = len(verses)
    covered_n = len(covered & set(verses))
    lemmas = sum(v for k, v in lemma_res.items() if k != 'no-lemma')
    eng_like = ocr['eng'] + ocr['cap'] + ocr['junk']
    metrics = {
        'pages': [pageno[lo], pageno[hi]], 'intro_pages': [pageno[lo], pageno[notes_from] - 1], 'notes_pages': [pageno[notes_from], pageno[hi]],
        'notes': len(notes_out), 'additional_notes': len(addl_out),
        'notes_with_lemma': sum(1 for n in notes_out if n['lemma']),
        'kjv_verses': total_verses, 'verses_covered': covered_n, 'verse_coverage': round(covered_n / total_verses, 3),
        'lemma_check': dict(sorted(lemma_res.items())),
        'lemma_keyed_rate': round((lemma_res['exact'] + lemma_res['fuzzy']) / lemmas, 3) if lemmas else None,
        'verse_recovered': sum(1 for n in notes_out for f in n['flags'] if f.startswith('verse-recovered')),
        'verse_rekeyed': sum(1 for n in notes_out for f in n['flags'] if f.startswith('verse-rekeyed')),
        'verse_number_ocr_corrected': sum(1 for n in notes_out for f in n['flags'] if f.startswith('verse-number-ocr')),
        'out_of_range_numbers': len(diag['out_of_range']), 'unplaced_paragraphs': len(diag['unplaced']),
        'chapter_heading_mismatch': len(diag['chapter_heading_mismatch']),
        'notes_with_greek_marker': sum(1 for n in notes_out if 'greek-replaced' in n['flags']),
        'notes_with_hebrew_marker': sum(1 for n in notes_out if 'hebrew-replaced' in n['flags']),
        'notes_with_uncertain_word': sum(1 for n in notes_out if 'uncertain-word' in n['flags']),
        'greek_marker_rate': round(sum(1 for n in notes_out if 'greek-replaced' in n['flags']) / max(1, len(notes_out)), 3),
        'greek_spans_kept': stats['greek kept'], 'greek_spans_replaced': stats['greek replaced'], 'hebrew_spans_replaced': stats['hebrew replaced'],
        'reference_numerals': {'ok': stats['roman ok'], 'auto_fixed': stats['roman fixed'], 'still_bad': stats['roman bad']},
        'ocr_nondictionary_rate_english': round(ocr['junk'] / eng_like, 4) if eng_like else None,
        'tokens': dict(sorted(ocr.items())),
        'intro_repairs': dict(sorted(diag.get('intro_repairs', {}).items())),
        'intro': {'sections': len(sections), 'paragraphs': sum(len(s['paragraphs']) for s in sections),
                  'footnotes': sum(len(s['footnotes']) for s in sections),
                  'words': sum(len(x.split()) for s in sections for x in s['paragraphs'])},
        'notes_words': sum(len(x.split()) for n in notes_out + addl_out for x in n['paragraphs']),
        'layout': {k: diag[k] for k in ('head_lines', 'kjv_lines', 'margin_lines', 'toc_lines', 'notes_from_leaf')},
        'chapter_headings': diag.get('chapter_headings', []),
        'review_items': len(review),
    }
    book = {'book': cfg['book'], **({'id': bid, 'first': [first_ch, 1]} if bid != cfg['book'] else {}), 'title': cfg['title'], 'contributor': cfg['contributor'], 'pages': [pageno[lo], pageno[hi]],
            'introduction': [{'heading': s['heading'], 'paragraphs': s['paragraphs'], 'footnotes': s['footnotes']} for s in sections],
            'notes': notes_out, 'additional_notes': addl_out}
    return book, metrics, review


def use_volume2():
    global ARCHIVE_ID, IA, BOOKS, LEAF_FIRST, LEAF_LAST, PINNED, OCR, PAGE_OFFSET
    ARCHIVE_ID = VOLUME2['archive_id']
    IA = f'https://archive.org/download/{ARCHIVE_ID}/{ARCHIVE_ID}'
    BOOKS = VOLUME2['books']
    LEAF_FIRST, LEAF_LAST = VOLUME2['leaves']
    PINNED = dict(VOLUME2['pinned'], **{k: v for k, v in PINNED.items() if k == 'eng-kjv_usfm.zip'})
    OCR, PAGE_OFFSET = 'tesseract', VOLUME2['page_offset']


def load_tesseract_pages(path):
    p = HocrParser()
    p.feed(open(path, encoding='utf-8').read())
    p.close()
    for pg in p.pages:
        for ln in pg['lines']:
            ln['text'] = ' '.join(w['text'] for w in ln['words'])
    return [pg for pg in p.pages if LEAF_FIRST <= pg['leaf'] <= LEAF_LAST]


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    ap.add_argument('--volume', type=int, choices=(1, 2), default=1)
    ap.add_argument('--cache', default=os.path.join(root, 'data', 'cache', 'wace'))
    ap.add_argument('--out')
    ap.add_argument('--lxx-morph', default=os.path.join(root, 'data', 'cache', 'qf-lxx-morph'))
    ap.add_argument('--words', default='/usr/share/dict/words')
    ap.add_argument('--review')
    ap.add_argument('--metrics')
    ap.add_argument('--books')
    a = ap.parse_args()
    if a.volume == 2:
        use_volume2()
    vol = f'vol{a.volume}'
    a.out = a.out or os.path.join(root, 'pipeline', 'wace', f'wace_{vol}.json')
    a.review = a.review or os.path.join(root, 'pipeline', 'wace', f'review_{vol}.tsv')
    a.metrics = a.metrics or os.path.join(root, 'pipeline', 'wace', f'metrics_{vol}.json')
    a.books = a.books or ','.join(b.get('id', b['book']) for b in BOOKS)
    os.makedirs(a.cache, exist_ok=True)
    outdir = os.path.dirname(os.path.abspath(a.out))
    review_path = a.review or os.path.join(outdir, 'review.tsv')
    metrics_path = a.metrics or os.path.join(outdir, 'metrics.json')

    files = []
    if OCR == 'archive':
        pi = fetch(IA + '_hocr_pageindex.json.gz', os.path.join(a.cache, f'{ARCHIVE_ID}_hocr_pageindex.json.gz'))
        files.append(pi)
        index = json.loads(gzip.decompress(open(os.path.join(a.cache, pi['name']), 'rb').read()))
        rng = (index[LEAF_FIRST][2], index[LEAF_LAST][3] - 1)
        hf = fetch(IA + '_hocr.html', os.path.join(a.cache, f'{ARCHIVE_ID}_hocr.leaves{LEAF_FIRST}-{LEAF_LAST}.html'), rng)
        hf.update({'range': [rng[0], rng[1]], 'slice_of': HOCR_FULL})
    else:
        name = f'{ARCHIVE_ID}_tess.leaves{LEAF_FIRST}-{LEAF_LAST}.hocr'
        path = os.path.join(a.cache, name)
        if not os.path.exists(path):
            raise SystemExit(f'{path} is missing: make it with pipeline/ocr_wace.py')
        hf = {'name': name, 'bytes': os.path.getsize(path), 'sha256': sha256_file(path),
              'role': 'OCR of the page images by pipeline/ocr_wace.py (Tesseract, English + Ancient Greek)'}
        if PINNED.get(name) and PINNED[name] != hf['sha256']:
            raise SystemExit(f"{name}: sha256 {hf['sha256']} does not match pinned {PINNED[name]}")
    files.append(hf)
    kz = fetch(KJV_URL, os.path.join(a.cache, 'eng-kjv_usfm.zip'))
    files.append(kz)
    # local inputs
    WORDS.update(w.strip().lower() for w in open(a.words, encoding='utf-8', errors='replace'))
    files.append({'name': os.path.basename(a.words), 'bytes': os.path.getsize(a.words), 'sha256': sha256_file(a.words), 'role': 'word list (local)'})
    h = hashlib.sha256()
    for fn in sorted(os.listdir(a.lxx_morph)):
        if fn.endswith('.txt'):
            data = open(os.path.join(a.lxx_morph, fn), 'rb').read()
            h.update(fn.encode() + b'\0' + data)
            for line in data.decode('utf-8').splitlines():
                parts = line.split()
                if len(parts) > 4:
                    GVOCAB.add(strip_acc(parts[4]))
                    if len(parts) > 7:
                        GVOCAB.add(strip_acc(parts[-3]))
    files.append({'name': 'qf-lxx-morph/*.txt', 'sha256': h.hexdigest(), 'role': 'Greek form list (local, project data/cache)'})

    parsed = os.path.join(a.cache, f"parsed-{hf['sha256'][:16]}.json")      # derived; safe to delete
    if os.path.exists(parsed):
        pages = json.load(open(parsed, encoding='utf-8'))
    else:
        pages = load_pages(os.path.join(a.cache, hf['name']), index, rng[0]) if OCR == 'archive' \
            else load_tesseract_pages(os.path.join(a.cache, hf['name']))
        with open(parsed, 'w', encoding='utf-8') as f:
            json.dump(pages, f, ensure_ascii=False)
    pageno = page_numbers(pages)
    for pg in pages:
        for l in pg['lines']:
            for w in re.findall(r'[A-Za-z]{3,}', l['text']):
                CORPUS_FREQ[w.lower()] += 1
            ws = re.findall(r'[A-Za-z]+', l['text'].lower())
            for a_, b_ in zip(ws, ws[1:]):
                CORPUS_BIGRAM[(a_, b_)] += 1
    hname = f'{ARCHIVE_ID}_heb.leaves{LEAF_FIRST}-{LEAF_LAST}.tsv'
    hpath = os.path.join(a.cache, hname)
    if not os.path.exists(hpath):
        raise SystemExit(f'{hpath} is missing: make it with pipeline/ocr_wace.py --volume {a.volume}')
    hfile = {'name': hname, 'bytes': os.path.getsize(hpath), 'sha256': sha256_file(hpath),
             'role': 'Hebrew read at the places of the OCR\'s non-English words by pipeline/ocr_wace.py (Tesseract, English + Hebrew)'}
    if PINNED.get(hname) and PINNED[hname] != hfile['sha256']:
        raise SystemExit(f"{hname}: sha256 {hfile['sha256']} does not match pinned {PINNED[hname]}")
    files.append(hfile)
    HEBREW.update(load_hebrew(hpath, pageno))
    kjv = load_kjv(os.path.join(a.cache, kz['name']))
    wanted = a.books.split(',')
    books, metrics, review = [], {}, []
    diag_all = collections.defaultdict(collections.Counter)
    for cfg in BOOKS:
        if cfg.get('id', cfg['book']) not in wanted:
            continue
        b, m, r = build_book(cfg, pages, pageno, kjv, diag_all)
        bid = cfg.get('id', cfg['book'])
        m['intro_markers'] = dict(sorted(diag_all[bid].items()))
        books.append(b); metrics[bid] = m; review.extend(r)
    out = {'source': {'archive_id': ARCHIVE_ID, 'files': files,
                      'pages': f'{pageno[LEAF_FIRST]}-{pageno[LEAF_LAST]} (scan leaves {LEAF_FIRST}-{LEAF_LAST})',
                      'work': VOLUME2['work'] if a.volume == 2 else "The Holy Bible according to the Authorized Version (A.D. 1611) ... Apocrypha, ed. Henry Wace, vol. 1 (London: John Murray, 1888)",
                      'versification': 'King James Apocrypha, as printed (not converted)'},
           'books': books}
    with open(a.out, 'w', encoding='utf-8') as f:
        json.dump(out, f, ensure_ascii=False, indent=1)
        f.write('\n')
    with open(review_path, 'w', encoding='utf-8') as f:
        f.write('book\tnote_id\tpage\tkjv\tproblem\tdetail\n')
        for row in review:
            f.write('\t'.join(c.replace('\t', ' ').replace('\n', ' ') for c in row) + '\n')
    with open(metrics_path, 'w', encoding='utf-8') as f:
        json.dump(metrics, f, ensure_ascii=False, indent=1)
        f.write('\n')
    for f_ in files:
        print(f"{f_['name']}: {f_.get('bytes', '')} bytes sha256 {f_['sha256']}", file=sys.stderr)
    for k, m in metrics.items():
        print(k, json.dumps({x: m[x] for x in ('notes', 'additional_notes', 'verses_covered', 'kjv_verses', 'lemma_check', 'greek_marker_rate', 'review_items')}, ensure_ascii=False), file=sys.stderr)


if __name__ == '__main__':
    main()
