"""Student lists: read a CSV / Excel file, and keep students in a small SQLite database.

A student list needs these columns (the names can be written in several ways):
    Class, Roll No, and optionally Name
"""
import re
import sqlite3

import pandas as pd

DEFAULT_DB = "students.db"

# header names we accept (compared after removing spaces, dots and capital letters)
HEADERS = {
    "Class": {"class", "classname", "section", "division"},
    "Roll No": {"roll", "rollno", "rollnumber", "rollnum", "regno", "registrationno"},
    "Name": {"name", "studentname", "student"},
}


# ---------- roll numbers ----------
def natural_key(text):
    """Sort order that puts 2 before 10 and 21CS002 before 21CS010."""
    return [int(part) if part.isdigit() else part.lower() for part in re.split(r"(\d+)", str(text))]


def roll_value(text):
    """'12' becomes the number 12; things like '007' or '21CS001' stay as text."""
    text = str(text).strip()
    return int(text) if text.isdigit() and not (len(text) > 1 and text.startswith("0")) else text


# ---------- reading a file ----------
def read_student_file(source):
    """Read an uploaded (or saved) CSV / Excel file. Returns (table, errors).

    The table has the columns Class, Roll No, Name. If `errors` is not empty the list must not be used.
    """
    filename = str(getattr(source, "name", source)).lower()
    try:
        if filename.endswith((".xlsx", ".xlsm", ".xls")):
            raw = pd.read_excel(source, dtype=str)
        else:
            raw = pd.read_csv(source, dtype=str, keep_default_na=False, skipinitialspace=True)
    except Exception as error:                      # empty file, wrong format, broken file ...
        return None, [f"The file could not be read: {error}"]
    raw = raw.fillna("")

    # find the columns, whatever way their headers are written
    found = {}
    for column in raw.columns:
        simple = re.sub(r"[^a-z]", "", str(column).lower())
        for wanted, options in HEADERS.items():
            if simple in options and wanted not in found:
                found[wanted] = column
    errors = [f"The file has no '{wanted}' column." for wanted in ("Class", "Roll No") if wanted not in found]
    if errors:
        return None, errors + [f"Columns found: {', '.join(map(str, raw.columns))}."]

    table = pd.DataFrame({
        "Class": raw[found["Class"]].astype(str).str.strip(),
        "Roll No": raw[found["Roll No"]].astype(str).str.strip(),
        "Name": raw[found["Name"]].astype(str).str.strip() if "Name" in found else "",
    })
    table = table[(table["Class"] != "") | (table["Roll No"] != "") | (table["Name"] != "")]   # drop blank lines
    for line, row in table.iterrows():
        if row["Class"] == "" or row["Roll No"] == "":
            errors.append(f"Line {line + 2}: the class or the roll number is empty.")
    repeated = table[table.duplicated(["Class", "Roll No"], keep=False) & (table["Class"] != "")]
    for (class_name, roll), _ in repeated.groupby(["Class", "Roll No"]):
        errors.append(f"Roll number {roll} appears more than once in {class_name}.")
    if table.empty and not errors:
        errors.append("The file has no students.")
    return (None if errors else table.reset_index(drop=True)), errors


# ---------- grouping by class ----------
def table_to_pool(table):
    """{class name: [(roll, name), ...]} with the rolls in natural order."""
    pool = {}
    for class_name, rows in table.groupby("Class", sort=False):
        pairs = [(roll_value(r), n) for r, n in zip(rows["Roll No"], rows["Name"])]
        pool[class_name] = sorted(pairs, key=lambda p: natural_key(p[0]))
    return dict(sorted(pool.items(), key=lambda item: natural_key(item[0])))


def class_from_pool(class_name, pool):
    """The part of a class dictionary that comes from a student list."""
    pairs = pool[class_name]
    return {"rolls": [roll for roll, _ in pairs], "names": {roll: name for roll, name in pairs if name},
            "students": len(pairs)}


# ---------- the database ----------
def _connect(path):
    db = sqlite3.connect(path)
    db.execute("CREATE TABLE IF NOT EXISTS students (class_name TEXT NOT NULL, roll_no TEXT NOT NULL, "
               "name TEXT NOT NULL DEFAULT '', PRIMARY KEY (class_name, roll_no))")
    return db


def save_students(path, table):
    """Add the students to the database. A student with the same class and roll number is updated."""
    db = _connect(path)
    with db:
        db.executemany("INSERT OR REPLACE INTO students VALUES (?, ?, ?)",
                       list(zip(table["Class"], table["Roll No"], table["Name"])))
    db.close()
    return len(table)


def load_database(path):
    """All students in the database as a table (empty table if there are none)."""
    db = _connect(path)
    table = pd.read_sql_query("SELECT class_name AS Class, roll_no AS 'Roll No', name AS Name FROM students", db)
    db.close()
    return table


def delete_class(path, class_name):
    db = _connect(path)
    with db:
        db.execute("DELETE FROM students WHERE class_name = ?", (class_name,))
    db.close()
