# Wu-Tang Name Generator (mess.be, 2002) : rétro-ingénierie en boîte noire

## Résultat

Algorithme du serveur, reconstruit puis validé sur des entrées jamais utilisées pour l'inférer :

```php
$name = strtolower($realname);            // octets UTF-8 ; seules les lettres ASCII changent (locale C)
if (isset($special[$name])) {             // 10 noms codés en dur, comparaison exacte, pas de trim
    echo $special[$name];                 // ex. "donald glover" → Childish Gambino
} else {
    $seed = 0;
    for ($i = 0; $i < strlen($name); $i++) $seed += ($i + 1) * ord($name[$i]);
    srand($seed);                         // PHP 5.6 / Linux → glibc srandom((unsigned int)$seed)
    echo $firsts[rand(0, 44)] . " " . $lasts[rand(0, 39)];   // 45 et 40 mots, lus avec file()
}
```

| Validation (prédictions figées dans un fichier AVANT la requête) | Résultat exact |
|---|---|
| Hold-out 1 : 32 noms réalistes (accents, cyrillique, chinois, `&`, `"`, espaces, 9 000 caractères) | **52/53** mots prédits justes ; **21/21** noms entièrement prédictibles justes ; 11 mots non prédictibles (indice jamais vu) ; le seul échec est *Donald Glover* (cas spécial, voir plus bas) |
| Hold-out 2 : 28 entrées (14 confirmations d'indices, variantes de *Donald Glover*, 9 noms civils du Wu-Tang, l'auteur) | **17/17** entrées passant par l'algorithme justes (34/34 mots) ; **11** échecs, tous des cas spéciaux découverts à cette occasion |
| Hold-out 3 : 10 entrées, prédites par le livrable final `wu_name.py` | **10/10** justes en texte, **10/10** à l'octet près |
| Tests de régression `pytest` : toutes les réponses réelles de `results.jsonl` | **315/315** (texte et octets) |

Le 2ᵉ hold-out n'a **pas** prédit les cas spéciaux : la table a été apprise de ses échecs. La règle de comparaison de cette table n'a été validée qu'ensuite, au hold-out 3.

## Protocole et budget

- **Étape 0** (1 GET) : formulaire `POST /inickgenwuname.php`, champs `realname` et `Submit`. Aucun JavaScript de calcul côté client : le calcul est fait côté serveur (PHP/5.6.40, LiteSpeed, `Vary: User-Agent`). Le certificat HTTPS a **expiré** (certificat cPanel), donc tout est passé en **HTTP simple**, comme les propres liens du site, sans désactiver la vérification TLS.
- **Requêtes** : 1 GET + **155 POST**, toutes en HTTP 200, de 16:22 à 16:43. Détail : p1 37, p3 46, hold-out 32 + 28 + 10, complétion 1, répétition volontaire 1. Jamais plus de 2 threads ; au moins 0,5 s entre deux départs de requête, tous threads confondus. Ces bornes sont vérifiées par les tests de `wu_probe.py` et ne peuvent pas être assouplies. Aucune entrée n'a été envoyée deux fois, sauf la répétition volontaire de `john` (marquée `repeat: true`), qui renvoie les mêmes octets : le générateur est **déterministe**. Aucun 403/429/5xx.
- **Phase 2** (paires `aa`..`zz`, 676 requêtes) **non lancée** : après la phase 3, une seule hypothèse tenait sans aucune contradiction (voir plus bas).

## Ce que montrent les phases 1 et 3

| Test | Observation | Conclusion |
|---|---|---|
| `a` / `A`, `john` / `John` / `JOHN` | sorties identiques | casse normalisée (`strtolower`) |
| `john`, `" john"`, `"john "`, `john smith`, `john  smith`, `smith john`, `johnsmith` | 7 sorties différentes | pas de trim, chaque espace compte, l'ordre compte, aucun découpage en prénom/nom |
| anagrammes `abc acb bac bca cab cba` | `acb`=`bac` et `bca`=`cab` sur les **deux** mots ; `abc`, `cba` distincts | signature exacte d'une somme pondérée à poids linéaires : les paires égales ont même Σ i·cᵢ. Une double collision sur deux paires est quasi impossible avec crc32/md5 |
| lettres seules a-z, 0-9 | 22 premiers mots et 28 derniers distincts sur 36 ; les collisions tombent notamment à des écarts de 7, 46, 53, 60 (prénoms) et 23, 46, 69, mais aussi 40 et 6 (noms) | pas de `S mod N` (7 et 46 premiers entre eux) ; forme typique de `rand()` glibc graine sur une petite somme (presque linéaire, avec des cassures) |
| longueurs `a`…`a`×12, préfixes | aucun cycle visible | pas de modulo direct sur la longueur ni sur la somme |
| `o'neil`, `jean-luc`, `!`, `.`, `é`, `josé`, `""` | réponses normales ; `""` → *Arrogant Ambassador* | pas d'échappement ; vide → graine 0, que glibc remplace par 1 |

## Hypothèses testées (`analyze.py`, sur les 83 observations p1+p3)

L'ordre des listes est inconnu, donc chaque hypothèse (nom → indices) est jugée sur sa **cohérence**. Un *conflit* est un indice qui mène à deux mots différents ; c'est impossible si l'hypothèse est juste. Un *split* est un même mot atteint par deux indices, ce qui n'est possible que si la liste contient des doublons. Pour chaque liste, N parcourt 2..300 et on garde le meilleur. Score = conflits + splits, sur les deux listes (sortie brute : `docs/scan_p1_p3.txt`).

| Famille | Meilleur score | Verdict |
|---|---|---|
| somme ASCII mod N | 94 | rejetée ; contredite aussi directement par `abc` ≠ `cba` |
| somme pondérée par la position mod N (poids i, i+1, i+2, n−i) | 84 à 97 | rejetée : les écarts 7 et 46 entre lettres de même mot sont incompatibles avec un module |
| crc32 (non signé / signé) mod N | 92 / 95 | rejetée |
| md5 (32 bits hauts / bas) mod N | 98 / 94 | rejetée |
| première / dernière lettre | 132 / 132 | rejetée (`john smith` ≠ `johnsmith` ≠ `john `) |
| moitiés du nom (somme de chaque moitié) | 111 à 123 | rejetée |
| longueur | 116 | rejetée (toutes les lettres seules diffèrent) |
| `mt_srand`/`mt_rand` PHP 5 (avec ou sans le bug de twist), toutes graines, `rand(0,N-1)` ou `%N`, tout ordre de tirage | ≥ 85 | rejetée |
| `srand`/`rand` glibc avec les autres graines (somme, poids i / i+2 / n−i, crc32, md5…) | ≥ 77 | rejetée |
| **`srand(Σ (i+1)·ordᵢ)` glibc, `rand(0,N−1)`, 1ᵉʳ tirage → 1ᵉʳ mot, 2ᵉ tirage → 2ᵉ mot** | **0** (0 conflit, 0 split) | **retenue**, puis validée en hold-out |

La même graine avec `rand() % N`, ou avec les tirages inversés, score ≥ 43. Les tailles sont **uniques** : sur 2..2000, seuls **N₁ = 45** et **N₂ = 40** donnent 0 conflit et 0 split. Les émulateurs sont vérifiés par des valeurs de référence : glibc `srandom(1)` → 1804289383, 846930886… et MT19937 `init_genrand(1)`. La variante « bug PHP 5 » de `mt_rand` n'a pas pu être comparée à une valeur de référence. C'est sans conséquence ici, puisque toute la famille `mt_rand` est écartée.

## Cas spéciaux (codés en dur)

Découverts au hold-out 2. Ils ont leur propre signature d'octets : ` mot⏎  mot⏎` (espace en tête, double espace), au lieu de `mot⏎ mot⏎`. Cette signature apparaît sur exactement 13 des 155 réponses, toutes listées ci-dessous.

| Entrée (après `strtolower`) | Réponse | Ce qu'aurait donné l'algorithme |
|---|---|---|
| donald glover | Childish Gambino | E-ratic Knight |
| robert diggs | The RZA | Wacko Menace |
| gary grice | GZA | Zexy Mercenary |
| russell jones | Ol’ Dirty Bastard | Mad Dreamer |
| clifford smith | Method Man | Tuff Wizard |
| corey woods | Raekwon | X-cessive Ninja |
| dennis coles | Ghostface Killah | Drunken Mercenary |
| jason hunter | Inspectah Deck | Lazy-assed Assassin |
| lamont hawkins | U-God | Misunderstood Mastermind |
| elgin turner | Masta Killa | X-pert Bandit |

Règle de comparaison : le nom en minuscules est comparé tel quel, sans trim. `Donald Glover`, `donald glover`, `DONALD GLOVER` et `robert diggs` déclenchent le cas spécial ; `"Donald Glover "`, `"Robert Diggs "` et `Donald McKinley Glover` passent par l'algorithme. Ces trois derniers étaient prédits justes. *Pieter Dom* (l'auteur, qui signe « Bittah Leader ») **n'est pas** un cas spécial : c'est simplement la sortie de l'algorithme pour son nom. *Darryl Hill* (Cappadonna) n'est pas dans la table.

## Établi / incertain

**Établi** (prédit avant requête, puis confirmé) : l'algorithme ci-dessus ; les tailles 45/40 ; les deux listes complètes (chaque indice confirmé par au moins 2 graines distinctes) ; les entrées hachées comme octets UTF-8 sans minuscule hors ASCII (`ÉLISE DURAND`, cyrillique, chinois) ; pas d'échappement HTML avant le calcul (`&`, `"`) ; la graine tronquée à 32 bits (`z`×9000, graine 4 941 549 000) ; la règle de comparaison des cas spéciaux.

**Incertain / limites** :
- **D'autres cas spéciaux peuvent exister.** L'espace des noms possibles est infini et une boîte noire ne peut pas l'exclure. Seuls ont été testés les noms civils des 9 membres, Cappadonna, l'auteur et 42 noms réalistes variés.
- La règle de comparaison n'a été vérifiée que pour 2 des 10 entrées (*donald glover*, *robert diggs*) ; elle est supposée identique pour les 8 autres.
- Une liste de 90 mots où chaque mot serait doublé côte à côte serait indiscernable d'une liste de 45. C'est sans effet sur les sorties.
- Le clone reproduit le serveur **tel qu'il est aujourd'hui** (PHP 5.6 + glibc). Si l'hébergeur passait à PHP ≥ 7.1, où `rand()` est un alias de `mt_rand()`, les noms du site changeraient.
- **Affichage :** le site déclare UTF-8 mais sert `’` comme l'octet 0x92 (Windows-1252), qu'un navigateur affiche « � ». `wu_name()` rend le caractère voulu `’` ; `wu_name_bytes()` rend les octets exacts.
- Noms au-delà de 9 000 caractères : non testés.

## Incident corrigé en cours de route

La première version de la sonde décodait les réponses avec `errors="replace"`, ce qui détruisait l'octet 0x92 (*Smilin�*). La cause a été prouvée (EF BF BD stocké), puis corrigée en TDD : décodage sans perte, champ `output_hex`, HTML brut stocké en binaire. Les 3 réponses touchées (`n`, `q`, `x`) sont marquées `lossy_decode` dans `results.jsonl` et n'ont pas été renvoyées. L'octet a été retrouvé grâce à d'autres entrées tombant sur les mêmes mots (*Scratchin’* via `smith john`, *Smilin’* via `ad`).

## Fichiers

- `wu_probe.py` : sonde polie (limiteur global, cache, politique d'arrêt) ; `collect.py` : CLI de collecte ; `results.jsonl` : les 155 réponses brutes ; `raw/` : HTML brut des 40 premières ; `raw0/` : page du formulaire (étape 0).
- `analyze.py` : émulateurs glibc et `mt_rand`, familles d'hypothèses, score de cohérence ; `docs/scan_p1_p3.txt` : sortie du scan.
- `holdout.py` + `holdout*_predictions.json` : prédictions figées (horodatées) avant chaque hold-out.
- `wu_name.py` : le clone (`wu_name(real_name) -> str`, `wu_name_bytes(real_name) -> bytes`), sans dépendance à `analyze.py`.
- `words_first.txt` / `words_last.txt` : 45 et 40 mots, ligne k = indice k, note de complétude en en-tête.
- `tests/` : 315 tests (`.venv/bin/python -m pytest`).

Usage : `.venv/bin/python wu_name.py Marie Curie` → `Insane Observer`.
