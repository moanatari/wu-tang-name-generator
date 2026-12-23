# Design court — rétro-ingénierie du Wu-Tang Name Generator (mess.be)

## Intention
Clone hors ligne **fidèle** du générateur de mess.be (2002) : même sortie que le site pour toute entrée,
donc algorithme exact + **dictionnaires complets** (aucun indice manquant à la fin si possible).

## Contraintes (de l'utilisateur)
- Site perso : ≤ 2 threads, ≥ 0,5 s entre requêtes, aucune requête dupliquée (cache `results.jsonl`),
  arrêt immédiat + rapport si 403/429/5xx répétés. Aucun contournement de blocage.
- Rien n'est « trouvé » sans validation sur des entrées non utilisées pour l'inférence (hold-out prédit AVANT requête).
- Aucune donnée personnelle de l'utilisateur dans les requêtes (noms de test fictifs/publics uniquement).

## Faits établis à l'étape 0 (1 GET)
- `POST http://www.mess.be/inickgenwuname.php`, champs `realname`, `Submit=Enter the Wu-Tang`.
- Pas de JS de calcul côté client. Serveur PHP/5.6.40, LiteSpeed, `Vary: User-Agent`.
- Certificat HTTPS expiré → **HTTP simple** (le site lui-même lie en http). Pas de désactivation TLS.
- Cas gratuit : « Donald Glover » → « Childish Gambino » (cité par la page).

## Approche retenue (une seule raisonnable)
Sonde polie + cache → phases 1 / 3 (/ 2 si nécessaire) → modèles prédictifs comparés hors ligne → hold-out
→ complétion ciblée du dictionnaire → réimplémentation TDD.
Alternatives écartées : balayage massif (viole l'esprit des contraintes), recherche du code source en ligne
(hors périmètre « boîte noire »).

## Décisions (mes choix, validés par « vas-y »)
- UA fixe et neutre : `wu-probe/0.1 (research; low-rate)`.
- Limiteur **global** : ≥ 0,5 s entre deux requêtes quelles que soient les threads (plus strict que par thread).
- Une seule requête volontairement répétée (`repeat: true` dans le JSONL) pour tester le déterminisme.
- Arrêt : 2 réponses 403/429/5xx consécutives, ou 3 au total → exception, rien d'autre n'est envoyé.
- Famille d'hypothèses ajoutée : PRNG PHP 5.6 (`srand`/`rand` glibc, `mt_srand`/`mt_rand` PHP) seedé par
  crc32/md5/somme de la chaîne — testée hors ligne.
- Comme l'ordre des listes est inconnu, chaque hypothèse (nom → (i, j) mod N) est jugée par **cohérence** :
  un indice ↦ toujours le même mot et inversement ; puis par prédiction sur hold-out.
- Complétion : une fois l'algo validé, calculer pour chaque indice manquant une entrée qui y mène, 1 requête par trou.
- HTML brut des 40 premières réponses conservé dans `raw/`.

## Laissé à l'exécution
Format exact de l'extracteur (selon le HTML de réponse), choix des N candidats, liste des 30 noms hold-out.
