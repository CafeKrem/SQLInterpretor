"""The six tables of the subject, with invented rows.

The PDF gives the schema but no data. These rows are chosen so that each usual mistake
(forgotten DISTINCT, missing join condition, wrong bounds...) gives a visibly wrong result.
"""

SCHEMA_SQL = [
    """CREATE TABLE Departement(
        numDept NUMBER PRIMARY KEY NOT NULL, nomDept VARCHAR NOT NULL)""",
    """CREATE TABLE P2i(
        numP2i NUMBER PRIMARY KEY NOT NULL, nomP2i VARCHAR NOT NULL, nbPlaces NUMBER)""",
    """CREATE TABLE Etudiant(
        idEtudiant NUMBER PRIMARY KEY NOT NULL, nomEtud VARCHAR NOT NULL,
        prenomEtud VARCHAR NOT NULL, groupe NUMBER, numP2i NUMBER REFERENCES P2i(numP2i),
        anneeAffectation NUMBER)""",
    """CREATE TABLE Enseignant(
        idEnseignant NUMBER PRIMARY KEY NOT NULL, nomEns VARCHAR NOT NULL,
        prenomEns VARCHAR NOT NULL, numDept NUMBER REFERENCES Departement(numDept))""",
    """CREATE TABLE Participation(
        numP2i NUMBER NOT NULL REFERENCES P2i(numP2i),
        numDept NUMBER NOT NULL REFERENCES Departement(numDept),
        PRIMARY KEY (numP2i, numDept))""",
    """CREATE TABLE Intervention(
        idIntervention NUMBER PRIMARY KEY NOT NULL, anneeInter NUMBER, volume NUMBER,
        nomModule VARCHAR, idEnseignant NUMBER REFERENCES Enseignant(idEnseignant),
        numP2i NUMBER REFERENCES P2i(numP2i))""",
]

MATH, HIST, APPL = "mathématiques", "histoire des mathématiques", "mathématiques appliquées"

# Kept very small on purpose: with the cartesian product, sizes are multiplied.
ROWS = {
    "Departement": [(1, "FIMI"), (2, "IF"), (3, "GE"), (4, "TC"), (5, "GM")],
    # nbPlaces: 75 and 76 sit on both sides of "strictement supérieur à 75".
    "P2i": [
        (2, "Robotique", 90), (3, "Énergie", 75), (5, "Données", 76), (7, "Mobilités", 80),
        (8, "Systèmes connectés", 84),
    ],
    "Participation": [(2, 3), (2, 5), (3, 3), (5, 1), (5, 2), (7, 5), (8, 2), (8, 3), (8, 4)],
    # Another Raime and another Théo: both conditions of question 1.2 are needed.
    "Enseignant": [
        (101, "Raime", "Théo", 1), (102, "Raime", "Alice", 2), (103, "Lambert", "Théo", 3),
        (104, "Nguyen", "Linh", 4), (105, "Weber", "Clara", 1),
    ],
    # (id, year, hours, module, teacher, p2i)
    "Intervention": [
        # Théo Raime: 2019 and 2025 are just outside the window of 1.6; twice in p2i 2 in 2023.
        (1, 2019, 20, MATH, 101, 5), (2, 2020, 10, MATH, 101, 2), (3, 2023, 12, MATH, 101, 5),
        (4, 2023, 8, MATH, 101, 2), (5, 2023, 6, HIST, 101, 2), (6, 2025, 10, MATH, 101, 2),
        (7, 2025, 14, APPL, 101, 8),
        # Alice Raime: same module twice in one p2i (1.6); maths in 2025, but without GE (1.7)
        (8, 2022, 16, "programmation", 102, 7), (9, 2024, 16, "programmation", 102, 7),
        (10, 2025, 12, APPL, 102, 5),
        # Théo Lambert: maths with GE, but not in 2025; in 2025, but not maths
        (11, 2024, 18, MATH, 103, 3), (12, 2025, 9, "électronique", 103, 2),
        # Linh Nguyen (TC): p2i 7 and 8, where others also intervene (1.3)
        (13, 2024, 15, "réseaux", 104, 8), (14, 2024, 10, "réseaux", 104, 7),
        # Clara Weber: the module contains "math" without starting with it
        (15, 2025, 5, HIST, 105, 3),
    ],
    # (id, name, first name, group, p2i, year). AMERINSA: groups 86, 87, 88.
    "Etudiant": [
        (1, "Roux", "Nathan", 41, 7, 2025), (2, "Martin", "Léa", 85, 2, 2025),
        (3, "Silva", "Mariana", 86, 2, 2025), (4, "Garcia", "Lucas", 86, 8, 2025),
        (5, "Pereira", "João", 86, 3, 2025), (6, "Garcia", "Lucas", 87, 8, 2025),
        (7, "Ramirez", "Sofía", 87, 5, 2024), (8, "Torres", "Mateo", 88, 5, 2025),
        (9, "Kim", "Jisoo", 89, 8, 2025),
    ],
}
