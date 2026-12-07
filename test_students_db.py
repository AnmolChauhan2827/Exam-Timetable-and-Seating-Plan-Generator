import io
import os
import tempfile
import unittest

import pandas as pd

import students_db as sdb


def read(text, name="list.csv"):
    f = io.BytesIO(text.encode())
    f.name = name
    return sdb.read_student_file(f)


class TestReadingFiles(unittest.TestCase):
    def test_good_file_gives_rolls_in_order_per_class(self):
        table, errors = read("Class,Roll No,Name\nClass 1,10,Ravi\nClass 1,2,Asha\nClass 2,5,Joy\n")
        self.assertEqual(errors, [])
        pool = sdb.table_to_pool(table)
        self.assertEqual(pool["Class 1"], [(2, "Asha"), (10, "Ravi")])          # 2 comes before 10
        self.assertEqual(sdb.class_from_pool("Class 1", pool)["students"], 2)
        self.assertEqual(sdb.class_from_pool("Class 1", pool)["names"], {2: "Asha", 10: "Ravi"})

    def test_headers_can_be_written_in_different_ways(self):
        table, errors = read("class name, Roll No. ,Student Name\nA,1,X\n")
        self.assertEqual((errors, list(table.columns)), ([], ["Class", "Roll No", "Name"]))
        table, errors = read("Section,Roll Number\nA,1\n")                        # no name column is fine
        self.assertEqual((errors, table["Name"].tolist()), ([], [""]))

    def test_text_roll_numbers_and_natural_order(self):
        table, _ = read("Class,Roll No\nA,21CS010\nA,21CS002\nA,007\n")
        pool = sdb.table_to_pool(table)
        self.assertEqual([r for r, _ in pool["A"]], ["007", "21CS002", "21CS010"])
        self.assertEqual(sdb.roll_value("12"), 12)
        self.assertEqual(sdb.roll_value("007"), "007")                          # leading zeros are kept

    def test_problems_are_reported_clearly(self):
        _, errors = read("Class,Name\nA,X\n")
        self.assertTrue(any("Roll No" in e for e in errors))
        _, errors = read("Class,Roll No\nA,1\nA,1\nB,\n,3\n")
        text = " ".join(errors)
        self.assertIn("more than once", text)
        self.assertIn("Line 4", text)
        self.assertIn("Line 5", text)
        _, errors = read("")
        self.assertTrue(errors)
        _, errors = read("Class,Roll No\n")
        self.assertTrue(any("no students" in e for e in errors))

    def test_excel_file(self):
        buffer = io.BytesIO()
        pd.DataFrame({"Class": ["A", "A"], "Roll No": [1, 2], "Name": ["x", "y"]}).to_excel(buffer, index=False)
        buffer.seek(0)
        buffer.name = "students.xlsx"
        table, errors = sdb.read_student_file(buffer)
        self.assertEqual((errors, table["Roll No"].tolist()), ([], ["1", "2"]))


class TestDatabase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = os.path.join(self.tmp.name, "students.db")

    def tearDown(self):
        self.tmp.cleanup()

    def test_save_then_fetch_by_class(self):
        table, _ = read("Class,Roll No,Name\nClass 1,2,Asha\nClass 1,1,Ravi\nClass 2,1,Joy\n")
        self.assertEqual(sdb.save_students(self.path, table), 3)
        pool = sdb.table_to_pool(sdb.load_database(self.path))
        self.assertEqual(pool["Class 1"], [(1, "Ravi"), (2, "Asha")])
        self.assertEqual(list(pool), ["Class 1", "Class 2"])

    def test_saving_again_updates_instead_of_duplicating(self):
        first, _ = read("Class,Roll No,Name\nA,1,Old\n")
        second, _ = read("Class,Roll No,Name\nA,1,New\nA,2,Other\n")
        sdb.save_students(self.path, first)
        sdb.save_students(self.path, second)
        self.assertEqual(sdb.table_to_pool(sdb.load_database(self.path))["A"], [(1, "New"), (2, "Other")])

    def test_data_stays_after_reopening_and_class_can_be_removed(self):
        table, _ = read("Class,Roll No\nA,1\nB,1\n")
        sdb.save_students(self.path, table)
        self.assertEqual(len(sdb.load_database(self.path)), 2)                 # a fresh connection sees the data
        sdb.delete_class(self.path, "A")
        self.assertEqual(list(sdb.table_to_pool(sdb.load_database(self.path))), ["B"])


if __name__ == "__main__":
    unittest.main()
