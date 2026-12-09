"""Deep-learning FaceNet (InceptionResnetV1) facial embedding extractor."""

from typing import List

import cv2
import numpy as np
import torch
from facenet_pytorch import InceptionResnetV1


class FaceNetEmbedder:
    """Extracts 512-dimensional L2-normalized facial embeddings using FaceNet (VGGFace2)."""

    EMBEDDING_DIM = 512

    def __init__(self):
        self.device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
        self.model = InceptionResnetV1(pretrained="vggface2").eval().to(self.device)
        self.model_name = "FaceNet (InceptionResnetV1-VGGFace2)"

    @staticmethod
    def _preprocess_crop(crop_rgb: np.ndarray) -> torch.Tensor:
        resized = cv2.resize(crop_rgb, (160, 160), interpolation=cv2.INTER_AREA)
        arr = resized.astype(np.float32)
        arr = (arr - 127.5) / 128.0
        # HWC -> CHW
        tensor = torch.from_numpy(np.transpose(arr, (2, 0, 1)))
        return tensor

    def embed(self, crop_rgb: np.ndarray) -> np.ndarray:
        return self.embed_batch([crop_rgb])[0]

    def embed_batch(self, crops_rgb: List[np.ndarray]) -> List[np.ndarray]:
        if not crops_rgb:
            return []
        tensors = torch.stack([self._preprocess_crop(crop) for crop in crops_rgb]).to(self.device)
        with torch.no_grad():
            embeddings = self.model(tensors).cpu().numpy().astype(np.float32)

        normalized: List[np.ndarray] = []
        for vec in embeddings:
            norm = float(np.linalg.norm(vec))
            if norm > 1e-8:
                vec = vec / norm
            normalized.append(vec.astype(np.float32))
        return normalized


def embedding_to_bytes(vec: np.ndarray) -> bytes:
    return np.asarray(vec, dtype=np.float32).tobytes()


def bytes_to_embedding(raw: bytes, dim: int = 512) -> np.ndarray:
    arr = np.frombuffer(raw, dtype=np.float32)
    if arr.size != dim:
        raise ValueError(f"Expected embedding dimension {dim}, got {arr.size}")
    return arr
