"""Prepara le immagini per segnare a mano una targa Ayvens che la pulizia automatica non ha risolto.

Uso:
  python pipeline/provino_targa.py <url o nome file immagine Ayvens>            -> provini/<nome>_intera.jpg (con griglia ogni 50 px)
  python pipeline/provino_targa.py <url o nome> --zoom X Y                      -> provini/<nome>_zoom.jpg (160x80 px attorno a X,Y, ingrandito 4 volte, griglia ogni 10 px)
  python pipeline/provino_targa.py <url o nome> --prova "[[x,y],[x,y],[x,y],[x,y]]"  -> provini/<nome>_prova.jpg (prima e dopo)

Il nome file si cerca nelle offerte scaricate (dati/offerte_ayvens.json).
Trovati i 4 angoli, si aggiungono in pipeline/targhe_manuali.json con il nome del file come chiave.
"""
import json
import os
import sys

import cv2
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import targhe  # noqa: E402
from crea_catalogo import scarica_img  # noqa: E402

OUT = 'provini'


def trova_url(arg):
    if arg.startswith('http'):
        return arg
    d = json.load(open('dati/offerte_ayvens.json', encoding='utf-8'))
    for o in d['offerte']:
        u = o['card'].get('main_image') or ''
        if u.rsplit('/', 1)[-1] == arg:
            return u
    sys.exit('Immagine non trovata nelle offerte: ' + arg)


def griglia(img, passo, origine=(0, 0), scala=1, ogni_etichetta=50):
    h, w = img.shape[:2]
    ox, oy = origine
    for x in range(0, int(w / scala) + 1, passo):
        forte = (ox + x) % ogni_etichetta == 0
        cv2.line(img, (int(x * scala), 0), (int(x * scala), h), (0, 0, 255) if forte else (190, 190, 255), 1)
        if forte:
            cv2.putText(img, str(ox + x), (int(x * scala) + 2, 12), cv2.FONT_HERSHEY_SIMPLEX, 0.4, (0, 0, 255), 1)
    for y in range(0, int(h / scala) + 1, passo):
        forte = (oy + y) % ogni_etichetta == 0
        cv2.line(img, (0, int(y * scala)), (w, int(y * scala)), (0, 0, 255) if forte else (190, 190, 255), 1)
        if forte:
            cv2.putText(img, str(oy + y), (2, int(y * scala) - 2), cv2.FONT_HERSHEY_SIMPLEX, 0.4, (0, 0, 255), 1)
    return img


def main():
    url = trova_url(sys.argv[1])
    nome = os.path.splitext(url.rsplit('/', 1)[-1])[0]
    os.makedirs(OUT, exist_ok=True)
    im = scarica_img(url)
    bgr, alpha = targhe.su_bianco(im)
    if alpha is None:
        bgr, _ = targhe.taglia_fascia(bgr)
    if '--zoom' in sys.argv:
        i = sys.argv.index('--zoom')
        cx, cy = int(sys.argv[i + 1]), int(sys.argv[i + 2])
        x0, y0 = max(0, cx - 80), max(0, cy - 40)
        crop = bgr[y0:y0 + 80, x0:x0 + 160].copy()
        z = cv2.resize(crop, None, fx=4, fy=4, interpolation=cv2.INTER_NEAREST)
        cv2.imwrite(f'{OUT}/{nome}_zoom.jpg', griglia(z, 10, (x0, y0), 4, 50))
        print(f'{OUT}/{nome}_zoom.jpg (ogni quadretto = 10 px; etichette rosse = coordinate reali)')
    elif '--prova' in sys.argv:
        quad = json.loads(sys.argv[sys.argv.index('--prova') + 1])
        out, _, _ = targhe.pulisci(im, quad)
        o, _ = targhe.su_bianco(out)
        q = np.array(quad)
        x0, y0 = q.min(0)
        x1, y1 = q.max(0)
        pw = int(x1 - x0)
        X0, Y0, X1, Y1 = max(0, int(x0) - pw), max(0, int(y0) - pw // 2), int(x1) + pw, int(y1) + pw // 2
        a = cv2.resize(bgr[Y0:Y1, X0:X1], (480, 220))
        b = cv2.resize(o[Y0:Y1, X0:X1], (480, 220))
        cv2.imwrite(f'{OUT}/{nome}_prova.jpg', np.hstack([a, b]))
        print(f'{OUT}/{nome}_prova.jpg (a sinistra prima, a destra dopo)')
    else:
        f = 900 / bgr.shape[1]
        v = cv2.resize(bgr, None, fx=f, fy=f)
        cv2.imwrite(f'{OUT}/{nome}_intera.jpg', griglia(v, 50, (0, 0), f, 250))
        print(f'{OUT}/{nome}_intera.jpg ({bgr.shape[1]}x{bgr.shape[0]} px, griglia ogni 50 px)')


if __name__ == '__main__':
    main()
