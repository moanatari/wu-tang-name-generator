# Wu-Tang Name Generator — plan de rétro-ingénierie

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Retrouver l'algorithme exact du générateur mess.be et le cloner hors ligne avec des dictionnaires complets.

**Architecture:** `wu_probe.py` (seule porte vers le réseau : limiteur global, cache JSONL, politique d'arrêt) alimente `results.jsonl`.
`analyze.py` évalue hors ligne des familles d'hypothèses (nom → (i, j) mod N) par cohérence. `wu_name.py` est le clone final, testé sur des cas réels.

**Tech Stack:** Python 3.14 stdlib (urllib, concurrent.futures, zlib, hashlib), pytest dans `.venv`.

**Spec:** `wu-reverse/docs/2026-12-09-wu-reverse-design.md`

## Global Constraints
- ≤ 2 threads ; ≥ 0,5 s entre deux requêtes (limiteur global) ; aucune entrée envoyée deux fois sauf la requête `repeat: true` unique.
- 2 statuts 403/429/5xx consécutifs ou 3 au total → `ProbeAbort`, plus aucun envoi, rapport à l'utilisateur.
- URL `http://www.mess.be/inickgenwuname.php`, POST `realname=<x>&Submit=Enter the Wu-Tang`, UA `wu-probe/0.1 (research; low-rate)`, corps encodé UTF-8.
- Aucune donnée personnelle de l'utilisateur dans les entrées.
- Rien n'est « établi » sans hold-out prédit avant requête.
- Si après la phase 3 aucune hypothèse (y compris PRNG PHP) ne tient : STOP et résumé à l'utilisateur.

## Review Focus
- Entrées accentuées (`é`, `ü`) : le site reçoit des octets UTF-8 ; `wu_name` doit calculer sur les mêmes octets → test dans Task 6 avec un cas réel accentué.
- Espaces en tête/queue, espaces multiples : PHP fait-il `trim` ? → cas réels `" john"`, `"john "` en phase 3 + test Task 6.
- Entrée vide / uniquement des espaces : sortie du site → requête phase 3 + test Task 6.
- Entités HTML dans la sortie (`&#39;`, `&amp;`) : l'extracteur doit décoder → test Task 2.
- Noms très longs (> 64 caractères) : débordement 32 bits possible dans une somme/hash → cas hold-out + test Task 6.

---

### Task 1: Sonde polie (sans réseau)

**Files:** Create `wu-reverse/wu_probe.py`, `wu-reverse/tests/test_probe.py`

**Interfaces:**
- Produces: `class Probe(path: str, transport: Callable[[str], tuple[int, str]], min_interval: float = 0.5, workers: int = 2, raw_dir: str | None = None, raw_keep: int = 40)`
  - `Probe.query_many(inputs: list[str], phase: str) -> list[dict]` (respecte le cache, retourne les enregistrements)
  - `Probe.repeat(input: str, phase: str) -> dict` (seule voie pour renvoyer une entrée ; refuse un 2ᵉ appel)
  - `load_cache(path) -> dict[str, dict]` ; `class ProbeAbort(Exception)`
  - Enregistrement JSONL : `{"input", "phase", "status", "output", "first", "last", "ts", "repeat", "raw_file"}`
- `http_transport(realname: str) -> tuple[int, str]` (urllib, timeout 20 s)

- [ ] Tests (transport factice) : `test_cache_skips_known_inputs`, `test_resume_from_existing_jsonl`, `test_min_interval_global` (deux workers, écart mesuré ≥ 0,5 s entre appels), `test_abort_on_two_consecutive_errors` (aucun appel après l'abort), `test_abort_on_three_total_errors`, `test_repeat_only_once`.
- [ ] Les lancer : échec attendu (module absent). Implémenter. Les lancer : PASS.

### Task 2: Extracteur sur une vraie réponse

**Files:** Modify `wu-reverse/wu_probe.py` ; Create `wu-reverse/tests/fixtures/` ; Test `tests/test_probe.py`

**Interfaces:** Produces `extract_name(html: str) -> str | None` (texte décodé des entités, espaces normalisés).

- [ ] UNE requête réelle (`"a"`, phase `p1`) via `Probe` avec un extracteur provisoire qui renvoie `None` ; HTML brut dans `raw/`.
- [ ] Lire le HTML, copier en fixture, écrire `test_extract_from_real_response` (valeur lue à l'œil), `test_extract_decodes_entities`, `test_extract_returns_none_on_form_page` (fixture = la page formulaire de l'étape 0).
- [ ] Implémenter, PASS ; re-extraire l'enregistrement `"a"` depuis son HTML brut (pas de nouvelle requête).

### Task 3: Collecte phases 1 et 3

**Files:** Create `wu-reverse/inputs/p1.txt`, `wu-reverse/inputs/p3.txt`, `wu-reverse/collect.py` (CLI : `python collect.py inputs/p1.txt p1`)

- [ ] p1 : `a`..`z`, `0`..`9` (36).
- [ ] p3 : casse (`john`, `John`, `JOHN`), ordre/espaces (`john smith`, `smith john`, `johnsmith`, `john  smith`, ` john`, `john `), anagrammes (`abc acb bac bca cab cba`), longueurs `a`×2..12, préfixes `ab`..`abcdefghijkl`, accents/ponctuation (`é`, `e`, `josé`, `jose`, `o'neil`, `oneil`, `jean-luc`, `jean luc`, `!`, `.`), vide (`""`), `Donald Glover` mis de côté pour le hold-out (non envoyé ici).
- [ ] 1 répétition volontaire : `Probe.repeat("john", "p3")` → même sortie attendue (déterminisme).
- [ ] Vérifier : nombre de lignes = entrées uniques + 1, aucun statut ≠ 200.

### Task 4: Modèles d'hypothèses

**Files:** Create `wu-reverse/analyze.py`, `wu-reverse/tests/test_analyze.py`

**Interfaces:**
- `consistency(pairs: list[tuple[int, str]]) -> tuple[bool, int]` : (bijection index↔mot cohérente ?, nb de conflits)
- `HYPOTHESES: dict[str, Callable[[bytes, int], tuple[int, int]]]` — au moins : somme ASCII mod N (deux listes, même/différent N), somme pondérée par position, crc32 mod N, md5 (premiers/derniers octets) mod N, 1ʳᵉ/dernière lettre, moitiés du nom, longueur, PRNG PHP 5.6 (`srand(seed)+rand()` glibc TYPE_3 ; `mt_srand(seed)+mt_rand()` PHP 5.6 avec son bug de twist) seedé par crc32/somme/md5, et transformations d'entrée (brut, lower, trim).
- `score(hyp, data, n_first, n_last) -> dict` (conflits par liste) ; `scan(data) -> list` triée.
- [ ] Tests : `consistency` détecte un conflit index↔mot ; émulateur glibc : `srand(1)` → premiers `rand()` = 1804289383, 846930886, 1681692777 ; émulateur `mt_rand` PHP 5.6 : vérifier contre une valeur connue de référence (sinon marquer « non vérifié »).
- [ ] Taille des listes : borne inférieure = nb de mots distincts observés par position.
- [ ] **Point de décision** : une hypothèse à 0 conflit sur les données p1+p3 ? Sinon → phase 2 si elle discriminerait, ou STOP + résumé.

### Task 5 (conditionnelle) : Phase 2 (`aa`..`zz`, 676)
Seulement si Task 4 laisse plusieurs hypothèses ou montre une structure additive à confirmer.

### Task 6: Hold-out, puis clone TDD

**Files:** `wu-reverse/inputs/holdout.txt`, `wu-reverse/holdout_predictions.json`, `wu-reverse/wu_name.py`, `wu-reverse/tests/test_wu_name.py`

- [ ] 30 noms fictifs/publics variés (espaces, accents, > 64 caractères, `Donald Glover`) ; prédictions écrites dans `holdout_predictions.json` AVANT envoi (« inconnu » si l'indice n'a pas de mot connu).
- [ ] Envoyer, comparer, rapporter le taux exact (prédits / prédictibles / total).
- [ ] Tests `test_wu_name.py` paramétrés sur TOUTES les lignes 200 de `results.jsonl` dont les indices sont connus + cas Review Focus ; échec d'abord, puis `wu_name(real_name: str) -> str`.

### Task 7: Dictionnaire complet

- [ ] Pour chaque indice jamais observé, chercher hors ligne une entrée courte qui y mène (prédite), 1 requête par trou ; vérifier que les indices déjà connus prédits dans ces requêtes sont justes (validation supplémentaire).
- [ ] Écrire `words_first.txt` / `words_last.txt` (un mot par ligne, ordre = indice) + note de complétude.

### Task 8: ANALYSE.md et vérification finale
- [ ] Hypothèses testées / rejetées (avec chiffres), établi vs incertain, nb total de requêtes.
- [ ] `pytest -q` complet, sortie citée.
