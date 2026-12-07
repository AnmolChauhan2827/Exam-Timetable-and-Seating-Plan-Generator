import unittest
from datetime import date, time

import scheduler


def rooms(*caps):
    return [{"name": f"R{i + 1}", "capacity": c} for i, c in enumerate(caps)]


def sessions(days=2, slots=2, weekdays=range(7), start=date(2026, 12, 7)):     # 7 Dec 2026 is a Monday
    times = [("10:00 AM", "12:00 PM"), ("2:00 PM", "4:00 PM")][:slots]
    return scheduler.make_sessions(start, days, times, weekdays)


class TestRules(unittest.TestCase):
    def test_subjects_of_one_class_never_share_a_session(self):
        classes = [{"name": "A", "students": 20, "subjects": ["Maths", "Physics", "English"]}]
        s = sessions(3, 2)
        placed, missing = scheduler.make_timetable(classes, rooms(30), s)
        self.assertEqual(missing, {})
        self.assertEqual(len({v[0] for v in placed.values()}), 3)
        self.assertEqual(scheduler.verify(classes, rooms(30), s, placed), [])

    def test_different_classes_can_share_a_session_if_rooms_allow(self):
        classes = [{"name": "A", "students": 10, "subjects": ["Maths"]}, {"name": "B", "students": 10, "subjects": ["Art"]}]
        placed, _ = scheduler.make_timetable(classes, rooms(10, 10), sessions(1, 1))
        self.assertEqual(len(placed), 2)

    def test_same_subject_in_two_classes_is_one_exam(self):
        classes = [{"name": "A", "students": 10, "subjects": ["Maths"]}, {"name": "B", "students": 15, "subjects": ["maths"]}]
        exams = scheduler.build_exams(classes)
        self.assertEqual((len(exams), exams["maths"]["students"]), (1, 25))

    def test_room_is_not_used_twice_in_one_session(self):
        classes = [{"name": "A", "students": 20, "subjects": ["Maths"]}, {"name": "B", "students": 20, "subjects": ["Art"]}]
        placed, missing = scheduler.make_timetable(classes, rooms(20), sessions(1, 1))
        self.assertEqual((len(placed), len(missing)), (1, 1))

    def test_one_exam_per_day_option(self):
        classes = [{"name": "A", "students": 5, "subjects": ["Maths", "Art"]}]
        s = sessions(2, 2)
        placed, _ = scheduler.make_timetable(classes, rooms(10), s, max_per_day=1)
        self.assertEqual(len({s[v[0]]["day_no"] for v in placed.values()}), 2)

    def test_backtracking_reports_missing_exam_honestly(self):
        classes = [{"name": "X", "students": 5, "subjects": ["A", "B"]}, {"name": "Y", "students": 5, "subjects": ["B", "C"]},
                   {"name": "Z", "students": 5, "subjects": ["A", "C"]}]
        r = rooms(10, 10, 10)
        placed, missing = scheduler.make_timetable(classes, r, sessions(1, 2))     # A, B, C all clash: needs 3 sessions
        self.assertEqual(len(missing), 1)
        self.assertEqual(scheduler.verify(classes, r, sessions(1, 2), placed), [])
        self.assertEqual(scheduler.make_timetable(classes, r, sessions(2, 2))[1], {})


class TestDayRules(unittest.TestCase):
    def test_only_chosen_weekdays_are_used(self):
        s = sessions(days=4, slots=1, weekdays=[0, 2, 4])          # Mon, Wed, Fri only
        self.assertEqual([x["day"].weekday() for x in s], [0, 2, 4, 0])
        self.assertEqual([x["day_no"] for x in s], [0, 1, 2, 3])
        self.assertNotIn(5, [x["day"].weekday() for x in s])

    def test_start_date_on_a_non_exam_day_moves_to_next_exam_day(self):
        s = sessions(days=2, slots=1, weekdays=[0, 1, 2, 3, 4], start=date(2026, 12, 5))   # a Saturday
        self.assertEqual(s[0]["day"], date(2026, 12, 7))

    def test_gap_between_exams_of_a_class(self):
        classes = [{"name": "A", "students": 5, "subjects": ["Maths", "Art", "Music"]}]
        s = sessions(days=5, slots=1)
        placed, missing = scheduler.make_timetable(classes, rooms(10), s, gap_days=1)
        self.assertEqual(missing, {})
        days = sorted(s[v[0]]["day_no"] for v in placed.values())
        self.assertTrue(all(b - a >= 2 for a, b in zip(days, days[1:])), days)          # one free day in between
        self.assertEqual(scheduler.verify(classes, rooms(10), s, placed, gap_days=1), [])

    def test_gap_rule_is_checked_before_running(self):
        classes = [{"name": "A", "students": 5, "subjects": ["a", "b", "c"]}]
        errors = scheduler.check_inputs(classes, rooms(10), sessions(days=4, slots=1), gap_days=1)
        self.assertTrue(any("gap" in e for e in errors))              # needs 5 exam days, only 4
        self.assertEqual(scheduler.check_inputs(classes, rooms(10), sessions(days=5, slots=1), gap_days=1), [])

    def test_verify_catches_a_broken_gap(self):
        classes = [{"name": "A", "students": 5, "subjects": ["a", "b"]}]
        s = sessions(days=3, slots=1)
        placed = {"a": (0, rooms(10)), "b": (1, rooms(10))}           # back-to-back days
        self.assertTrue(scheduler.verify(classes, rooms(10), s, placed, gap_days=1))


class TestHolidays(unittest.TestCase):
    def test_festival_holiday_is_skipped_between_exams(self):
        # exam on Monday, Tuesday and Wednesday are a festival, next exam on Thursday
        festival = scheduler.holiday_dates([{"name": "Festival", "from": date(2026, 12, 8), "to": date(2026, 12, 9)}])
        s = scheduler.make_sessions(date(2026, 12, 7), 3, [("10:00 AM", "1:00 PM")], range(7), festival)
        self.assertEqual([x["day"] for x in s], [date(2026, 12, 7), date(2026, 12, 10), date(2026, 12, 11)])
        classes = [{"name": "A", "students": 5, "subjects": ["Maths", "Art"]}]
        placed, missing = scheduler.make_timetable(classes, rooms(10), s, max_per_day=1)
        self.assertEqual(missing, {})
        self.assertNotIn(date(2026, 12, 8), {s[v[0]]["day"] for v in placed.values()})

    def test_holiday_dates_range_and_single_day(self):
        days = scheduler.holiday_dates([{"name": "a", "from": date(2026, 12, 8), "to": date(2026, 12, 10)},
                                        {"name": "b", "from": date(2026, 12, 20), "to": date(2026, 12, 20)}])
        self.assertEqual(len(days), 4)
        self.assertIn(date(2026, 12, 9), days)

    def test_holidays_combine_with_weekday_rule(self):
        s = scheduler.make_sessions(date(2026, 12, 7), 3, [("10:00 AM", "1:00 PM")], [0, 1, 2, 3, 4], {date(2026, 12, 8)})
        self.assertEqual([x["day"].day for x in s], [7, 9, 10])


class TestTimings(unittest.TestCase):
    def test_am_pm_text_and_break(self):
        t = scheduler.day_timings(time(10, 0), 180, 60, 2)
        self.assertEqual(t, [("10:00 AM", "1:00 PM"), ("2:00 PM", "5:00 PM")])

    def test_midday_and_midnight_wording(self):
        self.assertEqual(scheduler.day_timings(time(12, 0), 60, 0, 1), [("12:00 PM", "1:00 PM")])
        self.assertEqual(scheduler.day_timings(time(0, 30), 60, 0, 1), [("12:30 AM", "1:30 AM")])

    def test_sessions_running_past_midnight_are_rejected(self):
        with self.assertRaises(ValueError):
            scheduler.day_timings(time(9, 0), 240, 120, 4)


class TestSeating(unittest.TestCase):
    def test_roll_one_gets_seat_one_and_so_on(self):
        classes = [{"name": "A", "students": 30, "subjects": ["Maths"]}]
        placed, _ = scheduler.make_timetable(classes, rooms(30), sessions(1, 1))
        rows = scheduler.seat_students(scheduler.build_exams(classes)["maths"], placed["maths"][1])
        self.assertEqual(len(rows), 30)
        self.assertTrue(all(r["Seat No"] == r["Roll"] for r in rows))
        self.assertEqual((rows[0]["Seat No"], rows[0]["Roll"]), (1, 1))

    def test_big_exam_uses_several_rooms_and_no_seat_is_reused(self):
        classes = [{"name": "A", "students": 45, "subjects": ["Maths"], "first_roll": 101}]
        placed, _ = scheduler.make_timetable(classes, rooms(20, 20, 20), sessions(1, 1))
        rows = scheduler.seat_students(scheduler.build_exams(classes)["maths"], placed["maths"][1])
        self.assertEqual([x["Roll"] for x in rows], list(range(101, 146)))         # every roll number once
        self.assertEqual(len({(x["Room"], x["Seat No"]) for x in rows}), 45)        # nobody shares a seat
        self.assertTrue(all(x["Seat No"] <= 20 for x in rows))

    def test_room_wise_chart_has_one_row_per_student_per_exam(self):
        classes = [{"name": "A", "students": 4, "subjects": ["Maths", "Art"]}]
        s = sessions(1, 2)
        placed, _ = scheduler.make_timetable(classes, rooms(10), s)
        rows = scheduler.all_seating(classes, placed, s)
        self.assertEqual(len(rows), 8)
        self.assertEqual({"Subject", "Date", "Time", "Room", "Seat No", "Class", "Roll No", "Name", "Shown As"}, set(rows[0]))
        self.assertEqual([r["Shown As"] for r in rows[:4]], ["1", "2", "3", "4"])   # one class in the room: plain roll no

    def test_class_is_written_beside_roll_no_when_a_room_has_two_classes(self):
        classes = [{"name": "A", "students": 3, "subjects": ["Maths"]}, {"name": "B", "students": 2, "subjects": ["Maths"]}]
        s = sessions(1, 1)
        placed, _ = scheduler.make_timetable(classes, rooms(10), s)
        rows = scheduler.all_seating(classes, placed, s)
        self.assertEqual([r["Shown As"] for r in rows], ["1 (A)", "2 (A)", "3 (A)", "1 (B)", "2 (B)"])
        self.assertEqual([r["Seat No"] for r in rows], [1, 2, 3, 4, 5])

    def test_class_wise_ranges_split_over_rooms(self):
        classes = [{"name": "A", "students": 38, "subjects": ["Maths"]}]
        r = [{"name": "Room 2", "capacity": 25}, {"name": "Room 5", "capacity": 20}]
        s = sessions(1, 1)
        placed, _ = scheduler.make_timetable(classes, r, s)
        rows = scheduler.class_roll_ranges(classes, placed, s)
        self.assertEqual([(x["Roll Numbers"], x["Room"], x["Students"]) for x in rows], [("1 - 25", "Room 2", 25), ("26 - 38", "Room 5", 13)])

    def test_class_wise_ranges_for_shared_exam_and_first_roll(self):
        classes = [{"name": "A", "students": 3, "subjects": ["Maths"], "first_roll": 11},
                   {"name": "B", "students": 2, "subjects": ["Maths"], "first_roll": 1}]
        s = sessions(1, 1)
        placed, _ = scheduler.make_timetable(classes, rooms(10), s)
        rows = scheduler.class_roll_ranges(classes, placed, s)
        self.assertEqual([(x["Class"], x["Roll Numbers"]) for x in rows], [("A", "11 - 13"), ("B", "1 - 2")])


class TestRealRollNumbers(unittest.TestCase):
    def test_roll_numbers_from_a_list_are_used_in_order(self):
        classes = [{"name": "A", "students": 4, "subjects": ["Maths"], "rolls": [3, 5, 6, 9],
                    "names": {3: "Asha", 5: "Ravi", 6: "Meena", 9: "Joy"}}]
        s = sessions(1, 1)
        placed, _ = scheduler.make_timetable(classes, rooms(10), s)
        rows = scheduler.all_seating(classes, placed, s)
        self.assertEqual([(r["Seat No"], r["Roll No"], r["Name"]) for r in rows],
                         [(1, 3, "Asha"), (2, 5, "Ravi"), (3, 6, "Meena"), (4, 9, "Joy")])

    def test_ranges_join_numbers_that_follow_each_other(self):
        self.assertEqual(scheduler.roll_ranges([1, 2, 3, 5, 7, 8]), "1 - 3, 5, 7 - 8")
        self.assertEqual(scheduler.roll_ranges([4]), "4")
        self.assertEqual(scheduler.roll_ranges(["21CS001", "21CS002", "21CS003"]), "21CS001 - 21CS003")

    def test_class_wise_chart_with_gaps_in_roll_numbers(self):
        classes = [{"name": "A", "students": 6, "subjects": ["Maths"], "rolls": [1, 2, 3, 7, 8, 9]}]
        r = [{"name": "R1", "capacity": 4}, {"name": "R2", "capacity": 4}]
        s = sessions(1, 1)
        placed, _ = scheduler.make_timetable(classes, r, s)
        rows = scheduler.class_roll_ranges(classes, placed, s)
        self.assertEqual([(x["Roll Numbers"], x["Room"]) for x in rows], [("1 - 3, 7", "R1"), ("8 - 9", "R2")])

    def test_list_and_count_must_agree(self):
        classes = [{"name": "A", "students": 5, "subjects": ["Maths"], "rolls": [1, 2, 3]}]
        self.assertTrue(any("roll numbers" in e for e in scheduler.check_inputs(classes, rooms(10), sessions(1, 1))))


class TestInputChecks(unittest.TestCase):
    def test_input_checks(self):
        s = sessions(1, 1)
        bad = [{"name": "A", "students": 100, "subjects": ["Maths"]}]
        self.assertTrue(any("seats" in m for m in scheduler.check_inputs(bad, rooms(10), s)))
        many = [{"name": "A", "students": 5, "subjects": ["a", "b", "c"]}]
        self.assertTrue(any("sessions" in m for m in scheduler.check_inputs(many, rooms(10), s)))
        self.assertTrue(any("same name" in m for m in scheduler.check_inputs([], rooms(10) + rooms(10), s)))
        self.assertTrue(scheduler.check_inputs(many, rooms(10), []))        # no exam days at all


if __name__ == "__main__":
    unittest.main()
