"""The exam: statements and corrections, as given in the PDF.

`checks` names what an SQL answer must contain, `avoid` what it must not (see checker.to_review).
"""

INTRO = {
    "title": "Interrogation écrite ISN3, 2e année, novembre 2026",
    "exercises": {
        "1": "Requêtes SQL",
        "2": "Modélisation",
        "3": "Dictionnaires",
        "libre": "Requête libre",
    },
    "instructions": {
        "1": "Prenez soin d'éliminer les doublons lorsque le résultat ne doit pas en comporter. "
             "Utilisez le nombre minimum de tables possible. Si vous utilisez DISTINCT, "
             "justifiez-en le besoin.",
        "2": "La direction du FIMI souhaite mémoriser les choix et classements des p2i par les "
             "étudiants et, une fois affectés, leur appartenance à des groupes de projet.",
        "3": "implications = {2 : {1 : 15, 4 : 20}, 5 : {4 : 30}} : le département 2 a fait 15 h "
             "dans le p2i 1 et 20 h dans le p2i 4 ; le département 5 a fait 30 h dans le p2i 4. "
             "Une clé n'existe que si le nombre d'heures n'est pas nul.",
        "libre": "INSERT, UPDATE et DELETE modifient vraiment la base, et les questions utilisent "
                 "ensuite ces nouvelles données. « Réinitialiser les données » revient au départ.",
    },
}

QUESTIONS = [
    {
        "id": "1.1", "type": "sql",
        "text": "Quels sont les noms des départements qui participent au p2i numéro 8 ?",
        "skills": "jointure, sélection",
        "solution": "SELECT nomDept\nFROM Departement, Participation\n"
                    "WHERE Departement.numDept = Participation.numDept\nAND numP2i = 8",
        "hints": ["Le nom est dans Departement, le lien avec les p2i est dans Participation.",
                  "La table P2i n'est pas nécessaire : Participation contient déjà numP2i."],
        "checks": ["jointures"],
        "avoid": ["tables_en_trop", "distinct_present"],
    },
    {
        "id": "1.2", "type": "sql", "justify": True,
        "text": "Quels sont les noms et les numéros des p2i où est déjà intervenu Monsieur Théo "
                "Raime, classés par ordre décroissant sur le numéro ?\nHypothèse : on suppose "
                "qu'il n'y a pas d'homonyme (deux personnes ayant le même nom et le même prénom).",
        "skills": "sélection, DISTINCT, double jointure, tri",
        "solution": "SELECT DISTINCT nomP2i, P2i.numP2i\nFROM P2i, Intervention, Enseignant\n"
                    "WHERE nomEns = \"Raime\"\nAND prenomEns = \"Théo\"\n"
                    "AND Enseignant.idEnseignant = Intervention.idEnseignant\n"
                    "AND Intervention.numP2i = P2i.numP2i\nORDER BY Intervention.numP2i DESC",
        "hints": ["Trois tables : la personne, ses interventions, les p2i concernés.",
                  "Théo Raime peut intervenir plusieurs fois dans le même p2i : que se passe-t-il "
                  "dans le résultat ?"],
        "justification": "Un même enseignant peut faire plusieurs interventions dans le même p2i "
                         "(années ou modules différents) : sans DISTINCT, ce p2i apparaîtrait "
                         "plusieurs fois.",
        "checks": ["jointures", "distinct_present", "tri"],
    },
    {
        "id": "1.3", "type": "sql",
        "text": "Quels sont les noms des p2i où n'est jamais intervenu aucun enseignant du "
                "département de nom TC ?",
        "skills": "requêtes imbriquées, NOT IN",
        "solution": "SELECT nomP2i\nFROM P2i\nWHERE numP2i NOT IN (\n"
                    "  SELECT numP2i\n  FROM Enseignant, Departement, Intervention\n"
                    "  WHERE Departement.numDept = Enseignant.numDept\n"
                    "  AND Enseignant.idEnseignant = Intervention.idEnseignant\n"
                    "  AND nomDept = 'TC')",
        "hints": ["« Jamais » ne s'écrit pas avec nomDept <> 'TC' : cette condition garderait un "
                  "p2i dès qu'un enseignant d'un autre département y intervient.",
                  "Cherchez d'abord les p2i où TC est intervenu, puis prenez tous les autres."],
        "checks": ["negation"],
        "avoid": ["tables_en_trop", "distinct_present"],
    },
    {
        "id": "1.4", "type": "sql",
        "text": "Quels sont les noms et prénoms des étudiants AMERINSA qui ont été affectés en 2025 "
                "à un p2i dont le nombre maximum de places disponibles est strictement supérieur à "
                "75 ? Le résultat doit indiquer le numéro du p2i. Utilisez une requête imbriquée.\n"
                "Indication : les étudiants de deuxième année AMERINSA sont dans les groupes de "
                "numéros 86, 87 et 88.",
        "skills": "requête imbriquée, IN",
        "solution": "SELECT nomEtud, prenomEtud, numP2i\nFROM Etudiant\n"
                    "WHERE groupe >= 86 AND groupe <= 88\nAND anneeAffectation = 2025\n"
                    "AND numP2i IN (\n  SELECT numP2i\n  FROM P2i\n  WHERE nbPlaces > 75)",
        "hints": ["La requête intérieure donne les numéros des p2i de plus de 75 places.",
                  "Deux étudiants différents peuvent porter le même nom : DISTINCT en ferait "
                  "disparaître un."],
        "checks": ["imbriquee", "in_juste"],
        "avoid": ["tables_en_trop", "distinct_present"],
    },
    {
        "id": "1.5", "type": "sql", "justify": True,
        "text": "Donnez les noms des enseignants avec tous les couples de p2i, représentés par leur "
                "numéro (numP2i), où ces enseignants sont intervenus la même année. Précisez "
                "l'année.",
        "skills": "auto-jointure",
        "solution": "SELECT DISTINCT nomEns, i1.numP2i, i2.numP2i, i1.anneeInter\n"
                    "FROM Enseignant, Intervention i1, Intervention i2\n"
                    "WHERE i1.idEnseignant = i2.idEnseignant\nAND i1.numP2i <> i2.numP2i\n"
                    "AND i1.anneeInter = i2.anneeInter\n"
                    "AND i1.idEnseignant = Enseignant.idEnseignant",
        "accepted": [
            # Also right: each pair given only once.
            "SELECT DISTINCT nomEns, i1.numP2i, i2.numP2i, i1.anneeInter "
            "FROM Enseignant, Intervention i1, Intervention i2 "
            "WHERE i1.idEnseignant = i2.idEnseignant AND i1.numP2i < i2.numP2i "
            "AND i1.anneeInter = i2.anneeInter AND i1.idEnseignant = Enseignant.idEnseignant",
        ],
        "hints": ["Il faut comparer deux interventions entre elles : utilisez deux fois la table "
                  "Intervention, avec deux alias.",
                  "Trois critères relient les deux interventions : même enseignant, même année, "
                  "p2i différents."],
        "justification": "La même année, un enseignant peut faire deux interventions dans un p2i et "
                         "deux dans un autre : le même couple serait alors trouvé plusieurs fois.",
        "checks": ["auto_jointure", "jointures", "distinct_present"],
        "avoid": ["tables_en_trop"],
    },
    {
        "id": "1.6", "type": "sql", "justify": True,
        "text": "Donnez par enseignant et par module le volume total d'intervention de chaque "
                "enseignant dans le module, sur les 5 années précédant 2025. L'enseignant sera "
                "représenté par son identifiant. Le résultat doit inclure uniquement les "
                "enseignants qui sont intervenus dans plus d'un p2i pour ce module.",
        "skills": "groupement, HAVING, COUNT(DISTINCT)",
        "solution": "SELECT idEnseignant, nomModule, SUM(volume) AS 'volume total'\n"
                    "FROM Intervention\nWHERE anneeInter >= 2020 AND anneeInter < 2025\n"
                    "GROUP BY idEnseignant, nomModule\nHAVING COUNT(DISTINCT numP2i) > 1",
        "hints": ["Tout est dans la table Intervention.",
                  "« Par enseignant et par module » donne les deux colonnes du GROUP BY. « Plus "
                  "d'un p2i » porte sur un groupe : c'est un HAVING."],
        "justification": "Sans DISTINCT, deux interventions dans le même p2i seraient comptées "
                         "comme deux p2i.",
        "checks": ["somme", "groupement", "groupement_double", "having", "compte_distinct"],
        "avoid": ["tables_en_trop"],
    },
    {
        "id": "1.7", "type": "sql", "justify": True,
        "text": "Donnez le nombre total d'intervenants en 2025, dans des modules dont le nom contient "
                "le mot « math », uniquement pour les p2i où participe le département de nom GE.",
        "skills": "double jointure, agrégation, LIKE",
        "solution": "SELECT COUNT(DISTINCT idEnseignant) AS 'nb total enseignant'\n"
                    "FROM Intervention, Participation, Departement\n"
                    "WHERE Intervention.numP2i = Participation.numP2i\n"
                    "AND Participation.numDept = Departement.numDept\nAND nomDept = \"GE\"\n"
                    "AND nomModule LIKE '%math%'\nAND anneeInter = 2025",
        "hints": ["GE est le département qui participe au p2i, pas celui de l'enseignant : la table "
                  "Enseignant est inutile.",
                  "On compte des personnes, pas des interventions."],
        "justification": "En 2025, un même enseignant peut intervenir dans deux modules contenant "
                         "« math », dans des p2i répondant aux critères : il ne doit compter "
                         "qu'une fois.",
        "checks": ["compte_distinct", "agregat_seul", "like"],
        "avoid": ["tables_en_trop"],
    },
    {
        "id": "1.8", "type": "tables",
        "text": "Soit la question suivante : quels sont le nom et le groupe de chaque étudiant "
                "affecté à un p2i où interviennent des enseignants affectés au département IF ?\n"
                "Sans écrire la requête qui répond à la question, donnez les noms des tables "
                "nécessaires pour faire la requête.",
        "skills": "choix des tables",
        "tables": ["Etudiant", "Intervention", "Enseignant", "Departement"],
        "solution": "Etudiant, Intervention, Enseignant, Departement",
        "demo": "SELECT nomEtud, groupe\nFROM Etudiant\nWHERE numP2i IN (\n  SELECT numP2i\n"
                "  FROM Intervention, Enseignant, Departement\n"
                "  WHERE Intervention.idEnseignant = Enseignant.idEnseignant\n"
                "  AND Enseignant.numDept = Departement.numDept\n  AND nomDept = 'IF')",
        "hints": ["Où se trouve le nom IF ?",
                  "Etudiant et Intervention ont toutes deux la colonne numP2i : faut-il passer par "
                  "la table P2i ?"],
    },
    {
        "id": "2.1", "type": "texte", "figure": "correction-2.1.png",
        "subject_figure": "schema-ea.png",
        "text": "Proposez des changements sur le schéma conceptuel pour prendre en compte ces "
                "nouveaux besoins. Justifiez vos choix.",
        "list": [
            "Les étudiants classent les p2i selon leurs souhaits de 1 à 8. Le nombre minimum de p2i "
            "classés par un étudiant est de 3.",
            "On doit pouvoir compter à tout moment le nombre d'étudiants qui ont classé un p2i donné "
            "à une certaine position.",
            "Lors du démarrage des p2i, chaque étudiant est affecté à un groupe de projet. Le nombre "
            "maximum d'étudiants par groupe de projet est de 7.",
            "On doit pouvoir lister par une requête les étudiants d'un groupe de projet.",
            "Chaque groupe de projet est rattaché à un seul p2i.",
            "Tous les p2i proposent une répartition des étudiants par groupe de projet.",
            "Un groupe de projet est décrit par un identifiant et un sujet."],
        "skills": "entités, associations, cardinalités",
        "solution": "Entité GroupeProjet(idGrProjet, sujet).\n"
                    "Association « appartient » : Etudiant 2..7, GroupeProjet 0..1.\n"
                    "Association « concerne » : GroupeProjet 0..*, P2i 1.\n"
                    "Association « classe », avec l'attribut ordre : Etudiant 0..*, P2i 3..8.",
    },
    {
        "id": "2.2", "type": "texte", "subject_figure": "schema-ea.png",
        "figure": "correction-2.1.png",
        "text": "Proposez une modification du schéma relationnel suite à vos propositions de mise à "
                "jour du schéma conceptuel. Indiquez pour chaque transformation la règle que vous "
                "appliquez.\nConseil : ne reproduisez que les relations que vous modifiez.",
        "skills": "passage au relationnel",
        "solution": "Règle 1 : créer une table GroupeProjet(idGrProjet, sujet), de clé idGrProjet.\n"
                    "Règle 2 : ajouter dans Etudiant un idGrProjet, clé étrangère qui référence la "
                    "table GroupeProjet.\n"
                    "Règle 2 : ajouter dans GroupeProjet un numP2i, clé étrangère qui référence la "
                    "table P2i.\n"
                    "Règle 3 : créer une table Classement(idEtudiant, numP2i, ordre), de clé "
                    "(idEtudiant, numP2i), avec idEtudiant et numP2i clés étrangères référençant "
                    "respectivement les tables Etudiant et P2i.",
    },
    {
        "id": "3.1", "type": "python",
        "text": "Écrivez la fonction total_tous_p2i_pour_departement(implications, "
                "numero_departement) qui renvoie le nombre total d'heures effectuées par ce "
                "département dans tous les p2i.\nPar exemple, l'appel "
                "total_tous_p2i_pour_departement(implications, 2) renverra 35.",
        "skills": "dictionnaire de dictionnaires, parcours",
        "solution": "def total_tous_p2i_pour_departement(implications, numero_departement):\n"
                    "    total = 0\n    if numero_departement in implications.keys():\n"
                    "        for nb_heures in implications[numero_departement].values():\n"
                    "            total += nb_heures\n    return total",
        "hints": ["Le département peut être absent du dictionnaire.",
                  "On additionne les valeurs du dictionnaire intérieur, pas ses clés."],
    },
    {
        "id": "3.2", "type": "texte",
        "text": "Soient n le nombre de départements et m le nombre de p2i. Donnez la complexité de la "
                "fonction total_tous_p2i_pour_departement. Justifiez votre réponse.",
        "skills": "complexité",
        "solution": "Complexité en O(m).\nJustification : la boucle for est en O(m), tout le reste est "
                    "en O(1).",
    },
    {
        "id": "3.3", "type": "python",
        "text": "Chaque déclaration est une liste [identifiant_enseignant, nombre_heures, "
                "numero_departement, numero_p2i].\ndeclarations = [[12345, 2, 5, 4], [99999, 8, 2, 1], "
                "[56789, 2, 5, 4], [99999, 2, 2, 3], [10007, 8, 7, 4]]\n"
                "Écrivez la fonction mise_a_jour(declarations, implications) qui, à partir de la liste "
                "de listes, met à jour le dictionnaire de dictionnaires reçu comme second paramètre.\n"
                "Résultat attendu sur l'exemple : {2 : {1 : 23, 4 : 20, 3 : 2}, 5 : {4 : 34}, "
                "7 : {4 : 8}}",
        "skills": "mise à jour d'un dictionnaire",
        "solution": "def mise_a_jour(declarations, implications):\n"
                    "    for realisation in declarations:\n"
                    "        id_enseignant, nb_heures, numero_departement, numero_p2i = realisation\n\n"
                    "        if not (numero_departement in implications.keys()):\n"
                    "            implications[numero_departement] = {}\n"
                    "        implication_departement = implications[numero_departement]\n"
                    "        total_p2i = implication_departement.get(numero_p2i, 0) + nb_heures\n\n"
                    "        implication_departement[numero_p2i] = total_p2i\n\n"
                    "    # Pas de return : le dictionnaire implications est modifié directement",
        "hints": ["Deux cas à prévoir : le département est absent, ou le p2i est absent pour ce "
                  "département.", "d.get(cle, 0) renvoie 0 si la clé n'existe pas."],
    },
    {
        "id": "3.4", "type": "texte",
        "text": "Soient k la taille de la liste declarations, n le nombre de départements et m le "
                "nombre de p2i. Donnez la complexité de la fonction mise_a_jour. Justifiez votre "
                "réponse.",
        "skills": "complexité",
        "solution": "Complexité en O(k).\nJustification : la boucle for est en O(k), tout le reste est "
                    "en O(1).",
    },
    {
        "id": "libre", "type": "libre", "skills": "essayer une requête",
        "text": "Écrivez n'importe quelle requête sur les six tables et suivez son exécution.",
    },
]

BY_ID = {q["id"]: q for q in QUESTIONS}
