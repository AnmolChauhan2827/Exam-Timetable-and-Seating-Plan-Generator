"""SeatWise: Exam Timetable and Seating Planner - a simple step by step app.

Run with:  streamlit run app.py
"""
import io
import os
import re
from datetime import date, time

import pandas as pd
import streamlit as st

import pdf_export
import scheduler
import students_db

TITLE = "SeatWise: Exam Timetable and Seating Planner"

st.set_page_config(page_title=TITLE, layout="centered")

WEEKDAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]


# ---------- small helpers ----------
def go(step):
    st.session_state.step = step
    st.rerun()


def progress(step_number, title):
    st.progress(step_number / 4)
    st.caption(f"Step {step_number} of 4")
    st.header(title)


def nav_buttons(back_step, next_label="Next"):
    """Back / Next buttons. Returns True when Next is clicked."""
    left, right = st.columns(2)
    if left.button("Back", width="stretch"):
        go(back_step)
    return right.button(next_label, type="primary", width="stretch")


def time_input(label, default, key):
    """Hour, minute and AM/PM boxes. Returns a datetime.time."""
    st.write(label)
    hour_box, minute_box, ampm_box = st.columns(3)
    hour = hour_box.selectbox("Hour", range(1, 13), index=(default.hour % 12 or 12) - 1, key=key + "h")
    minute = minute_box.selectbox("Minute", range(0, 60, 5), index=default.minute // 5,
                                  format_func=lambda m: f"{m:02d}", key=key + "m")
    ampm = ampm_box.selectbox("AM / PM", ["AM", "PM"], index=0 if default.hour < 12 else 1, key=key + "p")
    return time(hour % 12 + (12 if ampm == "PM" else 0), minute)


def sheet_name(text, used):
    """Excel sheet names: max 31 characters, no special characters, no repeats."""
    name = re.sub(r"[\[\]:*?/\\]", "", text)[:31] or "Sheet"
    while name in used:
        name = name[:28] + str(len(used))
    used.add(name)
    return name


# ---------- screens ----------
def start_screen():
    st.write("")
    st.write("")
    st.markdown(f"<h1 style='text-align:center; font-size:2.3rem'>{TITLE}</h1>", unsafe_allow_html=True)
    st.markdown("<p style='text-align:center; color:gray'>Enter your rooms, classes and subjects. "
                "The app makes the exam timetable and the seating plan for you.</p>", unsafe_allow_html=True)
    st.write("")
    _, middle, _ = st.columns([1, 2, 1])
    if middle.button("Make Timetable", type="primary", width="stretch"):
        go("calendar")


def calendar_screen():
    progress(1, "Exam days, timings and rules")
    data = st.session_state.data

    st.subheader("Exam days")
    start = st.date_input("First possible exam date", data.get("start_date", date.today()))
    weekdays = st.multiselect("Exams can be held on these days of the week", WEEKDAYS,
                              data.get("weekdays", WEEKDAYS[:5]))
    days = st.number_input("How many exam days do you need?", 1, 60, data.get("days", 5))

    st.subheader("Holidays (festivals)")
    st.caption("No exam is held on these dates. The exam continues on the next exam day after the holiday.")
    old_holidays = data.get("holidays", [])
    holiday_count = st.number_input("How many holiday periods are there during the exams?", 0, 15, len(old_holidays))
    holidays, holiday_error = [], False
    for i in range(int(holiday_count)):
        old = old_holidays[i] if i < len(old_holidays) else {}
        name_box, from_box, to_box = st.columns([2, 1, 1])
        name = name_box.text_input(f"Holiday {i + 1} name", old.get("name", ""), key=f"hn{i}", placeholder="Festival name")
        first_day = from_box.date_input("From", old.get("from", start), key=f"hf{i}")
        last_day = to_box.date_input("To", old.get("to", first_day), key=f"ht{i}")
        if last_day < first_day:
            st.error(f"Holiday {i + 1}: the last day is before the first day.")
            holiday_error = True
        holidays.append({"name": name.strip(), "from": first_day, "to": last_day})
    holiday_set = scheduler.holiday_dates(holidays) if not holiday_error else set()

    st.subheader("Sessions of each day")
    per_day = st.number_input("How many exam sessions per day?", 1, 5, data.get("per_day", 2))
    first_start = time_input("First session starts at", data.get("first_start", time(10, 0)), "first")
    length = st.number_input("Length of each exam (minutes)", 15, 480, data.get("length", 180), step=15)
    pause = st.number_input("Break between two sessions (minutes)", 0, 300, data.get("pause", 60), step=15)

    st.subheader("Rules")
    one_a_day = st.checkbox("A class should have at most one exam per day", data.get("one_a_day", True))
    gap = st.number_input("Gap between two exams of the same class (in exam days, 0 = no gap needed)",
                          0, 10, data.get("gap", 0),
                          help="With a gap of 1, a class always has at least one free exam day between two exams.")

    # show what the choices mean, so the user can check them
    times, sessions = [], []
    try:
        times = scheduler.day_timings(first_start, int(length), int(pause), int(per_day))
        st.info("Session timings: " + "  |  ".join(f"{a} to {b}" for a, b in times))
    except ValueError as error:
        st.error(str(error))
    if times and weekdays:
        sessions = scheduler.make_sessions(start, int(days), times, [WEEKDAYS.index(d) for d in weekdays], holiday_set)
        exam_dates = sorted({s["day"] for s in sessions})
        st.info("Exam dates: " + ", ".join(d.strftime("%a %d %b") for d in exam_dates))
        skipped = sorted(d for d in holiday_set if exam_dates and exam_dates[0] <= d <= exam_dates[-1])
        if skipped:
            st.info("Holidays inside this period: " + ", ".join(d.strftime("%a %d %b") for d in skipped))

    if nav_buttons("start"):
        if not weekdays:
            st.error("Please choose at least one day of the week.")
        elif not times:
            st.error("Please fix the session timings first.")
        elif holiday_error:
            st.error("Please fix the holiday dates first.")
        else:
            data.update(start_date=start, weekdays=weekdays, days=int(days), per_day=int(per_day),
                        first_start=first_start, length=int(length), pause=int(pause), times=times,
                        one_a_day=one_a_day, gap=int(gap), holidays=holidays)
            go("rooms")


def rooms_screen():
    progress(2, "Rooms")
    data = st.session_state.data
    old_rooms = data.get("rooms", [])
    count = st.number_input("How many rooms are available?", 1, 50, len(old_rooms) or 3)
    rooms = []
    for i in range(int(count)):
        a, b = st.columns([2, 1])
        name = a.text_input(f"Room {i + 1} name or number", old_rooms[i]["name"] if i < len(old_rooms) else f"Room {101 + i}",
                            key=f"rn{i}")
        seats = b.number_input("Seats", 1, 1000, old_rooms[i]["capacity"] if i < len(old_rooms) else 30, key=f"rc{i}")
        rooms.append({"name": name.strip(), "capacity": int(seats)})
    st.info(f"Total seats in all rooms: {sum(r['capacity'] for r in rooms)}")
    if nav_buttons("calendar"):
        names = [r["name"].lower() for r in rooms]
        if "" in names:
            st.error("Please give every room a name.")
        elif len(set(names)) != len(names):
            st.error("Two rooms have the same name.")
        else:
            data["rooms"] = rooms
            go("classes")


SAMPLE_LIST = "Class,Roll No,Name\nClass 1,1,Asha Rao\nClass 1,2,Ravi Das\nClass 2,1,Meena Nair\nClass 2,2,Joy Thomas\n"
SOURCES = ["Type the number of students", "Upload a student list (CSV or Excel)", "Use the database"]


def pool_summary(pool):
    """Small table: class, number of students, roll numbers."""
    rows = [{"Class": name, "Students": len(pairs), "Roll numbers": scheduler.roll_ranges([r for r, _ in pairs])}
            for name, pairs in pool.items()]
    st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch")


def get_pool_from_upload():
    """Let the user upload a student list. Returns {class: [(roll, name)]} or None."""
    st.caption("The file needs the columns Class and Roll No. A Name column is optional.")
    st.download_button("Download a sample file", SAMPLE_LIST, "students_sample.csv", "text/csv")
    uploaded = st.file_uploader("Student list", type=["csv", "xlsx", "xls"], key="roll_file")
    if uploaded is None:
        st.info("Upload the student list to continue.")
        return None
    table, errors = students_db.read_student_file(uploaded)
    if errors:
        for message in errors[:10]:
            st.error(message)
        return None
    pool = students_db.table_to_pool(table)
    st.success(f"Found {len(table)} students in {len(pool)} class(es).")
    pool_summary(pool)
    with st.expander("Save this list in the database for next time"):
        path = st.text_input("Database file", students_db.DEFAULT_DB, key="save_path")
        if st.button("Save to database"):
            st.success(f"Saved {students_db.save_students(path, table)} students in {path}.")
    return pool


def get_pool_from_database():
    """Read the students from the database file. Returns {class: [(roll, name)]} or None."""
    path = st.text_input("Database file", st.session_state.data.get("db_path", students_db.DEFAULT_DB), key="db_path_box")
    if not os.path.exists(path):
        st.warning("There is no database at this path yet. Upload a student list and save it to the database first.")
        return None
    table = students_db.load_database(path)
    if table.empty:
        st.warning("The database has no students yet.")
        return None
    pool = students_db.table_to_pool(table)
    st.success(f"The database has {len(table)} students in {len(pool)} class(es).")
    pool_summary(pool)
    st.session_state.data["db_path"] = path
    return pool


def classes_screen():
    progress(3, "Classes, students and subjects")
    data = st.session_state.data
    old = data.get("classes", [])

    st.subheader("Roll numbers")
    source = st.radio("Where do the roll numbers of the students come from?", SOURCES, key="roll_source")
    pool = None
    if source == SOURCES[1]:
        pool = get_pool_from_upload()
    elif source == SOURCES[2]:
        pool = get_pool_from_database()
    use_list = source != SOURCES[0]

    st.subheader("Classes")
    count = st.number_input("How many classes are giving exams?", 1, 30, len(old) or 2)
    classes = []
    for i in range(int(count)):
        with st.container(border=True):
            if use_list:
                if not pool:
                    st.write(f"Class {i + 1}: waiting for the student list.")
                    continue
                names = list(pool)
                wanted = old[i]["name"] if i < len(old) and old[i]["name"] in pool else names[min(i, len(names) - 1)]
                a, b = st.columns([2, 1])
                name = a.selectbox(f"Class {i + 1}", names, index=names.index(wanted), key=f"cp{i}")
                b.markdown(f"**{len(pool[name])}** students")
                details = students_db.class_from_pool(name, pool)
            else:
                a, b, c = st.columns([2, 1, 1])
                name = a.text_input(f"Class {i + 1} name", old[i]["name"] if i < len(old) else f"Class {i + 1}", key=f"cn{i}")
                students = b.number_input("Students", 1, 2000, old[i]["students"] if i < len(old) else 30, key=f"cs{i}")
                first_roll = c.number_input("First roll no.", 0, 100000, old[i].get("first_roll", 1) if i < len(old) else 1,
                                            key=f"cr{i}")
                details = {"students": int(students), "first_roll": int(first_roll)}
            subjects = st.text_input("Subjects of this class (separate with commas)",
                                     ", ".join(old[i]["subjects"]) if i < len(old) else "", key=f"cb{i}",
                                     placeholder="Maths, Physics, English")
            classes.append({"name": name.strip(), "subjects": [s.strip() for s in subjects.split(",") if s.strip()],
                            **details})
    st.caption("If two classes have a subject with the same name, they will write it together at the same time.")
    if nav_buttons("rooms", "Make Timetable"):
        if use_list and (not pool or len(classes) < int(count)):
            st.error("Please load the student list first.")
            return
        data["classes"] = classes
        sessions = scheduler.make_sessions(data["start_date"], data["days"], data["times"],
                                           [WEEKDAYS.index(d) for d in data["weekdays"]],
                                           scheduler.holiday_dates(data["holidays"]))
        max_per_day = 1 if data["one_a_day"] else 0
        problems = scheduler.check_inputs(classes, data["rooms"], sessions, data["gap"], max_per_day)
        if problems:
            for p in problems:
                st.error(p)
        else:
            placed, missing = scheduler.make_timetable(classes, data["rooms"], sessions, max_per_day, data["gap"])
            data["sessions"], data["placed"], data["missing"] = sessions, placed, missing
            data["files"] = make_files(data)                   # build the downloads once
            go("result")


def holiday_lines(data):
    """Holidays that fall between the first and the last exam day, as text."""
    days = [s["day"] for s in data["sessions"]]
    lines = []
    for h in data["holidays"]:
        if days and min(days) <= h["to"] and h["from"] <= max(days):
            span = h["from"].strftime("%a %d %b") + ("" if h["from"] == h["to"] else " to " + h["to"].strftime("%a %d %b"))
            lines.append(f"Holiday: {h['name'] or 'No exams'} ({span})")
    return lines


def build_tables(data):
    """The three tables used on screen and in the downloads."""
    sessions, placed = data["sessions"], data["placed"]
    exams = scheduler.build_exams(data["classes"])
    rows = []
    for key, (s, used) in sorted(placed.items(), key=lambda kv: kv[1][0]):
        rows.append({"Date": sessions[s]["day"].strftime("%a %d %b %Y"),
                     "Time": f"{sessions[s]['start']} - {sessions[s]['end']}", "Subject": exams[key]["name"],
                     "Classes": ", ".join(exams[key]["classes"]), "Students": exams[key]["students"],
                     "Rooms": ", ".join(r["name"] for r in used)})
    timetable = pd.DataFrame(rows)
    seating = pd.DataFrame(scheduler.all_seating(data["classes"], placed, sessions))
    if not seating.empty and seating["Roll No"].map(type).nunique() > 1:
        seating["Roll No"] = seating["Roll No"].astype(str)           # numbers and text rolls in one column
    ranges = pd.DataFrame(scheduler.class_roll_ranges(data["classes"], placed, sessions))
    return timetable, seating, ranges


def seating_columns(seating):
    """Columns written to CSV / Excel. The Name column is included only if the list had names."""
    columns = ["Subject", "Date", "Time", "Room", "Seat No", "Class", "Roll No"]
    return columns + (["Name"] if not seating.empty and (seating["Name"] != "").any() else [])


def make_files(data):
    """Every download (CSV, PDF, Excel) as bytes."""
    timetable, seating, ranges = build_tables(data)
    columns = seating_columns(seating)
    class_names = [c["name"] for c in data["classes"]]
    lines = holiday_lines(data)
    buffer = io.BytesIO()
    with pd.ExcelWriter(buffer, engine="openpyxl") as writer:
        used_names = set()
        timetable.to_excel(writer, sheet_name=sheet_name("Timetable", used_names), index=False)
        if not seating.empty:
            seating[columns].to_excel(writer, sheet_name=sheet_name("Room seating", used_names), index=False)
            ranges.to_excel(writer, sheet_name=sheet_name("Class-wise rooms", used_names), index=False)
            for room in seating["Room"].unique():              # one sheet for every room that is used
                one_room = seating[seating["Room"] == room][[c for c in columns if c != "Room"]]
                one_room.to_excel(writer, sheet_name=sheet_name(str(room), used_names), index=False)
    return {
        "timetable_csv": timetable.to_csv(index=False),
        "seating_csv": seating[columns].to_csv(index=False) if len(seating) else "",
        "ranges_csv": ranges.to_csv(index=False) if len(ranges) else "",
        "excel": buffer.getvalue(),
        "timetable_pdf": pdf_export.timetable_pdf(timetable, lines),
        "seating_pdf": pdf_export.room_seating_pdf(seating),
        "ranges_pdf": pdf_export.class_rooms_pdf(ranges, class_names),
        "everything_pdf": pdf_export.everything_pdf(timetable, seating, ranges, class_names, lines),
    }


def download_row(label, csv_data, csv_name, pdf_data, pdf_name):
    left, right = st.columns(2)
    left.download_button(f"{label} (CSV)", csv_data, csv_name, "text/csv", width="stretch")
    right.download_button(f"{label} (PDF)", pdf_data, pdf_name, "application/pdf", width="stretch")


def result_screen():
    data = st.session_state.data
    sessions, placed, missing = data["sessions"], data["placed"], data["missing"]
    exams = scheduler.build_exams(data["classes"])
    st.header("Your timetable")

    if missing:
        st.warning(f"{len(missing)} exam(s) could not be placed. Try adding more days, more sessions or bigger rooms, "
                   "or relax a rule.")
        for key, why in missing.items():
            st.write(f"- **{exams[key]['name']}**: {why}")
    else:
        st.success("All exams are placed. No class has two exams at the same time.")
    problems = scheduler.verify(data["classes"], data["rooms"], sessions, placed,
                                data["gap"], 1 if data["one_a_day"] else 0)
    if problems:
        st.error("Check failed: " + "; ".join(problems))

    timetable, seating, ranges = build_tables(data)
    tab1, tab2, tab3 = st.tabs(["Timetable", "Class timetable", "Seating chart"])
    with tab1:
        st.dataframe(timetable, hide_index=True, width="stretch")
        for line in holiday_lines(data):
            st.caption(line)
    with tab2:
        for c in data["classes"]:
            st.subheader(c["name"])
            mine = timetable[timetable["Classes"].apply(lambda text: c["name"] in text.split(", "))] if len(timetable) else timetable
            st.dataframe(mine.drop(columns=["Classes"]) if len(mine) else mine, hide_index=True, width="stretch")
    with tab3:
        if seating.empty:
            st.write("Nothing to show.")
        else:
            view = st.radio("Show the chart", ["Room-wise (seat by seat)", "Class-wise (roll numbers and rooms)"],
                            horizontal=True)
            if view.startswith("Room"):
                st.caption("Students are seated in roll-number order: seat 1 gets the first roll number, seat 2 the next, and so on.")
                exam_list = list(dict.fromkeys(zip(seating["Subject"], seating["Date"], seating["Time"])))
                pick = st.selectbox("Choose an exam", exam_list, format_func=lambda e: f"{e[0]}  -  {e[1]}, {e[2]}")
                this_exam = seating[(seating["Subject"] == pick[0]) & (seating["Date"] == pick[1]) & (seating["Time"] == pick[2])]
                show = ["Seat No", "Shown As"] + (["Name"] if (this_exam["Name"] != "").any() else [])
                for room, room_rows in this_exam.groupby("Room", sort=False):
                    st.markdown(f"**{room}**  ({len(room_rows)} students)")
                    if room_rows["Class"].nunique() > 1:
                        st.caption("This room has students of different classes, so the class is written next to the roll number.")
                    st.dataframe(room_rows[show].rename(columns={"Shown As": "Roll No"}), hide_index=True, width="stretch")
            else:
                class_name = st.selectbox("Choose a class", [c["name"] for c in data["classes"]])
                mine = ranges[ranges["Class"] == class_name].drop(columns=["Class"])
                st.dataframe(mine, hide_index=True, width="stretch")
                st.caption("Each row says which roll numbers of this class write in which room.")

    # downloads at the end
    files = data["files"]
    st.subheader("Download")
    st.caption("Every chart can be downloaded as CSV (opens in Excel) or as PDF (ready to print).")
    download_row("Timetable", files["timetable_csv"], "timetable.csv", files["timetable_pdf"], "timetable.pdf")
    download_row("Room-wise seating chart", files["seating_csv"], "seating_room_wise.csv", files["seating_pdf"],
                 "seating_room_wise.pdf")
    download_row("Class-wise rooms", files["ranges_csv"], "seating_class_wise.csv", files["ranges_pdf"],
                 "seating_class_wise.pdf")
    left, right = st.columns(2)
    left.download_button("Everything (Excel)", files["excel"], "seatwise_timetable.xlsx", width="stretch")
    right.download_button("Everything (PDF)", files["everything_pdf"], "seatwise_timetable.pdf", "application/pdf",
                          width="stretch")
    f, g = st.columns(2)
    if f.button("Change my inputs", width="stretch"):
        go("classes")
    if g.button("Start again", width="stretch"):
        st.session_state.data = {}
        go("start")


# ---------- main ----------
if "step" not in st.session_state:
    st.session_state.step = "start"
    st.session_state.data = {}

{"start": start_screen, "calendar": calendar_screen, "rooms": rooms_screen,
 "classes": classes_screen, "result": result_screen}[st.session_state.step]()
