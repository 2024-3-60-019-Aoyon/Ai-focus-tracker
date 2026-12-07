"""AI Focus Tracker - Streamlit UI. Run with:  streamlit run app.py"""
from pathlib import Path

import cv2
import pandas as pd
import streamlit as st

from database import init_db
from camera import Camera
from object_detector import ObjectDetector
from models import Admin, BlockedError, FocusSession, Leaderboard, ScoreManager, Student

CHECK_EVERY_SECONDS = 2

st.set_page_config(page_title="AI Focus Tracker", page_icon="🎯", layout="wide")
init_db()


@st.cache_resource
def load_detector():
    return ObjectDetector("yolov8n.pt")


state = st.session_state
state.setdefault("student", None)
state.setdefault("session", None)
state.setdefault("admin", False)
state.setdefault("notice", None)
state.setdefault("role", None)   # None = start page, "participant" or "admin"


def go_to(role):
    """Switch between the start page, participant login and admin login."""
    state.role = role
    state.notice = None
    st.rerun()


# ------------------------------------------------------------ Look & feel
# Hand-drawn colorful style for every page (fonts/colors: .streamlit/config.toml)
CSS = (Path(__file__).parent / "style.css").read_text(encoding="utf-8")
st.markdown(f"<style>{CSS}</style>", unsafe_allow_html=True)


# ------------------------------------------------------------ Start page
def start_page():
    st.markdown('<div class="pencil-title">AI Focus Tracker</div>',
                unsafe_allow_html=True)
    _, left, right, _ = st.columns([1.2, 1, 1, 1.2], gap=None)
    if left.button("Participant", key="go_participant", use_container_width=True):
        go_to("participant")
    if right.button("Admin", key="go_admin", use_container_width=True):
        go_to("admin")

    st.markdown(
        '<div class="page-footer">An AI-powered study focus monitoring system '
        'with gamified scoring, designed to help students stay focused, track '
        'their progress, and improve productivity.</div>',
        unsafe_allow_html=True)


def kick_out_student(message: str):
    """Sign out the current student (blocked or deleted by an admin)."""
    if state.session is not None and state.session.isRunning():
        state.student.endSession(state.session)   # stops camera; nothing is saved
    state.student, state.session = None, None
    state.notice = message


# ------------------------------------------------------------ Admin login
def admin_login():
    if st.button("← Back"):
        go_to(None)
    st.markdown("<h1 style='text-align: center;'>Admin</h1>", unsafe_allow_html=True)
    with st.columns([1, 2, 1])[1], st.form("admin_login"):
        pw = st.text_input("Admin password", type="password")
        if st.form_submit_button("Log in as admin"):
            if Admin.checkPassword(pw):
                state.admin = True
                st.rerun()
            else:
                st.error("Wrong password.")


# ------------------------------------------------------------ Admin panel
def admin_panel():
    if st.button("Log out of admin"):
        state.admin = False
        go_to(None)
    st.title("Admin Panel")

    students = Admin.listStudents()
    if not students:
        st.info("No students have been added yet.")
        return

    blocked = sum(s["is_blocked"] for s in students)
    c1, c2, c3 = st.columns(3)
    c1.metric("Students", len(students))
    c2.metric("Active", len(students) - blocked)
    c3.metric("Blocked", blocked)

    query = st.text_input("Search by name", placeholder="Type a name...")
    if query:
        students = [s for s in students if query.lower() in s["name"].lower()]

    st.divider()
    h = st.columns([3, 2, 2, 2, 2, 2])
    for col, label in zip(h, ["Name", "Points", "Sessions", "Status"]):
        col.markdown(f"**{label}**")

    for s in students:
        sid = s["student_id"]
        cols = st.columns([3, 2, 2, 2, 2, 2])
        cols[0].write(s["name"])
        cols[1].write(str(s["total_points"]))
        cols[2].write(str(s["sessions"]))
        cols[3].write("🚫 Blocked" if s["is_blocked"] else "✅ Active")

        if s["is_blocked"]:
            if cols[4].button("Unblock", key=f"unblock_{sid}", use_container_width=True):
                Admin.setBlocked(sid, False)
                st.toast(f"Unblocked {s['name']}")
                st.rerun()
        else:
            if cols[4].button("Block", key=f"block_{sid}", use_container_width=True):
                Admin.setBlocked(sid, True)
                st.toast(f"Blocked {s['name']}")
                st.rerun()

        # Two-step delete: first click asks for confirmation.
        confirm_key = f"confirm_delete_{sid}"
        if not state.get(confirm_key):
            if cols[5].button("🗑 Delete", key=f"delete_{sid}", use_container_width=True):
                state[confirm_key] = True
                st.rerun()
        else:
            if cols[5].button("Confirm", key=f"really_delete_{sid}",
                              type="primary", use_container_width=True):
                Admin.deleteStudent(sid)
                state.pop(confirm_key, None)
                st.toast(f"Deleted {s['name']} and all their sessions")
                st.rerun()
            st.caption(f"⚠️ Click **Confirm** to permanently delete **{s['name']}** "
                       "and all their sessions.")


if state.admin:
    admin_panel()
    st.stop()

if state.role is None:
    start_page()
    st.stop()

if state.role == "admin":
    admin_login()
    st.stop()

# ------------------------------------------------------------ Login
# If the admin blocked/deleted the logged-in student, sign them out.
if state.student is not None:
    status = Student.accountStatus(state.student.studentId)
    if status == Student.STATUS_BLOCKED:
        kick_out_student("Your account has been blocked by an admin.")
    elif status == Student.STATUS_DELETED:
        kick_out_student("Your account was deleted by an admin.")

if state.student is None:
    if st.button("← Back"):
        go_to(None)
    st.markdown("<h1 style='text-align: center;'>AI Focus Tracker</h1>",
                unsafe_allow_html=True)
    if state.notice:
        st.error(state.notice)
    with st.columns([1, 2, 1])[1], st.form("login"):
        name = st.text_input("Enter your name to begin")
        if st.form_submit_button("Continue") and name.strip():
            try:
                state.student = Student.login(name.strip())
                state.notice = None
                st.rerun()
            except BlockedError:
                st.error("This account has been blocked by an admin.")
    st.stop()

student: Student = state.student
session: FocusSession | None = state.session

st.title("AI Focus Tracker")
left, right = st.columns([2, 1])

# ------------------------------------------------------------ Controls
with right:
    st.subheader(f"👤 {student.name}")
    st.metric("Total points", student.totalPoints)

    running = session is not None and session.isRunning()
    if not running:
        if st.button("▶ Start Session", type="primary", use_container_width=True):
            with st.spinner("Starting camera and AI model..."):
                state.session = student.startSession(
                    Camera(0), load_detector(), ScoreManager()
                )
            st.rerun()
    else:
        if st.button("⏹ End Session", type="primary", use_container_width=True):
            student.endSession(session)
            st.rerun()

    if st.button("Switch student", use_container_width=True):
        if running:
            student.endSession(session)
        state.student, state.session = None, None
        st.rerun()

    st.divider()
    st.subheader("🏆 Leaderboard")
    board = Leaderboard()
    board.updateRanking()
    rankings = board.displayRankings()
    if rankings:
        # st.table (not st.dataframe) so the handwriting font and colors apply
        st.table(pd.DataFrame(rankings).set_index("Rank"))
        st.caption(f"Your rank: #{board.getRank(student)}")
    else:
        st.caption("No students yet.")


# ------------------------------------------------------------ Live monitor
@st.fragment(run_every=CHECK_EVERY_SECONDS)
def monitor():
    s: FocusSession | None = st.session_state.session
    if s is None:
        st.info("Press **Start Session** to begin tracking your focus.")
        return

    # Admin blocked/deleted this student mid-session: rerun the full app,
    # which signs them out.
    if Student.accountStatus(s.student.studentId) != Student.STATUS_ACTIVE:
        st.rerun(scope="app")

    if s.isRunning():
        s.monitorOnce()

    c1, c2, c3 = st.columns(3)
    c1.metric("Status", s.status)
    c2.metric("Session points", s.sessionPoints)
    mins, secs = divmod(s.calculateDuration(), 60)
    c3.metric("Duration", f"{mins:02d}:{secs:02d}")

    w = s.currentWarning()
    if s.status == FocusSession.CAMERA_UNAVAILABLE:
        st.error("📷 Camera unavailable. Close other apps using the webcam and start again.")
    elif w is not None:
        st.warning(f"⚠️ {w.type}! Scoring paused, penalty applied. Get back to work.")
    elif s.status == FocusSession.ACTIVE:
        st.success("✅ You are focused. Earning points.")
    elif s.status == FocusSession.ENDED:
        st.info(f"Session ended. You earned **{s.sessionPoints}** points "
                f"with **{len(s.warnings)}** warning(s).")

    if s.lastFrame is not None and s.isRunning():
        st.image(cv2.cvtColor(s.lastFrame, cv2.COLOR_BGR2RGB), use_container_width=True)


with left:
    monitor()
