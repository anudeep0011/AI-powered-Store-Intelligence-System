import math
import uuid
from datetime import datetime, timezone
from typing import Optional
import numpy as np


# Module-level variables to persist tracking state across instantiations for a camera clip
_exited_visitors = {}
_active_tracks = {}
track_to_visitor = {}
_visitor_staff_status = {}
_visitor_staff_votes = {}


class ReIDTracker:
    def __init__(self):
        # Memory structure: visitor_id -> { "exit_time": datetime, "embedding": list, "zones": list }
        self.exited_visitors = _exited_visitors
        # Active tracks: track_id -> { "visitor_id": str, "zones": list, "last_seen": datetime }
        self.active_tracks = _active_tracks
        self.visitor_staff_status = _visitor_staff_status
        self.visitor_staff_votes = _visitor_staff_votes
        self.extractor = None
        self.SIMILARITY_THRESHOLD = 0.85
        self.REENTRY_WINDOW_SECONDS = 300  # 5 minutes
        
        # Try importing torchreid for OSNet feature extraction
        try:
            import torchreid
            import torch
            # We use CPU as per CPU constraints
            self.extractor = torchreid.utils.FeatureExtractor(
                model_name='osnet_x0_25',
                device='cpu'
            )
            print("OSNet Re-ID Feature Extractor successfully initialized.")
        except Exception as e:
            print(f"OSNet not available locally ({e}). Using trajectory & color-assisted Re-ID fallback.")

    def get_appearance_embedding(self, frame, bbox) -> np.ndarray:
        """
        Extracts 512-dim embedding from bounding box in frame using OSNet.
        Falls back to a color-histogram representation if OSNet is unavailable.
        """
        x1, y1, x2, y2 = map(int, bbox)
        # Prevent out of bounds
        h, w = frame.shape[:2]
        x1, y1 = max(0, x1), max(0, y1)
        x2, y2 = min(w, x2), min(h, y2)
        
        crop = frame[y1:y2, x1:x2]
        if crop.size == 0:
            return np.zeros(512)

        if self.extractor is not None:
            try:
                import torch
                # Crop needs to be in RGB
                crop_rgb = crop[:, :, ::-1]
                # Extractor expects PIL image or list of numpy arrays (BGR/RGB check depending on model)
                feat = self.extractor([crop_rgb])
                # Convert tensor to numpy
                embedding = feat.cpu().numpy()[0]
                return embedding
            except Exception as e:
                pass
                
        # Robust fallback: BGR color histogram normalized to 512 bins
        # Compute 3D BGR histogram
        hist = []
        for channel in range(3):
            ch_hist = np.histogram(crop[:, :, channel], bins=170, range=(0, 256))[0]
            hist.append(ch_hist)
        hist = np.concatenate(hist)
        # Normalize
        norm = np.linalg.norm(hist)
        if norm > 0:
            hist = hist / norm
        # Pad to 512 dims
        padded = np.zeros(512)
        padded[:len(hist)] = hist
        return padded

    def match_or_create_visitor(self, embedding, timestamp: datetime) -> tuple[str, bool]:
        """
        Compares appearance embedding against exited visitors within the 5-minute window.
        Returns: (visitor_id, is_reentry)
        """
        best_vis_id = None
        best_sim = -1.0

        for vis_id, data in list(self.exited_visitors.items()):
            time_diff = (timestamp - data["exit_time"]).total_seconds()
            if 0 <= time_diff <= self.REENTRY_WINDOW_SECONDS:
                # Cosine similarity
                emb1 = np.array(embedding)
                emb2 = np.array(data["embedding"])
                
                denom = (np.linalg.norm(emb1) * np.linalg.norm(emb2))
                if denom > 0:
                    sim = np.dot(emb1, emb2) / denom
                else:
                    sim = 0.0
                
                if sim > self.SIMILARITY_THRESHOLD and sim > best_sim:
                    best_sim = sim
                    best_vis_id = vis_id

        if best_vis_id:
            # Found matching exited visitor -> REENTRY event triggered
            # Remove from exited to make active again
            del self.exited_visitors[best_vis_id]
            return best_vis_id, True

        # Generate a new unique visitor ID
        new_id = f"VIS_{uuid.uuid4().hex[:6]}"
        return new_id, False

    def register_track(self, track_id: int, visitor_id: str, embedding: np.ndarray, timestamp: datetime, is_staff: bool = False):
        self.active_tracks[track_id] = {
            "visitor_id": visitor_id,
            "embedding": embedding,
            "zones": [],
            "last_seen": timestamp,
            "is_staff": is_staff
        }
        track_to_visitor[track_id] = visitor_id
        self.visitor_staff_status[visitor_id] = is_staff

    def update_track_time(self, track_id: int, timestamp: datetime):
        if track_id in self.active_tracks:
            self.active_tracks[track_id]["last_seen"] = timestamp

    def get_visitor_id(self, track_id: int) -> Optional[str]:
        if track_id in self.active_tracks:
            return self.active_tracks[track_id]["visitor_id"]
        return None

    def exit_track(self, track_id: int, timestamp: datetime):
        """
        Transfers an active track to the exited_visitors cache, starting the 5-minute re-entry window.
        """
        if track_id in self.active_tracks:
            track = self.active_tracks[track_id]
            vis_id = track["visitor_id"]
            self.exited_visitors[vis_id] = {
                "exit_time": timestamp,
                "embedding": track["embedding"],
                "zones": track["zones"],
                "is_staff": track.get("is_staff", False)
            }
            del self.active_tracks[track_id]

    def add_staff_vote(self, visitor_id: str, is_staff: bool):
        if visitor_id not in self.visitor_staff_votes:
            self.visitor_staff_votes[visitor_id] = []
        self.visitor_staff_votes[visitor_id].append(is_staff)
        if len(self.visitor_staff_votes[visitor_id]) > 100:
            self.visitor_staff_votes[visitor_id].pop(0)

    def is_visitor_staff(self, visitor_id: str) -> bool:
        votes = self.visitor_staff_votes.get(visitor_id, [])
        if not votes:
            return False
        return (sum(votes) / len(votes)) >= 0.55
