"""Dal file scaricato da Ayvens prepara tutto quello che serve ai preventivatori.

Uso: python crea_catalogo.py dati/offerte_ayvens.json pubblico/

Scrive in pubblico/:
  catalogo.json   offerte con matrice prezzi (canoni Ayvens IVA esclusa, SENZA ricarico:
                  il ricarico lo aggiunge ogni agenzia nella sua pagina)
  img/<id>.webp   foto pulite (targa Ayvens tolta), 1000 px
  listino.csv     una riga per offerta, per il Google Sheet master
  variazioni.json differenze rispetto all'aggiornamento precedente
  stato.json      data, numeri, foto da controllare

Le foto si lavorano una volta sola: la cache (stato/foto.json) ricorda il risultato per ogni immagine.
Nessuna auto resta senza foto: se la targa non si pulisce si usa la foto pulita dello stesso
modello, poi le foto da studio del dettaglio, e solo alla fine l'originale (segnalata nel report).
"""
import csv
import hashlib
import io
import json
import os
import sys
import urllib.request
from concurrent.futures import ProcessPoolExecutor
from datetime import datetime, timezone

import cv2
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import targhe  # noqa: E402

UA = {'User-Agent': 'Mozilla/5.0'}
_MAN = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'targhe_manuali.json')
MANUALI = {k: v for k, v in json.load(open(_MAN)).items() if not k.startswith('_')} if os.path.exists(_MAN) else {}
LARGHEZZA = 1000
TIPO = {'nuovo': 'Nuovo', '2life': 'Usato', 'green': 'Green'}
CAT = {'citycar': 'City car', 'utilitaria': 'Utilitaria', 'berlina': 'Berlina', 'suv-crossover': 'SUV / Crossover',
       'station-wagon': 'Station wagon', 'monovolume': 'Monovolume', 'van': 'Veicolo commerciale'}


def num(v):
    try:
        return None if v in ('', None) else float(v) if '.' in str(v) else int(v)
    except (ValueError, TypeError):
        return None


def cap(s):
    return ' '.join(w[:1].upper() + w[1:] for w in str(s or '').replace('-', ' ').split())


def hid(s):
    return hashlib.sha1(s.encode()).hexdigest()[:12]


# ------------------------------------------------------------------ prezzi
def variante(g, s):
    return ('G' if g else '') + ('S' if s else '') or 'none'


def combinazioni(d):
    """Come il listino di David: per ogni durata/km/anticipo il canone base e i supplementi
    gomme invernali (G) e auto sostitutiva (S). 'I' = gia' incluso."""
    m = {}
    for x in d['offer']:
        k = (x['durata_in_mesi'], x.get('longrun') or '0', x['kilometraggio_annuo'], x['anticipo_no_iva'])
        m.setdefault(k, {})[variante(x.get('pneumatici') == '4W', bool(x.get('relief_car')))] = x
    og = (d.get('pneumatici_offerta_base') or '').lower() == '4w'
    os_ = bool(d.get('relief_offerta_base'))
    out = []
    for v in m.values():
        b = v.get(variante(og, os_)) or v.get('none') or next(iter(v.values()))
        g, s = b.get('pneumatici') == '4W', bool(b.get('relief_car'))
        wg, ws = v.get(variante(True, s)), v.get(variante(g, True))
        sg = 'I' if g else (wg['canone_mensile_no_iva'] - b['canone_mensile_no_iva'] if wg else None)
        ss = 'I' if s else (ws['canone_mensile_no_iva'] - b['canone_mensile_no_iva'] if ws else None)
        out.append((b, sg, ss))
    out.sort(key=lambda t: (int(t[0]['durata_in_mesi']), str(t[0].get('longrun') or '0'),
                            int(t[0]['kilometraggio_annuo']), t[0]['anticipo_no_iva']))
    return out


# ------------------------------------------------------------------ foto
def scarica_img(url, tentativi=5):
    import time
    for i in range(1, tentativi + 1):
        try:
            req = urllib.request.Request(url, headers=UA)
            with urllib.request.urlopen(req, timeout=60) as r:
                data = r.read()
            break
        except Exception:
            if i == tentativi:
                raise
            time.sleep(3 * i)
    im = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_UNCHANGED)
    if im is None:
        raise ValueError('immagine non leggibile')
    return im


def salva_webp(im, path):
    """Ridimensiona e salva. Le trasparenze diventano bianco (le pagine hanno fondo chiaro)."""
    if im.ndim == 3 and im.shape[2] == 4:
        bgr, _ = targhe.su_bianco(im)
    else:
        bgr = im
    # ritaglio dei bordi vuoti (molti render hanno grandi margini bianchi)
    g = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)
    ys, xs = np.nonzero(g < 245)
    if len(xs) > 100:
        pad = int(0.04 * max(bgr.shape[:2]))
        bgr = bgr[max(0, ys.min() - pad):ys.max() + pad, max(0, xs.min() - pad):xs.max() + pad]
    if bgr.shape[1] > LARGHEZZA:
        f = LARGHEZZA / bgr.shape[1]
        bgr = cv2.resize(bgr, None, fx=f, fy=f, interpolation=cv2.INTER_AREA)
    cv2.imwrite(path, bgr, [cv2.IMWRITE_WEBP_QUALITY, 82])


def lavora_foto(args):
    """Scarica, pulisce, salva. Restituisce (url, esito, dettagli). Gira in un processo separato."""
    url, cartella, solo_salva = args
    nome = hid(url) + '.webp'
    try:
        im = scarica_img(url)
        if solo_salva:
            salva_webp(im, os.path.join(cartella, nome))
            return url, 'studio', {'file': nome}
        pulita, esito, det = targhe.pulisci(im, MANUALI.get(url.rsplit('/', 1)[-1]))
        if esito == 'ok':
            salva_webp(pulita, os.path.join(cartella, nome))
        else:  # l'originale si tiene da parte, si usa solo come ultima scelta
            salva_webp(im if im.ndim == 2 or im.shape[2] != 4 else im, os.path.join(cartella, 'orig_' + nome))
        det['file'] = nome if esito == 'ok' else 'orig_' + nome
        return url, esito, det
    except Exception as e:
        return url, 'errore', {'errore': str(e)}


def prepara_foto(offerte, img_dir, cache_path, processi=2):
    cache = json.load(open(cache_path)) if os.path.exists(cache_path) else {}
    # le foto gia' lavorate devono esistere davvero
    cache = {u: v for u, v in cache.items() if v.get('esito') not in ('errore',) and v.get('file')
             and not (v.get('esito') == 'revisione' and u.rsplit('/', 1)[-1] in MANUALI)
             and os.path.exists(os.path.join(img_dir, v['file']))}
    da_fare = []
    for o in offerte:
        u = o['card'].get('main_image')
        if u and u not in cache:
            da_fare.append((u, img_dir, False))
    da_fare = list({a[0]: a for a in da_fare}.values())
    print('Foto nuove da lavorare:', len(da_fare))
    if da_fare:
        with ProcessPoolExecutor(processi) as ex:
            for i, (u, esito, det) in enumerate(ex.map(lavora_foto, da_fare), 1):
                cache[u] = dict(det, esito=esito)
                if i % 20 == 0:
                    print(f'  {i}/{len(da_fare)}')
                    json.dump(cache, open(cache_path, 'w'), indent=1)
    json.dump(cache, open(cache_path, 'w'), indent=1)
    return cache


def foto_studio(d, img_dir, cache):
    """Foto da studio del dettaglio (fornitore di immagini auto): senza targhe, piccole ma pulite."""
    for u in d.get('images') or []:
        if 'jato.com' in u and ('_225' in u or '_45' in u or '_180' in u):
            if u not in cache or not os.path.exists(os.path.join(img_dir, cache[u].get('file', '-'))):
                _, esito, det = lavora_foto((u, img_dir, True))
                if esito == 'errore':
                    continue
                cache[u] = dict(det, esito=esito)
            return cache[u]['file']
    return None


# ------------------------------------------------------------------ catalogo
def crea(sorgente, uscita):
    os.makedirs(os.path.join(uscita, 'img'), exist_ok=True)
    stato_dir = os.path.join(os.path.dirname(os.path.abspath(uscita)), 'stato')
    os.makedirs(stato_dir, exist_ok=True)
    dati = json.load(open(sorgente, encoding='utf-8'))
    offerte = [o for o in dati['offerte'] if o.get('detail')]
    img_dir = os.path.join(uscita, 'img')
    cache_path = os.path.join(stato_dir, 'foto.json')
    cache = prepara_foto(offerte, img_dir, cache_path, processi=int(os.environ.get('PROCESSI', '2')))

    # memoria per modello: foto pulita gia' vista per marca|modello (anche in aggiornamenti passati)
    mem_path = os.path.join(stato_dir, 'foto_modelli.json')
    memoria = json.load(open(mem_path)) if os.path.exists(mem_path) else {}

    righe = []
    for o in offerte:
        c, d = o['card'], o['detail']
        marca = c['brand'].replace('-', ' ').upper()
        modello = (d.get('title') or '').upper().replace(marca, '').strip() or c.get('model', '').upper()
        r = dict(o=o, marca=marca, modello=modello, chiave=f'{marca}|{modello}')
        info = cache.get(c.get('main_image') or '', {})
        r['foto_ok'] = info.get('file') if info.get('esito') == 'ok' else None
        r['foto_orig'] = info.get('file')
        if r['foto_ok'] and TIPO.get(c['type_vetrina']) != 'Usato':
            memoria[r['chiave']] = r['foto_ok']
        righe.append(r)

    man_path = os.path.join(stato_dir, 'foto_manuali.json')
    manuali = json.load(open(man_path)) if os.path.exists(man_path) else {}
    da_controllare, catalogo, csv_rows = [], [], []
    for r in righe:
        o, c, d = r['o'], r['o']['card'], r['o']['detail']
        foto, origine = r['foto_ok'], 'pulita'
        m = manuali.get(str(c['id'])) or manuali.get(r['chiave'])
        if m and os.path.exists(os.path.join(img_dir, m)):
            foto, origine = m, 'pulita'
        if not foto and memoria.get(r['chiave']) and os.path.exists(os.path.join(img_dir, memoria[r['chiave']])):
            foto, origine = memoria[r['chiave']], 'stesso modello'
        if not foto:
            foto = foto_studio(d, img_dir, cache)
            origine = 'studio' if foto else origine
        if not foto and r['foto_orig'] and os.path.exists(os.path.join(img_dir, r['foto_orig'])):
            foto, origine = r['foto_orig'], 'originale'
        if not foto:
            foto, origine = None, 'link esterno'
        if origine != 'pulita':
            da_controllare.append({'id': c['id'], 'auto': d.get('modelFull'), 'foto': origine, 'url': o['url']})

        lista = combinazioni(d)
        base_idx = next((i for i, (b, _, _) in enumerate(lista)
                         if str(b['durata_in_mesi']) == str(c['durata_base'])
                         and str(b['kilometraggio_annuo']) == str(c['kilometraggio_base'])
                         and b['anticipo_no_iva'] == num(d.get('anticipo_base_no_iva'))
                         and str(b.get('longrun') or '0') == str(d.get('longrun_offerta_base') or '0')), 0)
        b0 = lista[base_idx][0]
        mc = d.get('motori_consumi') or {}
        catalogo.append({
            'id': c['id'],
            'tipo': TIPO.get(c['type_vetrina'], 'Nuovo'),
            'veicolo': 'Commerciale' if c.get('type_veicolo') == 'VAN' else 'Auto',
            'marca': r['marca'], 'modello': r['modello'], 'versione': d.get('modelFull'),
            'categoria': CAT.get(c.get('tipologia'), cap(c.get('tipologia'))),
            'alimentazione': mc.get('alimentazione') or cap(c.get('alimentazione')),
            'cambio': cap(c.get('trasmissione')), 'trazione': cap(c.get('trazione')),
            'cv': num(b0.get('cavalli')), 'kw': num(b0.get('potenza_massima_kw') or b0.get('potenza_massima')),
            'posti': num(b0.get('n_posti_omologati')), 'neopatentati': c.get('neopatentati') == 'si',
            'co2': num(b0.get('emissioni_co2')), 'consumo': num(b0.get('consumo_misto')),
            'autonomia': num(b0.get('autonomia')), 'batteria': num(b0.get('capacita_batteria')),
            'lunghezza': num(b0.get('lunghezza')), 'bagagliaio': num(b0.get('dimensione_bagagliaio')),
            'colore': b0.get('colore_carrozzeria'), 'optional': b0.get('optional') or [],
            'targa': b0.get('targa') or None,
            'disponibili': num(c.get('disponibilita')),
            'penali': {'furto': num(d.get('penalita_furto')), 'incidente': num(d.get('penalita_incidente')),
                       'danni': num(d.get('penalita_danni'))},
            'foto': f'img/{foto}' if foto else c.get('main_image'),
            'base': base_idx,
            # [durata, km, km totali (si/no), anticipo IVA escl., canone IVA escl., suppl. gomme, suppl. auto sostitutiva]
            'combo': [[int(b['durata_in_mesi']), int(b['kilometraggio_annuo']), str(b.get('longrun') or '0') == '1',
                       b['anticipo_no_iva'], b['canone_mensile_no_iva'], sg, ss] for b, sg, ss in lista],
        })
        min_canone = min(x[4] for x in catalogo[-1]['combo'])
        csv_rows.append({
            'id': c['id'], 'tipo': catalogo[-1]['tipo'], 'marca': r['marca'], 'modello': r['modello'],
            'versione': d.get('modelFull'), 'categoria': catalogo[-1]['categoria'],
            'alimentazione': catalogo[-1]['alimentazione'],
            'durata_base': b0['durata_in_mesi'], 'km_base': b0['kilometraggio_annuo'],
            'anticipo_base_iva_escl': b0['anticipo_no_iva'], 'canone_base_iva_escl': b0['canone_mensile_no_iva'],
            'canone_minimo_iva_escl': min_canone, 'combinazioni': len(lista),
            'disponibili': c.get('disponibilita'), 'foto': origine, 'link_ayvens': o['url'],
        })

    json.dump(memoria, open(mem_path, 'w'), indent=1, ensure_ascii=False)

    # variazioni rispetto al catalogo precedente
    cat_path = os.path.join(uscita, 'catalogo.json')
    prima = json.load(open(cat_path)) if os.path.exists(cat_path) else {'offerte': []}
    vecchi = {x['id']: x for x in prima['offerte']}
    nuovi = {x['id']: x for x in catalogo}
    def prezzo(x): return x['combo'][x['base']][4]
    variazioni = {
        'nuove': [f"{x['marca']} {x['versione']}" for i, x in nuovi.items() if i not in vecchi],
        'tolte': [f"{x['marca']} {x['versione']}" for i, x in vecchi.items() if i not in nuovi],
        'prezzo_cambiato': [{'auto': f"{x['marca']} {x['versione']}", 'prima': prezzo(vecchi[i]), 'ora': prezzo(x)}
                            for i, x in nuovi.items() if i in vecchi and prezzo(vecchi[i]) != prezzo(x)],
    }

    ora = datetime.now(timezone.utc).isoformat(timespec='seconds')
    json.dump({'aggiornato': dati['scaricato'][:10], 'generato': ora, 'iva': 0.22, 'fonte': 'Ayvens',
               'offerte': catalogo}, open(cat_path, 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
    with open(os.path.join(uscita, 'listino.csv'), 'w', newline='', encoding='utf-8') as f:
        w = csv.DictWriter(f, fieldnames=list(csv_rows[0].keys()))
        w.writeheader()
        w.writerows(csv_rows)
    json.dump(variazioni, open(os.path.join(uscita, 'variazioni.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    stato = {'aggiornato': dati['scaricato'][:10], 'generato': ora, 'offerte': len(catalogo),
             'foto_pulite': sum(1 for x in csv_rows if x['foto'] == 'pulita'),
             'foto_da_controllare': da_controllare,
             'nuove': len(variazioni['nuove']), 'tolte': len(variazioni['tolte']),
             'prezzi_cambiati': len(variazioni['prezzo_cambiato'])}
    json.dump(stato, open(os.path.join(uscita, 'stato.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)

    # pulizia: tolgo le foto non piu' usate da nessuna offerta, dalla cache o dalla memoria
    usate = {x['foto'].split('/', 1)[1] for x in catalogo if x['foto'] and x['foto'].startswith('img/')} \
        | set(memoria.values()) | set(manuali.values())
    for f in os.listdir(img_dir):
        if f not in usate:
            os.remove(os.path.join(img_dir, f))
    print(f"Catalogo: {len(catalogo)} offerte | foto pulite {stato['foto_pulite']} | "
          f"da controllare {len(da_controllare)} | nuove {stato['nuove']} tolte {stato['tolte']} "
          f"prezzi cambiati {stato['prezzi_cambiati']}")
    return stato


if __name__ == '__main__':
    crea(sys.argv[1], sys.argv[2])
