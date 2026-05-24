"""
Semi-Auto Tracking Module
Handles automatic pan/tilt tracking to center detected persons in the frame.
Only works in Semi-Auto mode.
"""
import time
from backend import config
import traceback
from typing import List, Dict


class SemiAutoTracker:
    """
    Handles automatic tracking to center detected persons.
    Only active when in Semi-Auto mode.
    """
    
    def __init__(self, controller_ref):
        """
        Initialize tracker with reference to controller.
        
        Args:
            controller_ref: Reference to Controller instance for accessing state
        """
        self.controller = controller_ref
        # State machine
        self.state = "IDLE"  # IDLE, LOCKED, LOST
        self.lock_box = None
        self.lock_since = 0.0
        self.last_seen = 0.0
        self.last_cmd_ts = 0.0
        print("[DEBUG][SemiAutoTracker.__init__] Initialized Semi-Auto Tracker")

        # Tunables
        self.lost_timeout = 1.5       # s: how long we tolerate a missing lock before switching to another civilian
        self.ctrl_interval = max(0.05, getattr(config, "PAN_TILT_SEND_INTERVAL", 0.05))
        
        # Smoothing and anti-oscillation
        self.last_pan_adj = 0.0       # Track last pan adjustment for smoothing
        self.last_tilt_adj = 0.0      # Track last tilt adjustment for smoothing
        self._pan_axis_centered = False
        self._tilt_axis_centered = False
        self._last_motion_ui_log_ts = 0.0

    # -------------------------
    # Target selection helpers
    # -------------------------
    def _debug(self, message: str, every_n_frames: int = None, force: bool = False):
        if not force and not getattr(config, "TRACKING_DEBUG", False):
            return
        if every_n_frames and (self.controller._frame_counter % every_n_frames != 0):
            return
        print(message)

    @staticmethod
    def _clamp(value: float, low: float, high: float) -> float:
        return max(low, min(high, value))

    def _interpolate_by_target_size(self, far_value: float, near_value: float, area_ratio: float) -> float:
        far_ratio = max(1e-6, float(getattr(config, "TRACKING_FAR_BOX_AREA_RATIO", 0.01)))
        near_ratio = max(far_ratio + 1e-6, float(getattr(config, "TRACKING_NEAR_BOX_AREA_RATIO", 0.08)))
        blend = self._clamp((area_ratio - far_ratio) / (near_ratio - far_ratio), 0.0, 1.0)
        return far_value + (near_value - far_value) * blend

    def _score(self, box, fw, fh):
        """Higher score => nearer person (larger, closer to center, lower in frame).
        Prioritizes: 1) Size (larger = closer), 2) Distance from center, 3) Lower position (closer to camera).
        """
        x1, y1, x2, y2 = box
        area = max(1, (x2 - x1) * (y2 - y1))
        
        # Calculate center of box
        cx = (x1 + x2) / 2.0
        cy = (y1 + y2) / 2.0
        
        # Normalize values (0-1 range)
        area_norm = area / float(fw * fh)  # Larger area = higher score
        cy_bot = y2  # Bottom of box (lower = closer to camera)
        bot_norm = cy_bot / float(fh)  # Lower in frame = higher score
        
        # Distance from frame center (closer to center = higher score)
        frame_center_x = fw / 2.0
        frame_center_y = fh / 2.0
        dist_from_center = ((cx - frame_center_x)**2 + (cy - frame_center_y)**2)**0.5
        max_dist = ((fw/2)**2 + (fh/2)**2)**0.5  # Maximum possible distance
        center_score = 1.0 - (dist_from_center / max_dist) if max_dist > 0 else 0.0
        
        # Weighted scoring: prioritize size (40%), center proximity (35%), lower position (25%)
        score = 0.4 * area_norm + 0.35 * center_score + 0.25 * bot_norm
        return score

    def _iou(self, b1, b2):
        if b1 is None or b2 is None:
            return 0.0
        x11, y11, x12, y12 = b1
        x21, y21, x22, y22 = b2
        xi1, yi1 = max(x11, x21), max(y11, y21)
        xi2, yi2 = min(x12, x22), min(y12, y22)
        iw = max(0, xi2 - xi1)
        ih = max(0, yi2 - yi1)
        inter = iw * ih
        a1 = max(1, (x12 - x11) * (y12 - y11))
        a2 = max(1, (x22 - x21) * (y22 - y21))
        union = a1 + a2 - inter
        return inter / union if union > 0 else 0.0

    def _best_box(self, detections: List[Dict], fw: int, fh: int):
        best = None
        best_score = -1
        for d in detections:
            x = d.get("x", 0); y = d.get("y", 0)
            w = d.get("w", 0); h = d.get("h", 0)
            box = (x, y, x + w, y + h)
            score = self._score(box, fw, fh)
            if score > best_score:
                best_score = score
                best = (box, d)
        return best_score, best

    def _set_lock(self, box, now, reason: str, reset_motion: bool = False):
        self.state = "LOCKED"
        self.lock_box = box
        self.lock_since = now
        self.last_seen = now
        if reset_motion:
            self.last_pan_adj = 0.0
            self.last_tilt_adj = 0.0
            self._pan_axis_centered = False
            self._tilt_axis_centered = False
        self._debug(f"[DEBUG][SemiAutoTracker] {reason}", force=True)

    def reset(self, clear_detection: bool = True):
        self.state = "IDLE"
        self.lock_box = None
        self.lock_since = 0.0
        self.last_seen = 0.0
        self.last_cmd_ts = 0.0
        self.last_pan_adj = 0.0
        self.last_tilt_adj = 0.0
        self._pan_axis_centered = False
        self._tilt_axis_centered = False
        self._last_motion_ui_log_ts = 0.0
        if clear_detection:
            self.controller.last_detection = None

    def _matching_detection(self, detections: List[Dict], labels=None, min_iou: float = 0.3):
        if self.lock_box is None:
            return None, 0.0
        best_det = None
        best_iou = 0.0
        for d in detections:
            if labels is not None and d.get("label") not in labels:
                continue
            x = d.get("x", 0); y = d.get("y", 0)
            w = d.get("w", 0); h = d.get("h", 0)
            box = (x, y, x + w, y + h)
            iou = self._iou(box, self.lock_box)
            if iou > best_iou:
                best_iou = iou
                best_det = (box, d)
        if best_iou >= min_iou:
            return best_det, best_iou
        return None, best_iou

    def get_locked_detection(self, detections: List[Dict]):
        match, _ = self._matching_detection(detections, labels=["civilian", "indian", "person"], min_iou=0.3)
        if match is None:
            return None
        _, det = match
        return det

    # -------------------------
    # Public API
    # -------------------------
    def update_targets(self, detections: List[Dict]):
        """Select and lock onto the nearest detected CIVILIAN with hysteresis.
        ONLY tracks civilians - ignores Indian army personnel.
        When a civilian is detected, the system will smoothly center the civilian's
        bounding box in the video frame.
        
        HANDLES LABEL FLUCTUATIONS: If label temporarily changes (e.g., "civilian" -> "indian"),
        maintains lock as long as a person detection overlaps with the locked box.
        """
        if getattr(self.controller, "_latest_frame", None) is not None:
            fh, fw = self.controller._latest_frame.shape[:2]
        else:
            fw = getattr(config, "VIDEO_OUTPUT_WIDTH", 640)
            fh = getattr(config, "VIDEO_OUTPUT_HEIGHT", 480)
        now = time.time()

        # Filter for CIVILIANS ONLY - Semi-Auto must never lock onto Indian personnel.
        civilian_detections = [d for d in detections if d.get("label") == "civilian"]

        if not civilian_detections:
            if self.state == "LOCKED" and self.lock_box is not None:
                match, iou = self._matching_detection(detections, labels=["civilian", "indian", "person"])
                if match is not None:
                    box, det = match
                    self.lock_box = box
                    self.last_seen = now
                    x1, y1, x2, y2 = self.lock_box
                    self.controller.last_detection = (x1, y1, x2 - x1, y2 - y1)
                    self._debug(
                        f"[DEBUG][SemiAutoTracker] Label fluctuation detected - maintaining lock (IoU={iou:.2f}, label={det.get('label')})",
                        every_n_frames=60,
                    )
                    return

            if self.state == "LOCKED" and (now - self.last_seen) <= self.lost_timeout:
                return
            self.state = "LOST" if self.state == "LOCKED" else "IDLE"
            self.lock_box = None
            self.controller.last_detection = None
            self._pan_axis_centered = False
            self._tilt_axis_centered = False
            return

        score, best = self._best_box(civilian_detections, fw, fh)
        if best is None:
            return
        box, _ = best

        if self.state in ("IDLE", "LOST") or self.lock_box is None:
            self._set_lock(box, now, f"LOCKED onto nearest CIVILIAN (score={score:.3f})", reset_motion=True)
        else:
            match, iou = self._matching_detection(civilian_detections, labels=["civilian"])
            if match is not None:
                match_box, _ = match
                time_since_last_seen = now - self.last_seen
                self.lock_box = match_box
                self.last_seen = now
                if time_since_last_seen > 0.2:
                    self._debug(
                        f"[DEBUG][SemiAutoTracker] ✓ Lock returned to civilian (IoU={iou:.2f}, gap={time_since_last_seen*1000:.0f}ms)",
                        force=True,
                    )
            else:
                # Another civilian is present but the locked one is gone.
                # Hold the previous lock briefly to avoid instant target hopping,
                # then hand over to the nearest currently visible civilian.
                if (now - self.last_seen) > self.lost_timeout:
                    self._set_lock(
                        box,
                        now,
                        f"Switched lock to nearest visible CIVILIAN after loss timeout (score={score:.3f})",
                        reset_motion=True,
                    )

        # Expose last_detection for controller (format: x, y, w, h)
        if self.lock_box:
            x1, y1, x2, y2 = self.lock_box
            self.controller.last_detection = (x1, y1, x2 - x1, y2 - y1)
        else:
            self.controller.last_detection = None
    
    def should_track(self):
        """
        Check if tracking should be active.
        Returns True only when:
        - Mode is Semi-Auto
        - Tracking is enabled
        - Person is detected
        """
        # Check mode - only track in Semi-Auto
        normalized_mode = (self.controller._current_mode or "").strip().lower()
        if "semi" not in normalized_mode:
            self._debug(
                f"[DEBUG][SemiAutoTracker.should_track] Mode check failed: current_mode='{self.controller._current_mode}', normalized='{normalized_mode}'",
                every_n_frames=100,
            )
            return False, f"Not in Semi-Auto mode (current: '{self.controller._current_mode}')"
        
        # Check if tracking enabled
        if not self.controller._tracking_enabled:
            self._debug(
                f"[DEBUG][SemiAutoTracker.should_track] Tracking disabled: _tracking_enabled={self.controller._tracking_enabled}",
                every_n_frames=100,
            )
            return False, "Tracking disabled"
        
        # Check if person detected
        if not hasattr(self.controller, "last_detection") or self.controller.last_detection is None:
            self._debug(
                f"[DEBUG][SemiAutoTracker.should_track] No detection: last_detection={getattr(self.controller, 'last_detection', 'N/A')}",
                every_n_frames=100,
            )
            return False, "No person detected"
        
        # Check if detection list is not empty
        if not self.controller._detections or len(self.controller._detections) == 0:
            self._debug(
                f"[DEBUG][SemiAutoTracker.should_track] Detection list empty: _detections={self.controller._detections}",
                every_n_frames=100,
            )
            return False, "Detection list empty"
        
        return True, "Ready to track"
    
    def calculate_tracking_movement(self):
        """
        Calculate pan/tilt adjustments needed to center detected person.
        
        Returns:
            tuple: (pan_adj, tilt_adj, new_pan, new_tilt, info_dict) or None if no movement needed
        """
        try:
            # Check if tracking should proceed
            should_track, reason = self.should_track()
            if not should_track:
                self._debug(f"[DEBUG][SemiAutoTracker] Skipping: {reason}", every_n_frames=300)
                return None
            
            # Get detection coordinates
            x, y, w, h = self.controller.last_detection
            
            # Calculate person center (body center)
            cx = x + w // 2
            cy = y + h // 2
            
            # Frame dimensions
            if getattr(self.controller, "_latest_frame", None) is not None:
                frame_h, frame_w = self.controller._latest_frame.shape[:2]
            else:
                frame_w = config.VIDEO_OUTPUT_WIDTH
                frame_h = config.VIDEO_OUTPUT_HEIGHT
            
            # Target is frame center
            target_x = frame_w // 2
            target_y = frame_h // 2
            
            # Calculate error (how far person is from center)
            error_x = cx - target_x  # Positive = person RIGHT of center
            error_y = cy - target_y  # Positive = person BELOW center

            area_ratio = max(1.0, float(w * h)) / float(max(1, frame_w * frame_h))
            near_dead_zone = float(getattr(config, "TRACKING_DEADZONE_PX", 15))
            far_dead_zone = float(getattr(config, "TRACKING_FAR_DEADZONE_PX", near_dead_zone))
            dead_zone_x = self._interpolate_by_target_size(far_dead_zone, near_dead_zone, area_ratio)
            dead_zone_y = self._interpolate_by_target_size(far_dead_zone, near_dead_zone, area_ratio)
            exit_margin = max(0.0, float(getattr(config, "TRACKING_DEADZONE_EXIT_PX", near_dead_zone)) - near_dead_zone)
            dead_zone_exit_x = dead_zone_x + exit_margin
            dead_zone_exit_y = dead_zone_y + exit_margin

            if self._pan_axis_centered:
                pan_centered = abs(error_x) <= dead_zone_exit_x
            else:
                pan_centered = abs(error_x) <= dead_zone_x
            if self._tilt_axis_centered:
                tilt_centered = abs(error_y) <= dead_zone_exit_y
            else:
                tilt_centered = abs(error_y) <= dead_zone_y

            self._pan_axis_centered = pan_centered
            self._tilt_axis_centered = tilt_centered

            if pan_centered and tilt_centered:
                # Reset velocity when centered
                was_moving = abs(self.last_pan_adj) > 0.1 or abs(self.last_tilt_adj) > 0.1
                self.last_pan_adj = 0.0
                self.last_tilt_adj = 0.0
                # Log every time when centered (so user can see it stopped)
                if was_moving:  # Only log when transitioning from moving to stopped
                    self._debug(
                        f"[DEBUG][SemiAutoTracker] ✓✓✓ CIVILIAN CENTERED - MOTOR STOPPED! Error: dx={error_x:.1f}px, dy={error_y:.1f}px (dead zone: ±{dead_zone_x:.1f}px x ±{dead_zone_y:.1f}px)",
                        force=True,
                    )
                return None  # Civilian is centered, STOP moving
            
            # If only one axis is centered, still allow movement on the other axis
            # This ensures tilt can move even if pan is centered, and vice versa
            
            # If we were stopped (last adjustments were 0) and now we need to move, log resume
            if abs(self.last_pan_adj) < 0.1 and abs(self.last_tilt_adj) < 0.1 and (abs(error_x) >= dead_zone_x or abs(error_y) >= dead_zone_y):
                self._debug(
                    f"[DEBUG][SemiAutoTracker] ▶▶▶ CIVILIAN MOVED - RESUMING TRACKING! Error: dx={error_x:.1f}px, dy={error_y:.1f}px (outside dead zone)",
                    force=True,
                )
            
            # Get camera FOV (Field of View)
            pan_fov = getattr(config, 'CAMERA_PAN_FOV', 60.0)  # degrees horizontal
            tilt_fov = getattr(config, 'CAMERA_TILT_FOV', 45.0)  # degrees vertical
            
            # Convert pixel error to degrees
            # If person is RIGHT of center (error_x > 0), we need to pan RIGHT (positive)
            # If person is BELOW center (error_y > 0), we need to tilt DOWN (positive)
            pan_degrees_needed = (error_x / frame_w) * pan_fov
            tilt_degrees_needed = (error_y / frame_h) * tilt_fov

            # If an axis is already inside its dead zone, zero out the request on that axis
            # so we don't drift horizontally while waiting on tilt (or vice versa).
            if pan_centered:
                pan_degrees_needed = 0.0
            if tilt_centered:
                tilt_degrees_needed = 0.0
            
            near_gain = float(getattr(config, 'TRACKING_P_GAIN', 0.15))
            far_gain = float(getattr(config, "TRACKING_FAR_P_GAIN", near_gain))
            proportional_gain = self._interpolate_by_target_size(far_gain, near_gain, area_ratio)
            
            # Calculate raw adjustments needed to center civilian
            # If civilian is RIGHT of center (error_x > 0), pan RIGHT (positive)
            # If civilian is BELOW center (error_y > 0), tilt DOWN (positive)
            pan_adj_raw = pan_degrees_needed * proportional_gain
            tilt_adj_raw = tilt_degrees_needed * proportional_gain
            
            # Apply velocity smoothing to prevent oscillation
            smoothing = float(getattr(config, "TRACKING_ALPHA", 0.35))
            smoothing = max(0.0, min(0.95, smoothing))
            pan_adj = pan_adj_raw * (1.0 - smoothing) + self.last_pan_adj * smoothing
            tilt_adj = tilt_adj_raw * (1.0 - smoothing) + self.last_tilt_adj * smoothing
            
            # Prevent sudden direction reversals (anti-oscillation)
            if (self.last_pan_adj > 0 and pan_adj < 0) or (self.last_pan_adj < 0 and pan_adj > 0):
                pan_adj = pan_adj * 0.6  # Reduce by 40% on direction change
            if (self.last_tilt_adj > 0 and tilt_adj < 0) or (self.last_tilt_adj < 0 and tilt_adj > 0):
                tilt_adj = tilt_adj * 0.6  # Reduce by 40% on direction change
            
            near_max_step_deg = float(getattr(config, "TRACKING_MAX_SPEED_DEG", 3.0))
            far_max_step_deg = float(getattr(config, "TRACKING_FAR_MAX_SPEED_DEG", near_max_step_deg))
            max_step_deg = self._interpolate_by_target_size(far_max_step_deg, near_max_step_deg, area_ratio)
            pan_adj = max(-max_step_deg, min(max_step_deg, pan_adj))
            tilt_adj = max(-max_step_deg, min(max_step_deg, tilt_adj))
            
            # Round to integer degrees for motor commands
            # IMPORTANT: Don't round to 0 if there's actual error - ensure movement happens
            pan_adj_rounded = int(round(pan_adj))
            tilt_adj_rounded = int(round(tilt_adj))
            
            min_step_deg = max(1, int(round(getattr(config, "TRACKING_MIN_STEP_DEG", 1))))

            # Ensure tilt moves if there's vertical error outside dead zone
            if not tilt_centered and abs(error_y) > 1.0:
                if tilt_adj_rounded == 0:
                    tilt_adj_rounded = min_step_deg if error_y > 0 else -min_step_deg
                elif abs(tilt_adj_rounded) < min_step_deg:
                    tilt_adj_rounded = min_step_deg if tilt_adj > 0 else -min_step_deg
            
            # Ensure pan moves if there's horizontal error outside dead zone
            if not pan_centered and abs(error_x) > 1.0:
                if pan_adj_rounded == 0:
                    pan_adj_rounded = min_step_deg if error_x > 0 else -min_step_deg
                elif abs(pan_adj_rounded) < min_step_deg:
                    pan_adj_rounded = min_step_deg if pan_adj > 0 else -min_step_deg
            
            pan_adj = pan_adj_rounded
            tilt_adj = tilt_adj_rounded
            
            # Store for next frame's smoothing
            self.last_pan_adj = pan_adj
            self.last_tilt_adj = tilt_adj
            
            current_pan = self.controller._current_pan
            current_tilt = self.controller._current_tilt
            
            # Calculate new absolute positions
            new_pan = current_pan + pan_adj
            new_tilt = current_tilt + tilt_adj
            
            # Clamp to valid ranges
            new_pan = max(config.PAN_RANGE[0], min(config.PAN_RANGE[1], new_pan))
            new_tilt = max(config.TILT_RANGE[0], min(config.TILT_RANGE[1], new_tilt))
            
            # CRITICAL: Don't send command if already at limit and can't move toward person
            # If person is RIGHT and we're at max pan, or person is LEFT and we're at min pan, skip
            pan_at_limit = False
            if (new_pan == config.PAN_RANGE[1] and pan_adj > 0) or (new_pan == config.PAN_RANGE[0] and pan_adj < 0):
                pan_at_limit = True
                self._debug(
                    f"[DEBUG][SemiAutoTracker] ⚠ Pan at limit ({new_pan}°), cannot move toward person (error_x={error_x:.1f}px)",
                    every_n_frames=60,
                )
            
            tilt_at_limit = False
            if (new_tilt == config.TILT_RANGE[1] and tilt_adj > 0) or (new_tilt == config.TILT_RANGE[0] and tilt_adj < 0):
                tilt_at_limit = True
                self._debug(
                    f"[DEBUG][SemiAutoTracker] ⚠ Tilt at limit ({new_tilt}°), cannot move toward person (error_y={error_y:.1f}px)",
                    every_n_frames=60,
                )
            
            # If both axes are at limits, don't send command
            if pan_at_limit and tilt_at_limit:
                return None
            # If one axis is at limit and the other doesn't need movement, don't send
            if pan_at_limit and abs(tilt_adj) < 0.5:
                return None
            if tilt_at_limit and abs(pan_adj) < 0.5:
                return None
            
            # Check minimum movement threshold
            min_move_threshold = 0.5  # degrees
            if abs(pan_adj) < min_move_threshold and abs(tilt_adj) < min_move_threshold:
                self._debug(
                    f"[DEBUG][SemiAutoTracker] Adjustment too small: pan_adj={pan_adj}, tilt={tilt_adj}",
                    every_n_frames=120,
                )
                return None
            
            # Check if position actually changed (avoid redundant commands)
            if abs(new_pan - current_pan) < 0.5 and abs(new_tilt - current_tilt) < 0.5:
                self._debug(
                    f"[DEBUG][SemiAutoTracker] Position unchanged: pan={current_pan}→{new_pan}, tilt={current_tilt}→{new_tilt}",
                    every_n_frames=120,
                )
                return None
            
            # Return movement data
            info = {
                'person_center': (cx, cy),
                'frame_center': (target_x, target_y),
                'error_px': (error_x, error_y),
                'error_percent': (error_x/frame_w*100, error_y/frame_h*100),
                'degrees_needed': (pan_degrees_needed, tilt_degrees_needed),
                'adjustment': (pan_adj, tilt_adj),
                'current_pos': (current_pan, current_tilt),
                'new_pos': (new_pan, new_tilt),
                'fov': (pan_fov, tilt_fov),
                'gain': proportional_gain,
                'area_ratio': area_ratio,
                'max_step_deg': max_step_deg,
                'dead_zone': (dead_zone_x, dead_zone_y),
            }
            
            return (pan_adj, tilt_adj, new_pan, new_tilt, info)
            
        except Exception as e:
            print(f"[DEBUG][SemiAutoTracker.calculate_tracking_movement] ERROR: {e}")
            traceback.print_exc()
            return None
    
    def execute_tracking(self):
        """
        Execute tracking movement if needed.
        Called from controller's auto_track_target() method.
        """
        try:
            # Debug: Log tracking attempt
            self._debug(
                f"[DEBUG][SemiAutoTracker.execute_tracking] Attempting tracking - mode='{self.controller._current_mode}', enabled={self.controller._tracking_enabled}, has_detection={self.controller.last_detection is not None}",
                every_n_frames=60,
            )
            
            result = self.calculate_tracking_movement()
            if result is None:
                self._debug("[DEBUG][SemiAutoTracker.execute_tracking] No movement needed (result=None)", every_n_frames=60)
                return  # No movement needed

            # Rate-limit motor commands independent of vision FPS
            now = time.time()
            if now - self.last_cmd_ts < self.ctrl_interval:
                return
            self.last_cmd_ts = now

            pan_adj, tilt_adj, new_pan, new_tilt, info = result
            
            # Log detailed tracking info
            self._debug("[DEBUG][SemiAutoTracker] ========== CIVILIAN CENTERING MOVEMENT ==========")
            self._debug(f"[DEBUG][SemiAutoTracker] Civilian box center: {info['person_center']} | Frame center: {info['frame_center']}")
            self._debug(f"[DEBUG][SemiAutoTracker] Pixel error: dx={info['error_px'][0]:.1f}px ({info['error_percent'][0]:.1f}%), dy={info['error_px'][1]:.1f}px ({info['error_percent'][1]:.1f}%)")
            self._debug(f"[DEBUG][SemiAutoTracker] Area ratio={info['area_ratio']:.4f} | Dead zone=({info['dead_zone'][0]:.1f}px, {info['dead_zone'][1]:.1f}px)")
            self._debug(f"[DEBUG][SemiAutoTracker] FOV: Pan={info['fov'][0]}°, Tilt={info['fov'][1]}° | Max step={info['max_step_deg']:.2f}°")
            self._debug(f"[DEBUG][SemiAutoTracker] Degrees needed: pan={info['degrees_needed'][0]:.2f}°, tilt={info['degrees_needed'][1]:.2f}°")
            self._debug(f"[DEBUG][SemiAutoTracker] Smooth adjustment ({info['gain']*100:.0f}% gain): pan={pan_adj}°, tilt={tilt_adj}°")
            self._debug(f"[DEBUG][SemiAutoTracker] Motor: pan {info['current_pos'][0]}° → {new_pan}° | tilt {info['current_pos'][1]}° → {new_tilt}°")
            self._debug(f"[DEBUG][SemiAutoTracker] Sending: SET_PAN:{new_pan}, SET_TILT:{new_tilt}")
            
            # Update UI sliders first (this will trigger on_pan_tilt via signal)
            try:
                # Block signals temporarily to avoid double-sending
                self.controller.view.weapon_control.slider_pan.blockSignals(True)
                self.controller.view.weapon_control.slider_tilt.blockSignals(True)
                self.controller.view.weapon_control.slider_pan.setValue(int(new_pan))
                self.controller.view.weapon_control.slider_tilt.setValue(int(new_tilt))
                self.controller.view.weapon_control.slider_pan.blockSignals(False)
                self.controller.view.weapon_control.slider_tilt.blockSignals(False)
            except Exception as e:
                print(f"[DEBUG][SemiAutoTracker] WARNING: Could not update UI sliders: {e}")
            
            # Send commands to Arduino via controller (absolute positioning)
            # Arduino handles drift compensation and smooth acceleration internally
            self.controller.on_pan_tilt(int(new_pan), int(new_tilt))
            
            # Update controller's tracked positions (already done in on_pan_tilt, but ensure sync)
            self.controller._current_pan = int(new_pan)
            self.controller._current_tilt = int(new_tilt)
            
            # Log to UI
            if (now - self._last_motion_ui_log_ts) >= float(getattr(config, "TRACKING_LOG_INTERVAL_SEC", 0.8)):
                self.controller.view.append_detection_log(
                    f"Centering civilian: pan={new_pan}°, tilt={new_tilt}°"
                )
                self._last_motion_ui_log_ts = now
            
            self._debug("[DEBUG][SemiAutoTracker] ======================================")
            
        except Exception as e:
            print(f"[DEBUG][SemiAutoTracker.execute_tracking] ERROR: {e}")
            traceback.print_exc()
    
    def enable_for_mode(self, mode):
        """
        Enable/disable tracking based on mode.
        Auto-enables when Semi-Auto mode is selected.
        
        Args:
            mode: Current mode string (Manual, Semi-Auto, Full Auto)
        """
        normalized = (mode or "").strip().lower()
        
        if "semi" in normalized:
            # Start Semi-Auto from a clean tracking state so old manual/full-auto
            # detections do not move the mechanism until a fresh civilian lock is found.
            self.reset(clear_detection=True)
            if not self.controller._tracking_enabled:
                self._debug(f"[DEBUG][SemiAutoTracker] Auto-enabling tracking for Semi-Auto mode", force=True)
                self.controller.enable_tracking(True)
                # Update UI button
                try:
                    if hasattr(self.controller.view, 'weapon_control') and hasattr(self.controller.view.weapon_control, 'btn_track'):
                        self.controller.view.weapon_control.btn_track.setChecked(True)
                except Exception as e:
                    self._debug(f"[DEBUG][SemiAutoTracker] Could not update track button: {e}", force=True)
        else:
            # Disable tracking for other modes
            self.reset(clear_detection=True)
            if self.controller._tracking_enabled:
                self._debug(f"[DEBUG][SemiAutoTracker] Disabling tracking for {mode} mode", force=True)
                self.controller.enable_tracking(False)
                try:
                    if hasattr(self.controller.view, 'weapon_control') and hasattr(self.controller.view.weapon_control, 'btn_track'):
                        self.controller.view.weapon_control.btn_track.setChecked(False)
                except Exception:
                    pass
    
    def enable_on_detection(self):
        """
        Auto-enable tracking when CIVILIAN is detected in Semi-Auto mode.
        This ensures tracking is active when a civilian is detected.
        """
        normalized_mode = (self.controller._current_mode or "").strip().lower()
        
        if "semi" in normalized_mode:
            if not self.controller._tracking_enabled:
                self._debug(f"[DEBUG][SemiAutoTracker] ✓ CIVILIAN detected - AUTO-ENABLING tracking (mode: '{self.controller._current_mode}')", force=True)
                self.controller.enable_tracking(True)
                try:
                    if hasattr(self.controller.view, 'weapon_control') and hasattr(self.controller.view.weapon_control, 'btn_track'):
                        self.controller.view.weapon_control.btn_track.setChecked(True)
                except Exception as e:
                    self._debug(f"[DEBUG][SemiAutoTracker] Could not update track button: {e}", force=True)
