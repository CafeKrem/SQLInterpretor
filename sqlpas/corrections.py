"""Why each correction is written the way it is.

method: how to get from the statement to the answer.
lines: (number of lines of the solution, why). Together they cover the whole solution.
more: (something, why) for what the solution does not show: unused tables, costs...
variants: (other answer that is right too, remark).
"""

from .questions import BY_ID


def explained(question, method, lines, more=(), more_title="", variants=()):
    solution, parts, at = BY_ID[question]["solution"].split("\n"), [], 0
    for size, why in lines:
        parts.append({"text": "\n".join(solution[at:at + size]), "why": why})
        at += size
    assert at == len(solution), question
    return {"method": method, "parts": parts, "more_title": more_title,
            "more": [{"text": t, "why": w} for t, w in more],
            "variants": [{"text": t, "why": w} for t, w in variants]}


CORRECTIONS = {
    "1.1": explained(
        "1.1",
        "On affiche un nom de département (`Departement`) et on teste un numéro de p2i. Ce numéro est "
        "déjà dans `Participation` : deux tables suffisent.",
        [(1, "Seul le nom est demandé."),
         (1, "`Departement` pour le nom, `Participation` pour savoir qui participe à quoi."),
         (1, "La jointure : chaque participation est associée à son département, et à lui seul."),
         (1, "La sélection : uniquement les participations au p2i 8. Pas de `DISTINCT`, car un "
             "département participe au plus une fois à un p2i.")],
        variants=[("SELECT nomDept\nFROM Departement\n"
                   "JOIN Participation ON Departement.numDept = Participation.numDept\n"
                   "WHERE numP2i = 8",
                   "La même jointure, écrite avec `JOIN … ON`.")]),
    "1.2": explained(
        "1.2",
        "On part d'une personne (`Enseignant`), on passe par ses interventions (`Intervention`), on "
        "arrive aux p2i (`P2i`). Trois tables, donc deux jointures.",
        [(1, "Le nom et le numéro sont demandés. `numP2i` existe dans deux tables, d'où `P2i.numP2i`. "
             "`DISTINCT` car plusieurs interventions dans un même p2i donneraient plusieurs lignes."),
         (1, "`P2i` est nécessaire ici, car on affiche son nom."),
         (2, "Le nom et le prénom : une autre personne s'appelle Raime."),
         (1, "Première jointure : les interventions de cette personne."),
         (1, "Deuxième jointure : le p2i de chaque intervention."),
         (1, "`DESC`, car l'ordre demandé est décroissant. `P2i.numP2i` conviendrait aussi, les deux "
             "valeurs sont égales.")]),
    "1.3": explained(
        "1.3",
        "« Jamais » ne se vérifie pas sur une seule ligne. On cherche d'abord les p2i où TC est "
        "intervenu, puis on prend tous les autres.",
        [(2, "On affiche des noms de p2i. `P2i` suffit à l'extérieur, et chaque p2i y est une seule "
             "fois : pas de `DISTINCT`."),
         (1, "On garde les p2i dont le numéro n'est pas dans la liste qui suit."),
         (2, "La liste : les numéros des p2i où TC est intervenu. C'est aussi `numP2i`, la même chose "
             "que devant `NOT IN`."),
         (2, "Les deux jointures relient chaque intervention à son enseignant, puis à son département."),
         (1, "Ici on écrit bien `=`. La négation est dans le `NOT IN`, pas dans cette condition.")],
        variants=[("SELECT nomP2i\nFROM P2i\nWHERE NOT EXISTS (\n  SELECT *\n"
                   "  FROM Enseignant, Departement, Intervention\n"
                   "  WHERE Departement.numDept = Enseignant.numDept\n"
                   "  AND Enseignant.idEnseignant = Intervention.idEnseignant\n"
                   "  AND nomDept = 'TC'\n  AND Intervention.numP2i = P2i.numP2i)",
                   "Avec `NOT EXISTS` : il n'existe aucune intervention de TC dans ce p2i. Le résultat est "
                   "le même.")]),
    "1.4": explained(
        "1.4",
        "Les informations à afficher sont toutes dans `Etudiant`. La table `P2i` ne sert qu'à un test, "
        "le nombre de places : elle peut rester dans la requête intérieure.",
        [(2, "`numP2i` est déjà dans `Etudiant`. Pas de `DISTINCT` : deux étudiants peuvent avoir le "
             "même nom, et ils comptent tous les deux."),
         (1, "Les groupes AMERINSA, 86, 87 et 88, bornes comprises."),
         (1, "L'année d'affectation."),
         (1, "Le p2i de l'étudiant doit faire partie de la liste qui suit."),
         (3, "La liste : les p2i de plus de 75 places. « Strictement supérieur » s'écrit `>`.")],
        variants=[("SELECT nomEtud, prenomEtud, numP2i\nFROM Etudiant\nWHERE groupe IN (86, 87, 88)\n"
                   "AND anneeAffectation = 2025\nAND numP2i IN (\n  SELECT numP2i\n  FROM P2i\n"
                   "  WHERE nbPlaces > 75)",
                   "Les trois groupes donnés dans une liste. `groupe BETWEEN 86 AND 88` convient aussi.")]),
    "1.5": explained(
        "1.5",
        "Un couple de p2i, ce sont deux interventions à comparer. Une ligne n'en contient qu'une : il "
        "faut donc prendre `Intervention` deux fois.",
        [(1, "Le nom, les deux p2i du couple et l'année. `DISTINCT` car plusieurs interventions dans les "
             "mêmes p2i la même année donneraient le même couple."),
         (1, "`i1` et `i2` sont deux exemplaires de la même table, comme deux copies sur papier."),
         (1, "Même enseignant pour les deux interventions."),
         (1, "Deux p2i différents, sinon chaque intervention formerait un couple avec elle-même."),
         (1, "Même année."),
         (1, "La jointure avec `Enseignant`, pour obtenir le nom. Une seule suffit, car `i1` et `i2` ont "
             "déjà le même enseignant.")],
        variants=[("SELECT DISTINCT nomEns, i1.numP2i, i2.numP2i, i1.anneeInter\n"
                   "FROM Enseignant, Intervention i1, Intervention i2\n"
                   "WHERE i1.idEnseignant = i2.idEnseignant\nAND i1.numP2i < i2.numP2i\n"
                   "AND i1.anneeInter = i2.anneeInter\nAND i1.idEnseignant = Enseignant.idEnseignant",
                   "Avec `<`, chaque couple n'est donné qu'une fois : (2, 5) sans (5, 2). "
                   "C'est juste aussi.")]),
    "1.6": explained(
        "1.6",
        "« Par enseignant et par module » donne le `GROUP BY`. « Volume total » donne `SUM`. « Plus d'un "
        "p2i » se vérifie sur un groupe entier, donc dans `HAVING`.",
        [(1, "Les deux colonnes du groupement, puis la somme des heures de chaque groupe. "
             "L'identifiant suffit : pas besoin de `Enseignant`."),
         (1, "Tout est dans `Intervention`."),
         (1, "Les 5 années précédant 2025 : 2020, 2021, 2022, 2023 et 2024. Ce test porte sur chaque "
             "ligne, il se fait avant le groupement."),
         (1, "Un groupe par couple (enseignant, module)."),
         (1, "On garde les groupes qui contiennent au moins deux p2i différents. Sans `DISTINCT`, deux "
             "interventions dans le même p2i suffiraient.")],
        variants=[("SELECT idEnseignant, nomModule, SUM(volume) AS 'volume total'\nFROM Intervention\n"
                   "WHERE anneeInter BETWEEN 2020 AND 2024\nGROUP BY idEnseignant, nomModule\n"
                   "HAVING COUNT(DISTINCT numP2i) > 1",
                   "`BETWEEN` comprend les deux bornes, donc on s'arrête à 2024.")]),
    "1.7": explained(
        "1.7",
        "On compte des personnes à partir de leurs interventions. GE participe au p2i : le chemin va "
        "d'`Intervention` à `Participation`, puis à `Departement`.",
        [(1, "Un nombre, donc `COUNT`. `DISTINCT` car une personne peut avoir plusieurs interventions. "
             "Pas de `GROUP BY` : on veut un seul total."),
         (1, "Ni `P2i` ni `Enseignant` : leurs numéros sont déjà dans `Intervention`."),
         (1, "Première jointure, par le p2i : les départements qui participent au p2i de "
             "l'intervention."),
         (1, "Deuxième jointure : le nom de ces départements."),
         (1, "Seulement les p2i où GE participe."),
         (1, "« Contient le mot » : `%` des deux côtés."),
         (1, "L'année demandée.")]),
    "1.8": explained(
        "1.8",
        "On cherche d'abord où se trouve chaque information de la question, puis comment relier ces "
        "tables entre elles.",
        [(1, "Le chemin : étudiant, puis interventions dans le même p2i, puis enseignants, puis leur "
             "département.")],
        more_title="Le rôle de chaque table",
        more=[("Etudiant", "Utile : le nom et le groupe à afficher, et le p2i de l'étudiant."),
              ("Intervention", "Utile : dit quels enseignants interviennent dans ce p2i. Se relie "
                               "directement à `Etudiant` par `numP2i`."),
              ("Enseignant", "Utile : donne le département de chaque enseignant, mais seulement son "
                             "numéro."),
              ("Departement", "Utile : c'est la seule table qui contient le nom « IF »."),
              ("P2i", "Inutile : on ne demande ni le nom du p2i ni son nombre de places."),
              ("Participation", "Inutile : elle parle des départements qui participent, pas des "
                                "enseignants qui interviennent.")]),
    "2.1": explained(
        "2.1",
        "Dans le cahier des charges, repérez les choses décrites par des attributs (des entités) et les "
        "verbes qui relient deux choses (des associations). Les nombres donnent les cardinalités.",
        [(1, "Point 7 : un groupe a un identifiant et un sujet. Il existe par lui-même, c'est donc une "
             "entité, pas un attribut de `Etudiant`."),
         (1, "Points 3 et 4. Un groupe a au plus 7 étudiants, et au moins 2 pour former un groupe : 2..7 "
             "à côté de `Etudiant`. Un étudiant est dans un seul groupe, et dans aucun avant le "
             "démarrage : 0..1 à côté de `GroupeProjet`."),
         (1, "Points 5 et 6. Un groupe est rattaché à un seul p2i : 1 à côté de `P2i`. Un p2i a "
             "plusieurs groupes, et aucun tant qu'ils ne sont pas formés : 0..* à côté de "
             "`GroupeProjet`."),
         (1, "Points 1 et 2. Un étudiant classe de 3 à 8 p2i : 3..8 à côté de `P2i`. Un p2i peut être "
             "classé par beaucoup d'étudiants, ou par aucun : 0..* à côté de `Etudiant`. L'ordre "
             "dépend du couple, il va donc sur l'association.")],
        more_title="Pour le bonus",
        more=[("« est affecté » : 1 devient 0..1", "Quand les étudiants font leur classement, ils ne sont "
                                                  "pas encore affectés à un p2i.")]),
    "2.2": explained(
        "2.2",
        "Prenez les nouveautés de la question 2.1 une par une. Les cardinalités maximales disent quelle "
        "règle appliquer.",
        [(1, "Une entité devient une table."),
         (1, "« appartient » : un étudiant a au plus un groupe. La clé étrangère va donc dans "
             "`Etudiant`."),
         (1, "« concerne » : un groupe a un seul p2i. La clé étrangère va donc dans `GroupeProjet`."),
         (1, "« classe » : plusieurs p2i par étudiant et plusieurs étudiants par p2i. Il faut une table. "
             "La clé (idEtudiant, numP2i) empêche de classer deux fois le même p2i, et `ordre` suit "
             "l'association.")],
        more_title="Vérifier le résultat",
        more=[("« Combien d'étudiants ont classé le p2i 3 en 4e position ? »",
               "SELECT COUNT(*) FROM Classement WHERE numP2i = 3 AND ordre = 4. Une requête aussi simple "
               "montre que le schéma répond au besoin.")]),
    "3.1": explained(
        "3.1",
        "`implications[2]` est le dictionnaire {1 : 15, 4 : 20} : des numéros de p2i et des heures. On "
        "additionne ses valeurs, après avoir vérifié qu'il existe.",
        [(1, "Les deux paramètres de l'énoncé, dans le même ordre."),
         (1, "Le total commence à 0. C'est aussi la bonne réponse pour un département absent."),
         (1, "Un département sans heures n'a pas de clé : sans ce test, `KeyError`."),
         (1, "`.values()` donne les heures. Sans lui, on parcourrait les numéros de p2i."),
         (1, "On ajoute les heures de chaque p2i."),
         (1, "Après la boucle et hors du `if` : la fonction renvoie toujours un nombre.")],
        variants=[("def total_tous_p2i_pour_departement(implications, numero_departement):\n"
                   "    return sum(implications.get(numero_departement, {}).values())",
                   "Plus court : `get` renvoie un dictionnaire vide si le département est absent, et sa "
                   "somme vaut 0.")]),
    "3.2": explained(
        "3.2",
        "On donne le coût de chaque ligne, puis on garde le plus grand.",
        [(1, "m est le nombre de p2i. Un département intervient dans m p2i au maximum."),
         (1, "n n'apparaît pas : on ne parcourt pas les départements, on va directement au bon.")],
        more_title="Le coût de chaque ligne",
        more=[("total = 0", "O(1)"),
              ("if numero_departement in implications.keys()", "O(1) : recherche d'une clé."),
              ("for nb_heures in implications[…].values()", "m tours au maximum."),
              ("total += nb_heures", "O(1), fait m fois : O(m)."),
              ("return total", "O(1)")]),
    "3.3": explained(
        "3.3",
        "Pour chaque déclaration, on ajoute des heures à `implications[departement][p2i]`. Deux clés "
        "peuvent manquer, celle du département et celle du p2i : il faut prévoir les deux cas.",
        [(1, "Les deux paramètres de l'énoncé."),
         (1, "Une seule boucle : chaque déclaration est traitée une fois."),
         (2, "Les quatre valeurs de la liste sont rangées dans quatre variables, dans l'ordre de "
             "l'énoncé. C'est plus lisible que `realisation[1]`."),
         (2, "Premier cas : département absent. On crée son dictionnaire, vide, une seule fois."),
         (1, "Un nom plus court pour le dictionnaire de ce département. Ce n'est pas une copie : le "
             "modifier modifie `implications`."),
         (2, "Second cas : p2i absent. `get(…, 0)` part alors de 0. Sinon, il part des heures déjà "
             "enregistrées."),
         (2, "On range le nouveau total."),
         (1, "Le dictionnaire reçu est modifié sur place : rien à renvoyer.")],
        variants=[("def mise_a_jour(declarations, implications):\n"
                   "    for realisation in declarations:\n"
                   "        nb_heures = realisation[1]\n"
                   "        numero_departement = realisation[2]\n"
                   "        numero_p2i = realisation[3]\n\n"
                   "        implication_departement = implications.get(numero_departement, {})\n"
                   "        total_p2i = implication_departement.get(numero_p2i, 0) + nb_heures\n\n"
                   "        implication_departement[numero_p2i] = total_p2i\n\n"
                   "        implications[numero_departement] = implication_departement",
                   "L'autre solution du sujet. `get(…, {})` crée un dictionnaire qui n'est pas encore dans "
                   "`implications` : la dernière ligne est donc indispensable.")]),
    "3.4": explained(
        "3.4",
        "Même méthode : le coût de chaque ligne, puis le plus grand.",
        [(1, "k est le nombre de déclarations, donc le nombre de tours de la boucle."),
         (1, "Ni n ni m : accéder à une clé d'un dictionnaire ne dépend pas de sa taille.")],
        more_title="Le coût de chaque ligne",
        more=[("for realisation in declarations", "k tours."),
              ("… = realisation", "O(1) : toujours quatre valeurs."),
              ("numero_departement in implications.keys()", "O(1) : recherche d'une clé."),
              ("implications[numero_departement] = {}", "O(1) : ajout d'une clé."),
              ("implication_departement.get(numero_p2i, 0)", "O(1) : lecture par la clé."),
              ("implication_departement[numero_p2i] = total_p2i", "O(1) : écriture par la clé.")]),
}
