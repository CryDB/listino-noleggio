# Handoff per David: listino noleggio automatico

**Cosa fa.** Ogni lunedì mattina il tuo Claude scarica le offerte di noleggio a lungo termine dalla vetrina
pubblica Ayvens, pulisce le foto (toglie la targa Ayvens), controlla i prezzi e pubblica un listino unico.
Tutti i preventivatori delle agenzie (BIM Rent e i prossimi) leggono quel listino: se cambia un prezzo,
cambia ovunque. Ogni agenzia mette solo logo, colori e il suo ricarico.

**Cosa serve.** Un account GitHub (gratuito) e il tuo abbonamento Claude con Claude Code.
**Tempo:** circa 30 minuti la prima volta, poi niente: gira da solo.

---

## 1. Crea il repository su GitHub (5 minuti)

1. Vai su github.com e accedi (o crea l'account).
2. In alto a destra **+ → New repository**.
3. Nome: `listino-noleggio`. Visibilità: **Public**, perché GitHub pubblica gratis le pagine solo dai
   repository pubblici. Dentro ci sono solo dati già pubblici di Ayvens e il codice: niente dati dei clienti.
4. Non aggiungere README né altro, premi **Create repository**.

## 2. Carica il pacchetto (10 minuti)

Scompatta `listino-noleggio.zip` sul computer. Poi **un solo modo a scelta**.

**Modo A, consigliato: lo fa Claude Code.** Apri Claude Code (app desktop o terminale) nella cartella
scompattata `listino-ayvens` e scrivi:

> Inizializza git in questa cartella se non c'è già, collega il repository
> https://github.com/TUO-UTENTE/listino-noleggio e carica tutto sul branch main.
> Attenzione: devono andare anche le cartelle nascoste `.github` e il file `docs/.nojekyll`.

**Modo B: GitHub Desktop.** File → Add local repository → scegli la cartella → Publish repository
(nome `listino-noleggio`, togli la spunta "Keep this code private").

*Non usare il caricamento trascinando i file nel sito di GitHub: salta le cartelle nascoste.*

## 3. Accendi la pubblicazione (2 minuti)

1. Nel repository: **Settings → Pages**.
2. Source: **Deploy from a branch**. Branch: **main**, cartella **/docs**. **Save**.
3. Dopo 1-2 minuti apri `https://TUO-UTENTE.github.io/listino-noleggio/demo.html`: devi vedere il
   preventivatore con le offerte e le foto.
4. Manda a Filippo questo indirizzo: `https://TUO-UTENTE.github.io/listino-noleggio/catalogo.json`.
   Lui lo mette nelle pagine delle agenzie.

## 4. Collega Claude al repository (5 minuti)

1. Apri **claude.ai/code** con il tuo account.
2. Collega GitHub se non l'hai già fatto, e autorizza l'app di Claude ad accedere al repository
   `listino-noleggio` (serve per leggerlo e pubblicare gli aggiornamenti).
3. Nelle impostazioni dell'**ambiente** (environment) che userai per l'attività, l'accesso a Internet deve
   arrivare a questi indirizzi (accesso completo oppure dominio per dominio):

    - `noleggio.ayvens.com` (le offerte)
    - `shoponline0prd0we0sa0img.blob.core.windows.net` (le foto)
    - `sslphotos.jato.com` (le foto da studio di riserva)
    - `pypi.org` e `files.pythonhosted.org` (per installare i programmi necessari)

## 5. Crea l'attività programmata (5 minuti)

In Claude Code sul web crea una nuova **attività programmata** (scheduled task):

- **Nome:** Aggiorna listino noleggio
- **Repository:** `listino-noleggio`
- **Quando:** ogni settimana, **lunedì alle 6:00**, ora italiana
- **Ambiente:** quello del punto 4
- **Approvazione:** fai partire le azioni senza chiedere conferma, così l'attività gira anche senza di te.
  Deve poter pubblicare direttamente sul branch **main**.
- **Istruzione da incollare:**

> Esegui l'aggiornamento settimanale del listino seguendo esattamente le istruzioni in CLAUDE.md,
> dal passo 1 al passo 8. Pubblica direttamente sul branch main. Chiudi con il riepilogo del passo 8.

Poi lanciala **subito una volta a mano**, senza aspettare lunedì. La prima volta ci mette 10-15 minuti.
Controlla che:

- nel riepilogo ci sia "OK, si può pubblicare";
- su GitHub, nel repository, compaia un nuovo commit "Listino aggiornato …" (se il listino era già aggiornato
  può non esserci: va bene);
- la pagina `demo.html` mostri la data di oggi.

## 6. Google Sheet master (3 minuti)

1. Nel tuo Google Drive crea un foglio **"Listino Ayvens · master"**.
2. Nella cella **A1** scrivi:
   `=IMPORTDATA("https://TUO-UTENTE.github.io/listino-noleggio/listino.csv")`
3. Il foglio si riempie da solo e si aggiorna quando cambia il listino. È solo da consultare: le modifiche
   fatte nel foglio non vanno nei preventivatori.
4. Condividilo con Filippo e con chi serve.

---

## Ogni settimana: cosa guardare (1 minuto)

Il lunedì apri il riepilogo dell'attività in Claude Code:

- **Tutto ok:** non devi fare niente.
- **"NON PUBBLICARE":** il listino della settimana prima resta online, quindi le pagine non si rompono.
  Rilancia l'attività a mano; se si ripete, avvisa Filippo (di solito vuol dire che Ayvens ha cambiato il sito).
- **Foto ancora da controllare:** Claude prova a sistemarle da solo. Se ne resta qualcuna, l'auto mostra la
  foto originale. Avvisa Filippo se ti sembra brutta.

**Riserva.** Se Claude non è disponibile: repository su GitHub → **Actions → Aggiorna listino → Run workflow**.
Fa lo stesso aggiornamento, ma non sistema le foto difficili.

## Da sapere

- **Prezzi.** Il listino contiene i canoni Ayvens IVA esclusa, **senza ricarico**. Il ricarico (oggi 20 €/mese
  per UP Auto) lo imposta ogni agenzia nella sua pagina.
- **Sito Netlify.** `upauto-preventivi.netlify.app` non viene toccato e continua a funzionare com'è.
- **Costi.** GitHub è gratuito. L'aggiornamento usa la quota del tuo abbonamento Claude per qualche minuto alla
  settimana; il primo giro è il più lungo.
- **Da confermare tu:** che l'uso delle foto Ayvens (ripulite) sulle pagine delle agenzie che rivendono Ayvens
  sia consentito dal tuo mandato.
- **Se cambi utente GitHub o nome del repository**, cambia anche l'indirizzo del catalogo: avvisa Filippo.
