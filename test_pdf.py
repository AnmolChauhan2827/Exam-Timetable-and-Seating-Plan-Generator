import re
import unittest
from datetime import date, time

import pandas as pd

import pdf_export
import scheduler


def tables():
    classes = [{"name": "Class 1", "students": 38, "subjects": ["Maths", "Physics"]},
               {"name": "Class 2", "students": 22, "first_roll": 101, "subjects": ["Maths", "Chemistry"],
                "rolls": list(range(101, 123)), "names": {101: "Asha <Rao> & Co"}}]
    rooms = [{"name": "Room 2", "capacity": 25}, {"name": "Room 5", "capacity": 20}, {"name": "Room 7", "capacity": 30}]
    s = scheduler.make_sessions(date(2026, 12, 7), 4, scheduler.day_timings(time(10, 0), 180, 60, 2))
    placed, _ = scheduler.make_timetable(classes, rooms, s, 1, 0)
    exams = scheduler.build_exams(classes)
    rows = [{"Date": s[si]["day"].strftime("%a %d %b %Y"), "Time": f"{s[si]['start']} - {s[si]['end']}",
             "Subject": exams[k]["name"], "Classes": ", ".join(exams[k]["classes"]), "Students": exams[k]["students"],
             "Rooms": ", ".join(r["name"] for r in used)} for k, (si, used) in sorted(placed.items(), key=lambda kv: kv[1][0])]
    return (pd.DataFrame(rows), pd.DataFrame(scheduler.all_seating(classes, placed, s)),
            pd.DataFrame(scheduler.class_roll_ranges(classes, placed, s)), [c["name"] for c in classes])


def pages(pdf):
    return len(re.findall(rb"/Type\s*/Page\b", pdf))


class TestPdf(unittest.TestCase):
    def setUp(self):
        self.timetable, self.seating, self.ranges, self.classes = tables()

    def test_every_pdf_is_a_real_pdf(self):
        for pdf in (pdf_export.timetable_pdf(self.timetable, ["Holiday: Festival"]),
                    pdf_export.room_seating_pdf(self.seating),
                    pdf_export.class_rooms_pdf(self.ranges, self.classes),
                    pdf_export.everything_pdf(self.timetable, self.seating, self.ranges, self.classes)):
            self.assertTrue(pdf.startswith(b"%PDF"))
            self.assertTrue(pdf.rstrip().endswith(b"%%EOF"))
            self.assertGreaterEqual(pages(pdf), 1)

    def test_text_is_in_the_pdf(self):
        pdf = pdf_export.everything_pdf(self.timetable, self.seating, self.ranges, self.classes,
                                        ["Holiday: Festival (Tue 08 Dec)"], compress=False)
        for text in (b"Maths", b"Room 2", b"Seat No", b"Roll No", b"Holiday: Festival", b"Class 2"):
            self.assertIn(text, pdf)
        self.assertIn(b"(Class 2)", pdf)                      # class written beside the roll number in a mixed room

    def test_special_characters_do_not_break_the_pdf(self):
        pdf = pdf_export.room_seating_pdf(self.seating, compress=False)      # a name contains < > &
        self.assertTrue(pdf.startswith(b"%PDF"))
        self.assertIn(b"Asha", pdf)

    def test_one_page_for_each_exam_in_the_seating_pdf(self):
        exams = len(self.timetable)
        self.assertGreaterEqual(pages(pdf_export.room_seating_pdf(self.seating)), exams)

    def test_empty_tables_still_make_a_pdf(self):
        empty = pd.DataFrame()
        self.assertTrue(pdf_export.timetable_pdf(pd.DataFrame(columns=["Date"])).startswith(b"%PDF"))
        self.assertTrue(pdf_export.room_seating_pdf(empty).startswith(b"%PDF"))
        self.assertTrue(pdf_export.class_rooms_pdf(empty, []).startswith(b"%PDF"))

    def test_long_timetable_continues_on_next_page(self):
        long = pd.DataFrame({"Date": ["Mon 07 Dec 2026"] * 80, "Subject": [f"Subject {i}" for i in range(80)]})
        self.assertGreater(pages(pdf_export.timetable_pdf(long)), 1)


if __name__ == "__main__":
    unittest.main()
