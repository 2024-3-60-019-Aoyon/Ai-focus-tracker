"""Camera class from the class diagram."""
import cv2


class Camera:
    def __init__(self, index: int = 0):
        self.index = index
        self.isActive = False
        self._cap = None

    def startCamera(self) -> bool:
        """Open the webcam. Returns True if it works, False if unavailable."""
        # CAP_DSHOW opens much faster on Windows
        self._cap = cv2.VideoCapture(self.index, cv2.CAP_DSHOW)
        if not self._cap.isOpened():
            self._cap = cv2.VideoCapture(self.index)
        ok, _ = self._cap.read() if self._cap.isOpened() else (False, None)
        self.isActive = bool(ok)
        if not self.isActive:
            self.stopCamera()
        return self.isActive

    def captureSnapshot(self):
        """Return one BGR frame, or None if the camera fails."""
        if not self.isActive or self._cap is None:
            return None
        ok, frame = self._cap.read()
        return frame if ok else None

    def stopCamera(self):
        if self._cap is not None:
            self._cap.release()
        self._cap = None
        self.isActive = False
