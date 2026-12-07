"""Student, FocusSession, Warning, ScoreManager and Leaderboard classes
from the class diagram."""
import hmac
import os
from datetime import datetime

from database import get_connection
from camera import Camera
from object_detector import ObjectDetector


# ---------------------------------------------------------------- Warning
class Warning:
    AWAY = "Away"
    PHONE = "Phone detected"

    def __init__(self, type: str):
        self.warningId = None
        self.type = type
        self.triggeredAt = None
        self.isActive = False

    def trigger(self):
        self.isActive = True
        self.triggeredAt = datetime.now()

    def clear(self):
        self.isActive = False


# ----------------------------------------------------------- ScoreManager
class ScoreManager:
    def __init__(self, rewardPoints: int = 1, penaltyPoints: int = 5):
        self.rewardPoints = rewardPoints    # per focused check
        self.penaltyPoints = penaltyPoints  # per distraction incident
        self.paused = False

    def awardPoints(self, session: "FocusSession"):
        if not self.paused:
            session.sessionPoints += self.rewardPoints

    def applyIncidentPenalty(self, session: "FocusSession"):
        session.sessionPoints = max(0, session.sessionPoints - self.penaltyPoints)

    def pauseScoring(self, session: "FocusSession"):
        self.paused = True

    def resumeScoring(self, session: "FocusSession"):
        self.paused = False


# ----------------------------------------------------------- FocusSession
class FocusSession:
    ACTIVE = "Active"
    WARNING = "Warning"
    CAMERA_UNAVAILABLE = "Camera unavailable"
    ENDED = "Ended"

    def __init__(self, student: "Student", camera: Camera,
                 detector: ObjectDetector, scoreManager: ScoreManager):
        self.sessionId = None
        self.student = student
        self.startTime = None
        self.endTime = None
        self.status = None
        self.sessionPoints = 0
        self.warnings: list[Warning] = []   # composition: records 0..*
        self.camera = camera
        self.detector = detector
        self.scoreManager = scoreManager
        self.lastFrame = None

    # --- Sequence diagram Part 1: Start Session
    def start(self):
        self.startTime = datetime.now()
        if self.camera.startCamera():
            self.updateStatus(self.ACTIVE)
        else:
            self.updateStatus(self.CAMERA_UNAVAILABLE)

    def isRunning(self) -> bool:
        return self.status in (self.ACTIVE, self.WARNING)

    def currentWarning(self):
        if self.warnings and self.warnings[-1].isActive:
            return self.warnings[-1]
        return None

    # --- Sequence diagram Part 2: one iteration of the Monitor Focus loop
    def monitorOnce(self):
        if not self.isRunning():
            return
        snapshot = self.camera.captureSnapshot()
        if snapshot is None:
            self.updateStatus(self.CAMERA_UNAVAILABLE)
            return

        personPresent = self.detector.detectPerson(snapshot)
        phoneDetected = self.detector.detectPhone(snapshot)
        self.lastFrame = self.detector.last_annotated

        if not personPresent or phoneDetected:      # [person away OR phone]
            kind = Warning.PHONE if phoneDetected else Warning.AWAY
            active = self.currentWarning()
            if active is None:                       # new incident only
                warning = Warning(kind)
                warning.trigger()
                self.warnings.append(warning)
                self.scoreManager.pauseScoring(self)
                self.scoreManager.applyIncidentPenalty(self)
            else:
                active.type = kind
            self.updateStatus(self.WARNING)
        else:                                        # [student is focused]
            active = self.currentWarning()
            if active is not None:
                active.clear()
                self.scoreManager.resumeScoring(self)
            self.scoreManager.awardPoints(self)
            self.updateStatus(self.ACTIVE)

    # --- Sequence diagram Part 3: End Session
    def end(self):
        self.camera.stopCamera()
        self.endTime = datetime.now()
        active = self.currentWarning()
        if active:
            active.clear()
        self.updateStatus(self.ENDED)
        self.saveResult()

    def updateStatus(self, status: str):
        self.status = status

    def calculateDuration(self) -> int:
        end = self.endTime or datetime.now()
        return int((end - self.startTime).total_seconds()) if self.startTime else 0

    def saveResult(self):
        # Don't record anything for a student the admin blocked or deleted.
        if Student.accountStatus(self.student.studentId) != Student.STATUS_ACTIVE:
            return
        with get_connection() as conn:
            cur = conn.execute(
                "INSERT INTO sessions (student_id, start_time, end_time, status,"
                " session_points, duration_sec) VALUES (?, ?, ?, ?, ?, ?)",
                (self.student.studentId, self.startTime.isoformat(),
                 self.endTime.isoformat(), self.status, self.sessionPoints,
                 self.calculateDuration()),
            )
            self.sessionId = cur.lastrowid
            conn.executemany(
                "INSERT INTO warnings (session_id, type, triggered_at) VALUES (?, ?, ?)",
                [(self.sessionId, w.type, w.triggeredAt.isoformat()) for w in self.warnings],
            )
            conn.execute(
                "UPDATE students SET total_points = total_points + ? WHERE student_id = ?",
                (self.sessionPoints, self.student.studentId),
            )
        self.student.totalPoints += self.sessionPoints


# ---------------------------------------------------------------- Student
class BlockedError(Exception):
    """Raised when a blocked student tries to log in."""


class Student:
    STATUS_ACTIVE = "active"
    STATUS_BLOCKED = "blocked"
    STATUS_DELETED = "deleted"

    def __init__(self, studentId: int, name: str, totalPoints: int = 0):
        self.studentId = studentId
        self.name = name
        self.totalPoints = totalPoints

    @staticmethod
    def login(name: str) -> "Student":
        """Find a student by name, or create a new one.
        Raises BlockedError if an admin has blocked this student."""
        with get_connection() as conn:
            conn.execute("INSERT OR IGNORE INTO students (name) VALUES (?)", (name,))
            row = conn.execute(
                "SELECT student_id, name, total_points, is_blocked"
                " FROM students WHERE name = ?",
                (name,),
            ).fetchone()
        if row["is_blocked"]:
            raise BlockedError(name)
        return Student(row["student_id"], row["name"], row["total_points"])

    @staticmethod
    def accountStatus(studentId: int) -> str:
        with get_connection() as conn:
            row = conn.execute(
                "SELECT is_blocked FROM students WHERE student_id = ?", (studentId,)
            ).fetchone()
        if row is None:
            return Student.STATUS_DELETED
        return Student.STATUS_BLOCKED if row["is_blocked"] else Student.STATUS_ACTIVE

    def startSession(self, camera, detector, scoreManager) -> FocusSession:
        session = FocusSession(self, camera, detector, scoreManager)
        session.start()
        return session

    def endSession(self, session: FocusSession):
        session.end()


# ------------------------------------------------------------ Leaderboard
class Leaderboard:
    def __init__(self):
        self.rankings = []

    def updateRanking(self):
        with get_connection() as conn:
            rows = conn.execute(
                "SELECT name, total_points FROM students WHERE is_blocked = 0"
                " ORDER BY total_points DESC, name ASC"
            ).fetchall()
        self.rankings = [
            {"Rank": i, "Student": r["name"], "Total Points": r["total_points"]}
            for i, r in enumerate(rows, start=1)
        ]

    def getRank(self, student: Student):
        for row in self.rankings:
            if row["Student"] == student.name:
                return row["Rank"]
        return None

    def displayRankings(self):
        return self.rankings


# ------------------------------------------------------------------ Admin
class Admin:
    """Manages students: list, block/unblock and delete.
    Password comes from the FOCUS_ADMIN_PASSWORD environment variable."""
    DEFAULT_PASSWORD = "admin"

    @staticmethod
    def password() -> str:
        return os.environ.get("FOCUS_ADMIN_PASSWORD", Admin.DEFAULT_PASSWORD)

    @staticmethod
    def usingDefaultPassword() -> bool:
        return "FOCUS_ADMIN_PASSWORD" not in os.environ

    @staticmethod
    def checkPassword(attempt: str) -> bool:
        return hmac.compare_digest(attempt.encode(), Admin.password().encode())

    @staticmethod
    def listStudents():
        with get_connection() as conn:
            rows = conn.execute(
                "SELECT s.student_id, s.name, s.total_points, s.is_blocked,"
                "       COUNT(se.session_id) AS sessions"
                " FROM students s"
                " LEFT JOIN sessions se ON se.student_id = s.student_id"
                " GROUP BY s.student_id ORDER BY s.name COLLATE NOCASE"
            ).fetchall()
        return [dict(r) for r in rows]

    @staticmethod
    def setBlocked(studentId: int, blocked: bool):
        with get_connection() as conn:
            conn.execute(
                "UPDATE students SET is_blocked = ? WHERE student_id = ?",
                (1 if blocked else 0, studentId),
            )

    @staticmethod
    def deleteStudent(studentId: int):
        """Delete the student and all their sessions and warnings."""
        with get_connection() as conn:
            conn.execute(
                "DELETE FROM warnings WHERE session_id IN"
                " (SELECT session_id FROM sessions WHERE student_id = ?)",
                (studentId,),
            )
            conn.execute("DELETE FROM sessions WHERE student_id = ?", (studentId,))
            conn.execute("DELETE FROM students WHERE student_id = ?", (studentId,))
