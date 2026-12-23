"""Typical wrong answers, by question, with the reason why they are wrong.

SQL answers are run and compared with the correction by the program, which also finds the
words to highlight. In the other answers, [[...]] marks the part that is wrong.
"""

from .questions import BY_ID

S = {q["id"]: q.get("solution", "") for q in BY_ID.values()}


def swap(question, old, new=""):
    """The correction with one thing changed."""
    assert S[question].count(old) == 1, (question, old)
    return S[question].replace(old, new)


def wrong(title, text, why):
    return {"title": title, "text": text, "why": why}


MISTAKES = {
    "1.1": [
        wrong("Jointure oubliée",
              "SELECT nomDept\nFROM Departement, Participation\nWHERE numP2i = 8",
              "Rien ne relie les deux tables : chaque département est associé à chaque participation "
              "du p2i 8. Tous les départements sortent donc, plusieurs fois chacun. Il manque "
              "Departement.numDept = Participation.numDept."),
        wrong("Une table en trop",
              "SELECT nomDept\nFROM Departement, Participation, P2i\n"
              "WHERE Departement.numDept = Participation.numDept\n"
              "AND Participation.numP2i = P2i.numP2i\nAND P2i.numP2i = 8",
              "Le résultat est bon, mais P2i ne sert à rien : Participation contient déjà numP2i. "
              "L'énoncé demande le minimum de tables."),
        wrong("DISTINCT inutile", swap("1.1", "SELECT nomDept", "SELECT DISTINCT nomDept"),
              "Le résultat est bon, mais aucun doublon n'est possible : la clé de Participation est "
              "(numP2i, numDept), donc un département participe au plus une fois au p2i 8."),
    ],
    "1.2": [
        wrong("DISTINCT oublié", swap("1.2", "DISTINCT "),
              "Théo Raime intervient plusieurs fois dans le même p2i (années ou modules différents). "
              "Chaque intervention donne une ligne, donc le même p2i revient plusieurs fois."),
        wrong("Prénom oublié", swap("1.2", 'AND prenomEns = "Théo"\n'),
              "Une autre enseignante s'appelle Raime : ses p2i sont ajoutés au résultat. "
              "L'hypothèse exclut deux personnes ayant le même nom et le même prénom, pas le "
              "même nom seul."),
        wrong("Tri dans le mauvais sens", swap("1.2", " DESC"),
              "ORDER BY trie par ordre croissant par défaut. L'ordre décroissant demande DESC."),
    ],
    "1.3": [
        wrong("« Jamais TC » écrit nomDept <> 'TC'",
              "SELECT DISTINCT nomP2i\nFROM P2i, Intervention, Enseignant, Departement\n"
              "WHERE P2i.numP2i = Intervention.numP2i\n"
              "AND Intervention.idEnseignant = Enseignant.idEnseignant\n"
              "AND Enseignant.numDept = Departement.numDept\nAND nomDept <> 'TC'",
              "Cette requête répond à « où est intervenu au moins un enseignant d'un autre "
              "département ? ». Le p2i 8 sort parce que Théo Raime (FIMI) y intervient, alors que TC "
              "y intervient aussi. « Jamais » demande de chercher les p2i de TC, puis de les exclure."),
        wrong("Négation oubliée", swap("1.3", "NOT IN", "IN"),
              "Sans NOT, on obtient exactement le contraire : les p2i où TC est intervenu."),
        wrong("Comparaison d'un nom avec des numéros",
              swap("1.3", "WHERE numP2i NOT IN", "WHERE nomP2i NOT IN"),
              "La sous-requête renvoie des numéros. Un nom n'est jamais égal à un numéro, donc NOT IN "
              "est toujours vrai et tous les p2i sortent. Les deux côtés du IN doivent désigner la "
              "même chose."),
    ],
    "1.4": [
        wrong("« Strictement » mal lu", swap("1.4", "nbPlaces > 75", "nbPlaces >= 75"),
              "Strictement supérieur à 75 exclut 75. Avec >=, les étudiants d'un p2i de 75 places "
              "exactement sont ajoutés."),
        wrong("OR sans parenthèses",
              swap("1.4", "groupe >= 86 AND groupe <= 88", "groupe = 86 OR groupe = 87 OR groupe = 88"),
              "AND est prioritaire sur OR. La requête se lit : groupe 86, ou groupe 87, ou (groupe 88 "
              "en 2025 dans un grand p2i). Les groupes 86 et 87 échappent aux autres conditions. Il "
              "faut des parenthèses autour des OR, ou IN (86, 87, 88)."),
        wrong("DISTINCT inutile et faux", swap("1.4", "SELECT nomEtud", "SELECT DISTINCT nomEtud"),
              "Deux étudiants différents s'appellent Lucas Garcia et sont dans le même p2i. DISTINCT "
              "les confond et en fait disparaître un."),
    ],
    "1.5": [
        wrong("Année oubliée", swap("1.5", "AND i1.anneeInter = i2.anneeInter\n"),
              "Les deux interventions peuvent alors dater d'années différentes. On obtient des couples "
              "de p2i où l'enseignant n'est pas intervenu la même année."),
        wrong("p2i différents oublié", swap("1.5", "AND i1.numP2i <> i2.numP2i\n"),
              "Chaque intervention est aussi associée à elle-même : des faux couples comme (5, 5) "
              "apparaissent."),
        wrong("DISTINCT oublié", swap("1.5", "DISTINCT "),
              "En 2023, Théo Raime intervient une fois dans le p2i 5 et deux fois dans le p2i 2 : le "
              "couple (5, 2) est trouvé deux fois."),
    ],
    "1.6": [
        wrong("DISTINCT oublié dans COUNT", swap("1.6", "COUNT(DISTINCT numP2i)", "COUNT(numP2i)"),
              "COUNT(numP2i) compte les interventions, pas les p2i. Un enseignant intervenu deux fois "
              "dans le même p2i passe le filtre à tort."),
        wrong("Condition sur le groupe placée dans WHERE",
              "SELECT idEnseignant, nomModule, SUM(volume) AS 'volume total'\nFROM Intervention\n"
              "WHERE anneeInter >= 2020 AND anneeInter < 2025\nAND COUNT(DISTINCT numP2i) > 1\n"
              "GROUP BY idEnseignant, nomModule",
              "WHERE s'exécute avant GROUP BY : les groupes n'existent pas encore, on ne peut donc pas "
              "compter leurs p2i. La requête est refusée. Cette condition va dans HAVING."),
        wrong("Année 2025 comprise", swap("1.6", "anneeInter < 2025", "anneeInter <= 2025"),
              "Les 5 années précédant 2025 vont de 2020 à 2024. Avec <= 2025, on additionne six "
              "années."),
    ],
    "1.7": [
        wrong("DISTINCT oublié", swap("1.7", "DISTINCT "),
              "On compte des interventions au lieu de personnes : un enseignant intervenu dans deux "
              "modules de mathématiques compte deux fois."),
        wrong("Motif LIKE trop strict", swap("1.7", "'%math%'", "'math%'"),
              "math% veut dire « commence par math ». Le module « histoire des mathématiques » "
              "contient le mot mais ne commence pas par lui."),
        wrong("GE pris pour le département de l'enseignant",
              "SELECT COUNT(DISTINCT Intervention.idEnseignant) AS 'nb total enseignant'\n"
              "FROM Intervention, Enseignant, Departement\n"
              "WHERE Intervention.idEnseignant = Enseignant.idEnseignant\n"
              "AND Enseignant.numDept = Departement.numDept\nAND nomDept = \"GE\"\n"
              "AND nomModule LIKE '%math%'\nAND anneeInter = 2025",
              "Cette requête compte les enseignants affectés à GE. L'énoncé parle des p2i où GE "
              "participe : le lien passe par Participation, quel que soit le département de "
              "l'enseignant."),
    ],
    "1.8": [
        wrong("P2i en trop", "Etudiant, [[P2i]], Intervention, Enseignant, Departement",
              "Etudiant et Intervention contiennent toutes les deux numP2i : on les relie directement. "
              "P2i ne servirait que pour son nom ou son nombre de places."),
        wrong("Departement oublié", "Etudiant, Intervention, Enseignant",
              "Enseignant ne contient que numDept. Le nom « IF » se trouve seulement dans "
              "Departement, qui est donc nécessaire."),
        wrong("Participation au lieu d'Intervention",
              "Etudiant, [[Participation]], [[Departement]]",
              "Participation dit quels départements participent à un p2i. La question porte sur les "
              "enseignants qui y interviennent : il faut Intervention et Enseignant."),
    ],
    "2.1": [
        wrong("Les vœux en attributs de Etudiant",
              "Etudiant(idEtudiant, nomEtud, prenomEtud, groupe, "
              "[[voeu1, voeu2, voeu3, voeu4, voeu5, voeu6, voeu7, voeu8]])",
              "Huit colonnes, souvent vides, et compter les étudiants qui ont classé un p2i donné "
              "oblige à les tester toutes. Un classement relie un étudiant et un p2i : c'est une "
              "association n:m « classe », avec l'attribut ordre."),
        wrong("Ordre placé dans P2i", "P2i(numP2i, nomP2i, nbPlaces, [[ordre]])",
              "Un p2i n'a pas un ordre unique : il est 1er pour un étudiant et 4e pour un autre. "
              "L'ordre dépend du couple (étudiant, p2i), il va donc sur l'association « classe »."),
        wrong("Cardinalités inversées sur « appartient »",
              "Association « appartient » : [[Etudiant 0..1, GroupeProjet 2..7]]",
              "Avec les conventions du sujet, cela voudrait dire qu'un groupe a au plus un étudiant et "
              "qu'un étudiant est dans 2 à 7 groupes. C'est l'inverse : 2..7 se place côté Etudiant, "
              "0..1 côté GroupeProjet."),
    ],
    "2.2": [
        wrong("Clé de Classement incomplète",
              "Classement(idEtudiant, numP2i, ordre), [[de clé idEtudiant]]",
              "Avec idEtudiant seul comme clé, un étudiant ne pourrait classer qu'un seul p2i. La "
              "règle 3 donne une clé composée des deux clés étrangères : (idEtudiant, numP2i)."),
        wrong("Clé étrangère du mauvais côté",
              "GroupeProjet(idGrProjet, sujet, [[idEtudiant]])",
              "Un groupe contient jusqu'à 7 étudiants, mais cette colonne n'en retient qu'un. La "
              "règle 2 place la clé étrangère du côté qui n'a qu'un seul correspondant : idGrProjet "
              "dans Etudiant."),
        wrong("Table créée pour « concerne »",
              "GroupeProjet(idGrProjet, sujet)\n[[Concerne(idGrProjet, numP2i)]]",
              "Un groupe est rattaché à un seul p2i : la règle 2 suffit, avec numP2i comme clé "
              "étrangère dans GroupeProjet. Une table séparée est réservée aux associations n:m."),
    ],
    "3.1": [
        wrong("Parcours des clés au lieu des valeurs",
              "def total_tous_p2i_pour_departement(implications, numero_departement):\n"
              "    total = 0\n    if numero_departement in implications:\n"
              "        for nb_heures in [[implications[numero_departement]]]:\n"
              "            total += nb_heures\n    return total",
              "Parcourir un dictionnaire donne ses clés. On additionne les numéros de p2i : "
              "1 + 4 = 5 au lieu de 15 + 20 = 35. Il faut ajouter .values()."),
        wrong("return dans la boucle",
              "def total_tous_p2i_pour_departement(implications, numero_departement):\n"
              "    total = 0\n    if numero_departement in implications:\n"
              "        for nb_heures in implications[numero_departement].values():\n"
              "            total += nb_heures\n            [[return total]]",
              "La fonction s'arrête au premier p2i et renvoie 15. De plus, elle renvoie None si le "
              "département est absent. return doit être aligné avec total = 0."),
        wrong("Département absent non prévu",
              "def total_tous_p2i_pour_departement(implications, numero_departement):\n"
              "    total = 0\n"
              "    for nb_heures in [[implications[numero_departement]]].values():\n"
              "        total += nb_heures\n    return total",
              "Un département sans heures n'a pas de clé dans le dictionnaire : l'appel avec le "
              "département 3 provoque une KeyError au lieu de renvoyer 0."),
    ],
    "3.2": [
        wrong("Tous les départements comptés", "Complexité en [[O(n × m)]] : il y a n départements et "
              "m p2i.",
              "La fonction ne parcourt qu'un seul département. Trouver sa clé coûte O(1), puis la "
              "boucle fait au plus m tours : O(m)."),
        wrong("Recherche de clé jugée linéaire",
              "Complexité en [[O(n + m)]] : [[le test in implications.keys() parcourt les n "
              "départements]].",
              "Chercher une clé dans un dictionnaire est en O(1), voir l'aide-mémoire. Ce serait O(n) "
              "dans une liste ou dans d.values()."),
    ],
    "3.3": [
        wrong("Heures remplacées au lieu d'être ajoutées",
              "def mise_a_jour(declarations, implications):\n"
              "    for id_ens, nb_heures, dept, p2i in declarations:\n"
              "        if dept not in implications:\n            implications[dept] = {}\n"
              "        [[implications[dept][p2i] = nb_heures]]",
              "Les heures déjà enregistrées sont perdues : le département 2 aurait 8 h dans le p2i 1 "
              "au lieu de 15 + 8 = 23."),
        wrong("Clé absente non prévue",
              "def mise_a_jour(declarations, implications):\n"
              "    for id_ens, nb_heures, dept, p2i in declarations:\n"
              "        [[implications[dept][p2i] += nb_heures]]",
              "+= lit d'abord l'ancienne valeur. Pour le p2i 3 du département 2, puis pour le "
              "département 7, la clé n'existe pas encore : KeyError."),
        wrong("Département vidé à chaque tour",
              "def mise_a_jour(declarations, implications):\n"
              "    for id_ens, nb_heures, dept, p2i in declarations:\n"
              "        [[implications[dept] = {}]]\n"
              "        implications[dept][p2i] = implications[dept].get(p2i, 0) + nb_heures",
              "Le dictionnaire du département est remplacé par un dictionnaire vide à chaque "
              "déclaration : tout ce qu'il contenait est effacé. Il ne faut le créer que s'il est "
              "absent."),
    ],
    "3.4": [
        wrong("Dictionnaires comptés comme des boucles",
              "Complexité en [[O(k × n × m)]] : pour chaque déclaration, on cherche le département "
              "puis le p2i.",
              "La recherche d'une clé dans un dictionnaire est en O(1) : elle ne dépend ni de n ni de "
              "m. Il ne reste que la boucle sur les k déclarations : O(k)."),
        wrong("Mauvaise grandeur", "Complexité en [[O(n)]] : il y a une boucle for.",
              "La boucle parcourt declarations, dont la taille est k. Le nombre de départements n ne "
              "change pas le nombre de tours."),
    ],
}
