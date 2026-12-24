"""Build the reading edition: the same translation as continuous dialogue.

The publication edition splits the English at every Stephanus milestone, with
dashes and "(continuing)" labels. This script rejoins it. translations/*.md are
read, never written. Everything that is not a mechanical rejoin is listed in
SEAM, REPAIRS or RELABEL below, and verify() fails if any other word changes.

Output: reading/phaedo-reading.epub (+ .kepub.epub and .azw3).
"""
from __future__ import annotations
import difflib, html, re, subprocess, sys, uuid, zipfile
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "reading"
PARA_WORDS = 130

# Punctuation where a cut sentence is rejoined; default is a plain space.
SEAM = {}
for refs, p in {
    "58b 59e 60a 60c 61d 64b 64e 65b 66e 69e 70b 71b 71d 72b 74d 74e 75d 76b 76e 77e 78e 80a "
    "80d 81a 81e 82b 84b 86a 86b 86d 87a 87d 87e 88d 90a 91b 91c 92c 93a 94b 94d 97c 99d 100e "
    "101e 102a 102b 102d 104a 104b 105a 105b 106c 107b 109c 110a 110d 111d 111e 112d 113c "
    "114a 114c 115a 115c 115e 116d 117d": ",",
    "59b 60d 60e 70c 81c 82a 90c 93b 101b 101d 114e": "—",
    "69a 77a 78d 109e 117a 117e": ":",
    "77b 110b 115d": ";",
    "111c 112c": ".",
}.items():
    for r in refs.split(): SEAM[r] = p

# Words the cut had left ungrammatical (section, old, new); Greek checked for each.
REPAIRS = []
# Wrong or misleading speaker labels (section, old, new).
RELABEL = []
NOTE = re.compile(r"^(\*Text note:\*|The Greek text marks)|\s*\[The source marks[^\]]*\]")

CHAPTERS = [  # (section, opening words of the chapter, title)
    ("57a", "Phaedo, were you there", "The Prison"),
    ("61c", "What a message", "Why a Philosopher Welcomes Death"),
    ("69e", "After Socrates had said", "Life from Death"),
    ("72e", "And indeed, Socrates", "Learning as Recollection"),
    ("78a", "Where, then, Socrates", "The Soul and the Unseen"),
    ("84c", "After Socrates had said", "The Lyre and the Cloak"),
    ("88c", "We all felt", "The Danger of Hating Argument"),
    ("91e", "Then do you reject", "The Soul Is Not a Harmony"),
    ("95a", "Well then", "The Search for Causes"),
    ("102a", "As I recall", "The Final Argument"),
    ("107c", "But, gentlemen", "The Journey of the Soul"),
    ("115b", "All right, Socrates", "The Death of Socrates"),
]


def mark(r): return f"\u27e6{r}\u27e7"
MARK = re.compile("\u27e6(\\d+[a-e])\u27e7")


def sections():
    """(ref, [paragraphs]) with working notes removed and no other change."""
    for path in sorted((ROOT / "translations").glob("batch-*.md")):
        body = re.split(r"(?m)^## ", path.read_text(encoding="utf-8"))[0]
        g = re.split(r"(?m)^### (\d+[a-e])\s*$", body)
        for ref, c in zip(g[1::2], g[2::2]):
            ps = [p.strip() for p in re.split(r"\n\s*\n", c.strip()) if p.strip()]
            ps = [NOTE.sub("", p) if p.count("[The source") else p for p in ps if not re.match(NOTE.pattern.split(")|")[0] + ")", p)]
            yield ref, ps


def corrected():
    todo = {id(x): x for x in REPAIRS + RELABEL}
    for ref, ps in sections():
        t = "\n\n".join(ps)
        for k, (r, a, b) in list(todo.items()):
            if r == ref:
                assert t.count(a) == 1, (r, a, t.count(a)); t = t.replace(a, b); del todo[k]
        t = re.sub(r"[ \u00a0\u202f]+", " ", t).replace("'", "’")
        # “ ‘whole speech’” : a stray second pair of quotation marks
        ps = [re.sub(r"^((?:\*\*.+?\*\*\s*)?)“ ‘(.*)’”$",
                     lambda m: m[1] + "“" + m[2].replace("“", "‘").replace("”", "’") + "”", p, flags=re.S)
              for p in t.split("\n\n")]
        yield ref, ps
    assert not todo, todo.values()


def parse(p):
    m = re.match(r"\*\*(.+?):\*\*\s*", p)
    if not m: return None, False, p
    return re.sub(r"\s*\(.*\)", "", m[1]), "continuing" in m[1], p[m.end():]


def ends(t):
    m = re.search("[”’]*$", t); return t[:m.start()], t[m.start():]


def starts(t):
    m = re.match("[“‘]*", t); return m[0], t[m.end():]


def special(ref, ps, out):
    """Sections whose nesting of voices needs setting by hand. True if handled."""
    last = out[-1]
    if ref == "94d":      # Homer, Odyssey 20.17-18
        intro, verse = parse(ps[0])[2].strip("“”‘’").lstrip("—").split(" ‘")
        last["paras"][-1] = ends(last["paras"][-1])[0].rstrip("—") + SEAM[ref] + " " + mark(ref) + intro
        last["paras"].append("V|" + verse.rstrip("—") + ":")
        assert len(ps) == 1; return True
    if ref == "94e":
        last["paras"].append("V|" + mark(ref) + parse(ps[0])[2].strip("“”‘’—"))
        last["paras"].append(parse(ps[1])[2])
        for p in ps[2:]: out.append(dict(who=parse(p)[0], paras=[parse(p)[2]]))
        return True
    return False


def stitch():
    out = []
    for ref, ps in corrected():
        if out and special(ref, ps, out): continue
        for i, p in enumerate(ps):
            who, cont, text = parse(p)
            m = "" if i else mark(ref)
            if not out: out.append(dict(who=who, paras=[m + text])); continue
            prev = out[-1]
            if who in ("Phaedo", "Socrates") and text.startswith("“‘") and "89b" <= ref <= "90e":
                who = None                                       # reported exchange, not a new turn
            if who is None and ref in ("70c", "72c", "91b", "91c", "114c", "114d") and text.startswith("“"):
                who = "Socrates"                                 # second paragraph of one speech
            # Batch 4 leaves the turns of Socrates and Simmias unlabelled.
            if who is None and "73b" <= ref <= "76e" and prev["who"] and not re.search(r"” (said|Socrates said)|interrupted", text):
                who = "Simmias" if prev["who"] == "Socrates" else "Socrates"
            a, tail = ends(prev["paras"][-1]); head, b = starts(text)
            if ref == "89c" and not i:                           # one speech of Socrates
                prev["paras"][-1] = a + " " + m + b; continue
            dash = not i and a.endswith("—") and (b.startswith("—") or ref in SEAM)
            if dash:
                sep = SEAM.get(ref, "")
                b = b.lstrip("—").lstrip()
                keep = tail[:max(0, len(tail) - len(head))] if head else ""
                prev["paras"][-1] = a[:-1].rstrip() + keep + sep + ("" if sep == "—" else " ") + m + b
                continue
            same = who == prev["who"] and who is not None
            if same and ref == "103c":
                prev["paras"].append(head + m + b)              # new voice inside Phaedo's report
            elif same and not i and cont and len(MARK.sub("", a).split()) <= PARA_WORDS:
                k = len(tail) - len(head) if tail and head else len(tail)
                prev["paras"][-1] = a + tail[:max(0, k)] + " " + m + (b if head or not tail else b)
            elif same:
                prev["paras"][-1] = a + (tail[:max(0, len(tail) - len(head))] if head else tail)
                prev["paras"].append(head + m + b)
            else:
                out.append(dict(who=who, paras=[head + m + b]))
    return out


# --- quotation marks -------------------------------------------------------
POSSESSIVE = re.compile(r"(?:Simmias|Cebes|Aeschylus|Cadmus|Anaxagoras|Glaucus|Socrates|gods|others)$")


def promote(t):
    """Raise quotation marks one level once the outer pair is gone."""
    r, depth = [], 0
    for i, c in enumerate(t):
        if c == "‘": r.append("“"); depth += 1
        elif (c == "’" and depth and not t[i + 1:i + 2].isalpha()
              and not (POSSESSIVE.search(t[:i]) and re.match(" [a-z]", t[i + 1:]))):
            r.append("”"); depth -= 1
        elif c == "“": r.append("‘")
        elif c == "”": r.append("’")
        else: r.append(c)
    return "".join(r)


def unquote(who, paras):
    """A labelled speech needs no quotation marks unless narration interrupts it."""
    t = "\n".join(paras)
    v = MARK.sub("", t)
    if not v.startswith("“"): return paras
    body = v[1:]
    if body.endswith("”"): body = body[:-1]
    if re.search(r"”(?!\n“)", body.replace("”\n“", "\n")) and "‘" not in v[:3]: return paras
    out = []
    for p in paras:
        m = re.match(f"((?:{MARK.pattern})?)“", p)
        q = re.sub(f"^((?:{MARK.pattern})?)“", lambda k: k[1], p)
        q = re.sub("”$", "", q)
        out.append(promote(q).replace("\u27e7 ", "\u27e7").lstrip())
    return out


def book():
    o = stitch()
    for s in o:
        s["paras"] = [re.sub(f"^([“‘]+)({MARK.pattern})", r"\2\1", p) for p in s["paras"]]
        if s["who"]: s["paras"] = unquote(s["who"], s["paras"])
        elif s["paras"][0].lstrip("\u27e6\u27e70123456789abcde").startswith("“‘"): s["paras"] = unquote(None, s["paras"])
    return o


# --- check that only listed words changed ----------------------------------
def words(t): return re.findall(r"[A-Za-z0-9’'-]*[A-Za-z0-9]", MARK.sub(" ", t).replace("V|", " ").replace("'", "’").replace("*", " ").replace("—", " "))


def verify(o):
    src = words(" ".join(parse(p)[2] for _, ps in sections() for p in ps))
    new = words(" ".join(p for s in o for p in s["paras"]))
    diffs = [(" ".join(src[a:b]), " ".join(new[c:d])) for op, a, b, c, d in
             difflib.SequenceMatcher(None, src, new, autojunk=False).get_opcodes() if op != "equal"]
    refs = MARK.findall(" ".join(p for s in o for p in s["paras"]))
    assert refs == [r for r, _ in sections()], "section marks lost or out of order"
    return len(src), len(new), diffs


# --- ebook ------------------------------------------------------------------
CSS = """body{margin:0 4%;line-height:1.45;font-family:serif}
h1{font-size:1.5em;font-weight:normal;text-align:center;margin:2.5em 0 .2em;line-height:1.2}
.range{text-align:center;font-size:.8em;margin:0 0 2em;text-indent:0;color:#555}
p{margin:0 0 .55em;text-indent:0}
p.more{text-indent:1.3em}
.sp{font-variant:small-caps;font-weight:bold;letter-spacing:.02em}
.verse{margin:.5em 0 .5em 1.8em;font-style:italic}
.title{text-align:center;margin-top:25%}.title h1{font-size:2.6em;font-style:italic}.title p{text-align:center;margin:.6em 0}
.cover{text-align:center;margin:0;padding:0}.cover img{max-width:100%;height:auto}
.small{font-size:.9em}
"""


def tidy(t):
    t = html.escape(t, quote=False)
    t = re.sub(r"\*([^*]+)\*", r"<em>\1</em>", t)
    return MARK.sub(lambda m: f'<span epub:type="pagebreak" role="doc-pagebreak" id="s-{m[1]}" aria-label="{m[1]}"></span>', t)


def page(title, body):
    return ('<?xml version="1.0" encoding="utf-8"?>\n<!DOCTYPE html>\n<html xmlns="http://www.w3.org/1999/xhtml" '
            'xmlns:epub="http://www.idpf.org/2007/ops" lang="en" xml:lang="en"><head>'
            f'<title>{html.escape(title)}</title><link rel="stylesheet" type="text/css" href="style.css"/></head><body>{body}</body></html>')


def chapters(o):
    todo, res, ref = list(CHAPTERS), [], None
    for s in o:
        here = MARK.match(s["paras"][0]); here = here[1] if here else ref
        plain = MARK.sub("", s["paras"][0]).lstrip("“")
        if todo and here == todo[0][0] and plain.startswith(todo[0][1]):
            res.append(dict(title=todo.pop(0)[2], start=here, end=here, turns=[]))
        res[-1]["turns"].append(s)
        for m in MARK.findall(" ".join(s["paras"])): ref = m
        res[-1]["end"] = ref
    assert not todo, todo
    return res


def cover(path):
    from PIL import Image, ImageDraw, ImageFont
    im = Image.new("RGB", (1200, 1800), "#e9eee8"); d = ImageDraw.Draw(im)
    d.rectangle((60, 60, 1140, 1740), outline="#315b49", width=3)
    f = "C:/Windows/Fonts/"
    for y, t, font, size, col in ((420, "PLATO", "georgia.ttf", 64, "#315b49"), (640, "Phaedo", "georgiai.ttf", 230, "#202923"),
                                  (1010, "A New Translation", "georgia.ttf", 60, "#46534a"), (1480, "Reading Edition", "georgia.ttf", 50, "#315b49")):
        d.text((600, y), t, font=ImageFont.truetype(f + font, size), fill=col, anchor="ma")
    im.save(path, quality=90)


def main():
    o = book(); a, b, diffs = verify(o)
    allowed = 0
    assert len(diffs) == allowed, diffs
    OUT.mkdir(exist_ok=True); cover(OUT / "cover.jpg")
    chs = chapters(o)
    files = {"style.css": CSS, "cover.xhtml": page("Cover", '<div class="cover"><img src="cover.jpg" alt="Phaedo, by Plato: a new translation, reading edition"/></div>'),
             "title.xhtml": page("Phaedo", '<div class="title"><p>Plato</p><h1>Phaedo</h1><p>A New Translation</p><p>Reading Edition</p></div>')}
    files["about.xhtml"] = page("About This Edition", """<h1>About This Edition</h1>
<p>This is the 2026 translation of the <em>Phaedo</em> set for continuous reading. The reference edition divides the text at every Stephanus number. Here those divisions are removed, and the sentences and speeches they interrupted run on. The chapters and their titles are additions for convenience; Plato’s text has none.</p>
<p>The Stephanus range of each chapter stands under its title. The individual numbers are kept as invisible page markers, which some reading apps can use for navigation.</p>
<p>Names at the head of a speech show who is talking. Socrates’ last conversation is reported throughout by Phaedo, who is telling it to Echecrates, so narrative between the speeches is his.</p>
<h1>The Speakers</h1>
<p><span class="sp">Phaedo</span>, the narrator<br/><span class="sp">Echecrates</span>, who hears the story<br/><span class="sp">Socrates</span><br/><span class="sp">Simmias</span> and <span class="sp">Cebes</span>, of Thebes<br/><span class="sp">Crito</span><br/><span class="sp">The attendant</span> of the prison<br/><span class="sp">The man with the poison</span></p>""")
    where = {}
    for n, c in enumerate(chs, 1):
        fn = f"ch{n:02}.xhtml"
        h = [f'<h1>{html.escape(c["title"])}</h1><p class="range">{c["start"]}–{c["end"]}</p>']
        for s in c["turns"]:
            for i, p in enumerate(s["paras"]):
                if p.startswith("V|"): h.append(f'<p class="verse">{tidy(p[2:])}</p>')
                elif i == 0 and s["who"]: h.append(f'<p><span class="sp">{s["who"]}:</span> {tidy(p)}</p>')
                else: h.append(f'<p class="more">{tidy(p)}</p>' if i else f"<p>{tidy(p)}</p>")
            for m in MARK.findall(" ".join(s["paras"])): where[m] = fn
        files[fn] = page(c["title"], "\n".join(h)); c["fn"] = fn
    files["colophon.xhtml"] = page("Colophon", """<h1>Colophon</h1>
<p class="small">Translated from the Greek text of John Burnet, <em>Platonis Opera</em>, vol. 1 (Oxford Classical Texts), as represented in the Perseus Digital Library. Translation project, 2026.</p>
<p class="small">The reference edition, with every Stephanus number, is at spinchange.com/phaedo.</p>""")
    order = ["cover", "title", "about"] + [c["fn"][:-6] for c in chs] + ["colophon"]
    li = "".join(f'<li><a href="{c["fn"]}">{html.escape(c["title"])}</a></li>' for c in chs)
    pl = "".join(f'<li><a href="{f}#s-{r}">{r}</a></li>' for r, f in where.items())
    files["nav.xhtml"] = page("Contents", f'<nav epub:type="toc" id="toc"><h1>Contents</h1><ol><li><a href="about.xhtml">About This Edition</a></li>{li}<li><a href="colophon.xhtml">Colophon</a></li></ol></nav><nav epub:type="page-list" hidden="hidden"><h1>Stephanus numbers</h1><ol>{pl}</ol></nav>')
    now = datetime.now(timezone.utc)
    ident = "urn:uuid:" + str(uuid.uuid5(uuid.NAMESPACE_URL, "phaedo-new-translation-2026-reading"))
    items = "".join(f'<item id="{x}" href="{x}.xhtml" media-type="application/xhtml+xml"/>' for x in order)
    files["content.opf"] = f"""<?xml version="1.0" encoding="utf-8"?>
<package xmlns="http://www.idpf.org/2007/opf" version="3.0" unique-identifier="id" xml:lang="en"><metadata xmlns:dc="http://purl.org/dc/elements/1.1/"><dc:identifier id="id">{ident}</dc:identifier><dc:title>Phaedo: Reading Edition</dc:title><dc:creator>Plato</dc:creator><dc:language>en</dc:language><dc:date>2026</dc:date><dc:description>A modern-English translation of Plato’s Phaedo, set as continuous dialogue.</dc:description><meta property="dcterms:modified">{now:%Y-%m-%dT%H:%M:%SZ}</meta><meta name="cover" content="cover-img"/></metadata><manifest><item id="nav" href="nav.xhtml" media-type="application/xhtml+xml" properties="nav"/><item id="css" href="style.css" media-type="text/css"/><item id="cover-img" href="cover.jpg" media-type="image/jpeg" properties="cover-image"/>{items}</manifest><spine>{"".join(f'<itemref idref="{x}"/>' for x in order)}</spine></package>"""
    epub = OUT / "phaedo-reading.epub"
    with zipfile.ZipFile(epub, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("mimetype", "application/epub+zip", compress_type=zipfile.ZIP_STORED)
        z.writestr("META-INF/container.xml", '<?xml version="1.0"?><container version="1.0" xmlns="urn:oasis:names:tc:opendocument:xmlns:container"><rootfiles><rootfile full-path="EPUB/content.opf" media-type="application/oebps-package+xml"/></rootfiles></container>')
        for n, d in files.items(): z.writestr("EPUB/" + n, d)
        z.write(OUT / "cover.jpg", "EPUB/cover.jpg")
    subprocess.run(["kepubify", "-o", str(OUT / "phaedo-reading.kepub.epub"), str(epub)], check=True, capture_output=True)
    subprocess.run(["ebook-convert", str(epub), str(OUT / "phaedo-reading.azw3")], check=True, capture_output=True)
    print(f"{a} words in, {b} out; {len(diffs)} listed repairs; {len(where)} section marks; {len(chs)} chapters")
    for c in chs: print(f'  {c["start"]}-{c["end"]}  {c["title"]}')


if __name__ == "__main__":
    main()
