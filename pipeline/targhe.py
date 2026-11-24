"""Rende neutre le targhe Ayvens nelle foto delle offerte.

Le foto Ayvens hanno sempre una targa con il logo "ayvens":
  - render da studio (PNG trasparente): targa chiara con logo blu scuro
  - foto dell'usato 2life (JPG 1280x960): targa blu-petrolio con logo bianco, piu' una fascia Ayvens in basso

Render: il logo si cerca col confronto a modello (dimensioni e scorci diversi, perche' la targa
puo' essere vista di tre quarti); ogni candidato si controlla (deve stare su una targa chiara);
le scritte si coprono con una superficie liscia ricavata dalla targa stessa (stessa luce).
Usato: si taglia la fascia in basso, si trova la targa blu-petrolio dal colore e se ne coprono
le scritte bianche.

Se non c'e' certezza la foto resta com'e' (nessuna auto rimane senza foto) e va nel report.
"""
import os
import cv2
import numpy as np

_QUI = os.path.dirname(os.path.abspath(__file__))
_MODELLO = cv2.imread(os.path.join(_QUI, 'logo_ayvens.png'), cv2.IMREAD_GRAYSCALE)
SOGLIA_MATCH = 0.66


# ------------------------------------------------------------------ base
def su_bianco(im):
    """Porta un PNG trasparente su fondo bianco. Restituisce (bgr, alpha o None)."""
    if im.ndim == 2:
        return cv2.cvtColor(im, cv2.COLOR_GRAY2BGR), None
    if im.shape[2] == 4:
        a = im[:, :, 3:4].astype(np.float32) / 255.0
        bgr = (im[:, :, :3].astype(np.float32) * a + 255 * (1 - a)).astype(np.uint8)
        return bgr, im[:, :, 3].copy()
    return im[:, :, :3].copy(), None


def taglia_fascia(bgr):
    """Toglie la fascia grigia con il logo Ayvens in fondo alle foto dell'usato."""
    h = bgr.shape[0]
    g = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY).astype(np.float32)
    righe = g.mean(1)
    best, y0 = 0.0, None
    for y in range(int(h * 0.8), h - 8):
        salto = righe[y:y + 6].mean() - righe[y - 6:y].mean()
        if salto > best:
            best, y0 = salto, y
    if y0 is not None and best > 20:
        hsv = cv2.cvtColor(bgr[y0:], cv2.COLOR_BGR2HSV)
        logo = ((hsv[..., 0] >= 90) & (hsv[..., 0] <= 125) & (hsv[..., 1] > 60) & (hsv[..., 2] < 160)).mean()
        if logo > 0.01:
            return bgr[:y0 - 1], True
    return bgr, False


def _superficie(bgr, campione, dove):
    """Superficie liscia (quadratica) stimata sui pixel 'campione', valutata sui pixel 'dove'."""
    ys, xs = np.nonzero(campione)
    cx, cy = xs.mean(), ys.mean()
    sc = max(xs.std(), ys.std(), 1.0)

    def A(x, y):
        x, y = (x - cx) / sc, (y - cy) / sc
        return np.stack([np.ones_like(x), x, y, x * x, y * y, x * y], 1).astype(np.float32)

    yd, xd = np.nonzero(dove)
    out = np.zeros(bgr.shape, np.float32)
    for c in range(3):
        coef, *_ = np.linalg.lstsq(A(xs, ys), bgr[ys, xs, c].astype(np.float32), rcond=None)
        out[yd, xd, c] = A(xd, yd) @ coef
    return np.clip(out, 0, 255)


def _applica(bgr, scritte, sup):
    out = bgr.copy()
    out[scritte] = sup[scritte].astype(np.uint8)
    return out


# ------------------------------------------------------------------ render: ricerca del logo
def _deforma(t, sx, k):
    """Schiaccia in orizzontale (sx) e inclina (taglio k) il modello: e' lo scorcio di una targa
    vista di tre quarti (le verticali restano verticali, le orizzontali si inclinano)."""
    h, w = t.shape
    nw = max(4, int(round(w * sx)))
    nh = int(round(h + abs(k) * nw))
    M = np.array([[sx, 0, 0], [k * sx, 1, 0]], np.float32)
    M[0, 2] = nw / 2 - sx * w / 2
    M[1, 2] = nh / 2 - (k * sx * w / 2 + h / 2)
    return cv2.warpAffine(t, M, (nw, nh), flags=cv2.INTER_LINEAR, borderValue=int(np.median(t)))


def _cerca(g, larghezze, schiacci, tagli, zona=None, quanti=1, sfoca=0.0):
    """Confronto a modello. Restituisce fino a 'quanti' candidati in punti diversi:
    tuple (score, cx, cy, larghezza, schiaccio, taglio)."""
    ox, oy = 0, 0
    if zona:
        x0, y0, x1, y1 = zona
        g = g[y0:y1, x0:x1]
        ox, oy = x0, y0
    if sfoca:
        g = cv2.GaussianBlur(g, (0, 0), sfoca)
    trovati = []
    for larg in larghezze:
        sc = larg / _MODELLO.shape[1]
        base = cv2.resize(_MODELLO, None, fx=sc, fy=sc, interpolation=cv2.INTER_AREA)
        if base.shape[0] < 6:
            continue
        for sx in schiacci:
            for k in tagli:
                t = _deforma(base, sx, k)
                if sfoca:
                    t = cv2.GaussianBlur(t, (0, 0), sfoca)
                if t.shape[0] >= g.shape[0] or t.shape[1] >= g.shape[1]:
                    continue
                r = cv2.matchTemplate(g, t, cv2.TM_CCOEFF_NORMED)
                for _ in range(quanti):
                    _, mx, _, (x, y) = cv2.minMaxLoc(r)
                    if mx < 0.5:
                        break
                    trovati.append((float(mx), ox + x + t.shape[1] / 2, oy + y + t.shape[0] / 2, larg, sx, k))
                    r[max(0, y - t.shape[0]):y + t.shape[0], max(0, x - t.shape[1]):x + t.shape[1]] = -1
    # gli scorci forti somigliano 'per caso' a tante texture: li penalizzo nell'ordine
    trovati.sort(key=lambda c: -(c[0] - 0.15 * (1 - c[4]) - 0.08 * abs(c[5])))
    scelti = []
    for c in trovati:
        if all(abs(c[1] - d[1]) > d[3] * 0.5 or abs(c[2] - d[2]) > d[3] * 0.3 for d in scelti):
            scelti.append(c)
            if len(scelti) >= quanti:
                break
    return scelti


def candidati_logo(bgr, quanti=14):
    """Possibili posizioni del logo. Ricerca grossolana su immagine ridotta con passi di dimensione
    fitti (il confronto e' molto sensibile alla scala), poi raffinamento a piena risoluzione."""
    g = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)
    f = 640.0 / max(g.shape)
    gs = cv2.resize(g, None, fx=f, fy=f, interpolation=cv2.INTER_AREA)
    tagli = (-0.5, -0.36, -0.24, -0.12, 0.0, 0.12, 0.24, 0.36, 0.5)
    grezzi = _cerca(gs, np.geomspace(15, 150, 30), (1.0, 0.84, 0.7, 0.58, 0.48), tagli, quanti=quanti)
    out = []
    for s, cx, cy, larg, sx, k in grezzi:
        L = larg / f
        zona = (int(max(0, cx / f - L * 1.6)), int(max(0, cy / f - L * 1.0)),
                int(min(g.shape[1], cx / f + L * 1.6)), int(min(g.shape[0], cy / f + L * 1.0)))
        fine = _cerca(g, np.linspace(L * 0.85, L * 1.15, 13),
                      sorted({max(0.35, sx * 0.9), sx, min(1.0, sx * 1.1)}), (k - 0.06, k, k + 0.06), zona)
        if not fine:
            continue
        s2, cx2, cy2, L2, sx2, k2 = fine[0]
        out.append(dict(score=s2, cx=cx2, cy=cy2, larghezza=L2, schiaccio=sx2, taglio=k2))
    out.sort(key=lambda p: -(p['score'] - 0.15 * (1 - p['schiaccio']) - 0.08 * abs(p['taglio'])))
    return out[:quanti]


def _poligono(p, mx=0.57, my=0.17):
    L, sx, k = p['larghezza'], p['schiaccio'], p['taglio']
    pts = []
    for u, v in ((-mx, -my), (mx, -my), (mx, my), (-mx, my)):
        pts.append((p['cx'] + sx * u * L, p['cy'] + (v + 0.015) * L + k * sx * u * L))
    return np.array(pts, np.float32)


def _riempi(mask):
    """Riempie i buchi di una maschera (le lettere dentro la targa chiara)."""
    cont, _ = cv2.findContours(mask.astype(np.uint8), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    out = np.zeros(mask.shape, np.uint8)
    cv2.drawContours(out, cont, -1, 1, thickness=-1)
    return out.astype(bool)


def _zona_targa(hsv, p, extra=1.15):
    """Parte chiara della targa attorno al logo, lettere comprese."""
    largo = _maschera_area(hsv.shape, p, extra=extra)
    chiari = _chiari(hsv, _maschera_area(hsv.shape, p))
    k = max(3, int(p['larghezza'] * 0.06)) | 1
    base = cv2.morphologyEx((chiari & largo).astype(np.uint8), cv2.MORPH_CLOSE,
                            cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (k, k)))
    return _riempi(base) & largo, chiari


def _maschera_area(shape, p, extra=1.0):
    """Quadrilatero che copre logo + sottoscritta."""
    m = np.zeros(shape[:2], np.uint8)
    cv2.fillConvexPoly(m, np.round(_poligono(p, 0.57 * extra, 0.17 * extra)).astype(np.int32), 1)
    return m.astype(bool)


def _chiari(hsv, dove):
    """Pixel 'sfondo targa': poco saturi e vicini alla luminosita' tipica della targa in quella zona."""
    V = hsv[..., 2]
    rif = np.percentile(V[dove], 85) if dove.any() else 200
    return (V > max(110, rif - 50)) & (hsv[..., 1] < 70)


def verifica_targa_chiara(hsv, p):
    """Il logo deve stare su una targa chiara: nell'area ci sono pixel chiari e poco saturi
    (sfondo) e pixel scuri bluastri (il logo) sparsi su tutta la larghezza, in piu' pezzi (le lettere)."""
    dentro = _maschera_area(hsv.shape, p)
    if dentro.sum() < 40:
        return False
    chiari_m = _chiari(hsv, dentro)
    V, H = hsv[..., 2], hsv[..., 0]
    scuri_m = dentro & ~chiari_m & (V < np.percentile(V[dentro], 85) - 50)
    chiari = chiari_m[dentro].mean()
    scuri = scuri_m[dentro].mean()
    blu = (scuri_m & (H >= 90) & (H <= 135)).sum() / max(1, scuri_m.sum())
    if not (chiari > 0.4 and 0.05 < scuri < 0.55 and blu > 0.3):
        return False
    # forma: proietto i pixel scuri sull'asse del logo
    ys, xs = np.nonzero(scuri_m)
    u = (xs - p['cx']) / (p['schiaccio'] * p['larghezza'])
    estensione = np.percentile(u, 97) - np.percentile(u, 3)
    n, _, st, _ = cv2.connectedComponentsWithStats(scuri_m.astype(np.uint8), 8)
    pezzi = int((st[1:, 4] >= 3).sum())
    return estensione > 0.7 and pezzi >= 2


def _piastra(bgr, hsv, p):
    """Trova la targa intera (quadrilatero chiaro attorno al logo). None se non e' netta
    (es. targa che si confonde con un paraurti bianco)."""
    h, w = bgr.shape[:2]
    finestra = _maschera_area(bgr.shape, p, extra=2.2)
    ys, xs = np.nonzero(finestra)
    if len(xs) < 50:
        return None
    x0, x1, y0, y1 = xs.min(), xs.max() + 1, ys.min(), ys.max() + 1
    V = hsv[y0:y1, x0:x1, 2]
    S = hsv[y0:y1, x0:x1, 1]
    soglia, _ = cv2.threshold(V, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    chiaro = ((V >= soglia) & (S < 80)).astype(np.uint8)
    chiaro = cv2.morphologyEx(chiaro, cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))
    area = _maschera_area(bgr.shape, p)[y0:y1, x0:x1]
    n, lab, st, _ = cv2.connectedComponentsWithStats(_riempi(chiaro).astype(np.uint8), 8)
    if n < 2:
        return None
    sovrap = [(lab == i)[area].sum() for i in range(1, n)]
    i = int(np.argmax(sovrap)) + 1
    comp = lab == i
    hull = cv2.convexHull(np.column_stack(np.nonzero(comp))[:, ::-1].astype(np.int32))
    hm = np.zeros(comp.shape, np.uint8)
    cv2.fillConvexPoly(hm, hull, 1)
    hm = hm.astype(bool)
    solidita = comp.sum() / max(1, hm.sum())
    copre = (hm & area).sum() / max(1, area.sum())
    rapporto = hm.sum() / max(1, area.sum())
    tocca_bordo = comp[0].any() or comp[-1].any() or comp[:, 0].any() or comp[:, -1].any()
    if solidita < 0.85 or copre < 0.9 or not (1.0 <= rapporto <= 4.0) or tocca_bordo:
        return None
    # forma da targa: quadrilatero (4 lati) e allungato
    per = cv2.arcLength(hull, True)
    quad = cv2.approxPolyDP(hull, 0.035 * per, True)
    (_, _), (rw, rh), _ = cv2.minAreaRect(hull)
    allung = max(rw, rh) / max(1.0, min(rw, rh))
    if len(quad) != 4 or not (1.6 <= allung <= 7.0):
        return None
    out = np.zeros((h, w), bool)
    out[y0:y1, x0:x1] = cv2.erode(hm.astype(np.uint8), np.ones((5, 5), np.uint8)).astype(bool)
    return out


def _copri_targa_intera(bgr, hsv, p):
    """Ridipinge tutto l'interno della targa con la sua luce (superficie liscia): targa vuota e pulita."""
    piastra = _piastra(bgr, hsv, p)
    if piastra is None:
        return None
    V = hsv[..., 2]
    rif = np.percentile(V[piastra], 75)
    campione = piastra & (V > rif - 35) & (hsv[..., 1] < 80)
    if campione.sum() < 40:
        return None
    sup = _superficie(bgr, campione, piastra)
    out = bgr.copy()
    out[piastra] = sup[piastra].astype(np.uint8)
    # bordo morbido di 1 px verso la cornice originale
    m = cv2.GaussianBlur(piastra.astype(np.float32), (0, 0), 0.6)[..., None]
    morb = (bgr * (1 - m) + out * m).astype(np.uint8)
    morb[cv2.erode(piastra.astype(np.uint8), np.ones((3, 3), np.uint8)).astype(bool)] = \
        out[cv2.erode(piastra.astype(np.uint8), np.ones((3, 3), np.uint8)).astype(bool)]
    return morb


def _copri_logo(bgr, hsv, p):
    intera = _copri_targa_intera(bgr, hsv, p)
    if intera is not None and not _residui(intera, p):
        return intera, 'targa'
    lettere = _copri_logo_lettere(bgr, hsv, p)
    if lettere is None or _residui_larghi(lettere, p):
        return None, None
    return lettere, 'lettere'


def _copri_logo_lettere(bgr, hsv, p):
    """Copre logo e sottoscritta con il colore della targa. None se la targa non e' leggibile."""
    targa, chiari = _zona_targa(hsv, p)
    targa = cv2.erode(targa.astype(np.uint8), np.ones((3, 3), np.uint8)).astype(bool)
    campione = targa & chiari
    if campione.sum() < 30:
        return None
    scritte = None
    for _ in range(2):  # stimo la superficie, segno cio' che e' piu' scuro, ristimo senza scritte
        sup = _superficie(bgr, campione, targa)
        diff = sup.sum(2) - bgr.astype(np.float32).sum(2)
        scritte = cv2.dilate((targa & ((diff > 24) | ~chiari)).astype(np.uint8),
                             np.ones((5, 5), np.uint8)).astype(bool) & targa
        campione = targa & ~scritte & chiari
        if campione.sum() < 30:
            return None
    area = _maschera_area(bgr.shape, p)
    scuri = area & targa & ~chiari
    if scuri.sum() < 10 or (scuri & scritte).sum() / scuri.sum() < 0.85:
        return None
    out = _applica(bgr, scritte, _superficie(bgr, campione, targa))
    if _residui(out, p):
        return None
    return out


def _residui(bgr, p):
    """Dopo la pulizia: restano pezzi di logo (blu scuro) sulla targa?"""
    hsv = cv2.cvtColor(bgr, cv2.COLOR_BGR2HSV)
    zona, chiari = _zona_targa(hsv, p, extra=1.6)
    H, S, V = hsv[..., 0], hsv[..., 1], hsv[..., 2]
    blu = zona & ~chiari & (H >= 90) & (H <= 135) & (S > 40) & (V < 175)
    return blu.sum() > max(10, 0.003 * zona.sum())


def _residui_larghi(bgr, p):
    """Controllo piu' severo per la pulizia 'lettera per lettera': fascia larga attorno al logo,
    soglia di chiaro piu' bassa (targhe in ombra), nessun pixel blu scuro ammesso."""
    hsv = cv2.cvtColor(bgr, cv2.COLOR_BGR2HSV)
    banda = np.zeros(bgr.shape[:2], np.uint8)
    cv2.fillConvexPoly(banda, np.round(_poligono(p, 1.25, 0.3)).astype(np.int32), 1)
    banda = banda.astype(bool)
    V, S, H = hsv[..., 2], hsv[..., 1], hsv[..., 0]
    rif = np.percentile(V[banda], 85)
    chiari = (V > rif - 85) & (S < 70)
    zona = _riempi(cv2.morphologyEx((chiari & banda).astype(np.uint8), cv2.MORPH_CLOSE, np.ones((3, 3), np.uint8))) & banda
    blu = zona & ~chiari & (H >= 95) & (H <= 130) & (S > 50) & (V < 150)
    return blu.sum() > 8


def _targa_delimitata(hsv, p):
    """Una targa ha un bordo: attorno all'area del logo non e' tutto 'sfondo chiaro' (scarta fiancate e cofani)."""
    fuori = _maschera_area(hsv.shape, p, extra=1.9) & ~_maschera_area(hsv.shape, p, extra=1.2)
    chiari = _chiari(hsv, _maschera_area(hsv.shape, p))
    return fuori.any() and (~chiari[fuori]).mean() > 0.12


def _un_passaggio(bgr):
    hsv = cv2.cvtColor(bgr, cv2.COLOR_BGR2HSV)
    cand = candidati_logo(bgr)
    for p in cand:
        if p['score'] < SOGLIA_MATCH or not verifica_targa_chiara(hsv, p) or not _targa_delimitata(hsv, p):
            continue
        out, metodo = _copri_logo(bgr, hsv, p)
        if out is not None:
            p['metodo'] = metodo
            return out, p
    return None, (cand[0] if cand else None)


def logo_presente(bgr, soglia=0.85):
    """C'e' ancora un logo Ayvens riconoscibile su una targa chiara?"""
    hsv = cv2.cvtColor(bgr, cv2.COLOR_BGR2HSV)
    for c in candidati_logo(bgr, quanti=6):
        if c['score'] < soglia or c['schiaccio'] < 0.66 or not verifica_targa_chiara(hsv, c):
            continue
        # le lettere stanno al centro dell'area: li' ci devono essere pixel scuri (una targa vuota non ne ha)
        centro = _maschera_area(hsv.shape, c, extra=0.75)
        ch = _chiari(hsv, centro)
        H, S, V = hsv[..., 0], hsv[..., 1], hsv[..., 2]
        blu = centro & ~ch & (H >= 95) & (H <= 130) & (S > 50) & (V < 160)
        if blu.sum() / max(1, centro.sum()) > 0.05:
            return True
    return False


def pulisci_render(bgr):
    """Pulisce la targa; poi ricontrolla l'immagine: se resta un logo riconoscibile (targa sbagliata o
    seconda targa) ritenta, altrimenti rinuncia e la foto va in revisione."""
    out, p = _un_passaggio(bgr)
    if out is None:
        return None, p
    for _ in range(2):
        if not logo_presente(out):
            return out, p
        di_nuovo, _ = _un_passaggio(out)
        if di_nuovo is None:
            return None, p
        out = di_nuovo
    return (None, p) if logo_presente(out) else (out, p)


def trova_targa_per_forma(bgr, alpha=None):
    """Ricerca alternativa (senza confronto a modello): rettangolo chiaro, a 4 lati, allungato,
    con dentro scritte blu scuro al centro. Serve quando il logo e' troppo piccolo o sfocato."""
    hsv = cv2.cvtColor(bgr, cv2.COLOR_BGR2HSV)
    H, S, V = hsv[..., 0], hsv[..., 1], hsv[..., 2]
    h, w = V.shape
    blu = (H >= 95) & (H <= 130) & (S > 50) & (V < 160)
    migliori = []
    for soglia in (185, 165, 145):
        chiaro = (V >= soglia) & (S < 60)
        if alpha is not None:  # lo sfondo trasparente non e' una targa
            chiaro &= cv2.erode((alpha > 200).astype(np.uint8), np.ones((3, 3), np.uint8)).astype(bool)
        chiaro = cv2.morphologyEx(chiaro.astype(np.uint8), cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))
        n, lab, st, _ = cv2.connectedComponentsWithStats(chiaro, 8)
        for i in range(1, n):
            x, y, bw, bh, area = st[i]
            if area < 300 or area > 0.02 * h * w or bw < 25 or y < h * 0.3:
                continue
            comp = _riempi(lab[y:y + bh, x:x + bw] == i)
            hull = cv2.convexHull(np.column_stack(np.nonzero(comp))[:, ::-1].astype(np.int32))
            hm = np.zeros(comp.shape, np.uint8)
            cv2.fillConvexPoly(hm, hull, 1)
            hm = hm.astype(bool)
            if comp.sum() / max(1, hm.sum()) < 0.75:
                continue
            per = cv2.arcLength(hull, True)
            (_, _), (rw, rh), _ = cv2.minAreaRect(hull)
            allung = max(rw, rh) / max(1.0, min(rw, rh))
            if len(cv2.approxPolyDP(hull, 0.035 * per, True)) != 4 or not (2.0 <= allung <= 6.5):
                continue
            interno = cv2.erode(hm.astype(np.uint8), np.ones((5, 5), np.uint8)).astype(bool)
            b = blu[y:y + bh, x:x + bw] & interno
            frac = b.sum() / max(1, interno.sum())
            if not (0.02 <= frac <= 0.35):
                continue
            ys, xs = np.nonzero(b)
            # scritte distribuite in orizzontale e al centro della targa
            if (xs.max() - xs.min()) < 0.45 * bw or abs(ys.mean() - bh / 2) > 0.3 * bh:
                continue
            quad = cv2.approxPolyDP(hull, 0.035 * per, True).reshape(-1, 2).astype(np.float32) + (x, y)
            migliori.append((frac, quad))
        if migliori:
            break
    if len(migliori) != 1:  # nessuna o piu' targhe possibili: meglio non toccare
        return None
    return migliori[0][1]


def _quad_maschera(shape, quad, rientro=0.0):
    """Maschera del quadrilatero, eventualmente rimpicciolito verso il centro di 'rientro' pixel."""
    c = quad.mean(0)
    q = quad.copy()
    if rientro:
        for i in range(4):
            d = c - q[i]
            n = np.linalg.norm(d)
            if n > 0:
                q[i] = q[i] + d / n * rientro
    m = np.zeros(shape[:2], np.uint8)
    cv2.fillConvexPoly(m, np.round(q).astype(np.int32), 1)
    return m.astype(bool)


def _navy(hsv):
    H, S, V = hsv[..., 0], hsv[..., 1], hsv[..., 2]
    return (H >= 85) & (H <= 130) & (S > 45) & (V < 175)


def _ridipingi(bgr, hsv, quad):
    """Ridipinge l'interno della targa (quadrilatero) con la sua luce, lati dritti, senza uscire.
    None se restano scritte (targa trovata solo in parte)."""
    piena = _quad_maschera(bgr.shape, quad)
    zona = _quad_maschera(bgr.shape, quad, rientro=1.5)
    V = hsv[..., 2]
    if zona.sum() < 60:
        return None
    rif = np.percentile(V[zona], 75)
    campione = zona & (V > rif - 35) & (hsv[..., 1] < 80) & ~_navy(hsv)
    if campione.sum() < 40:
        return None
    out, sup = None, None
    for _ in range(3):
        sup = _superficie(bgr, campione, piena)
        out = bgr.copy()
        out[zona] = sup[zona].astype(np.uint8)
        resto = _navy(cv2.cvtColor(out, cv2.COLOR_BGR2HSV)) & piena
        if resto.sum() <= 2:
            break
        zona = zona | (cv2.dilate(resto.astype(np.uint8), np.ones((3, 3), np.uint8)).astype(bool) & piena)
    # puntini scuri rimasti sul bordo interno
    bordo = piena & ~zona
    rif_luce = np.median(sup[zona].sum(1)) if zona.any() else 600
    scuri = bordo & (out.astype(np.float32).sum(2) < rif_luce - 90)
    out[scuri] = np.clip(sup[scuri], 0, 255).astype(np.uint8)
    # controllo finale attorno e dentro la targa: nessuna scritta Ayvens (blu su fondo chiaro) deve restare
    ys, xs = np.nonzero(piena)
    alt = ys.max() - ys.min() + 1
    larg = xs.max() - xs.min() + 1
    fascia = np.zeros(bgr.shape[:2], bool)
    fascia[max(0, ys.min() - alt):min(bgr.shape[0], ys.max() + alt),
           max(0, xs.min() - larg // 3):min(bgr.shape[1], xs.max() + larg // 3)] = True
    hsv2 = cv2.cvtColor(out, cv2.COLOR_BGR2HSV)
    # una lettera rimasta e' circondata dal chiaro della targa (piu' di meta' dei vicini);
    # le griglie scure vicino al bordo della targa no
    rif_v = np.percentile(hsv2[..., 2][piena], 60)
    bianco = ((hsv2[..., 2] > min(150, rif_v - 45)) & (hsv2[..., 1] < 45)).astype(np.float32)
    circondato = cv2.blur(bianco, (9, 9)) > 0.55
    if (_navy(hsv2) & circondato & fascia).sum() > 4:
        return None
    return out


# ------------------------------------------------------------------ usato
def pulisci_usato(bgr):
    """Targa blu-petrolio con logo bianco (foto dell'usato)."""
    h, w = bgr.shape[:2]
    hsv = cv2.cvtColor(bgr, cv2.COLOR_BGR2HSV)
    H, S, V = hsv[..., 0], hsv[..., 1], hsv[..., 2]
    petrolio = (H >= 93) & (H <= 107) & (S >= 140) & (V >= 35) & (V <= 150)
    chiusa = cv2.morphologyEx(petrolio.astype(np.uint8), cv2.MORPH_CLOSE, np.ones((11, 11), np.uint8))
    n, lab, st, _ = cv2.connectedComponentsWithStats(chiusa, 8)
    cand = []
    for i in range(1, n):
        x, y, bw, bh, area = st[i]
        if y + bh / 2 < h * 0.4 or area < 1500 or area > 0.03 * h * w or not (0.5 <= bw / bh <= 4.5):
            continue
        hull = cv2.convexHull(np.column_stack(np.nonzero(lab == i))[:, ::-1].astype(np.int32))
        hm = np.zeros((h, w), np.uint8)
        cv2.fillConvexPoly(hm, hull, 1)
        hm = hm.astype(bool)
        pieno = area / max(1, hm.sum())
        bianco = ((V > 170) & (S < 80) & hm).sum() / max(1, hm.sum())
        if pieno >= 0.6 and 0.03 < bianco < 0.35:
            cand.append((area, hm))
    if not cand:
        return None
    hm = max(cand, key=lambda c: c[0])[1]
    interno = cv2.erode(hm.astype(np.uint8), np.ones((5, 5), np.uint8)).astype(bool)
    scritte = cv2.dilate((interno & ~petrolio).astype(np.uint8), np.ones((3, 3), np.uint8)).astype(bool) & interno
    campione = interno & petrolio
    if campione.sum() < 30:
        return None
    return _applica(bgr, scritte, _superficie(bgr, campione, interno))


# ------------------------------------------------------------------ ingresso
def pulisci_manuale(im, quad):
    """Targa segnata a mano: 4 angoli in pixel, oppure 'nessuna' (foto gia' senza targa Ayvens)."""
    bgr, alpha = su_bianco(im)
    if alpha is None:
        bgr, _ = taglia_fascia(bgr)
    if quad != 'nessuna':
        q = np.array(quad, np.float32)
        hsv = cv2.cvtColor(bgr, cv2.COLOR_BGR2HSV)
        piena = _quad_maschera(bgr.shape, q)
        zona = _quad_maschera(bgr.shape, q, rientro=1.0)
        V = hsv[..., 2]
        campione = zona & (V > np.percentile(V[zona], 70) - 40) & (hsv[..., 1] < 80) & ~_navy(hsv)
        sup = _superficie(bgr, campione, piena)
        bgr = bgr.copy()
        bgr[piena] = sup[piena].astype(np.uint8)
    out = bgr if alpha is None else np.dstack([bgr, alpha[:bgr.shape[0]]])
    return out, 'ok', {'tipo': 'manuale'}


def pulisci(im, manuale=None):
    """Restituisce (immagine pulita BGR/BGRA, esito, dettagli).
    esito: 'ok' (logo tolto) oppure 'revisione' (foto lasciata intatta, da controllare)."""
    if manuale is not None:
        return pulisci_manuale(im, manuale)
    bgr, alpha = su_bianco(im)
    det = {'fascia_tagliata': False}
    if alpha is None:
        bgr, det['fascia_tagliata'] = taglia_fascia(bgr)
        if det['fascia_tagliata']:
            pulita = pulisci_usato(bgr)
            det['tipo'] = 'usato'
            if pulita is not None:
                return pulita, 'ok', det
            return bgr, 'revisione', det
    # 1) targa trovata dalla forma (rettangolo chiaro con scritte blu): si ridipinge tutta, risultato piu' pulito
    pulita, p = None, None
    quad = trova_targa_per_forma(bgr, alpha)
    if quad is not None:
        pulita = _ridipingi(bgr, cv2.cvtColor(bgr, cv2.COLOR_BGR2HSV), quad)
        if pulita is not None:
            xs, ys = quad[:, 0], quad[:, 1]
            p = dict(score=1.0, cx=xs.mean(), cy=ys.mean(), larghezza=(xs.max() - xs.min()) * 0.6,
                     schiaccio=1.0, taglio=0.0, metodo='forma')
    # 2) altrimenti ricerca del logo col modello
    if pulita is None:
        pulita, p = pulisci_render(bgr)
    if p:
        det.update(score=round(p['score'], 3), cx=int(p['cx']), cy=int(p['cy']), larghezza=int(p['larghezza']),
                   schiaccio=round(float(p['schiaccio']), 2), taglio=round(float(p['taglio']), 2),
                   metodo=p.get('metodo'))
    if pulita is not None and logo_presente(pulita, soglia=0.8):
        pulita = None
        det['motivo'] = 'logo ancora visibile'
    if pulita is None:
        return (bgr if alpha is None else np.dstack([bgr, alpha])), 'revisione', det
    det['tipo'] = 'render'
    return (pulita if alpha is None else np.dstack([pulita, alpha])), 'ok', det
