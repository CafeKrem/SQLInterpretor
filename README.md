# SQL pas à pas

Un interpréteur SQL pédagogique pour s'entraîner sur l'interrogation ISN3 de novembre 2026.
Il exécute une requête étape par étape et montre, à chaque étape, la table avant et après.

## Lancer

    python3 main.py

Python 3.10 ou plus suffit, rien à installer. La page s'ouvre dans le navigateur
(http://localhost:8321). Options : `--port 8322`, `--no-browser`, `--data DOSSIER`.

## Les deux pages

**Questions.** Les 14 questions du sujet, un champ pour répondre et la correction.
- « Exécuter pas à pas » déroule la requête : texte surligné, arbre de syntaxe (AST), tables avant et
  après, raison pour laquelle chaque ligne est gardée ou éliminée. Survoler une ligne montre d'où
  elle vient.
- « Vérifier » compare le résultat à celui de la correction, sur les données visibles puis sur 40
  jeux de données aléatoires, puis renvoie aux rappels de cours utiles. Les erreurs fréquentes sont reconnues dans la
  réponse (mêmes tables et même résultat sur tous les jeux de données). Les justifications, la
  modélisation et les exercices Python sont à relire soi-même, correction en main.
- « Exemples de réponses fausses » propose 2 ou 3 erreurs typiques par question. On cherche l'erreur,
  puis on ouvre l'explication : les mots fautifs sont surlignés à côté de la correction.
- « Voir la correction » explique la démarche, puis chaque ligne, et donne parfois une autre réponse juste.
- « Rappels de cours » ouvre les notions utiles pour la question. Le bouton du même nom, en haut de
  la page, les montre toutes : 16 notions, avec un exemple et les erreurs fréquentes.
- « Requête libre » accepte toute requête, y compris INSERT, UPDATE et DELETE.

**Comparaison**, dans un second onglet. Deux requêtes côte à côte : différences surlignées dans le texte
et dans les tables, première clause où elles divergent. Les différences sans effet (ordre des
conditions, `a = b` ou `b = a`, virgule ou JOIN) ne sont pas surlignées.

## Deux lectures du FROM

Pour `FROM A, B WHERE A.x = B.x`, le résultat est toujours le même, seul le chemin change.
- **Produit cartésien d'abord** (par défaut) : la définition de SQL. Tous les couples, puis WHERE filtre.
- **Par jointures** : la condition est appliquée dès que les deux tables sont lues. C'est plus proche
  d'un vrai SGBD, dont l'optimiseur évite de construire le produit.

## Données

Le sujet donne le schéma mais aucune ligne : celles de `sqlpas/seed.py` sont inventées. Il y en a
peu, pour que les produits restent lisibles, et elles sont choisies pour qu'oublier une condition ou un DISTINCT donne un résultat visiblement faux.

Tout est conservé dans `data/` : `p2i.sqlite` (les six tables) et `progression.sqlite` (les réponses).
« Réinitialiser les données » ne touche que les tables.

## SQL reconnu

SELECT, DISTINCT, alias, jointures (virgule, INNER, LEFT, RIGHT, FULL, CROSS, NATURAL, USING), WHERE,
GROUP BY, HAVING, ORDER BY, LIMIT, sous-requêtes (IN, EXISTS, ANY, ALL, scalaires, corrélées, dans
FROM), UNION, INTERSECT, EXCEPT, CASE, LIKE, BETWEEN, IS NULL, COUNT, SUM, AVG, MIN, MAX, quelques
fonctions de texte et de calcul, INSERT, UPDATE, DELETE. Pas de CREATE TABLE.

Choix à connaître : LIKE ignore la casse, la division de deux entiers est entière, et `"texte"` est
accepté comme `'texte'`, comme dans la correction du sujet.

## Mettre en ligne sur PythonAnywhere (gratuit)

1. Créer un compte gratuit sur https://www.pythonanywhere.com. Son nom, `NOM` ci-dessous, donne
   l'adresse du site : `https://NOM.pythonanywhere.com`.
2. Sur son ordinateur, dans ce dossier, préparer l'archive (sans le PDF ni vos réponses) :

       rm -f sqlpas.zip && zip -r sqlpas.zip sqlpas web -x '*__pycache__*'

3. Page **Files** : envoyer `sqlpas.zip`. Puis page **Consoles**, ouvrir une console Bash :

       unzip -o sqlpas.zip -d sqlpas-site

4. Page **Web** : « Add a new web app », « Manual configuration », Python 3.10 ou plus.
   Aucun virtualenv n'est nécessaire.
5. Sur la même page, ouvrir le « WSGI configuration file », tout effacer et mettre, avec son `NOM` :

       import sys
       sys.path.insert(0, "/home/NOM/sqlpas-site")
       from sqlpas.online import make_application
       application = make_application()

6. Activer « Force HTTPS », puis cliquer sur « Reload ».

Pour mettre à jour : refaire les étapes 2 et 3, puis « Reload ». Les réponses des visiteurs restent.
Un site gratuit expire au bout d'un mois : il faut revenir le prolonger sur la page **Web**. En cas
d'erreur, le « Error log » de cette page dit pourquoi.

Différences avec la version locale : chaque visiteur a ses propres tables et réponses, retrouvées grâce
à un cookie (donc pas sur un autre appareil). Une requête est arrêtée après 10 secondes. Au-delà de 2000
visiteurs, les données des plus anciennement venus sont effacées.

## Code

| Fichier | Rôle |
|---|---|
| `sqlpas/lexer.py`, `parser.py`, `nodes.py` | texte → AST |
| `sqlpas/binder.py` | vérifie les noms, explique les erreurs |
| `sqlpas/engine.py`, `values.py` | exécution, une étape par transformation |
| `sqlpas/tracing.py`, `explain.py` | contenu et texte de chaque étape |
| `sqlpas/checker.py` | vérification, comparaison, différences |
| `sqlpas/questions.py`, `mistakes.py` | énoncés, corrections, réponses fausses |
| `sqlpas/corrections.py`, `course.py` | explication des corrections, rappels de cours |
| `sqlpas/store.py`, `seed.py`, `server.py` | stockage, données, serveur local |
| `sqlpas/online.py`, `budget.py` | version en ligne, durée maximale d'une requête |
| `web/` | les deux pages |

Tests : `python3 -m unittest`. Ils comparent notamment chaque résultat à celui de SQLite.
