"""Course reminders: one chapter per notion, with its usual mistakes.

In the texts, `code` is shown as code. In the examples of mistakes, [[...]] marks the words
that matter. The tests run every SQL and Python example: a "wrong" one is refused or gives
another result than the "right" one, unless `same` says that the result is the same.
"""


def mistake(title, wrong, right, why, same=False):
    return {"title": title, "wrong": wrong, "right": right, "why": why, "same": same}


def chapter(id, title, summary, points, example=None, mistakes=(), table=None, kind="sql"):
    """example = (what it looks for, code)."""
    return {"id": id, "title": title, "summary": summary, "points": points, "kind": kind,
            "example": example and {"text": example[0], "code": example[1]},
            "mistakes": list(mistakes), "table": table}


COURSE = [
    {"title": "Requêtes SQL", "chapters": [
        chapter(
            "ordre", "L'ordre d'exécution",
            "Une requête ne s'exécute pas dans l'ordre où elle s'écrit.",
            ["On écrit `SELECT … FROM … WHERE … GROUP BY … HAVING … ORDER BY`.",
             "Elle s'exécute dans cet ordre : `FROM` (prendre les lignes), `WHERE` (garder les bonnes "
             "lignes), `GROUP BY` (faire des groupes), `HAVING` (garder les bons groupes), `SELECT` "
             "(choisir les colonnes), `DISTINCT` (enlever les doublons), `ORDER BY` (ordonner).",
             "Chaque clause ne voit que ce que les précédentes ont produit. C'est ce qui explique "
             "presque toutes les erreurs de placement.",
             "Pour écrire une requête, suivez l'ordre d'exécution : quelles tables, quelles lignes, "
             "quels groupes, puis seulement quelles colonnes."],
            ("Le volume par enseignant depuis 2020, s'il dépasse 15 h, du plus grand au plus petit.",
             "SELECT idEnseignant, SUM(volume) AS total\nFROM Intervention\nWHERE anneeInter >= 2020\n"
             "GROUP BY idEnseignant\nHAVING SUM(volume) > 15\nORDER BY total DESC"),
            [mistake("Clauses dans le mauvais ordre",
                     "SELECT numP2i, COUNT(*)\nFROM Intervention\nGROUP BY numP2i\n"
                     "[[WHERE anneeInter = 2025]]",
                     "SELECT numP2i, COUNT(*)\nFROM Intervention\n[[WHERE anneeInter = 2025]]\n"
                     "GROUP BY numP2i",
                     "`WHERE` choisit les lignes avant le regroupement : il s'écrit donc avant "
                     "`GROUP BY`. L'ordre d'écriture des clauses est imposé."),
             mistake("Fonction d'agrégation dans WHERE",
                     "SELECT numP2i\nFROM Intervention\n[[WHERE COUNT(*) > 2]]\nGROUP BY numP2i",
                     "SELECT numP2i\nFROM Intervention\nGROUP BY numP2i\n[[HAVING COUNT(*) > 2]]",
                     "Au moment du `WHERE`, les groupes n'existent pas encore : il n'y a rien à "
                     "compter.")]),
        chapter(
            "tables", "Choisir les tables",
            "Le moins de tables possible : celles dont une colonne sert vraiment.",
            ["Faites deux listes : les colonnes à afficher, et les colonnes à tester. Cherchez dans "
             "quelle table se trouve chacune.",
             "Reliez ensuite ces tables. Si deux tables partagent une même clé, on les relie "
             "directement, sans passer par la table de cette clé.",
             "Une table manque souvent à l'énoncé : « le département IF » est un nom, donc il faut "
             "`Departement`, même si la question ne parle que d'enseignants.",
             "`Participation` : un département participe à un p2i. `Intervention` : un enseignant "
             "intervient dans un p2i. Ce sont deux informations différentes."],
            ("Les interventions faites dans le p2i 7. `numP2i` est déjà dans `Intervention` : `P2i` ne "
             "servirait à rien.",
             "SELECT idEnseignant, anneeInter\nFROM Intervention\nWHERE numP2i = 7"),
            [mistake("Table qui n'apporte rien",
                     "SELECT nomEtud\nFROM Etudiant[[, P2i]]\nWHERE [[Etudiant.numP2i = P2i.numP2i]]\n"
                     "AND P2i.numP2i = 2",
                     "SELECT nomEtud\nFROM Etudiant\nWHERE numP2i = 2",
                     "`numP2i` est déjà dans `Etudiant`. Le résultat est le même, mais la jointure est "
                     "inutile et le sujet demande de l'éviter.", same=True),
             mistake("Participation confondue avec Intervention",
                     "SELECT nomEns\nFROM Enseignant, [[Participation]]\n"
                     "WHERE [[Enseignant.numDept = Participation.numDept]]\nAND numP2i = 7",
                     "SELECT DISTINCT nomEns\nFROM Enseignant, [[Intervention]]\n"
                     "WHERE [[Enseignant.idEnseignant = Intervention.idEnseignant]]\nAND numP2i = 7",
                     "On cherche qui est intervenu dans le p2i 7. La première requête donne les "
                     "enseignants des départements participants, qu'ils y soient intervenus ou non.")]),
        chapter(
            "selection", "Choisir les lignes : WHERE",
            "WHERE teste les lignes une par une et garde celles dont la condition est vraie.",
            ["« Strictement supérieur », « plus de » : `>`. « Au moins », « à partir de » : `>=`.",
             "`BETWEEN 2020 AND 2024` comprend les deux bornes.",
             "`AND` est calculé avant `OR`, comme × avant +. Dès que les deux se mélangent, mettez des "
             "parenthèses.",
             "`groupe IN (86, 87, 88)` remplace trois conditions reliées par `OR`.",
             "`NULL` veut dire « inconnu ». On le teste avec `IS NULL` ou `IS NOT NULL`, jamais avec "
             "`=`."],
            ("Les étudiants des groupes 85 ou 89 affectés au p2i 8.",
             "SELECT nomEtud, groupe\nFROM Etudiant\nWHERE (groupe = 85 OR groupe = 89)\n"
             "AND numP2i = 8"),
            [mistake("OR sans parenthèses",
                     "SELECT nomEtud, groupe\nFROM Etudiant\n"
                     "WHERE [[groupe = 85 OR groupe = 89]]\nAND numP2i = 8",
                     "SELECT nomEtud, groupe\nFROM Etudiant\n"
                     "WHERE [[(]]groupe = 85 OR groupe = 89[[)]]\nAND numP2i = 8",
                     "Sans parenthèses, on lit : groupe 85, ou bien (groupe 89 et p2i 8). Le groupe 85 "
                     "sort quel que soit son p2i."),
             mistake("« et » du français traduit par AND",
                     "SELECT nomEtud\nFROM Etudiant\nWHERE groupe = 86 [[AND]] groupe = 87",
                     "SELECT nomEtud\nFROM Etudiant\nWHERE groupe = 86 [[OR]] groupe = 87",
                     "« Les étudiants des groupes 86 et 87 » : un même étudiant n'est jamais dans les "
                     "deux. La condition porte sur une seule ligne à la fois, donc c'est `OR`."),
             mistake("Borne comprise à tort",
                     "SELECT nomP2i\nFROM P2i\nWHERE nbPlaces [[>=]] 80",
                     "SELECT nomP2i\nFROM P2i\nWHERE nbPlaces [[>]] 80",
                     "« Plus de 80 places » exclut 80. Relisez toujours l'énoncé pour les bornes."),
             mistake("Comparaison avec NULL",
                     "SELECT nomEtud\nFROM Etudiant\nWHERE numP2i [[<> NULL]]",
                     "SELECT nomEtud\nFROM Etudiant\nWHERE numP2i [[IS NOT NULL]]",
                     "Comparer avec une valeur inconnue donne « inconnu », jamais « vrai » : aucune "
                     "ligne ne sort.")]),
        chapter(
            "jointure", "Les jointures",
            "Relier les lignes de deux tables qui parlent de la même chose.",
            ["`FROM A, B` associe chaque ligne de A à chaque ligne de B. La condition de jointure ne "
             "garde que les couples qui vont ensemble.",
             "Elle relie presque toujours une clé étrangère à la clé primaire qu'elle référence : "
             "`Enseignant.numDept = Departement.numDept`.",
             "Pour n tables, il faut au moins n − 1 conditions de jointure. Comptez-les en vous "
             "relisant.",
             "Une colonne présente dans deux tables doit être précédée du nom de sa table.",
             "`FROM A JOIN B ON A.x = B.x` est une autre écriture de `FROM A, B WHERE A.x = B.x`."],
            ("Chaque enseignant avec le nom de son département.",
             "SELECT nomEns, nomDept\nFROM Enseignant, Departement\n"
             "WHERE Enseignant.numDept = Departement.numDept"),
            [mistake("Condition de jointure oubliée",
                     "SELECT nomEns, nomP2i\nFROM Enseignant, Intervention, P2i\n"
                     "WHERE Enseignant.idEnseignant = Intervention.idEnseignant\nAND anneeInter = 2024",
                     "SELECT nomEns, nomP2i\nFROM Enseignant, Intervention, P2i\n"
                     "WHERE Enseignant.idEnseignant = Intervention.idEnseignant\n"
                     "[[AND Intervention.numP2i = P2i.numP2i]]\nAND anneeInter = 2024",
                     "Trois tables demandent deux conditions de jointure. Ici `P2i` n'est reliée à "
                     "rien : chaque intervention est associée à tous les p2i. Un résultat beaucoup trop "
                     "grand est le signe de cet oubli."),
             mistake("Mauvaises colonnes reliées",
                     "SELECT nomEns, nomDept\nFROM Enseignant, Departement\n"
                     "WHERE [[Enseignant.idEnseignant]] = Departement.numDept",
                     "SELECT nomEns, nomDept\nFROM Enseignant, Departement\n"
                     "WHERE [[Enseignant.numDept]] = Departement.numDept",
                     "Les deux colonnes sont des nombres, donc SQL accepte. Mais un numéro "
                     "d'enseignant n'est pas un numéro de département : les deux côtés doivent désigner "
                     "la même chose."),
             mistake("Colonne ambiguë",
                     "SELECT nomEns, [[numDept]]\nFROM Enseignant, Departement\n"
                     "WHERE Enseignant.numDept = Departement.numDept",
                     "SELECT nomEns, [[Enseignant.numDept]]\nFROM Enseignant, Departement\n"
                     "WHERE Enseignant.numDept = Departement.numDept",
                     "`numDept` existe dans les deux tables : il faut dire laquelle, même si les deux "
                     "valeurs sont égales.")]),
        chapter(
            "autojointure", "L'auto-jointure",
            "Utiliser deux fois la même table pour comparer deux de ses lignes.",
            ["À utiliser quand l'énoncé parle de couples, ou de deux éléments ayant quelque chose en "
             "commun : « le même département », « la même année ».",
             "Donnez un alias à chaque exemplaire : `Enseignant e1, Enseignant e2`. Imaginez deux "
             "copies de la table, posées côte à côte.",
             "Écrivez ce qui doit être égal entre les deux, puis ce qui doit être différent.",
             "`e1.id <> e2.id` donne chaque couple dans les deux sens, (A, B) et (B, A). "
             "`e1.id < e2.id` le donne une seule fois."],
            ("Les couples d'enseignants du même département.",
             "SELECT e1.nomEns, e2.nomEns\nFROM Enseignant e1, Enseignant e2\n"
             "WHERE e1.numDept = e2.numDept\nAND e1.idEnseignant < e2.idEnseignant"),
            [mistake("Lignes associées à elles-mêmes",
                     "SELECT e1.nomEns, e2.nomEns\nFROM Enseignant e1, Enseignant e2\n"
                     "WHERE e1.numDept = e2.numDept",
                     "SELECT e1.nomEns, e2.nomEns\nFROM Enseignant e1, Enseignant e2\n"
                     "WHERE e1.numDept = e2.numDept\n[[AND e1.idEnseignant <> e2.idEnseignant]]",
                     "Toute ligne a le même département qu'elle-même. Sans la seconde condition, chaque "
                     "enseignant forme un faux couple avec lui-même."),
             mistake("Une seule ligne pour deux valeurs",
                     "SELECT idEnseignant\nFROM Intervention\n"
                     "WHERE [[numP2i = 2 AND numP2i = 5]]",
                     "SELECT DISTINCT i1.idEnseignant\nFROM [[Intervention i1, Intervention i2]]\n"
                     "WHERE i1.idEnseignant = i2.idEnseignant\n"
                     "AND [[i1.numP2i = 2 AND i2.numP2i = 5]]",
                     "« Intervenu dans le p2i 2 et dans le p2i 5 » : ce sont deux interventions, donc "
                     "deux lignes. Une seule ligne ne peut pas valoir 2 et 5 à la fois.")]),
        chapter(
            "distinct", "Les doublons : DISTINCT",
            "À mettre seulement si des doublons sont possibles, et à justifier.",
            ["`SELECT` garde toutes les lignes. Dès qu'on n'affiche plus la clé, deux lignes "
             "différentes peuvent devenir identiques.",
             "`DISTINCT` s'écrit une fois, juste après `SELECT`, et compare les lignes entières du "
             "résultat.",
             "Pour savoir s'il en faut un, demandez-vous : une même réponse peut-elle être obtenue de "
             "plusieurs façons ?",
             "Pour le justifier, décrivez la situation : « le même enseignant peut intervenir plusieurs "
             "fois dans le même p2i, qui sortirait donc plusieurs fois ».",
             "Deux personnes différentes peuvent avoir le même nom : `DISTINCT` en ferait disparaître "
             "une."],
            ("Les modules enseignés en 2025, chacun une fois.",
             "SELECT DISTINCT nomModule\nFROM Intervention\nWHERE anneeInter = 2025"),
            [mistake("DISTINCT oublié",
                     "SELECT idEnseignant\nFROM Intervention\nWHERE numP2i = 2",
                     "SELECT [[DISTINCT]] idEnseignant\nFROM Intervention\nWHERE numP2i = 2",
                     "Il y a une ligne par intervention, pas par enseignant. Quelqu'un qui est intervenu "
                     "quatre fois sort quatre fois."),
             mistake("DISTINCT qui supprime un homonyme",
                     "SELECT [[DISTINCT]] nomEtud, prenomEtud\nFROM Etudiant\nWHERE numP2i = 8",
                     "SELECT nomEtud, prenomEtud\nFROM Etudiant\nWHERE numP2i = 8",
                     "Deux étudiants s'appellent Lucas Garcia. Ce ne sont pas des doublons : chaque ligne "
                     "de `Etudiant` est une personne différente."),
             mistake("DISTINCT placé devant une seule colonne",
                     "SELECT nomModule, [[DISTINCT]] anneeInter\nFROM Intervention",
                     "SELECT [[DISTINCT]] nomModule, anneeInter\nFROM Intervention",
                     "`DISTINCT` porte sur la ligne entière, pas sur une colonne. La seule exception est "
                     "dans une fonction : `COUNT(DISTINCT numP2i)`.")]),
        chapter(
            "imbriquee", "Les requêtes imbriquées : IN",
            "La requête intérieure donne une liste, la requête extérieure s'en sert.",
            ["Lisez de l'intérieur vers l'extérieur. La requête entre parenthèses doit avoir un sens "
             "toute seule : exécutez-la d'abord.",
             "Elle renvoie une seule colonne, qui désigne la même chose que celle écrite devant `IN`.",
             "Elle ne crée pas de doublons : chaque ligne de la table extérieure est gardée ou non, une "
             "seule fois.",
             "La requête extérieure ne peut afficher que ses propres colonnes. Pour afficher une colonne "
             "de l'autre table, il faut une jointure."],
            ("Les enseignants déjà intervenus dans le p2i 2. Pas besoin de `DISTINCT`.",
             "SELECT nomEns, prenomEns\nFROM Enseignant\nWHERE idEnseignant IN (\n"
             "  SELECT idEnseignant\n  FROM Intervention\n  WHERE numP2i = 2)"),
            [mistake("Colonnes qui ne se correspondent pas",
                     "SELECT nomEns\nFROM Enseignant\nWHERE idEnseignant IN (\n"
                     "  SELECT [[idIntervention]]\n  FROM Intervention\n  WHERE numP2i = 2)",
                     "SELECT nomEns\nFROM Enseignant\nWHERE idEnseignant IN (\n"
                     "  SELECT [[idEnseignant]]\n  FROM Intervention\n  WHERE numP2i = 2)",
                     "On chercherait des numéros d'enseignants dans une liste de numéros "
                     "d'interventions. SQL ne signale rien, mais le résultat n'a aucun sens."),
             mistake("Colonne de la sous-requête affichée dehors",
                     "SELECT nomEns, [[anneeInter]]\nFROM Enseignant\nWHERE idEnseignant IN (\n"
                     "  SELECT idEnseignant\n  FROM Intervention\n  WHERE numP2i = 2)",
                     "SELECT DISTINCT nomEns, [[anneeInter]]\nFROM Enseignant, [[Intervention]]\n"
                     "WHERE Enseignant.idEnseignant = Intervention.idEnseignant\nAND numP2i = 2",
                     "`Intervention` n'existe qu'à l'intérieur des parenthèses. Pour afficher l'année, il "
                     "faut mettre cette table dans le `FROM` extérieur.")]),
        chapter(
            "negation", "« Jamais », « aucun » : NOT IN",
            "Chercher ceux qui l'ont fait, puis prendre tous les autres.",
            ["« Jamais » porte sur toutes les lignes liées à un élément. Or `WHERE` ne regarde qu'une "
             "ligne à la fois : il ne peut pas conclure seul.",
             "Méthode : écrivez la requête affirmative (« ceux où TC est intervenu »), puis excluez son "
             "résultat avec `NOT IN`.",
             "`<> 'TC'` veut dire « au moins un autre que TC », pas « jamais TC ».",
             "Les éléments sans aucune ligne liée (un p2i sans intervention) sortent avec `NOT IN`. "
             "Une jointure les aurait perdus.",
             "Si la sous-requête peut renvoyer `NULL`, ajoutez-y `IS NOT NULL` : un seul `NULL` vide "
             "tout le résultat."],
            ("Les départements qui ne participent pas au p2i 8.",
             "SELECT nomDept\nFROM Departement\nWHERE numDept NOT IN (\n  SELECT numDept\n"
             "  FROM Participation\n  WHERE numP2i = 8)"),
            [mistake("Négation écrite avec <>",
                     "SELECT DISTINCT nomDept\nFROM Departement, Participation\n"
                     "WHERE Departement.numDept = Participation.numDept\nAND [[numP2i <> 8]]",
                     "SELECT nomDept\nFROM Departement\nWHERE numDept [[NOT IN]] (\n  SELECT numDept\n"
                     "  FROM Participation\n  WHERE [[numP2i = 8]])",
                     "La première requête donne les départements qui participent à un autre p2i. IF "
                     "participe au 8 et aussi au 5 : il sort à tort."),
             mistake("NULL dans la liste",
                     "SELECT nomDept\nFROM Departement\nWHERE numDept NOT IN (1, [[NULL]])",
                     "SELECT nomDept\nFROM Departement\nWHERE numDept NOT IN (1)",
                     "Pour le département 2, « 2 est-il différent de NULL ? » reste inconnu. La condition "
                     "n'est donc vraie pour personne et rien ne sort.")]),
        chapter(
            "agregation", "Compter et additionner",
            "COUNT, SUM, AVG, MIN et MAX transforment plusieurs lignes en une valeur.",
            ["`COUNT(*)` compte les lignes. `COUNT(colonne)` compte celles où la colonne n'est pas "
             "`NULL`. `COUNT(DISTINCT colonne)` compte les valeurs différentes.",
             "Demandez-vous ce que représente une ligne. Dans `Intervention`, c'est une intervention, pas "
             "une personne : pour compter des personnes, il faut `COUNT(DISTINCT idEnseignant)`.",
             "`SUM` additionne des valeurs (un volume total), `COUNT` compte des lignes (un nombre "
             "d'interventions).",
             "Une fonction d'agrégation sans `GROUP BY` donne toujours exactement une ligne."],
            ("En 2025 : combien d'interventions, combien d'enseignants, combien d'heures ?",
             "SELECT COUNT(*) AS interventions,\n  COUNT(DISTINCT idEnseignant) AS enseignants,\n"
             "  SUM(volume) AS heures\nFROM Intervention\nWHERE anneeInter = 2025"),
            [mistake("COUNT à la place de SUM",
                     "SELECT [[COUNT]](volume)\nFROM Intervention\nWHERE numP2i = 7",
                     "SELECT [[SUM]](volume)\nFROM Intervention\nWHERE numP2i = 7",
                     "« Volume total » demande d'additionner les heures. `COUNT(volume)` ne dit que "
                     "combien d'interventions il y a eu."),
             mistake("DISTINCT hors de la fonction",
                     "SELECT [[DISTINCT]] COUNT(idEnseignant)\nFROM Intervention\n"
                     "WHERE anneeInter = 2025",
                     "SELECT COUNT([[DISTINCT]] idEnseignant)\nFROM Intervention\n"
                     "WHERE anneeInter = 2025",
                     "`SELECT DISTINCT` agit après le comptage, sur une seule ligne : il ne change rien. "
                     "Pour compter des valeurs différentes, il doit être dans les parenthèses."),
             mistake("DISTINCT dans une somme",
                     "SELECT SUM([[DISTINCT]] volume)\nFROM Intervention\nWHERE numP2i = 7",
                     "SELECT SUM(volume)\nFROM Intervention\nWHERE numP2i = 7",
                     "Deux interventions de 16 h font bien 32 h. Avec `DISTINCT`, 16 n'est additionné "
                     "qu'une fois.")]),
        chapter(
            "groupement", "GROUP BY et HAVING",
            "Un résultat par groupe de lignes, puis un filtre sur les groupes.",
            ["« Par enseignant », « pour chaque p2i », « selon le module » : ces mots donnent les colonnes "
             "du `GROUP BY`.",
             "Chaque groupe donne une seule ligne. Une colonne du `SELECT` est donc soit dans le "
             "`GROUP BY`, soit dans une fonction d'agrégation.",
             "`WHERE` filtre des lignes avant le regroupement, `HAVING` filtre des groupes après. Si la "
             "condition contient `COUNT`, `SUM`, `AVG`…, c'est un `HAVING`.",
             "Groupez sur un identifiant plutôt que sur un nom : deux homonymes seraient réunis."],
            ("Le nombre d'interventions et d'heures par p2i, à partir de 3 interventions.",
             "SELECT numP2i, COUNT(*) AS nombre, SUM(volume) AS heures\nFROM Intervention\n"
             "GROUP BY numP2i\nHAVING COUNT(*) >= 3"),
            [mistake("Colonne absente du GROUP BY",
                     "SELECT numP2i, [[idEnseignant]], SUM(volume)\nFROM Intervention\nGROUP BY numP2i",
                     "SELECT numP2i, [[idEnseignant]], SUM(volume)\nFROM Intervention\n"
                     "GROUP BY numP2i, [[idEnseignant]]",
                     "Dans le groupe du p2i 2, il y a plusieurs enseignants : lequel afficher ? La "
                     "plupart des SGBD refusent ; ce programme en prend un et vous avertit. Groupez aussi "
                     "par enseignant, ou retirez la colonne."),
             mistake("Condition sur les lignes placée dans HAVING",
                     "SELECT numP2i, SUM(volume)\nFROM Intervention\nGROUP BY numP2i\n"
                     "[[HAVING anneeInter = 2025]]",
                     "SELECT numP2i, SUM(volume)\nFROM Intervention\n[[WHERE anneeInter = 2025]]\n"
                     "GROUP BY numP2i",
                     "L'année est une information de chaque intervention, pas du groupe. Il faut choisir "
                     "les lignes avant de les regrouper."),
             mistake("Groupement par nom",
                     "SELECT nomEns, SUM(volume)\nFROM Enseignant, Intervention\n"
                     "WHERE Enseignant.idEnseignant = Intervention.idEnseignant\nGROUP BY nomEns",
                     "SELECT nomEns, SUM(volume)\nFROM Enseignant, Intervention\n"
                     "WHERE Enseignant.idEnseignant = Intervention.idEnseignant\n"
                     "GROUP BY [[Enseignant.idEnseignant,]] nomEns",
                     "Théo Raime et Alice Raime sont réunis dans le même groupe, et leurs heures "
                     "additionnées.")]),
        chapter(
            "like", "Chercher dans un texte : LIKE",
            "Comparer un texte à un motif, où % remplace n'importe quoi.",
            ["`%` remplace une suite quelconque de caractères, même vide. `_` remplace exactement un "
             "caractère.",
             "`'math%'` : commence par. `'%math'` : finit par. `'%math%'` : contient.",
             "`%` et `_` n'ont ce sens qu'avec `LIKE`. Avec `=`, ce sont des caractères ordinaires.",
             "Selon le SGBD, `LIKE` distingue ou non les majuscules. Ce programme ne les distingue pas."],
            ("Les p2i dont le nom contient la lettre i.",
             "SELECT nomP2i\nFROM P2i\nWHERE nomP2i LIKE '%i%'"),
            [mistake("= avec un motif",
                     "SELECT nomP2i\nFROM P2i\nWHERE nomP2i [[=]] 'Sys%'",
                     "SELECT nomP2i\nFROM P2i\nWHERE nomP2i [[LIKE]] 'Sys%'",
                     "`=` chercherait un p2i dont le nom est exactement « Sys% »."),
             mistake("LIKE sans %",
                     "SELECT nomP2i\nFROM P2i\nWHERE nomP2i LIKE 'connectés'",
                     "SELECT nomP2i\nFROM P2i\nWHERE nomP2i LIKE '[[%]]connectés[[%]]'",
                     "Sans `%`, le motif doit correspondre au texte entier.")]),
        chapter(
            "tri", "Ordonner le résultat : ORDER BY",
            "Sans ORDER BY, l'ordre des lignes n'est pas garanti.",
            ["L'ordre est croissant par défaut (`ASC`). Pour un ordre décroissant, ajoutez `DESC`.",
             "Avec plusieurs colonnes, la seconde départage les égalités de la première.",
             "`DESC` ne porte que sur la colonne qui le précède.",
             "`ORDER BY` s'écrit et s'exécute en dernier."],
            ("Les p2i, du plus grand au plus petit.",
             "SELECT nomP2i, nbPlaces\nFROM P2i\nORDER BY nbPlaces DESC"),
            [mistake("DESC oublié",
                     "SELECT nomP2i, nbPlaces\nFROM P2i\nORDER BY nbPlaces",
                     "SELECT nomP2i, nbPlaces\nFROM P2i\nORDER BY nbPlaces [[DESC]]",
                     "Sans précision, le plus petit vient en premier."),
             mistake("Un seul DESC pour deux colonnes",
                     "SELECT groupe, nomEtud\nFROM Etudiant\nORDER BY groupe, nomEtud DESC",
                     "SELECT groupe, nomEtud\nFROM Etudiant\nORDER BY groupe [[DESC]], nomEtud DESC",
                     "Dans la première requête, `groupe` reste croissant : `DESC` ne concerne que "
                     "`nomEtud`.")]),
    ]},
    {"title": "Modélisation", "chapters": [
        chapter(
            "entite", "Le schéma entité-association",
            "Ce dont on parle, ce qui les relie, et combien de fois.", kind="texte",
            points=[
                "Entité : une chose qui existe par elle-même, avec un identifiant et des attributs "
                "(`GroupeProjet`).",
                "Association : un lien entre des entités, souvent un verbe (« participe », « classe »).",
                "Un attribut qui dépend du couple, et pas d'une seule entité, se met sur l'association : "
                "l'ordre d'un classement dépend de l'étudiant et du p2i.",
                "Dans ce sujet, la cardinalité notée à côté d'une entité dit combien d'éléments de cette "
                "entité sont reliés à un seul élément de l'autre côté. « 1 » à côté de `Departement` : "
                "un enseignant a un seul département.",
                "Pour la trouver, partez d'un seul élément et demandez « au moins combien, au plus "
                "combien ? ». Justifiez-la avec une phrase du cahier des charges.",
                "D'autres cours (Merise) notent les cardinalités du côté opposé : vérifiez la convention "
                "utilisée."],
            mistakes=[
                mistake("Clé étrangère dans le schéma conceptuel",
                        "Entité GroupeProjet(idGrProjet, sujet, [[numP2i]])",
                        "Entité GroupeProjet(idGrProjet, sujet)\n"
                        "[[Association « concerne » entre GroupeProjet et P2i]]",
                        "Dans le schéma entité-association, un lien se dessine. La clé étrangère "
                        "n'apparaît qu'au passage au relationnel."),
                mistake("Liste de valeurs en attributs",
                        "Etudiant(idEtudiant, nomEtud, [[voeu1, voeu2, voeu3]])",
                        "[[Association « classe »]] entre Etudiant et P2i, avec l'attribut ordre",
                        "Des colonnes numérotées cachent toujours une association : elles fixent un nombre "
                        "maximum et rendent les recherches pénibles."),
                mistake("Cardinalités inversées",
                        "« estEnPoste » : [[Enseignant 1, Departement 1..*]]",
                        "« estEnPoste » : [[Enseignant 1..*, Departement 1]]",
                        "Relisez la phrase : un enseignant est dans 1 département, donc 1 se note à côté de "
                        "`Departement`. Un département a plusieurs enseignants, donc 1..* se note à côté de "
                        "`Enseignant`.")]),
        chapter(
            "relationnel", "Du schéma aux tables",
            "Trois règles, choisies d'après les cardinalités maximales.", kind="texte",
            points=[
                "Règle 1 : chaque entité devient une table. Son identifiant devient la clé primaire.",
                "Règle 2 : si un élément n'a qu'un seul correspondant (maximum 1), on ajoute dans sa table "
                "une clé étrangère. Un enseignant a un seul département : `numDept` va dans "
                "`Enseignant`.",
                "Règle 3 : si les deux maximums sont supérieurs à 1, l'association devient une table. Sa "
                "clé est formée des deux clés étrangères : `Participation(numP2i, numDept)`.",
                "Les attributs de l'association suivent : avec la clé étrangère (règle 2, comme "
                "`anneeAffectation` dans `Etudiant`) ou dans la nouvelle table (règle 3).",
                "Pour chaque clé étrangère, dites quelle table elle référence."],
            mistakes=[
                mistake("Clé étrangère du mauvais côté",
                        "Departement(numDept, nomDept, [[idEnseignant]])",
                        "Enseignant(idEnseignant, nomEns, prenomEns, [[numDept]])",
                        "Une case ne contient qu'une valeur, alors qu'un département a plusieurs "
                        "enseignants. La clé étrangère va du côté qui n'a qu'un seul correspondant."),
                mistake("Clé incomplète dans une table d'association",
                        "Participation(numP2i, numDept), [[de clé numP2i]]",
                        "Participation(numP2i, numDept), [[de clé (numP2i, numDept)]]",
                        "Une clé ne se répète pas : avec `numP2i` seul, un p2i n'aurait qu'un seul "
                        "département."),
                mistake("Table inutile pour un maximum de 1",
                        "Enseignant(idEnseignant, nomEns, prenomEns)\n[[EstEnPoste(idEnseignant, numDept)]]",
                        "Enseignant(idEnseignant, nomEns, prenomEns, [[numDept]])",
                        "La règle 3 ne sert qu'aux associations dont les deux maximums dépassent 1. Ici, la "
                        "règle 2 suffit et évite une jointure.")]),
    ]},
    {"title": "Dictionnaires et complexité", "chapters": [
        chapter(
            "dictionnaires", "Les dictionnaires Python",
            "Retrouver une valeur à partir de sa clé.", kind="python",
            points=[
                "`d[cle]` lit la valeur, et provoque une `KeyError` si la clé n'existe pas. "
                "`d.get(cle, 0)` renvoie 0 dans ce cas.",
                "`for x in d` parcourt les clés. `d.values()` donne les valeurs, `d.items()` les couples "
                "(clé, valeur).",
                "`cle in d` cherche parmi les clés, jamais parmi les valeurs.",
                "Dans un dictionnaire de dictionnaires, `d[a]` est lui-même un dictionnaire : on écrit "
                "`d[a][b]`. Il faut créer `d[a] = {}` avant d'y écrire.",
                "Une fonction qui modifie le dictionnaire reçu n'a pas besoin de le renvoyer : c'est le "
                "même objet."],
            example=("Compter combien de fois chaque mot apparaît. `resultat` vaut "
                     "{'sql': 2, 'python': 1}.",
                     "resultat = {}\nfor mot in ['sql', 'python', 'sql']:\n"
                     "    resultat[mot] = resultat.get(mot, 0) + 1"),
            mistakes=[
                mistake("Clés parcourues au lieu des valeurs",
                        "heures = {1: 15, 4: 20}\nresultat = 0\nfor h in [[heures]]:\n    resultat += h",
                        "heures = {1: 15, 4: 20}\nresultat = 0\nfor h in [[heures.values()]]:\n"
                        "    resultat += h",
                        "On additionne les numéros 1 et 4 au lieu des heures 15 et 20. Python ne signale "
                        "rien, car les clés sont aussi des nombres."),
                mistake("Clé absente non prévue",
                        "resultat = {}\nfor mot in ['sql', 'sql']:\n    [[resultat[mot] += 1]]",
                        "resultat = {}\nfor mot in ['sql', 'sql']:\n"
                        "    [[resultat[mot] = resultat.get(mot, 0) + 1]]",
                        "`+= 1` lit d'abord l'ancienne valeur. Au premier passage il n'y en a pas : "
                        "`KeyError`."),
                mistake("Recherche d'une valeur avec in",
                        "heures = {1: 15, 4: 20}\nresultat = 20 in [[heures]]",
                        "heures = {1: 15, 4: 20}\nresultat = 20 in [[heures.values()]]",
                        "`in` cherche parmi les clés 1 et 4 : la réponse est False alors que 20 est bien une "
                        "valeur.")]),
        chapter(
            "complexite", "La complexité",
            "Comment le nombre d'opérations grandit avec la taille des données.", kind="texte",
            points=[
                "Regardez d'abord les boucles : une boucle qui fait k tours d'un travail en O(1) coûte "
                "O(k).",
                "Deux boucles imbriquées se multiplient, deux boucles l'une après l'autre "
                "s'additionnent.",
                "Cherchez ensuite les opérations coûteuses cachées dans la boucle, avec le tableau "
                "ci-dessous.",
                "Ne gardez que le terme le plus grand, sans les constantes : O(3n + 2) s'écrit O(n).",
                "Utilisez les lettres de l'énoncé, et dites ce qui est en O(1) dans votre justification."],
            table={"head": ["Opération", "Coût", "Sur quoi ?"], "rows": [
                ["`d[c]`, `d[c] = v`, `d.get(c, 0)`, `c in d`", "O(1)", "dictionnaire, par la clé"],
                ["`v in d.values()`, boucle sur `d`", "O(n)", "dictionnaire, en entier"],
                ["`l[i]`, `l.append(v)`, `l.pop()`", "O(1)", "liste, par l'indice ou à la fin"],
                ["`v in l`, `l.remove(v)`, `l.insert(0, v)`, `l.pop(0)`", "O(n)",
                 "liste, par la valeur ou au début"]]},
            mistakes=[
                mistake("Parcours caché oublié",
                        "for x in l1:          # n tours\n    if x in l2:       # [[O(1)]]\n        …\n"
                        "Donc O(n)",
                        "for x in l1:          # n tours\n    if x in l2:       # [[O(m), l2 est une liste]]\n"
                        "        …\nDonc O(n × m)",
                        "`in` sur une liste compare les éléments un par un. Sur un dictionnaire, ce serait "
                        "bien O(1)."),
                mistake("Toutes les grandeurs multipliées",
                        "Il y a n départements et m p2i, [[donc O(n × m)]]",
                        "La boucle parcourt les m p2i d'un seul département, [[donc O(m)]]",
                        "Une grandeur ne compte que si le programme la parcourt. Cherchez les boucles, pas "
                        "les lettres de l'énoncé."),
                mistake("Boucles successives multipliées",
                        "for x in l1: …   # n tours\nfor y in l2: …   # m tours\n[[Donc O(n × m)]]",
                        "for x in l1: …   # n tours\nfor y in l2: …   # m tours\n[[Donc O(n + m)]]",
                        "La seconde boucle ne commence qu'une fois la première finie. On ne multiplie que si "
                        "l'une est à l'intérieur de l'autre.")]),
    ]},
]

# Chapters to read for each question, most useful first.
FOR_QUESTION = {
    "1.1": ["jointure", "tables"], "1.2": ["jointure", "distinct", "tri"],
    "1.3": ["negation", "imbriquee"], "1.4": ["imbriquee", "selection"],
    "1.5": ["autojointure", "distinct"], "1.6": ["groupement", "agregation", "ordre"],
    "1.7": ["agregation", "like", "tables"], "1.8": ["tables"], "2.1": ["entite"],
    "2.2": ["relationnel"], "3.1": ["dictionnaires"], "3.2": ["complexite"],
    "3.3": ["dictionnaires"], "3.4": ["complexite"], "libre": ["ordre"],
}

# Chapter to review when an answer fails a check (see checker.to_review).
FOR_CHECK = {
    "jointures": "jointure", "tables_en_trop": "tables",
    "distinct_present": "distinct", "tri": "tri", "negation": "negation", "imbriquee": "imbriquee",
    "in_juste": "imbriquee", "auto_jointure": "autojointure", "somme": "agregation",
    "compte_distinct": "agregation", "agregat_seul": "agregation", "groupement": "groupement",
    "groupement_double": "groupement", "having": "groupement", "like": "like",
}
