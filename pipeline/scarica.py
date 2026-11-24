"""Scarica tutte le offerte di noleggio a lungo termine dalla vetrina pubblica Ayvens.

Stessa logica dello script di David (scarica_offerte.mjs): la pagina elenco e ogni pagina
di dettaglio contengono i dati in un blocco JSON 'serverApp-state'.
Uso: python scarica.py dati/offerte_ayvens.json
"""
import json
import re
import sys
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone

BASE = 'https://noleggio.ayvens.com/it-it/noleggio-lungo-termine/'
UA = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
                    '(KHTML, like Gecko) Chrome/130.0 Safari/537.36'}
STATO = re.compile(r'<script id="serverApp-state" type="application/json">([\s\S]*?)</script>')


def get(url, tentativi=4):
    for i in range(1, tentativi + 1):
        try:
            req = urllib.request.Request(url, headers=UA)
            with urllib.request.urlopen(req, timeout=60) as r:
                return r.read().decode('utf-8')
        except Exception:
            if i == tentativi:
                raise
            time.sleep(2 * i)


def stato(html):
    m = STATO.search(html)
    if not m:
        raise ValueError('serverApp-state non trovato')
    return json.loads(m.group(1))


def _parse(x):
    return json.loads(x) if isinstance(x, str) and x[:1] in '[{' else x


def scarica():
    html = get(BASE)
    st = stato(html)
    vetrina = next(v['b'] for v in st.values()
                   if isinstance(v, dict) and isinstance(v.get('b'), list) and len(v['b']) > 20
                   and isinstance(v['b'][0], dict) and v['b'][0].get('campaignId'))
    slug = {m.group(2): m.group(1) for m in re.finditer(r'dettaglio/([^"?]+)\?id=([0-9a-f]{40})', html)}
    print('Offerte in vetrina:', len(vetrina))

    def dettaglio(card):
        url = f"{BASE}dettaglio/{slug.get(card['campaignId'], card['brand'] + '/x')}?id={card['campaignId']}"
        try:
            s = stato(get(url))
            d = next(v['b'] for v in s.values()
                     if isinstance(v, dict) and isinstance(v.get('b'), dict) and v['b'].get('campaignId') == card['campaignId'])
            d = dict(d)
            for k in ('offer', 'services', 'motori_consumi', 'specifiche', 'dimensioni'):
                if k in d:
                    d[k] = _parse(d[k])
            for k in ('seo', 'campagne_consigliate', 'external_gallery'):
                d.pop(k, None)
            return {'url': url, 'card': card, 'detail': d}
        except Exception as e:
            return {'url': url, 'card': card, 'errore': str(e)}

    with ThreadPoolExecutor(6) as ex:
        offerte = list(ex.map(dettaglio, vetrina))
    errori = [o for o in offerte if 'errore' in o]
    print('Completate:', len(offerte) - len(errori), 'Errori:', len(errori))
    for e in errori:
        print('  ERR', e['url'], e['errore'])
    return {'scaricato': datetime.now(timezone.utc).isoformat(), 'offerte': offerte}


if __name__ == '__main__':
    dati = scarica()
    if len(dati['offerte']) < 50:
        sys.exit('Troppe poche offerte: la pagina Ayvens potrebbe essere cambiata. Niente aggiornamento.')
    with open(sys.argv[1], 'w', encoding='utf-8') as f:
        json.dump(dati, f, ensure_ascii=False)
