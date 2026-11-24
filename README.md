# Listino noleggio a lungo termine (Ayvens) e preventivatore per le agenzie

Un solo listino, aggiornato da solo ogni settimana, che alimenta tutti i preventivatori delle agenzie.

## Come funziona

1. **Ogni lunedì mattina** un'attività programmata di Claude Code (istruzioni in `CLAUDE.md`,
   impostazione in `HANDOFF.md`) scarica tutte le offerte
   della vetrina pubblica Ayvens: prezzi per ogni durata, chilometraggio e anticipo, supplementi gomme
   invernali e auto sostitutiva, scheda tecnica, foto.
2. **Le foto vengono pulite**: la targa con il marchio Ayvens diventa una targa bianca/vuota, e la fascia
   Ayvens in fondo alle foto dell'usato viene tagliata. Ogni foto si lavora una volta sola.
   Nessuna auto resta senza foto: se una targa non si pulisce in automatico si usa la foto pulita dello stesso
   modello o la foto da studio; le eccezioni si risolvono una volta per tutte in `pipeline/targhe_manuali.json`.
3. Il risultato va in `docs/` ed è pubblicato da GitHub Pages:
   - `catalogo.json`: il file che leggono tutti i preventivatori (canoni Ayvens IVA esclusa, **senza ricarico**)
   - `img/`: le foto pulite
   - `listino.csv`: una riga per offerta, letta dal Google Sheet master
   - `variazioni.json`: offerte nuove, tolte e prezzi cambiati rispetto alla settimana prima
   - `stato.json`: data, numeri e foto da controllare
   - `demo.html`: il preventivatore di prova
4. **Ogni agenzia** ha la sua pagina con il blocco `pagina/preventivatore.html` incollato in un elemento
   Custom Code. Si cambia solo la CONFIGURAZIONE in fondo al blocco: nome, logo, colori, ricarico, WhatsApp,
   privacy, webhook del CRM. Prezzi e foto si aggiornano da soli per tutte.

## Aggiornare a mano

Rilancia l'attività programmata da Claude Code, oppure su GitHub: scheda **Actions** → *Aggiorna listino* →
**Run workflow** (riserva: stesso aggiornamento, senza la sistemazione delle foto difficili).
In locale:

```
pip install -r pipeline/requirements.txt
python pipeline/scarica.py dati/offerte_ayvens.json
python pipeline/crea_catalogo.py dati/offerte_ayvens.json docs/
python pipeline/verifica.py dati/offerte_ayvens.json docs/
```

## Se una foto non si pulisce

Il riepilogo dell'aggiornamento (in Actions) elenca le foto "da controllare". Per sistemarne una per sempre,
aggiungi in `pipeline/targhe_manuali.json` il nome del file dell'immagine e i 4 angoli della targa in pixel
(oppure `"nessuna"` se la foto non ha la targa Ayvens) e rilancia l'aggiornamento.

## Richieste dal preventivatore

Il modulo manda al webhook del CRM: first_name, last_name, full_name, phone (+39…), email, city, profilo,
quando_serve_auto, quando_chiamare, note, auto, offerta_id, tipo_offerta, durata, km, anticipo,
servizi_aggiuntivi, canone (IVA esclusa, con ricarico), canone_iva_inclusa, prezzi_mostrati, riepilogo,
venditore (dal link `?agente=nome`, altrimenti "Sito"), source, tags, privacy_consenso, marketing_consenso,
privacy_data, pagina, utm_* e click id.

Un link a un'auto precisa: `…/pagina?auto=<id>`. Un link personale del venditore: `…/pagina?agente=simone`.
