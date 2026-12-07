# AI Focus Tracker

Watches your webcam while you study. You earn points while you are focused. You
get a warning and a penalty if you leave or pick up your phone.

## Setup (once)
```
cd /d D:\ai-focus-tracker
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
```

## Run
```
cd /d D:\ai-focus-tracker
venv\Scripts\activate
streamlit run app.py
```
Open http://localhost:8501

## Admin panel
The start page has two boxes: **Participant** (students) and **Admin**.
Click **Admin** and log in with the admin password.
The admin can see every student, **Block / Unblock** them, and **Delete** them
(this also deletes all their sessions and warnings).

- Blocked students cannot log in and are hidden from the leaderboard.
- A student who is blocked or deleted mid-session is signed out right away, and
  that session is not saved.
- The default password is `admin`. Change it before running:
  ```
  set FOCUS_ADMIN_PASSWORD=your-secret-password
  streamlit run app.py
  ```

## Files → class diagram
| File | Classes |
|---|---|
| `camera.py` | Camera |
| `object_detector.py` | ObjectDetector (YOLOv8, detects "person" and "cell phone") |
| `models.py` | Student, FocusSession, Warning, ScoreManager, Leaderboard, Admin |
| `database.py` | SQLite storage (`focus.db`) |
| `app.py` | Streamlit web UI |
| `style.css`, `.streamlit/config.toml` | Hand-drawn look: colours, fonts and borders |

## Scoring
- +1 point for each check (every 2 s) where you are focused
- -5 points each time a new warning starts (Away or Phone detected)
- No points are earned while a warning is active
