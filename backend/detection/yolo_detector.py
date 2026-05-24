from PyQt5 import QtCore
import os
import traceback
import numpy as np
from backend import config   # config lives in backend/config.py

# optional libs (import lazily if available)
try:
    import clip  # type: ignore
    from PIL import Image  # type: ignore
except Exception:
    clip = None
    Image = None

try:
    import torch
except Exception:
    torch = None


def _download_clip_model(model_name="ViT-B/32"):
    """Download CLIP model with fallback sources and retry logic."""
    if clip is None:
        return False
    
    cache_dir = os.path.expanduser("~/.cache/clip")
    os.makedirs(cache_dir, exist_ok=True)
    
    # Try multiple download sources
    sources = [
        ("HuggingFace", "https://huggingface.co/openai/clip-vit-base-patch32/resolve/main/pytorch_model.bin"),
        ("OpenAI CDN", "https://openaipublic.azureedge.net/clip/models/40d365715913c9da98579312b8c85cd1.pt"),
    ]
    
    for source_name, url in sources:
        try:
            print(f"[YoloDetector] Attempting CLIP download from {source_name}...")
            import urllib.request
            import socket
            socket.setdefaulttimeout(120)
            urllib.request.urlretrieve(url, os.path.join(cache_dir, "model.pt"))
            print(f"[YoloDetector] ✓ Downloaded from {source_name}")
            return True
        except Exception as e:
            print(f"[YoloDetector] ✗ {source_name} failed: {e}")
            continue
    
    return False

class YoloDetector(QtCore.QObject):
    """
    YOLOv8 Detector worker. Optionally classifies detected persons with CLIP as
    'indian' vs 'civilian'. Emits list of dicts: {'x','y','w','h','cls','label','color','conf'}.
    """
    detections = QtCore.pyqtSignal(object)

    def __init__(self, device="auto", model_path=None, **kw):
        super().__init__()
        self.device = device
        self.model_path = model_path or "yolov8n.pt"
        self.model = None
        self.clip_model = None
        self.clip_preprocess = None
        self.clip_text_features = None
        self.clip_prompts_count_indian = 0
        self._debug_clip = False
        # self.model.detections_ready.emit(detections)


        # choose device string for ultralytics
        #
        # NOTE:
        # - For NVIDIA+CUDA and AMD+ROCm builds, PyTorch exposes the GPU via torch.cuda.
        # - Rely on torch.cuda.is_available() instead of CUDA_VISIBLE_DEVICES so that
        #   AMD ROCm GPUs (like your RX 7600 XT) are correctly detected.
        if device == "cpu":
            use_dev = "cpu"
        else:
            try:
                preferred = getattr(config, "YOLO_DEVICE", "auto")
                if preferred and preferred != "auto":
                    use_dev = preferred
                elif torch is not None and torch.cuda.is_available():
                    # let ultralytics pick the default GPU (cuda:0)
                    use_dev = "cuda:0"
                else:
                    use_dev = "cpu"
            except Exception:
                use_dev = "cpu"

        # remember the resolved device for use in predict()
        self.device = use_dev
        try:
            from ultralytics import YOLO  # local import to avoid import-time GPU init
            print(f"[YoloDetector] loading YOLO model {self.model_path} on {use_dev} ...")
            self.model = YOLO(self.model_path)

            # IMPORTANT:
            # Directly calling model.to('cuda') is causing a segmentation fault with this
            # ROCm/PyTorch/Ultralytics combination. Instead of moving the whole model here,
            # we let Ultralytics handle device placement via the `device=` argument to
            # model.predict() below. That keeps the rest of the app working.

            # prefer half precision on CUDA/ROCm for speed (when supported), but avoid
            # any aggressive conversions that might trigger the same segfault path.
            try:
                half_cfg = getattr(config, "YOLO_USE_HALF", False)
                if use_dev != "cpu" and torch is not None and torch.cuda.is_available() and half_cfg:
                    self._use_half = True
                else:
                    self._use_half = False
            except Exception:
                self._use_half = False

            print("[YoloDetector] model loaded OK")
        except Exception as e:
            print("[YoloDetector] model load failed:", e)
            traceback.print_exc()
            if use_dev != "cpu":
                # fallback to CPU if GPU init fails
                try:
                    self.device = "cpu"
                    print("[YoloDetector] retrying on CPU after GPU init failure...")
                    from ultralytics import YOLO  # type: ignore
                    self.model = YOLO(self.model_path)
                    self._use_half = False
                    print("[YoloDetector] model loaded on CPU")
                except Exception:
                    raise
            else:
                raise

        # CLIP: prefer ViT-B/32 for speed
        try:
            if clip is not None and Image is not None:
                print("[YoloDetector] clip and Image are available, attempting to load CLIP model...")
                clip_device = "cuda" if (torch is not None and torch.cuda.is_available()) else "cpu"
                clip_model_name = "ViT-B/32"
                print(f"[YoloDetector] Using device: {clip_device}")
                try:
                    self.clip_model, self.clip_preprocess = clip.load(clip_model_name, device=clip_device)  # type: ignore
                    print("[YoloDetector] CLIP model loaded from cache")
                except Exception as e:
                    # Try downloading if not in cache
                    print(f"[YoloDetector] CLIP load failed ({e}), attempting download...")
                    if _download_clip_model(clip_model_name):
                        try:
                            self.clip_model, self.clip_preprocess = clip.load(clip_model_name, device=clip_device)  # type: ignore
                            print("[YoloDetector] CLIP model loaded after download")
                        except Exception as e2:
                            print(f"[YoloDetector] CLIP still failed after download: {e2}")
                            self.clip_model = None
                            self.clip_preprocess = None
                    else:
                        print("[YoloDetector] CLIP download failed, running without classification")
                        self.clip_model = None
                        self.clip_preprocess = None
                
                # If we have CLIP model, initialize prompts
                if self.clip_model is not None:
                    print("[YoloDetector] CLIP model loaded successfully, initializing prompts...")
                    # prompts: first N = army (indian), remaining = civilian
                    army_prompts = [
                        "Indian army soldier in camouflage uniform",
                        "person wearing Indian military camouflage uniform",
                        "Indian army personnel in olive green uniform",
                        "soldier in Indian army camouflage combat uniform",
                        "person in Indian army olive green military uniform",
                        "Indian soldier wearing camouflage battle dress",
                        "military personnel in Indian army uniform",
                        "person in Indian army khaki uniform",
                        "Indian army soldier with camouflage pattern",
                        "person in Indian defense forces uniform",
                        "Indian army combat uniform with patches",
                        "soldier in Indian army tactical uniform",
                    ]
                    civilian_prompts = [
                        "person in civilian clothes",
                        "person wearing casual everyday clothes",
                        "person in normal street clothes",
                        "person in civilian outfit",
                        "person wearing regular clothes",
                        "person in non-military clothing",
                    ]
                    text_labels = army_prompts + civilian_prompts
                    print(f"[YoloDetector] Encoding {len(text_labels)} text prompts...")
                    text_tokens = clip.tokenize(text_labels).to(clip_device)  # type: ignore
                    print(f"[YoloDetector] Text tokens shape: {text_tokens.shape}")
                    with torch.no_grad():  # type: ignore
                        self.clip_text_features = self.clip_model.encode_text(text_tokens)  # type: ignore
                        # Normalize features
                        self.clip_text_features = self.clip_text_features / self.clip_text_features.norm(dim=-1, keepdim=True)
                    print(f"[YoloDetector] Text features shape: {self.clip_text_features.shape}")
                    self.clip_prompts_count_indian = len(army_prompts)
                    
                    # Debug: check if text features are reasonable
                    print(f"[YoloDetector] Text features min/max: {self.clip_text_features.min():.4f}/{self.clip_text_features.max():.4f}")
                    print(f"[YoloDetector] First army prompt feature norm: {self.clip_text_features[0].norm():.4f}")
                    print(f"[YoloDetector] First civilian prompt feature norm: {self.clip_text_features[len(army_prompts)].norm():.4f}")
                    
                    print(f"[YoloDetector] CLIP initialized ({clip_model_name}) - army:{len(army_prompts)} civilian:{len(civilian_prompts)}")
                else:
                    print("[YoloDetector] ⚠ CLIP model is None, classification disabled")
            else:
                print(f"[YoloDetector] clip or Image not available (clip={clip}, Image={Image})")
        except Exception as e:
            print("[YoloDetector] CLIP init failed:", e)
            traceback.print_exc()
            self.clip_model = None
            self.clip_preprocess = None
            self.clip_text_features = None
            self.clip_prompts_count_indian = 0

    @QtCore.pyqtSlot(object)
    def process_frame(self, rgb_frame: np.ndarray):
        """Run YOLO (and optional CLIP) on rgb_frame (H,W,3, RGB). Emits results via detections signal."""
        out = []
        try:
            if self.model is None:
                print("[DEBUG][YoloDetector.process_frame] Model is None, emitting empty detections")
                self.detections.emit([])
                return
            # ultralytics expects BGR or RGB depending on wrapper; pass BGR to be safe
            bgr = rgb_frame[..., ::-1]
            conf_threshold = getattr(config, 'YOLO_CONFIDENCE_THRESHOLD', 0.35)
            predict_kwargs = {
                "source": bgr,
                "device": ("cpu" if self.device == "cpu" else self.device),
                "verbose": False,
                "conf": conf_threshold,
                "max_det": getattr(config, 'YOLO_MAX_DETECTIONS', 50),
                "imgsz": getattr(config, 'YOLO_IMAGE_SIZE', 480),
            }
            if getattr(self, "_use_half", False):
                predict_kwargs["half"] = True
            
            print(f"[DEBUG][YoloDetector.process_frame] Running YOLO prediction on {bgr.shape} frame, device={predict_kwargs['device']}, conf={conf_threshold}")
            import time as _time
            start_time = _time.time()
            results = self.model.predict(**predict_kwargs)
            inference_time = (_time.time() - start_time) * 1000
            print(f"[DEBUG][YoloDetector.process_frame] YOLO inference took {inference_time:.1f}ms")
            if results and len(results):
                r = results[0]
                boxes = getattr(r, "boxes", None)
                names = getattr(self.model, "names", {}) or {}
                print(f"[DEBUG][YoloDetector.process_frame] YOLO found {len(boxes) if boxes else 0} raw boxes")
                if boxes is not None:
                    h_img, w_img = bgr.shape[:2]
                    for box in boxes:
                        try:
                            xyxy = box.xyxy[0].cpu().numpy()
                            conf = float(box.conf[0].cpu().numpy())
                            cls_idx = int(box.cls[0].cpu().numpy())
                        except Exception:
                            # fallback access
                            xyxy = getattr(box, "xyxy", None)
                            conf = float(getattr(box, "conf", 0.0))
                            cls_idx = int(getattr(box, "cls", -1))
                        if xyxy is None:
                            continue
                        cls_name = names.get(cls_idx, str(cls_idx)).lower()
                        # STRICT: Only process "person" class - skip ALL other classes (chair, car, etc.)
                        if cls_name != "person":
                            # skip non-person classes (chair, car, dog, etc.)
                            print(f"[DEBUG][YoloDetector.process_frame] Skipping non-person class: {cls_name}")
                            continue
                        # Only person detections reach here - will be classified by CLIP as civilian/indian
                        x1, y1, x2, y2 = map(int, xyxy)
                        w_box = max(1, x2 - x1)
                        h_box = max(1, y2 - y1)
                        person_cls = "person"
                        # CLIP decision
                        do_clip = (self.clip_model is not None and self.clip_preprocess is not None and self.clip_text_features is not None and Image is not None)
                        if do_clip:
                            # skip tiny boxes and throttle via config.CLIP_FRAME_STRIDE
                            min_area = getattr(config, 'MIN_PERSON_BOX_AREA_RATIO', 0.002) * float(h_img * w_img)
                            if (w_box * h_box) < min_area:
                                do_clip = False
                                print(f"[DEBUG][YoloDetector.process_frame] Box too small ({w_box*h_box} < {min_area}), skipping CLIP")
                        
                        if do_clip:
                            print(f"[DEBUG][YoloDetector.process_frame] CLIP available, processing box at ({x1}, {y1}) size ({w_box}, {h_box})")
                        
                        label = "person"
                        color = (255, 255, 0)
                        if do_clip:
                            try:
                                pad = int(0.15 * max(w_box, h_box))
                                x1c = max(0, x1 - pad)
                                y1c = max(0, y1 - pad)
                                x2c = min(w_img, x2 + pad)
                                y2c = min(h_img, y2 + pad)
                                if x2c > x1c and y2c > y1c:
                                    crop_bgr = bgr[y1c:y2c, x1c:x2c]
                                    pil_img = Image.fromarray(crop_bgr[..., ::-1])
                                    image_input = self.clip_preprocess(pil_img).unsqueeze(0).to(self.clip_text_features.device)  # type: ignore
                                    with torch.no_grad():  # type: ignore
                                        image_features = self.clip_model.encode_image(image_input)  # type: ignore
                                        # Normalize image features
                                        image_features = image_features / image_features.norm(dim=-1, keepdim=True)
                                        # Compute similarity as dot product (should be 0-1 range now)
                                        sims = (image_features @ self.clip_text_features.T).cpu().numpy()[0]  # type: ignore
                                    n_ind = self.clip_prompts_count_indian
                                    army_score = float(np.mean(sims[:n_ind])) if n_ind > 0 else 0.0
                                    civilian_score = float(np.mean(sims[n_ind:])) if n_ind > 0 else 0.0
                                    
                                    # STRICT classification: require high confidence for either label
                                    if army_score > civilian_score and army_score > 0.20:
                                        label = "indian"
                                        color = (0, 255, 0)
                                        print(f"[DEBUG][YoloDetector.process_frame] ✓ Classified as INDIAN (score: {army_score:.3f})")
                                    elif civilian_score > army_score and civilian_score > 0.20:
                                        label = "civilian"
                                        color = (255, 0, 0)
                                        print(f"[DEBUG][YoloDetector.process_frame] ✓ Classified as CIVILIAN (score: {civilian_score:.3f})")
                                    else:
                                        # Don't emit this detection - low confidence for both
                                        label = None  # Mark for skipping
                                        print(f"[DEBUG][YoloDetector.process_frame] ✗ Skipped low confidence (army: {army_score:.3f}, civilian: {civilian_score:.3f})")
                                else:
                                    label = None
                                    print(f"[DEBUG][YoloDetector.process_frame] Crop box invalid ({x1c}, {y1c}, {x2c}, {y2c})")
                            except Exception as e:
                                # CLIP error -> skip detection
                                print(f"[DEBUG][YoloDetector.process_frame] CLIP ERROR: {e}")
                                label = None
                        # append detection entry
                        if label is not None:  # Skip low-confidence detections
                            out.append({
                                "x": x1, "y": y1, "w": w_box, "h": h_box,
                                "cls": cls_name, "label": label, "color": color, "conf": float(conf)
                            })
                        
            print(f"[DEBUG][YoloDetector.process_frame] Processed {len(out)} person detections")
        except Exception as e:
            print(f"[DEBUG][YoloDetector.process_frame] ERROR: {e}")
            traceback.print_exc()
        finally:
            try:
                print(f"[DEBUG][YoloDetector.process_frame] Emitting {len(out)} detections via signal")
                self.detections.emit(out)
            except Exception as e:
                print(f"[DEBUG][YoloDetector.process_frame] ERROR emitting detections: {e}")
                traceback.print_exc()

    def detect(self, frame):
        """Synchronous detect wrapper returning raw result list (for tests)."""
        try:
            # try calling process_frame synchronously
            self.process_frame(frame)
            # NOTE: processing emits via signal; for direct call return empty (consumer should use signal)
            return None
        except Exception as e:
            print("[YoloDetector] detect error:", e)
            return None