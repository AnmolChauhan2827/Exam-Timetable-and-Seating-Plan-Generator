# SeatWise: Exam Timetable and Seating Planner

Opens with the app name and a **Make Timetable** button. Then it asks, step by step:
1. Exam days (which weekdays are allowed, and festival holiday dates to skip), sessions per day, first start time (hour / minute / AM-PM),
   exam length, break between sessions, and the rules (one exam per day, gap between a class's exams)
2. Number of rooms, each room's name and seats
3. Where the roll numbers come from, then the classes and their subjects:
   - **Type the number of students** (roll numbers start from a first roll number you give), or
   - **Upload a student list** (CSV or Excel with columns `Class`, `Roll No` and optionally `Name`), or
   - **Use the database** (`students.db`, a small SQLite file). Upload a list once, press "Save to database",
     and next time just fetch the classes from the database.
   With a list, each class takes its real roll numbers (gaps like 1-12, 14-25 are fine, and rolls like 21CS001 work).
   If the list has names, they are shown in the seating charts.

Result: exam timetable, class-wise timetable, and seating charts in two views:
- **Room-wise (seat by seat):** for each exam and each room, seat 1 gets the first roll number, seat 2 the next, and so on.
  If a room holds students of different classes, the class is written next to the roll number, e.g. `5 (Class 2)`.
- **Class-wise:** short roll-number ranges per room, e.g. roll 1 - 25 in Room 2, roll 26 - 38 in Room 5.

Downloads: every chart as **CSV and as PDF** (timetable, room-wise seating chart, class-wise rooms), plus
one Excel file (Timetable, Room seating, Class-wise rooms, one sheet per room) and one PDF with everything.
The seating PDF has one page per exam with a chart for every room.

Rules it always follows: a class never has two exams in the same session, a room hosts only one exam per session,
and an exam never gets fewer seats than students (big exams use several rooms).

## Run on Windows
```
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
streamlit run app.py
```
Tests: `python -m pytest test_scheduler.py -q`

## Files
- `app.py` - the screens
- `students_db.py` - reads student lists (CSV / Excel) and the SQLite student database
- `pdf_export.py` - makes the PDF files
- `scheduler.py` - the timetable logic (conflict graph, backtracking with the most-clashing exams first, room choice, seating)
- `test_scheduler.py` - 42 tests
