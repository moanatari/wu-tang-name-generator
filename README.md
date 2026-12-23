# Wu-Tang Name Generator

Clone fidèle du [Wu-Tang Name Generator de mess.be](http://www.mess.be/inickgenwuname.php) (2002), reconstruit en boîte noire.

**Essayer en ligne : https://moanatari.github.io/wu-tang-name-generator/**

La page calcule tout dans le navigateur : le nom saisi n'est envoyé nulle part.

## Contenu

- [`index.html`](index.html) : la page de test, avec le générateur porté en JavaScript.
- [`wu_name.py`](wu_name.py) : le clone Python (`python wu_name.py Marie Curie` → `Insane Observer`).
- [`wu_server.py`](wu_server.py) : le même formulaire servi en local.
- [`ANALYSE.md`](ANALYSE.md) : l'algorithme, la méthode, les validations et les limites connues.

Le HTML brut des réponses (`raw/`, `raw0/`), mentionné dans l'analyse, n'est pas publié ; les réponses extraites sont dans `results.jsonl`.

## Tests

```sh
python -m venv .venv && .venv/bin/pip install pytest
.venv/bin/python -m pytest
```

Les tests de `index.html` ont besoin de Chromium ; ils sont ignorés s'il est absent.

## Licence et crédits

Le code de ce dépôt est sous [licence MIT](LICENSE).

Le générateur original est le [Wu-Tang Name Generator](http://www.mess.be/inickgenwuname.php) de [mess.be](http://www.mess.be/) (2002), signé « Bittah Leader ». L'idée, les listes de mots et les pages du site reproduites dans `tests/fixtures/` viennent de mess.be et ne sont pas couvertes par cette licence. Ce projet n'est affilié ni à mess.be ni au Wu-Tang Clan.
