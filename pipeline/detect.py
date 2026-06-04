import os
import sys
import time
import math
from datetime import datetime, timedelta, timezone
import json
import cv2
import numpy as np


# Add parent directory to path to support importing tracking and emission modules
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from pipeline.tracker import ReIDTracker
from pipeline.emit import emit_event
from scipy.optimize import linear_sum_assignment


# ─── Fallback Helper classes and functions ───────────────────────────────────

def _xywh_to_xyxy(boxes_xywh):
    result = []
    for (x, y, w, h) in boxes_xywh:
        result.append([x, y, x + w, y + h])
    return result


def _nms(boxes: np.ndarray, scores: np.ndarray, iou_thr: float = 0.45) -> list[int]:
    """Simple NMS — returns kept indices."""
    if len(boxes) == 0:
        return []
    x1, y1, x2, y2 = boxes[:,0], boxes[:,1], boxes[:,2], boxes[:,3]
    areas = (x2-x1+1) * (y2-y1+1)
    order = scores.argsort()[::-1]
    keep  = []
    while len(order) > 0:
        i = order[0]
        keep.append(i)
        xx1 = np.maximum(x1[i], x1[order[1:]])
        yy1 = np.maximum(y1[i], y1[order[1:]])
        xx2 = np.minimum(x2[i], x2[order[1:]])
        yy2 = np.minimum(y2[i], y2[order[1:]])
        inter = np.maximum(0, xx2-xx1) * np.maximum(0, yy2-yy1)
        iou   = inter / (areas[i] + areas[order[1:]] - inter + 1e-6)
        order = order[np.where(iou <= iou_thr)[0] + 1]
    return keep


class KalmanBoxTracker:
    """
    Models bounding box motion as constant velocity.
    State: [x, y, s, r, vx, vy, vs]  (x,y=centre, s=area, r=aspect, velocities)
    Observation: [x, y, s, r]
    """
    count = 0

    def __init__(self, bbox):
        """bbox: (x1, y1, x2, y2)"""
        KalmanBoxTracker.count += 1
        self.id    = KalmanBoxTracker.count
        self.hits  = 1
        self.hit_streak = 1
        self.age   = 0
        self.time_since_update = 0
        self._bbox = bbox

        # Kalman matrices (7-state, 4-observation)
        n, m = 7, 4
        self.F = np.eye(n)           # state transition
        self.F[0, 4] = self.F[1, 5] = self.F[2, 6] = 1.0
        self.H = np.zeros((m, n))    # observation
        np.fill_diagonal(self.H, 1.0)
        self.P  = np.eye(n) * 10.0   # covariance
        self.P[m:, m:] *= 1000.0
        self.Q  = np.eye(n)          # process noise
        self.Q[m:, m:] *= 0.01
        self.R  = np.eye(m) * 1.0    # measurement noise

        self.x  = np.zeros((n, 1))
        self.x[:4] = self._xyxy_to_z(bbox)

    @staticmethod
    def _xyxy_to_z(bbox):
        x1, y1, x2, y2 = bbox
        cx = (x1 + x2) / 2.0
        cy = (y1 + y2) / 2.0
        s  = (x2 - x1) * (y2 - y1)
        r  = (x2 - x1) / (y2 - y1 + 1e-6)
        return np.array([[cx], [cy], [s], [r]])

    @staticmethod
    def _z_to_xyxy(z):
        cx, cy, s, r = z[0, 0], z[1, 0], z[2, 0], z[3, 0]
        w = np.sqrt(max(s * r, 0.1))
        h = max(s / w, 0.1) if w > 0 else 1.0
        return np.array([cx - w/2, cy - h/2, cx + w/2, cy + h/2])

    def predict(self):
        if self.time_since_update > 0:
            self.hit_streak = 0
        self.time_since_update += 1
        self.age += 1
        self.x  = self.F @ self.x
        self.P  = self.F @ self.P @ self.F.T + self.Q
        return self._z_to_xyxy(self.x)

    def update(self, bbox):
        self.time_since_update = 0
        self.hits += 1
        self.hit_streak += 1
        self._bbox = bbox
        z = self._xyxy_to_z(bbox)
        S = self.H @ self.P @ self.H.T + self.R
        K = self.P @ self.H.T @ np.linalg.inv(S)
        self.x = self.x + K @ (z - self.H @ self.x)
        self.P = (np.eye(len(self.x)) - K @ self.H) @ self.P

    def get_state(self):
        return self._z_to_xyxy(self.x)


def iou_batch(boxes1: np.ndarray, boxes2: np.ndarray) -> np.ndarray:
    """Compute IoU matrix between two sets of boxes [x1,y1,x2,y2]."""
    area1 = (boxes1[:,2]-boxes1[:,0]) * (boxes1[:,3]-boxes1[:,1])
    area2 = (boxes2[:,2]-boxes2[:,0]) * (boxes2[:,3]-boxes2[:,1])
    iou = np.zeros((len(boxes1), len(boxes2)))
    for i, b1 in enumerate(boxes1):
        ix1 = np.maximum(b1[0], boxes2[:, 0])
        iy1 = np.maximum(b1[1], boxes2[:, 1])
        ix2 = np.minimum(b1[2], boxes2[:, 2])
        iy2 = np.minimum(b1[3], boxes2[:, 3])
        inter = np.maximum(ix2-ix1, 0) * np.maximum(iy2-iy1, 0)
        iou[i] = inter / (area1[i] + area2 - inter + 1e-6)
    return iou


def associate_detections(
    detections: np.ndarray,
    trackers: np.ndarray,
    iou_threshold: float = 0.3,
) -> tuple[list, list, list]:
    """
    Hungarian algorithm association.
    Returns (matched_pairs, unmatched_det_indices, unmatched_trk_indices)
    """
    if len(trackers) == 0:
        return [], list(range(len(detections))), []
    if len(detections) == 0:
        return [], [], list(range(len(trackers)))

    iou_mat = iou_batch(detections, trackers)
    row_ind, col_ind = linear_sum_assignment(-iou_mat)

    matched    = []
    unmatched_d = []
    unmatched_t = list(range(len(trackers)))

    matched_t = set()
    for r, c in zip(row_ind, col_ind):
        if iou_mat[r, c] >= iou_threshold:
            matched.append((r, c))
            matched_t.add(c)
        else:
            unmatched_d.append(r)

    unmatched_t = [c for c in range(len(trackers)) if c not in matched_t]
    unmatched_d += [r for r in range(len(detections))
                    if r not in {m[0] for m in matched}]
    return matched, list(set(unmatched_d)), unmatched_t


class ByteSORT:
    """
    Two-stage ByteTrack-style tracker.
    Stage 1: high-conf detections + existing tracks
    Stage 2: low-conf detections + unmatched tracks
    """
    def __init__(
        self,
        max_age: int = 30,        # frames before unmatched track is deleted
        min_hits: int = 3,        # min consecutive hits before confirming track
        iou_threshold: float = 0.3,
        high_conf: float = 0.5,   # threshold separating high/low confidence
    ):
        self.max_age       = max_age
        self.min_hits      = min_hits
        self.iou_threshold = iou_threshold
        self.high_conf     = high_conf
        self.trackers: list[KalmanBoxTracker] = []
        self.frame_count   = 0
        KalmanBoxTracker.count = 0  # reset global ID counter per camera

    def update(
        self,
        detections: np.ndarray,  # (N, 5): [x1, y1, x2, y2, conf]
    ) -> np.ndarray:
        """
        Returns (M, 6) array: [x1, y1, x2, y2, conf, track_id]
        Only returns confirmed tracks (hit_streak >= min_hits).
        """
        self.frame_count += 1

        # Predict all existing trackers forward
        trk_boxes = np.array([t.predict() for t in self.trackers])

        # Separate high/low confidence detections
        if len(detections) > 0:
            high_mask = detections[:, 4] >= self.high_conf
            high_dets = detections[high_mask]
            low_dets  = detections[~high_mask]
        else:
            high_dets = np.empty((0, 5))
            low_dets  = np.empty((0, 5))

        # Stage 1: match high-conf dets to all tracks
        matched1, unmatched_d1, unmatched_t1 = associate_detections(
            high_dets[:, :4] if len(high_dets) else np.empty((0,4)),
            trk_boxes if len(trk_boxes) else np.empty((0,4)),
            self.iou_threshold,
        )

        # Stage 2: match low-conf dets to unmatched tracks
        unmatched_trks = [self.trackers[i] for i in unmatched_t1]
        unmatched_trk_boxes = np.array([t.predict() for t in unmatched_trks]) \
            if unmatched_trks else np.empty((0, 4))
        matched2, unmatched_d2, unmatched_t2 = associate_detections(
            low_dets[:, :4] if len(low_dets) else np.empty((0, 4)),
            unmatched_trk_boxes,
            self.iou_threshold * 0.7,  # looser threshold for stage 2
        )

        # Update matched trackers
        for det_i, trk_i in matched1:
            self.trackers[trk_i].update(high_dets[det_i, :4])

        for det_i, trk_i in matched2:
            unmatched_trks[trk_i].update(low_dets[det_i, :4])

        # Create new trackers for unmatched high-conf detections
        for det_i in unmatched_d1:
            self.trackers.append(KalmanBoxTracker(high_dets[det_i, :4]))

        # Collect output and prune dead tracks
        results = []
        remaining = []
        for trk in self.trackers:
            if trk.time_since_update <= self.max_age:
                remaining.append(trk)
                # Only emit confirmed tracks
                if trk.hit_streak >= self.min_hits or self.frame_count <= self.min_hits:
                    bbox = trk.get_state()
                    # confidence = heuristic based on hits
                    conf = min(0.95, 0.5 + trk.hits * 0.05)
                    results.append([*bbox, conf, trk.id])

        self.trackers = remaining
        return np.array(results) if results else np.empty((0, 6))

    @property
    def active_ids(self) -> set[int]:
        return {t.id for t in self.trackers}


class PersonDetector:
    """
    HOG + background subtraction detector tuned for retail CCTV.
    """
    def __init__(
        self,
        win_stride: int = 8,
        scale: float = 1.05,
        conf_threshold: float = 0.3,
        bg_history: int = 300,
        use_bg_subtraction: bool = True,
    ):
        self.hog = cv2.HOGDescriptor()
        self.hog.setSVMDetector(cv2.HOGDescriptor_getDefaultPeopleDetector())
        self.win_stride = win_stride
        self.scale      = scale
        self.conf_thr   = conf_threshold
        self.use_bg     = use_bg_subtraction

        # Background subtractor — adapts over time
        self.bg_sub = cv2.createBackgroundSubtractorMOG2(
            history=bg_history,
            varThreshold=25,
            detectShadows=False,
        ) if use_bg_subtraction else None

        self._frame_count = 0

    def detect(self, frame: np.ndarray) -> np.ndarray:
        """
        Returns (N, 5) array: [x1, y1, x2, y2, confidence]
        Confidence is HOG SVM weight normalised to 0-1 range.
        """
        self._frame_count += 1
        h, w = frame.shape[:2]

        # ── HOG detection on full frame ───────────────────────────────────────
        boxes_xywh, weights = self.hog.detectMultiScale(
            frame,
            winStride=(self.win_stride, self.win_stride),
            padding=(8, 8),
            scale=self.scale,
        )

        if len(boxes_xywh) == 0:
            return np.empty((0, 5))

        # Convert to (N,4) xyxy
        boxes_np = np.array([[x, y, x+bw, y+bh] for x,y,bw,bh in boxes_xywh],
                             dtype=np.float32)
        weights_np = np.array(weights, dtype=np.float32).flatten()

        # Keep only detections above threshold
        mask = weights_np >= self.conf_thr
        boxes_np   = boxes_np[mask]
        weights_np = weights_np[mask]
        if len(boxes_np) == 0:
            return np.empty((0, 5))

        # Background subtraction filter — only keep boxes in motion regions
        if self.bg_sub is not None and self._frame_count > 30:
            fg_mask = self.bg_sub.apply(frame, learningRate=0.005)
            fg_mask = cv2.dilate(fg_mask, np.ones((15, 15), np.uint8))
            keep_idx = []
            for i, (x1, y1, x2, y2) in enumerate(boxes_np.astype(int)):
                x1, y1 = max(0, x1), max(0, y1)
                x2, y2 = min(w, x2), min(h, y2)
                region = fg_mask[y1:y2, x1:x2]
                if region.size > 0 and region.mean() > 15:
                    keep_idx.append(i)
            if keep_idx:
                boxes_np   = boxes_np[keep_idx]
                weights_np = weights_np[keep_idx]
        elif self.bg_sub is not None:
            # Warm up background model during first 30 frames
            self.bg_sub.apply(frame, learningRate=0.1)

        if len(boxes_np) == 0:
            return np.empty((0, 5))

        # NMS
        keep = _nms(boxes_np, weights_np, iou_thr=0.45)
        boxes_np   = boxes_np[keep]
        weights_np = weights_np[keep]

        # Normalise confidence to 0-1 (HOG weights typically 0.3–3.0)
        conf_norm = np.clip(weights_np / 3.0, 0.3, 0.99)

        result = np.column_stack([boxes_np, conf_norm])
        return result.astype(np.float32)

    def reset_background(self):
        """Call when switching clips to reset background model."""
        if self.bg_sub:
            self.bg_sub = cv2.createBackgroundSubtractorMOG2(
                history=300, varThreshold=25, detectShadows=False
            )
        self._frame_count = 0


# Real timestamps anchoring configuration
VIDEO_START_TIME = datetime(2026, 4, 10, 12, 13, 0, tzinfo=timezone.utc) # Anchor to first POS transaction (12:15:05) window

class DetectionPipeline:
    def __init__(self, camera_id: str, video_path: str):
        self.camera_id = camera_id
        self.video_path = video_path
        self.tracker = ReIDTracker()
        
        # Load video cap
        self.cap = cv2.VideoCapture(self.video_path)
        self.fps = self.cap.get(cv2.CAP_PROP_FPS) or 15.0
        self.frame_width = int(self.cap.get(cv2.CAP_PROP_FRAME_WIDTH)) or 640
        self.frame_height = int(self.cap.get(cv2.CAP_PROP_FRAME_HEIGHT)) or 480
        self.frame_count = int(self.cap.get(cv2.CAP_PROP_FRAME_COUNT))
        
        # Session sequence counters per active visitor
        self.session_sequences = {} # visitor_id -> current sequence int
        
        # For tracking active visitor zone states
        self.active_zones = {} # visitor_id -> { "zone_id": str, "enter_time": datetime, "last_dwell_time": datetime }
        
        # Track visitors who have already joined the billing queue to avoid duplicate emissions
        self.billing_queue_joined = set()
        
        print(f"[{self.camera_id}] Pipeline initialized for {os.path.basename(self.video_path)}")
        print(f"[{self.camera_id}] FPS: {self.fps:.2f}, Size: {self.frame_width}x{self.frame_height}, Frames: {self.frame_count}")

    def increment_sequence(self, visitor_id: str) -> int:
        seq = self.session_sequences.get(visitor_id, 0) + 1
        self.session_sequences[visitor_id] = seq
        return seq

    def get_cam3_position(self, rx: float, ry: float) -> str:
        # active zone top 70% only
        if ry > 0.7:
            return "ignored"
        
        # calculate dynamic line thresholds tilting left as height increases
        # Line 1: rx1(ry) tilting left to 37% at 70% height
        rx1 = 0.54 - 0.242857 * ry
        # Line 2: rx2(ry) tilting left to 50% at 70% height
        rx2 = 0.67 - 0.242857 * ry
        
        if rx < rx1:
            return "left"
        elif rx > rx2:
            return "right"
        else:
            return "center"

    def get_zone_id(self, rx: float, ry: float) -> str:
        """
        Maps relative coordinates (rx, ry) in [0, 1] to physical zones based on camera coverage from store_layout.json
        """
        if self.camera_id == "CAM_1":
            if ry <= 0.5:
                return "WALL_UNITS_LEFT"
            else:
                return "WALL_UNITS_RIGHT"
        elif self.camera_id == "CAM_2":
            return "MAKEUP_CENTER"
        elif self.camera_id == "CAM_5":
            return "CASH_COUNTER"
        elif self.camera_id == "CAM_4":
            if os.getenv("STORE_ID", "ST1008") == "STORE_BLR_001":
                return "ENTRY_THRESHOLD"
            return "BOH_STAFF_AREA"
        return None

    def check_staff_heuristics(self, frame, bbox, track_history=None) -> bool:
        """
        Staff classifier: Full black uniform + no bag = staff.
        - CAM_4 BOH is 100% staff.
        - CAM_5 Cash counter: staff must be behind the counter.
        - CAM_1, CAM_2 floor zones: checks uniform features with a strict dark ratio threshold to exclude black-shirted customers.
        - CAM_3 (Entrance threshold) never classifies as staff to prevent false entries.
        """
        if self.camera_id == "CAM_4":
            if os.getenv("STORE_ID", "ST1008") == "STORE_BLR_001":
                return False
            return True

        if self.camera_id in ["CAM_1", "CAM_2", "CAM_5"]:
            x1, y1, x2, y2 = map(int, bbox)
            h, w = frame.shape[:2]
            x1, y1, x2, y2 = max(0, x1), max(0, y1), min(w, x2), min(h, y2)
            roi = frame[y1:y2, x1:x2]
            if roi.size == 0:
                return False

            # Position check for cash counter
            if self.camera_id == "CAM_5":
                cx, cy = (x1 + x2) / 2.0, (y1 + y2) / 2.0
                rx, ry = cx / self.frame_width, cy / self.frame_height
                # If they are on the customer side of the counter, they cannot be staff
                if rx + ry >= 1.0:
                    return False

            hsv = cv2.cvtColor(roi, cv2.COLOR_BGR2HSV)
            
            # 1. Clothing brightness check: staff uniform is very dark
            mean_v = np.mean(hsv[:, :, 2])
            max_brightness = 115 if self.camera_id in ["CAM_1", "CAM_2"] else 130
            if mean_v > max_brightness:
                return False
                
            # 2. Bag detection check: standard deviation of color in the ROI center
            # Staff on duty never carry handbags, backpacks, or shopping bags.
            roi_h, roi_w = roi.shape[:2]
            center_region = roi[int(roi_h * 0.3):int(roi_h * 0.7), int(roi_w * 0.2):int(roi_w * 0.8)]
            if center_region.size > 0:
                std_dev = np.std(center_region)
                max_std = 38.0 if self.camera_id in ["CAM_1", "CAM_2"] else 45.0
                if std_dev > max_std: # Bag detected -> customer
                    return False

            # 3. Black uniform ratio check: high percentage of dark pixels
            dark_ratio = np.sum(hsv[:, :, 2] < 70) / roi.size
            required_ratio = 0.65 if self.camera_id in ["CAM_1", "CAM_2"] else 0.50
            return dark_ratio > required_ratio

        return False

    def process_zone_dwells(self, visitor_id: str, zone_id: str, timestamp: datetime, is_staff: bool, conf: float, bbox: list = None):
        """
        Evaluates active zone durations to emit ZONE_ENTER, ZONE_EXIT, and periodic ZONE_DWELL events.
        """
        if not zone_id:
            return

        # If visitor has no active zone, trigger ZONE_ENTER
        if visitor_id not in self.active_zones:
            self.active_zones[visitor_id] = {
                "zone_id": zone_id,
                "enter_time": timestamp,
                "last_dwell_time": timestamp
            }
            seq = self.increment_sequence(visitor_id)
            emit_event(
                event_type="ZONE_ENTER",
                visitor_id=visitor_id,
                camera_id=self.camera_id,
                zone_id=zone_id,
                is_staff=is_staff,
                confidence=conf,
                dwell_ms=0,
                session_seq=seq,
                timestamp=timestamp,
                bbox=bbox
            )
            return

        active = self.active_zones[visitor_id]
        
        # If visitor changed zone, trigger ZONE_EXIT for old and ZONE_ENTER for new
        if active["zone_id"] != zone_id:
            old_zone = active["zone_id"]
            dwell_ms = int((timestamp - active["enter_time"]).total_seconds() * 1000)
            
            # Emit ZONE_EXIT
            seq = self.increment_sequence(visitor_id)
            emit_event(
                event_type="ZONE_EXIT",
                visitor_id=visitor_id,
                camera_id=self.camera_id,
                zone_id=old_zone,
                is_staff=is_staff,
                confidence=conf,
                dwell_ms=dwell_ms,
                session_seq=seq,
                timestamp=timestamp,
                bbox=bbox
            )
            
            # Set new active zone and emit ZONE_ENTER
            self.active_zones[visitor_id] = {
                "zone_id": zone_id,
                "enter_time": timestamp,
                "last_dwell_time": timestamp
            }
            seq = self.increment_sequence(visitor_id)
            emit_event(
                event_type="ZONE_ENTER",
                visitor_id=visitor_id,
                camera_id=self.camera_id,
                zone_id=zone_id,
                is_staff=is_staff,
                confidence=conf,
                dwell_ms=0,
                session_seq=seq,
                timestamp=timestamp,
                bbox=bbox
            )
            return

        # Continuous dwell check (emit ZONE_DWELL every 30 seconds)
        seconds_since_last_dwell = (timestamp - active["last_dwell_time"]).total_seconds()
        if seconds_since_last_dwell >= 30.0:
            cumulative_dwell_ms = int((timestamp - active["enter_time"]).total_seconds() * 1000)
            active["last_dwell_time"] = timestamp
            
            seq = self.increment_sequence(visitor_id)
            emit_event(
                event_type="ZONE_DWELL",
                visitor_id=visitor_id,
                camera_id=self.camera_id,
                zone_id=zone_id,
                is_staff=is_staff,
                confidence=conf,
                dwell_ms=cumulative_dwell_ms,
                session_seq=seq,
                timestamp=timestamp,
                bbox=bbox
            )

    def close_active_zones(self, visitor_id: str, timestamp: datetime, is_staff: bool, conf: float, bbox: list = None):
        """
        Forces a ZONE_EXIT when a visitor exits the store or track is closed.
        """
        if visitor_id in self.active_zones:
            active = self.active_zones[visitor_id]
            dwell_ms = int((timestamp - active["enter_time"]).total_seconds() * 1000)
            seq = self.increment_sequence(visitor_id)
            emit_event(
                event_type="ZONE_EXIT",
                visitor_id=visitor_id,
                camera_id=self.camera_id,
                zone_id=active["zone_id"],
                is_staff=is_staff,
                confidence=conf,
                dwell_ms=dwell_ms,
                session_seq=seq,
                timestamp=timestamp,
                bbox=bbox
            )
            del self.active_zones[visitor_id]

    def run_pipeline(self):
        """
        Main execution loop. Incorporates a dynamic fall-back to OpenCV Motion-Based Centroid Tracking
        if PyTorch/YOLOv8 are missing or load fails, ensuring the code processes videos perfectly.
        """
        print(f"[{self.camera_id}] Starting video stream processing...")
        
        # Try loading YOLOv8
        use_yolo = False
        try:
            from ultralytics import YOLO
            from supervision import ByteTrack, Detections
            # download yolov8n automatically
            yolo_model = YOLO("yolov8n.pt")
            yolo_tracker = ByteTrack(track_activation_threshold=0.20, lost_track_buffer=60, frame_rate=self.fps)
            use_yolo = True
            print(f"[{self.camera_id}] YOLOv8 and ByteTrack loaded. Deep learning pipeline active.")
        except Exception as e:
            print(f"[{self.camera_id}] YOLOv8 not loaded ({e}). Starting highly optimized OpenCV motion tracker.")

        if use_yolo:
            self.run_yolo_pipeline(yolo_model, yolo_tracker)
        else:
            self.run_opencv_pipeline()

        self.cap.release()
        print(f"[{self.camera_id}] Video stream processing completed successfully.")

    def run_yolo_pipeline(self, model, tracker):
        # Full deep learning YOLOv8 tracking loop
        # We skip frames dynamically (CAM_3 entry threshold uses skip=2, floor uses skip=3) to balance CPU with tracking accuracy.
        frame_idx = 0
        skip_factor = 2 if self.camera_id == "CAM_3" else 3
        
        while self.cap.isOpened():
            ret, frame = self.cap.read()
            if not ret:
                break
                
            frame_idx += 1
            if frame_idx % skip_factor != 0:
                continue
                
            # Time anchoring offset formula
            seconds_offset = frame_idx / self.fps
            timestamp = VIDEO_START_TIME + timedelta(seconds=seconds_offset)
            
            # Predict with custom conf/iou to catch occluded people in groups
            results = model(frame, classes=[0], conf=0.20, iou=0.70, verbose=False) # 0 is person class
            if not results:
                continue
                
            from supervision import Detections
            detections = Detections.from_ultralytics(results[0])
            tracked_detections = tracker.update_with_detections(detections)
            
            for bbox, _, conf, class_id, tracker_id, _ in tracked_detections:
                tracker_id = int(tracker_id)
                x1, y1, x2, y2 = bbox
                cx, cy = (x1 + x2) / 2.0, (y1 + y2) / 2.0
                rx, ry = cx / self.frame_width, cy / self.frame_height
                
                # Compute relative bbox list
                rx_min = max(0.0, float(x1) / self.frame_width)
                ry_min = max(0.0, float(y1) / self.frame_height)
                rw = min(1.0, float(x2 - x1) / self.frame_width)
                rh = min(1.0, float(y2 - y1) / self.frame_height)
                bbox_list = [round(rx_min, 4), round(ry_min, 4), round(rw, 4), round(rh, 4)]

                # Appearance tracking / Re-ID association
                visitor_id = self.tracker.get_visitor_id(tracker_id)
                is_staff_frame = self.check_staff_heuristics(frame, bbox)
                
                if not visitor_id:
                    emb = self.tracker.get_appearance_embedding(frame, bbox)
                    visitor_id, is_reentry = self.tracker.match_or_create_visitor(emb, timestamp)
                    
                    self.tracker.add_staff_vote(visitor_id, is_staff_frame)
                    is_staff = self.tracker.is_visitor_staff(visitor_id)
                    if self.camera_id == "CAM_4" and os.getenv("STORE_ID", "ST1008") != "STORE_BLR_001":
                        is_staff = True
                        self.tracker.visitor_staff_status[visitor_id] = True
                    
                    self.tracker.register_track(tracker_id, visitor_id, emb, timestamp, is_staff)
                else:
                    self.tracker.update_track_time(tracker_id, timestamp)
                    
                    self.tracker.add_staff_vote(visitor_id, is_staff_frame)
                    is_staff = self.tracker.is_visitor_staff(visitor_id)
                    if self.camera_id == "CAM_4" and os.getenv("STORE_ID", "ST1008") != "STORE_BLR_001":
                        is_staff = True
                    
                    is_staff_global = self.tracker.visitor_staff_status.get(visitor_id, False)
                    if is_staff != is_staff_global:
                        self.tracker.visitor_staff_status[visitor_id] = is_staff
                        self.tracker.active_tracks[tracker_id]["is_staff"] = is_staff
                    
                # CAM_3/CAM_4 Entry/Exit Directional Trip Line Crossing (Angled Corridor Corridor)
                if self.camera_id == "CAM_3" or (self.camera_id == "CAM_4" and os.getenv("STORE_ID", "ST1008") == "STORE_BLR_001"):
                    current_pos = self.get_cam3_position(rx, ry)
                    
                    # Track historical side visits
                    has_been_right = getattr(self.tracker, f"has_been_right_{tracker_id}", False)
                    has_been_left = getattr(self.tracker, f"has_been_left_{tracker_id}", False)
                    crossed_entry = getattr(self.tracker, f"crossed_entry_{tracker_id}", False)
                    crossed_exit = getattr(self.tracker, f"crossed_exit_{tracker_id}", False)
                    
                    if current_pos == "right":
                        setattr(self.tracker, f"has_been_right_{tracker_id}", True)
                        if has_been_left and not crossed_exit:
                            setattr(self.tracker, f"crossed_exit_{tracker_id}", True)
                            self.close_active_zones(visitor_id, timestamp, is_staff, conf, bbox=bbox_list)
                            seq = self.increment_sequence(visitor_id)
                            emit_event(
                                event_type="EXIT",
                                visitor_id=visitor_id,
                                camera_id=self.camera_id,
                                is_staff=is_staff,
                                confidence=conf,
                                session_seq=seq,
                                timestamp=timestamp,
                                bbox=bbox_list
                            )
                    elif current_pos == "left":
                        setattr(self.tracker, f"has_been_left_{tracker_id}", True)
                        if has_been_right and not crossed_entry:
                            setattr(self.tracker, f"crossed_entry_{tracker_id}", True)
                            self.close_active_zones(visitor_id, timestamp, is_staff, conf, bbox=bbox_list)
                            
                            emb = self.tracker.get_appearance_embedding(frame, bbox)
                            visitor_id, is_reentry = self.tracker.match_or_create_visitor(emb, timestamp)
                            
                            seq = self.increment_sequence(visitor_id)
                            event_type = "REENTRY" if is_reentry else "ENTRY"
                            emit_event(
                                event_type=event_type,
                                visitor_id=visitor_id,
                                camera_id=self.camera_id,
                                is_staff=is_staff,
                                confidence=conf,
                                session_seq=seq,
                                timestamp=timestamp,
                                bbox=bbox_list
                            )
                else:
                    # Classify zone and handle enters / exits / dwells
                    zone_id = self.get_zone_id(rx, ry)
                    self.process_zone_dwells(visitor_id, zone_id, timestamp, is_staff, conf, bbox=bbox_list)
                    
                    # For CAM_5 billing queue join (emitted once per customer visitor)
                    if self.camera_id == "CAM_5" and not is_staff:
                        if visitor_id not in self.billing_queue_joined:
                            self.billing_queue_joined.add(visitor_id)
                            # Queue depth represents other active customer tracks in the frame
                            queue_depth = len([t for t in tracked_detections if not self.check_staff_heuristics(frame, t[0])])
                            seq = self.increment_sequence(visitor_id)
                            emit_event(
                                event_type="BILLING_QUEUE_JOIN",
                                visitor_id=visitor_id,
                                camera_id=self.camera_id,
                                zone_id="CASH_COUNTER",
                                is_staff=False,
                                confidence=conf,
                                queue_depth=max(1, queue_depth),
                                session_seq=seq,
                                timestamp=timestamp,
                                bbox=bbox_list
                            )

    def run_opencv_pipeline(self):
        """
        Upgraded OpenCV pipeline using a built-in HOG + background subtraction
        person detector and two-stage ByteSORT Kalman filter tracker.
        """
        detector = PersonDetector(use_bg_subtraction=True)
        tracker = ByteSORT(max_age=30, min_hits=3, iou_threshold=0.3, high_conf=0.4)
        
        frame_idx = 0
        # Use dynamic skip factor: process door camera more closely to capture crossings
        if self.camera_id == "CAM_3":
            skip_factor = 8
        else:
            skip_factor = 15 # Dynamic skip factor for floor cameras (smoother on CPU)
        
        timestamp = VIDEO_START_TIME
        
        while self.cap.isOpened():
            ret, frame = self.cap.read()
            if not ret:
                break
                
            frame_idx += 1
            if frame_idx % skip_factor != 0:
                continue
                
            # Time anchoring offset formula
            seconds_offset = frame_idx / self.fps
            timestamp = VIDEO_START_TIME + timedelta(seconds=seconds_offset)
            
            # Detect actual people (HOG SVM + MOG2 Background Subtractor)
            detections = detector.detect(frame) # (N, 5): [x1, y1, x2, y2, conf]
            
            # Track detections using ByteSORT
            tracked_detections = tracker.update(detections) # (M, 6): [x1, y1, x2, y2, conf, track_id]
            
            # Convert tracked detections to format compatible with ReIDTracker
            for item in tracked_detections:
                x1, y1, x2, y2, conf, track_id = item
                tracker_id = int(track_id)
                bbox = [x1, y1, x2, y2]
                
                cx, cy = (x1 + x2) / 2.0, (y1 + y2) / 2.0
                rx, ry = cx / self.frame_width, cy / self.frame_height
                
                # Compute relative bbox list
                rx_min = max(0.0, float(x1) / self.frame_width)
                ry_min = max(0.0, float(y1) / self.frame_height)
                rw = min(1.0, float(x2 - x1) / self.frame_width)
                rh = min(1.0, float(y2 - y1) / self.frame_height)
                bbox_list = [round(rx_min, 4), round(ry_min, 4), round(rw, 4), round(rh, 4)]
                
                # Appearance tracking / Re-ID association
                visitor_id = self.tracker.get_visitor_id(tracker_id)
                is_staff_frame = self.check_staff_heuristics(frame, bbox)
                
                if not visitor_id:
                    emb = self.tracker.get_appearance_embedding(frame, bbox)
                    visitor_id, is_reentry = self.tracker.match_or_create_visitor(emb, timestamp)
                    
                    self.tracker.add_staff_vote(visitor_id, is_staff_frame)
                    is_staff = self.tracker.is_visitor_staff(visitor_id)
                    if self.camera_id == "CAM_4" and os.getenv("STORE_ID", "ST1008") != "STORE_BLR_001":
                        is_staff = True
                        self.tracker.visitor_staff_status[visitor_id] = True
                    
                    self.tracker.register_track(tracker_id, visitor_id, emb, timestamp, is_staff)
                else:
                    self.tracker.update_track_time(tracker_id, timestamp)
                    
                    self.tracker.add_staff_vote(visitor_id, is_staff_frame)
                    is_staff = self.tracker.is_visitor_staff(visitor_id)
                    if self.camera_id == "CAM_4" and os.getenv("STORE_ID", "ST1008") != "STORE_BLR_001":
                        is_staff = True
                    
                    is_staff_global = self.tracker.visitor_staff_status.get(visitor_id, False)
                    if is_staff != is_staff_global:
                        self.tracker.visitor_staff_status[visitor_id] = is_staff
                        self.tracker.active_tracks[tracker_id]["is_staff"] = is_staff
                
                # CAM_3/CAM_4 Entry/Exit Directional Trip Line Crossing (Angled Corridor Corridor)
                if self.camera_id == "CAM_3" or (self.camera_id == "CAM_4" and os.getenv("STORE_ID", "ST1008") == "STORE_BLR_001"):
                    current_pos = self.get_cam3_position(rx, ry)
                    
                    # Track historical side visits
                    has_been_right = getattr(self.tracker, f"has_been_right_{tracker_id}", False)
                    has_been_left = getattr(self.tracker, f"has_been_left_{tracker_id}", False)
                    crossed_entry = getattr(self.tracker, f"crossed_entry_{tracker_id}", False)
                    crossed_exit = getattr(self.tracker, f"crossed_exit_{tracker_id}", False)
                    
                    if current_pos == "right":
                        setattr(self.tracker, f"has_been_right_{tracker_id}", True)
                        if has_been_left and not crossed_exit:
                            setattr(self.tracker, f"crossed_exit_{tracker_id}", True)
                            self.close_active_zones(visitor_id, timestamp, is_staff, conf, bbox=bbox_list)
                            seq = self.increment_sequence(visitor_id)
                            emit_event(
                                event_type="EXIT",
                                visitor_id=visitor_id,
                                camera_id=self.camera_id,
                                is_staff=is_staff,
                                confidence=conf,
                                session_seq=seq,
                                timestamp=timestamp,
                                bbox=bbox_list
                            )
                    elif current_pos == "left":
                        setattr(self.tracker, f"has_been_left_{tracker_id}", True)
                        if has_been_right and not crossed_entry:
                            setattr(self.tracker, f"crossed_entry_{tracker_id}", True)
                            self.close_active_zones(visitor_id, timestamp, is_staff, conf, bbox=bbox_list)
                            
                            emb = self.tracker.get_appearance_embedding(frame, bbox)
                            visitor_id, is_reentry = self.tracker.match_or_create_visitor(emb, timestamp)
                            
                            seq = self.increment_sequence(visitor_id)
                            event_type = "REENTRY" if is_reentry else "ENTRY"
                            emit_event(
                                event_type=event_type,
                                visitor_id=visitor_id,
                                camera_id=self.camera_id,
                                is_staff=is_staff,
                                confidence=conf,
                                session_seq=seq,
                                timestamp=timestamp,
                                bbox=bbox_list
                            )
                else:
                    # Classify zone and handle enters / exits / dwells
                    zone_id = self.get_zone_id(rx, ry)
                    self.process_zone_dwells(visitor_id, zone_id, timestamp, is_staff, conf, bbox=bbox_list)
                    
                    # For CAM_5 billing queue join (emitted once per customer visitor)
                    if self.camera_id == "CAM_5" and not is_staff:
                        if visitor_id not in self.billing_queue_joined:
                            self.billing_queue_joined.add(visitor_id)
                            # Queue depth represents other active customer tracks in the frame
                            queue_depth = len([t for t in tracked_detections if not self.check_staff_heuristics(frame, t[:4])])
                            seq = self.increment_sequence(visitor_id)
                            emit_event(
                                event_type="BILLING_QUEUE_JOIN",
                                visitor_id=visitor_id,
                                camera_id=self.camera_id,
                                zone_id="CASH_COUNTER",
                                is_staff=False,
                                confidence=conf,
                                queue_depth=max(1, queue_depth),
                                session_seq=seq,
                                timestamp=timestamp,
                                bbox=bbox_list
                            )
            
            # Clean up active tracks in ReIDTracker that are no longer active in ByteSORT
            active_ids_in_tracker = list(self.tracker.active_tracks.keys())
            active_ids_in_bytesort = tracker.active_ids
            for track_id in active_ids_in_tracker:
                if track_id not in active_ids_in_bytesort:
                    vis_id = self.tracker.get_visitor_id(track_id)
                    is_staff = self.tracker.active_tracks[track_id].get("is_staff", False)
                    self.close_active_zones(vis_id, timestamp, is_staff, 0.85)
                    self.tracker.exit_track(track_id, timestamp)
                    
        # Force clean up for all remaining active tracks at end of video
        active_ids_in_tracker = list(self.tracker.active_tracks.keys())
        for track_id in active_ids_in_tracker:
            vis_id = self.tracker.get_visitor_id(track_id)
            is_staff = self.tracker.active_tracks[track_id].get("is_staff", False)
            self.close_active_zones(vis_id, timestamp, is_staff, 0.85)
            self.tracker.exit_track(track_id, timestamp)

if __name__ == "__main__":
    if len(sys.argv) < 3:
        print("Usage: python detect.py <camera_id> <video_path>")
        sys.exit(1)
        
    cam_id = sys.argv[1]
    vid_path = sys.argv[2]
    
    pipeline = DetectionPipeline(camera_id=cam_id, video_path=vid_path)
    pipeline.run_pipeline()
