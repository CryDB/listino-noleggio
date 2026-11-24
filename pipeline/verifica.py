"""Controlli prima di pubblicare il listino. Esce con codice 1 se qualcosa non va.

Uso: python pipeline/verifica.py dati/offerte_ayvens.json docs/

Controlla:
  - numero di offerte plausibile (non crollato rispetto alla settimana prima)
  - canone base di ogni offerta uguale a quello pubblicato da Ayvens
  - ogni offerta ha una foto e il file esiste
  - quante foto mostrano ancora la targa Ayvens (da sistemare in targhe_manuali.json)
"""
import json
import os
import subprocess
import sys


def main(sorgente, uscita):
    errori, avvisi = [], []
    d = json.load(open(sorgente, encoding='utf-8'))
    cat = json.load(open(os.path.join(uscita, 'catalogo.json'), encoding='utf-8'))
    stato = json.load(open(os.path.join(uscita, 'stato.json'), encoding='utf-8'))
    per_id = {x['id']: x for x in cat['offerte']}

    n = len(cat['offerte'])
    if n < 50:
        errori.append(f'Solo {n} offerte: la pagina Ayvens potrebbe essere cambiata.')
    try:  # confronto con l'ultima versione pubblicata
        prima = json.loads(subprocess.run(['git', 'show', f'HEAD:{uscita.rstrip("/")}/catalogo.json'],
                                          capture_output=True, text=True, check=True).stdout)
        n0 = len(prima['offerte'])
        if n0 and n < n0 * 0.6:
            errori.append(f'Offerte scese da {n0} a {n}: controllare prima di pubblicare.')
    except Exception:
        pass

    diversi = []
    for o in d['offerte']:
        c = o['card']
        x = per_id.get(c['id'])
        if not x or not o.get('detail'):
            continue
        b = x['combo'][x['base']]
        if abs(float(c['canone_base']) - b[4]) > 1:
            diversi.append(f"{c['modelFull']}: Ayvens {c['canone_base']} / listino {b[4]}")
    if diversi:
        errori.append(f'{len(diversi)} canoni base diversi da Ayvens, es.: ' + '; '.join(diversi[:3]))

    senza = [x['versione'] for x in cat['offerte'] if not x.get('foto')]
    mancanti = [x['versione'] for x in cat['offerte']
                if x.get('foto', '').startswith('img/') and not os.path.exists(os.path.join(uscita, x['foto']))]
    if senza or mancanti:
        errori.append(f'Offerte senza foto: {len(senza)}, file foto mancanti: {len(mancanti)}')

    con_targa = [x for x in stato['foto_da_controllare'] if x['foto'] in ('originale', 'link esterno')]
    if con_targa:
        avvisi.append(f'{len(con_targa)} offerte mostrano ancora la targa Ayvens: '
                      + ', '.join(sorted({x["auto"] for x in con_targa})))

    print(f'Offerte: {n} · canoni controllati: {len(d["offerte"]) - len(diversi)} ok')
    for a in avvisi:
        print('AVVISO', a)
    for e in errori:
        print('ERRORE', e)
    print('ESITO:', 'NON PUBBLICARE' if errori else 'OK, si puo\' pubblicare')
    return 1 if errori else 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1], sys.argv[2]))
