"""Builds a SYNTHETIC records database for demos. All names/data are fictional.
Run: python seed_records.py   (rebuilds records.db)"""
import random
import sqlite3
from pathlib import Path

NAMES = ["Asha Menon", "Ravi Kulkarni", "Meera Nair", "Suresh Iyer", "Lakshmi Rao", "Farid Khan",
         "Anita Deshmukh", "Joseph Mathew", "Kavita Sharma", "Harpreet Singh", "Latha Pillai", "Mohan Das"]
DIAGNOSES = {"Alzheimer's disease": ["donepezil 10mg", "donepezil 5mg", "memantine 20mg", "donepezil 10mg + memantine 20mg"],
             "Vascular dementia": ["none", "aspirin 75mg", "atorvastatin 20mg"],
             "Lewy body dementia": ["rivastigmine 6mg", "none"],
             "Mixed dementia": ["donepezil 5mg", "none"]}
STAGES = ["mild", "moderate", "severe"]
# clinician -> patients; carer -> patient (one carer per first 4 patients)
CLINICIANS = {"dr-rao": range(1, 7), "dr-iyer": range(7, 13)}
CARERS = {"carer-01": 1, "carer-02": 2, "carer-03": 7, "carer-04": 8}


def build(path: Path = Path("records.db")) -> None:
    path = Path(path)
    if path.exists():
        path.unlink()
    rnd = random.Random(42)
    con = sqlite3.connect(path)
    con.execute("""CREATE TABLE patients (patient_id TEXT PRIMARY KEY, name TEXT, age INTEGER,
        diagnosis TEXT, stage TEXT, medications TEXT, last_visit TEXT)""")
    con.execute("CREATE TABLE assignments (user_id TEXT, patient_id TEXT, PRIMARY KEY (user_id, patient_id))")
    for i, name in enumerate(NAMES, 1):
        dx = rnd.choice(list(DIAGNOSES))
        con.execute("INSERT INTO patients VALUES (?,?,?,?,?,?,?)",
                    (f"P{i:03d}", name, rnd.randint(66, 91), dx, rnd.choice(STAGES),
                     rnd.choice(DIAGNOSES[dx]), f"2026-{rnd.randint(8, 10):02d}-{rnd.randint(1, 28):02d}"))
    for doc, ids in CLINICIANS.items():
        con.executemany("INSERT INTO assignments VALUES (?,?)", [(doc, f"P{i:03d}") for i in ids])
    for carer, i in CARERS.items():
        con.execute("INSERT INTO assignments VALUES (?,?)", (carer, f"P{i:03d}"))
    con.commit()
    con.close()


if __name__ == "__main__":
    build()
    print("records.db rebuilt with synthetic data")
