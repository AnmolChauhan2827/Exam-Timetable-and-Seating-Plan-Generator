"""Scheduling logic for the Exam Timetable Optimizer (no Streamlit code in here).

Main idea:
  * every subject is an exam
  * two exams "clash" if some class has both of them (same students)
  * clashing exams must never be placed in the same session
  * each exam also needs enough room seats in its session
  * extra rules: exam days, gap between a class's exams, one exam per day
"""
from datetime import datetime, timedelta


# ---------- dates and times ----------
def fmt_time(moment):
    """10:00 AM style text."""
    return moment.strftime("%I:%M %p").lstrip("0")


def day_timings(first_start, exam_minutes, break_minutes, per_day):
    """Timings of the sessions of one day, e.g. [("10:00 AM", "1:00 PM"), ("2:00 PM", "5:00 PM")].

    Each session starts `break_minutes` after the previous one ends.
    """
    begin = datetime(2000, 1, 1, first_start.hour, first_start.minute)
    day = begin.date()
    times = []
    for _ in range(per_day):
        end = begin + timedelta(minutes=exam_minutes)
        if end.date() != day:
            raise ValueError("The sessions run past midnight. Start earlier, shorten the exams or the break, "
                             "or use fewer sessions per day.")
        times.append((fmt_time(begin), fmt_time(end)))
        begin = end + timedelta(minutes=break_minutes)
    return times


def holiday_dates(periods):
    """All dates inside the holiday periods. Each period is {"name": ..., "from": date, "to": date}."""
    days = set()
    for p in periods:
        day = p["from"]
        while day <= p["to"]:
            days.add(day)
            day += timedelta(days=1)
    return days


def make_sessions(start_date, num_days, times, weekdays=range(7), holidays=()):
    """One session for every (exam day, time slot).

    Only days whose weekday is in `weekdays` (Monday = 0 ... Sunday = 6) are exam days,
    and dates in `holidays` (for example festivals) are skipped.
    """
    sessions = []
    day, day_no = start_date, 0
    while day_no < num_days and (day - start_date).days < 400:
        if day.weekday() in weekdays and day not in holidays:
            for start, end in times:
                sessions.append({"day": day, "day_no": day_no, "start": start, "end": end})
            day_no += 1
        day += timedelta(days=1)
    return sessions


# ---------- exams and clashes ----------
def class_rolls(c):
    """Roll numbers of a class: the real list if we have one, otherwise first_roll, first_roll + 1, ..."""
    if c.get("rolls"):
        return list(c["rolls"])
    first = c.get("first_roll", 1)
    return [first + i for i in range(c["students"])]


def build_exams(classes):
    """Group subjects by name. If two classes have the same subject, they sit it together."""
    exams = {}
    for c in classes:
        for subject in c["subjects"]:
            key = subject.strip().lower()
            exam = exams.setdefault(key, {"name": subject.strip(), "classes": [], "class_sizes": [], "students": 0})
            exam["classes"].append(c["name"])
            exam["class_sizes"].append((c["name"], class_rolls(c), c.get("names", {})))
            exam["students"] += c["students"]
    return exams


def find_clashes(exams):
    """For every exam, the set of other exams that share at least one class with it."""
    clashes = {key: set() for key in exams}
    for a in exams:
        for b in exams:
            if a != b and set(exams[a]["classes"]) & set(exams[b]["classes"]):
                clashes[a].add(b)
    return clashes


def check_inputs(classes, rooms, sessions, gap_days=0, max_per_day=0):
    """Return a list of simple error messages (empty list = inputs look fine)."""
    errors = []
    if not sessions:
        return ["There are no exam sessions. Choose at least one exam day."]
    room_names = [r["name"].strip().lower() for r in rooms]
    if "" in room_names:
        errors.append("Every room needs a name.")
    if len(set(room_names)) != len(room_names):
        errors.append("Two rooms have the same name.")
    class_names = [c["name"].strip().lower() for c in classes]
    if "" in class_names:
        errors.append("Every class needs a name.")
    if len(set(class_names)) != len(class_names):
        errors.append("Two classes have the same name.")
    total_seats = sum(r["capacity"] for r in rooms)
    for exam in build_exams(classes).values():
        if exam["students"] > total_seats:
            errors.append(f"{exam['name']} has {exam['students']} students but all rooms together "
                          f"have only {total_seats} seats.")
    exam_days = len({s["day_no"] for s in sessions})
    for c in classes:
        count = len(c["subjects"])
        if count == 0:
            errors.append(f"Class {c['name']} has no subjects.")
        if len(set(s.lower() for s in c["subjects"])) != count:
            errors.append(f"Class {c['name']} lists the same subject twice.")
        if c.get("rolls") and len(c["rolls"]) != c["students"]:
            errors.append(f"Class {c['name']}: the student list has {len(c['rolls'])} roll numbers "
                          f"but the number of students is {c['students']}.")
        if count > len(sessions):
            errors.append(f"Class {c['name']} has {count} subjects but there are only {len(sessions)} sessions. "
                          "Add more days or sessions.")
        elif max_per_day and count > exam_days * max_per_day:
            errors.append(f"Class {c['name']} has {count} subjects but with {max_per_day} exam(s) per day "
                          f"{exam_days} exam day(s) are not enough.")
        elif gap_days and count and (count - 1) * (gap_days + 1) + 1 > exam_days:
            errors.append(f"Class {c['name']} has {count} subjects. With a gap of {gap_days} day(s) between "
                          f"exams it needs {(count - 1) * (gap_days + 1) + 1} exam days, but only {exam_days} are set.")
    return errors


# ---------- rooms ----------
def pick_rooms(students, free_rooms):
    """Choose rooms for one exam. Use one room if possible, otherwise the biggest rooms first."""
    fitting = [r for r in free_rooms if r["capacity"] >= students]
    if fitting:
        return [min(fitting, key=lambda r: r["capacity"])]      # smallest room that is big enough
    chosen, seats = [], 0
    for room in sorted(free_rooms, key=lambda r: -r["capacity"]):
        chosen.append(room)
        seats += room["capacity"]
        if seats >= students:
            return chosen
    return None                                                  # not enough free seats


class Planner:
    """Holds the partly-built timetable so we can place and undo exams (backtracking)."""

    def __init__(self, exams, rooms, sessions, max_per_day=0, gap_days=0):
        self.exams, self.rooms, self.sessions = exams, rooms, sessions
        self.max_per_day, self.gap_days = max_per_day, gap_days
        self.placed = {}            # exam key -> (session number, [rooms])
        self.class_busy = set()     # (class, session number)
        self.class_days = {}        # class -> exam day numbers already used
        self.room_busy = set()      # (room name, session number)
        self.steps = 0

    def try_place(self, key, s):
        """Return the rooms if exam `key` fits in session `s`, otherwise None."""
        exam = self.exams[key]
        day_no = self.sessions[s]["day_no"]
        for cls in exam["classes"]:
            if (cls, s) in self.class_busy:
                return None                                       # same students already writing something
            used_days = self.class_days.get(cls, [])
            if self.max_per_day and used_days.count(day_no) >= self.max_per_day:
                return None
            if self.gap_days and any(abs(d - day_no) < self.gap_days + 1 for d in used_days):
                return None                                       # too close to another exam of this class
        free = [r for r in self.rooms if (r["name"], s) not in self.room_busy]
        return pick_rooms(exam["students"], free)

    def place(self, key, s, rooms):
        self.placed[key] = (s, rooms)
        for cls in self.exams[key]["classes"]:
            self.class_busy.add((cls, s))
            self.class_days.setdefault(cls, []).append(self.sessions[s]["day_no"])
        for r in rooms:
            self.room_busy.add((r["name"], s))

    def undo(self, key):
        s, rooms = self.placed.pop(key)
        for cls in self.exams[key]["classes"]:
            self.class_busy.discard((cls, s))
            self.class_days[cls].remove(self.sessions[s]["day_no"])
        for r in rooms:
            self.room_busy.discard((r["name"], s))


def make_timetable(classes, rooms, sessions, max_per_day=0, gap_days=0, step_limit=100000):
    """Build the timetable.

    1. Exams with the most clashes go first (they are the hardest to place).
    2. Each exam tries the sessions in date order (backtracking: if we get stuck,
       we undo earlier choices and try again).
    3. If no full timetable is found, we return the best partial one and say what is missing.
    Returns (placed, unscheduled) where placed[key] = (session number, rooms).
    """
    exams = build_exams(classes)
    clashes = find_clashes(exams)
    order = sorted(exams, key=lambda k: (-len(clashes[k]), -exams[k]["students"], k))
    planner = Planner(exams, rooms, sessions, max_per_day, gap_days)
    best = {}

    def search(i):
        planner.steps += 1
        if planner.steps > step_limit:
            return False
        if i == len(order):
            return True
        key = order[i]
        for s in range(len(sessions)):
            chosen = planner.try_place(key, s)
            if chosen is None:
                continue
            planner.place(key, s, chosen)
            if len(planner.placed) > len(best):
                best.clear()
                best.update(planner.placed)
            if search(i + 1):
                return True
            planner.undo(key)
        return False

    if search(0):
        return dict(planner.placed), {}
    unscheduled = {k: "No session is free for all its classes (with the day rules and enough room seats)."
                   for k in order if k not in best}
    return dict(best), unscheduled


# ---------- seating ----------
def seat_students(exam, rooms_used):
    """Give every student of an exam a room and a seat number.

    Students are seated in roll-number order: the first roll number gets seat 1, the next gets seat 2, and so on.
    """
    students = []
    for class_name, rolls, names in exam["class_sizes"]:
        students += [(class_name, roll, names.get(roll, "")) for roll in rolls]
    rows, position = [], 0
    for room in sorted(rooms_used, key=lambda r: (-r["capacity"], r["name"])):
        for seat in range(1, room["capacity"] + 1):
            if position >= len(students):
                break
            class_name, roll, name = students[position]
            position += 1
            rows.append({"Room": room["name"], "Seat No": seat, "Class": class_name, "Roll": roll, "Name": name})
    return rows


def all_seating(classes, placed, sessions):
    """Room-wise seating: one row per student per exam, in date order.

    "Shown As" is what the chart displays. If a room holds students of different classes, the class is
    written next to the roll number, e.g. "5 (Class 2)", so equal roll numbers can be told apart.
    """
    exams = build_exams(classes)
    rows = []
    for key, (s, used) in sorted(placed.items(), key=lambda kv: kv[1][0]):
        seats = seat_students(exams[key], used)
        classes_in_room = {}
        for seat in seats:
            classes_in_room.setdefault(seat["Room"], set()).add(seat["Class"])
        for seat in seats:
            mixed = len(classes_in_room[seat["Room"]]) > 1
            shown = f"{seat['Roll']} ({seat['Class']})" if mixed else str(seat["Roll"])
            rows.append({"Subject": exams[key]["name"], "Date": sessions[s]["day"].strftime("%a %d %b %Y"),
                         "Time": f"{sessions[s]['start']} - {sessions[s]['end']}", "Room": seat["Room"],
                         "Seat No": seat["Seat No"], "Class": seat["Class"], "Roll No": seat["Roll"],
                         "Name": seat["Name"], "Shown As": shown})
    return rows


def roll_ranges(rolls):
    """Short text for a list of roll numbers in seating order: [1, 2, 3, 5] -> "1 - 3, 5".

    Numbers that follow each other are joined. Rolls that are not plain numbers (like 21CS001)
    are written as "first - last".
    """
    if len(rolls) == 1:
        return str(rolls[0])
    if not all(isinstance(r, int) for r in rolls):
        return f"{rolls[0]} - {rolls[-1]}"
    parts, start, previous = [], rolls[0], rolls[0]
    for roll in rolls[1:] + [None]:
        if roll is not None and roll == previous + 1:
            previous = roll
            continue
        parts.append(str(start) if start == previous else f"{start} - {previous}")
        start = previous = roll
    return ", ".join(parts)


def class_roll_ranges(classes, placed, sessions):
    """Class-wise chart: which roll numbers of a class sit in which room, e.g. "1 - 25" in Room 2."""
    exams = build_exams(classes)
    class_order = {c["name"]: i for i, c in enumerate(classes)}
    rows = []
    for key, (s, used) in sorted(placed.items(), key=lambda kv: kv[1][0]):
        in_room, order = {}, []
        for seat in seat_students(exams[key], used):
            group = (seat["Class"], seat["Room"])
            if group not in in_room:
                in_room[group] = []
                order.append(group)
            in_room[group].append(seat["Roll"])
        for class_name, room in order:
            rolls = in_room[(class_name, room)]
            rows.append({"Class": class_name, "Subject": exams[key]["name"],
                         "Date": sessions[s]["day"].strftime("%a %d %b %Y"),
                         "Time": f"{sessions[s]['start']} - {sessions[s]['end']}",
                         "Roll Numbers": roll_ranges(rolls), "Room": room, "Students": len(rolls)})
    rows.sort(key=lambda r: class_order[r["Class"]])            # stable: keeps date order inside a class
    return rows


# ---------- final check ----------
def verify(classes, rooms, sessions, placed, gap_days=0, max_per_day=0):
    """Re-check a finished timetable from scratch. Returns a list of problems (empty = all good)."""
    exams = build_exams(classes)
    problems = []
    seen_class, seen_room, class_days = {}, {}, {}
    for key, (s, used) in placed.items():
        day_no = sessions[s]["day_no"]
        for cls in exams[key]["classes"]:
            if (cls, s) in seen_class:
                problems.append(f"Class {cls} has {seen_class[(cls, s)]} and {exams[key]['name']} at the same time.")
            seen_class[(cls, s)] = exams[key]["name"]
            class_days.setdefault(cls, []).append(day_no)
        for r in used:
            if (r["name"], s) in seen_room:
                problems.append(f"Room {r['name']} is used twice in the same session.")
            seen_room[(r["name"], s)] = key
        if sum(r["capacity"] for r in used) < exams[key]["students"]:
            problems.append(f"{exams[key]['name']} has more students than seats.")
    for cls, days in class_days.items():
        days.sort()
        if max_per_day and any(days.count(d) > max_per_day for d in days):
            problems.append(f"Class {cls} has too many exams on one day.")
        if gap_days and any(b - a < gap_days + 1 for a, b in zip(days, days[1:])):
            problems.append(f"Class {cls} has exams closer together than the required gap.")
    return problems
