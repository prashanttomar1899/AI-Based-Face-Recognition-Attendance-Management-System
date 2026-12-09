"""Pre-downloads and verifies MediaPipe FaceDetector, FaceLandmarker, and FaceNet weights."""

import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(BACKEND_DIR))

from app.ai.engine import get_face_engine


def main() -> None:
    print("Initializing AI Face Recognition Engine (downloading pretrained weights if needed)...")
    engine = get_face_engine()
    print(f"Detector backend : {engine.detector_backend}")
    print(f"Recognition model: {engine.model_name}")
    print("All AI models initialized and ready.")


if __name__ == "__main__":
    main()
