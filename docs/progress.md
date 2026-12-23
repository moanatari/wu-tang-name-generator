# Ledger — plan: docs/plans/2026-12-09-wu-reverse.md

Ruling: pas de dépôt git ni de commit — l'utilisateur n'a pas demandé de commit — coût si faux : historique absent, ce ledger le remplace.
Ruling: ledger dans docs/progress.md au lieu de .superpowers/sdd — pas de git, scripts sdd inapplicables — coût : nul.
Pre-flight: Task 2 consomme Probe(extractor=...) de Task 1 ; Task 4/6 consomment results.jsonl (format Task 1) — cohérent.
Task 1: complete (tests: pytest -q → 11 passed)
Task 2: complete (1 requête réelle 'a' → 'Violent Magician'; tests: pytest -q → 17 passed). Ruling: ajout des champs output_raw/echo au JSONL — l'écho révèle la normalisation serveur, le brut garde la frontière first/last (\n) — coût : nul.
Bug (systematic-debugging): http_transport décodait avec errors="replace" → octet non-UTF-8 du site (Smilin?, Scratchin?) détruit. Cause racine prouvée (EF BF BD stocké). Fix: decode_body (surrogateescape) + to_text (UTF-8 sinon cp1252) + output_hex + raw en binaire. Tests RED→GREEN, suite 21/21.
Ruling: records n, q, x marqués lossy_decode au lieu d'être renvoyés — l'octet sera révélé par d'autres entrées tombant sur les mêmes mots — coût si faux : 3 mots dont l'octet reste inconnu jusqu'à ce qu'une autre entrée y tombe.
Task 3: complete (p1 36 + p3 46 requêtes, toutes HTTP 200 ; 1 répétition restant à faire).
Task 4: complete (tests: pytest -q → 32 passed). Seule hypothèse à 0 conflit/0 split sur 83 obs : glibc srand(Σ(i+1)·ord, strtolower) + rand(0,44) / rand(0,39). N1=45, N2=40 uniques sur 2..2000. Suivante : score 43.
Ruling: interface consistency() renvoie (conflicts, splits) au lieu de (bool, int) — les splits sont nécessaires pour pénaliser les grands N — coût : nul.
Ruling: Task 5 (phase 2, 676 requêtes) sautée — une hypothèse unique à 0 conflit, N uniques ; la phase 2 n'apporterait rien — coût si faux : le hold-out le révélera.
Task 6: complete — hold-out 1 : 52/53 mots, 21/21 noms ; échec unique Donald Glover = cas spécial. Clone TDD : tests RED (module absent) → GREEN 262, puis suite 315 passed.
Task 7: complete — 'a0' (graine 193) a rempli les indices 29/28 ; 14 + 1 entrées de confirmation : chaque indice ≥ 2 graines distinctes. Hold-out 2 : 17/17 algorithmiques, 11 cas spéciaux découverts. Hold-out 3 (clone) : 10/10 texte et octets.
Ruling: cas spéciaux (Wu-Tang, Donald Glover) intégrés au clone — découverts par échec de hold-out, règle validée ensuite (hold-out 3) — coût si faux : règle de comparaison supposée pour 8 des 10 entrées.
Ruling: la répétition volontaire a été faite sur 'john' — déterminisme confirmé à l'octet — coût : 1 requête.
Ruling: revue finale en auto-revue, pas en sous-agent — consigne système : pas de sous-agent sans demande explicite de l'utilisateur — coût : revue plus faible qu'un regard neuf.
Task 8: complete — ANALYSE.md écrit, chiffres revérifiés par script (13/155 signatures, 22/28 mots distincts p1, 42 noms réalistes).
