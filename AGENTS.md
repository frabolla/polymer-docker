# Regole di progetto — Polymer Docker

## Consenso esplicito obbligatorio per Git (`commit` e `push`)

- **NON eseguire mai `git commit` né `git push` autonomamente** dopo aver modificato file di questo repository.
- Dopo ogni modifica, mostra brevemente cosa è stato cambiato/verificato e **chiedi sempre esplicitamente il consenso all'utente** prima di eseguire `git commit` o `git push`.
- Esegui `git commit` e/o `git push` **solo** dopo che l'utente li ha esplicitamente autorizzati.

## Richiesta esplicita di aggiornamento `VERSION` dopo cambiamenti significativi

- Ogni volta che vengono apportati **cambiamenti significativi** a Polymer o Polymer-GUI (nuove funzionalità, fix rilevanti, cambi di comportamento o di interfaccia), **chiedi sempre esplicitamente all'utente** se vuole aggiornare il numero di versione nel file `VERSION` (e preparare le relative release notes), in modo che gli utenti finali possano rilevare la disponibilità dell'aggiornamento tramite il sistema di update check.

## Numero di versione a ogni pubblicazione

- A ogni nuova pubblicazione su GitHub aumenta di 1 l'ultima cifra di `VERSION` (X.Y.Z diventa X.Y.Z+1), senza chiedere, così chi fa le prove riconosce la copia che sta usando. Per commit e push resta obbligatorio il consenso descritto sopra.
