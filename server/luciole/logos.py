"""Logos de chaînes : fond retiré, rognés, posés sur un carré transparent de taille fixe.

Les fournisseurs livrent des logos de toutes les formes : PNG transparents, JPEG avec
un fond noir incrusté, images très larges ou presque carrées, avec ou sans marges.
Pour qu'ils aient tous la même présence à l'écran :

1. si l'image a déjà de la transparence, on la garde telle quelle ;
2. sinon, si le bord de l'image est d'une couleur sombre et uniforme, ce fond est retiré
   par remplissage depuis les bords : le noir à l'intérieur du logo (lettres, contours
   fermés) n'est pas touché, et les bords adoucis sont « démêlés » du fond ;
3. l'image est rognée au plus près de ce qui reste visible ;
4. elle est réduite pour occuper une surface comparable d'un logo à l'autre, centrée
   dans un carré transparent ;
5. un logo presque entièrement sombre recevrait un fond invisible sur l'interface :
   il est posé sur une plaque claire arrondie.

Ce traitement réussit sur la grande majorité des logos. Les ratés se corrigent à la main
depuis la page web (éditeur de logos), ce qui reste la bonne réponse aux cas tordus.
"""
from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageStat

VERSION = "1"            # à changer si le traitement change : les caches sont alors refaits
WORK = 360               # taille de travail : le remplissage est fait sur une image réduite
DARK = 70                # luminance maximale d'un fond considéré comme sombre (0-255)
TOL = 38                 # écart toléré avec la couleur du fond
SOFT = 90                # au-delà de TOL et jusqu'ici : bord adouci, partiellement transparent
FILL = 0.46              # surface visée du logo dans le carré (fraction)
MARGIN = 0.90            # le logo ne dépasse jamais 90 % du côté


def _lum(c):
    return 0.299 * c[0] + 0.587 * c[1] + 0.114 * c[2]


def _border(img):
    w, h = img.size
    px = img.load()
    step = max(1, min(w, h) // 60)
    pts = [(x, 0) for x in range(0, w, step)] + [(x, h - 1) for x in range(0, w, step)]
    pts += [(0, y) for y in range(0, h, step)] + [(w - 1, y) for y in range(0, h, step)]
    return pts, [px[p][:3] for p in pts]


def _has_alpha(img):
    if img.mode not in ("RGBA", "LA", "PA") and not (img.mode == "P" and "transparency" in img.info):
        return False
    a = img.convert("RGBA").getchannel("A")
    lo, _ = a.getextrema()
    return lo < 250


def _uniform_dark_bg(img):
    """Couleur du fond si le pourtour est sombre et uniforme, sinon None."""
    pts, cols = _border(img)
    if not cols:
        return None
    med = tuple(sorted(c[i] for c in cols)[len(cols) // 2] for i in range(3))
    close = sum(1 for c in cols if max(abs(c[i] - med[i]) for i in range(3)) <= TOL)
    if close < 0.85 * len(cols) or _lum(med) > DARK:
        return None
    return med


def _remove_bg(rgb, bg):
    """Masque du fond par remplissage depuis les bords, puis alpha adouci sur la lisière."""
    w, h = rgb.size
    probe = rgb.copy()
    mark = (bg[0] ^ 0x5A, 255 - bg[1], bg[2] ^ 0xA5)           # couleur témoin, loin du fond
    pts, cols = _border(rgb)
    for p, c in zip(pts, cols):
        if max(abs(c[i] - bg[i]) for i in range(3)) <= TOL and probe.getpixel(p) != mark:
            ImageDraw.floodfill(probe, p, mark, thresh=TOL)
    flooded = ImageChops.difference(probe, Image.new("RGB", (w, h), mark)).convert("L")
    bgmask = flooded.point(lambda v: 255 if v == 0 else 0)      # 255 = fond
    # lisière : quelques pixels autour du fond, où l'alpha dépend de l'écart avec le fond
    edge = bgmask.filter(ImageFilter.MaxFilter(5))
    diff = ImageChops.difference(rgb, Image.new("RGB", (w, h), bg))
    dist = _maxchannel(diff)
    alpha = Image.new("L", (w, h), 255)
    a_px, m_px, e_px, d_px, c_px = alpha.load(), bgmask.load(), edge.load(), dist.load(), rgb.load()
    out = Image.new("RGBA", (w, h))
    o_px = out.load()
    for y in range(h):
        for x in range(w):
            r, g, b = c_px[x, y]
            if m_px[x, y]:
                o_px[x, y] = (r, g, b, 0)
                continue
            a = 255
            if e_px[x, y]:
                d = d_px[x, y]
                if d <= TOL:
                    a = 0
                elif d < SOFT:
                    a = int(255 * (d - TOL) / (SOFT - TOL))
            if 0 < a < 255:
                # on retire la part du fond mélangée à la couleur du bord
                k = a / 255.0
                r = max(0, min(255, int((r - bg[0] * (1 - k)) / k)))
                g = max(0, min(255, int((g - bg[1] * (1 - k)) / k)))
                b = max(0, min(255, int((b - bg[2] * (1 - k)) / k)))
            o_px[x, y] = (r, g, b, a)
    return out


def _maxchannel(img):
    r, g, b = img.split()
    return ImageChops.lighter(ImageChops.lighter(r, g), b)


def process(img, size, tight=False, tint=None):
    """Image PIL quelconque -> carré RGBA de size × size.
    tight : pas de carré, le logo seul au plus près (au plus size de large ou de haut),
    pour l'afficher en grand là où sa forme compte (barre du direct)."""
    img.load()
    if _has_alpha(img):
        work = img.convert("RGBA")
    else:
        rgb = img.convert("RGB")
        if max(rgb.size) > WORK:
            rgb.thumbnail((WORK, WORK), Image.LANCZOS)
        bg = _uniform_bg(rgb) if tint else _uniform_dark_bg(rgb)
        work = _remove_bg(rgb, bg) if bg else rgb.convert("RGBA")
    # rognage au plus près de ce qui est visible
    box = work.getchannel("A").point(lambda v: 255 if v > 16 else 0).getbbox()
    if box:
        work = work.crop(box)
    w, h = work.size
    if not w or not h:
        return Image.new("RGBA", (size, size), (0, 0, 0, 0))
    if tint:
        work = mono(work, tint)
        box = work.getchannel("A").point(lambda v: 255 if v > 16 else 0).getbbox()
        if box:
            work = work.crop(box)
        w, h = work.size
    dark = (lambda im: False) if tint else _too_dark      # couleur du thème : jamais de plaque claire
    if tight:
        if max(w, h) > size:
            work = work.resize((max(1, round(w * size / max(w, h))), max(1, round(h * size / max(w, h)))), Image.LANCZOS)
        pad = max(2, max(work.size) // 40) if dark(work) else 2
        out = Image.new("RGBA", (work.width + 2 * pad, work.height + 2 * pad), (0, 0, 0, 0))
        if dark(work):
            ImageDraw.Draw(out).rounded_rectangle((0, 0, out.width - 1, out.height - 1), radius=pad * 2,
                                                  fill=(232, 236, 242, 255))
        layer = Image.new("RGBA", out.size, (0, 0, 0, 0))
        layer.paste(work, (pad, pad))
        return Image.alpha_composite(out, layer)
    scale = min(MARGIN * size / w, MARGIN * size / h, (FILL * size * size / (w * h)) ** 0.5)
    nw, nh = max(1, round(w * scale)), max(1, round(h * scale))
    work = work.resize((nw, nh), Image.LANCZOS)
    canvas = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    if dark(work):
        pad = max(2, size // 14)
        plate = Image.new("RGBA", (size, size), (0, 0, 0, 0))
        ImageDraw.Draw(plate).rounded_rectangle(
            ((size - nw) // 2 - pad, (size - nh) // 2 - pad, (size + nw) // 2 + pad, (size + nh) // 2 + pad),
            radius=pad * 2, fill=(232, 236, 242, 255))
        canvas = Image.alpha_composite(canvas, plate)
    layer = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    layer.paste(work, ((size - nw) // 2, (size - nh) // 2))
    return Image.alpha_composite(canvas, layer)


def _uniform_bg(img):
    """Couleur du fond si le pourtour est uniforme, clair ou sombre (logos « couleur du thème »)."""
    pts, cols = _border(img)
    if not cols:
        return None
    med = tuple(sorted(c[i] for c in cols)[len(cols) // 2] for i in range(3))
    close = sum(1 for c in cols if max(abs(c[i] - med[i]) for i in range(3)) <= TOL)
    return med if close >= 0.85 * len(cols) else None


def _otsu(hist):
    """Seuil qui sépare le mieux deux tons (méthode d'Otsu) ; hist : 256 cases."""
    total = sum(hist)
    if not total:
        return 128, 0.0
    s_all = sum(i * h for i, h in enumerate(hist))
    w0 = s0 = 0
    best, t_best = -1.0, 128
    for t in range(256):
        w0 += hist[t]
        if not w0 or w0 == total:
            continue
        s0 += t * hist[t]
        m0, m1 = s0 / w0, (s_all - s0) / (total - w0)
        v = w0 * (total - w0) * (m0 - m1) ** 2
        if v > best:
            best, t_best = v, t
    return t_best, best


def mono(img, color):
    """Logo d'une seule couleur (celle du thème), sur fond transparent.

    img : RGBA déjà traité par process() (fond sombre retiré, rogné, centré).
    - un seul ton (logo dessiné d'une couleur) : tout ce qui est visible prend la couleur ;
    - deux tons bien distincts (lettres claires sur une forme pleine, par exemple) : la forme prend la
      couleur et l'autre ton devient une découpe transparente, pour que le logo reste lisible.
    Le ton « forme » est celui qui touche le plus le contour du logo. Les bords restent adoucis.
    """
    img = img.convert("RGBA")
    alpha = img.getchannel("A")
    solid = alpha.point(lambda v: 255 if v > 128 else 0)
    if not solid.getbbox():
        return Image.new("RGBA", img.size, color + (0,))
    # « ton » d'un pixel : clarté et absence de couleur mêlées, pour séparer aussi un blanc d'un jaune vif
    # (TV blanc sur pastille jaune), pas seulement le clair du foncé
    rgb = img.convert("RGB")
    sat = rgb.convert("HSV").getchannel(1)
    lum = ImageChops.add(rgb.convert("L").point(lambda v: v // 2), ImageChops.invert(sat).point(lambda v: v // 2))
    hist = lum.histogram(mask=solid)
    t, _var = _otsu(hist)
    n = sum(hist)
    lo_n = sum(hist[:t + 1])
    hi_n = n - lo_n
    mean_lo = sum(i * hist[i] for i in range(t + 1)) / max(1, lo_n)
    mean_hi = sum(i * hist[i] for i in range(t + 1, 256)) / max(1, hi_n)
    weight = None
    if min(lo_n, hi_n) >= 0.03 * n and mean_hi - mean_lo >= 70:
        # pourtour du logo : pixels pleins qui touchent le transparent
        # (bordure transparente ajoutée : un logo rogné au ras touche le bord de l'image)
        pad = Image.new("L", (solid.width + 4, solid.height + 4), 0)
        pad.paste(solid, (2, 2))
        edge = ImageChops.subtract(pad, pad.filter(ImageFilter.MinFilter(3))).crop((2, 2, solid.width + 2, solid.height + 2))
        eh = lum.histogram(mask=edge)
        e_lo, e_hi = sum(eh[:t + 1]), sum(eh[t + 1:])
        keep_hi = e_hi >= e_lo
        # découpe seulement si l'autre ton est À L'INTÉRIEUR de la forme (lettres dans un cadre) ;
        # deux éléments posés côte à côte sur le transparent (texte et pastille) restent pleins tous les deux
        r_fill = (e_hi / max(1, hi_n)) if keep_hi else (e_lo / max(1, lo_n))
        r_other = (e_lo / max(1, lo_n)) if keep_hi else (e_hi / max(1, hi_n))
        inside = r_other < 0.35 * r_fill
        ramp = 22
        if not inside:
            weight = None
        elif keep_hi:
            weight = lum.point(lambda v: max(0, min(255, int((v - (t - ramp)) * 255 / (2 * ramp)))))
        else:
            weight = lum.point(lambda v: max(0, min(255, int(((t + ramp) - v) * 255 / (2 * ramp)))))
    a = ImageChops.multiply(alpha, weight) if weight is not None else alpha
    out = Image.new("RGBA", img.size, color + (0,))
    out.putalpha(a)
    return out


def _too_dark(img):
    """Vrai si ce qui est visible est presque noir : illisible sur l'interface sombre."""
    a = img.getchannel("A")
    if not a.getbbox():
        return False
    lum = img.convert("RGB").convert("L")
    st = ImageStat.Stat(lum, a.point(lambda v: 255 if v > 128 else 0))
    return bool(st.count[0]) and st.mean[0] < 48
