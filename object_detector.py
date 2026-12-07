"""ObjectDetector class: uses a pretrained YOLO model (COCO classes include
'person' and 'cell phone', so no training is needed)."""
from ultralytics import YOLO


class ObjectDetector:
    def __init__(self, modelName: str = "yolov8n.pt", confidence: float = 0.4):
        self.modelName = modelName
        self.confidence = confidence
        self._model = YOLO(modelName)  # downloads ~6 MB on first run
        self._last_id = None
        self._last_labels = set()
        self.last_annotated = None

    def _detect(self, snapshot) -> set:
        """Run the model once per snapshot and cache the labels found."""
        if id(snapshot) != self._last_id:
            result = self._model(snapshot, conf=self.confidence, verbose=False)[0]
            self._last_labels = {self._model.names[int(c)] for c in result.boxes.cls}
            self.last_annotated = result.plot()  # frame with boxes drawn
            self._last_id = id(snapshot)
        return self._last_labels

    def detectPerson(self, snapshot) -> bool:
        return "person" in self._detect(snapshot)

    def detectPhone(self, snapshot) -> bool:
        return "cell phone" in self._detect(snapshot)
