#!/usr/bin/env python3
"""
RTSP probe script — tries common RTSP paths for a camera and reports ffprobe output.
Usage:
  python3 test_camera.py "rtsp://admin:123456@192.168.0.60:554"

This script does not change your project files — it's a standalone diagnostic tool.
"""
import subprocess
import sys
from urllib.parse import urlparse

COMMON_PATHS = [
    # Will try original path first (if present), then these
    "/stream1",
    "/stream2",
    "/h264Preview_01_main",
    "/live.sdp",
    "/onvif-media/media.amp",
    "/cam/realmonitor?channel=1&subtype=0",
    "/cam/realmonitor?channel=6&subtype=0",
    "/stream/profile1",
    "/stream/profile2",
    "/av0_1",
    "/ch1_0",
    "/",
]


def probe_url(test_url, timeout=10):
    cmd = [
        "ffprobe",
        "-v",
        "error",
        "-rtsp_transport",
        "tcp",
        "-i",
        test_url,
    ]
    try:
        proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=timeout)
    except FileNotFoundError:
        print("ffprobe not found — install ffmpeg (ffprobe) and retry")
        sys.exit(2)
    except subprocess.TimeoutExpired:
        print(f"TIMEOUT when probing: {test_url}")
        return False, "timeout"

    stderr = proc.stderr.decode("utf-8", errors="ignore")
    if proc.returncode == 0:
        return True, stderr
    return False, stderr


def main():
    if len(sys.argv) != 2:
        print("Usage: python3 test_camera.py 'rtsp://user:pass@IP:554'\n")
        sys.exit(1)

    base = sys.argv[1].strip()
    parsed = urlparse(base)
    if not parsed.scheme or not parsed.netloc:
        print("Invalid URL. Provide e.g. rtsp://admin:123456@192.168.0.60:554")
        sys.exit(1)

    # If original URL contains a path (e.g. /cam/realmonitor?...), try it first
    tried = []
    candidates = []
    if parsed.path and parsed.path != "/":
        candidates.append(base)
    # Build base without path for variations
    base_no_path = f"{parsed.scheme}://{parsed.netloc}"
    for p in COMMON_PATHS:
        candidates.append(base_no_path + p)

    print(f"Probing {len(candidates)} RTSP paths for: {parsed.netloc}\n")
    for i, url in enumerate(candidates, 1):
        if url in tried:
            continue
        tried.append(url)
        print(f"[{i}/{len(candidates)}] Trying: {url}")
        ok, out = probe_url(url, timeout=8)
        if ok:
            print("  -> SUCCESS: stream opened")
            print("  ffprobe output (truncated):")
            print('\n'.join(out.splitlines()[:20]))
            print("\nCopy this working URL into config.py DEFAULT_CAMERA_URL or UI settings.")
            return
        else:
            s = out.strip().splitlines()
            if s:
                first = s[0]
            else:
                first = "(no output)"
            print(f"  -> FAILED: {first[:200]}")
            # Show useful hints
            if "404" in out or "404 Not Found" in out:
                print("     Hint: 404 -> likely wrong RTSP path on the camera (path not enabled)")
            if "401" in out or "Unauthorized" in out or "401 Unauthorized" in out:
                print("     Hint: 401 -> authentication failed (check username/password)")
            if "Connection refused" in out or "No route to host" in out:
                print("     Hint: Network error -> check camera IP / port / firewall")
            print("")

    print("\nNo working RTSP path found. Next steps:\n"
          " - Check camera web UI for RTSP/Streaming settings and the exact path.\n"
          " - Enable RTSP in camera firmware if it's disabled.\n"
          " - Try ONVIF discovery tools (e.g., ONVIF Device Manager) to list stream URIs.\n"
          " - If you want, run me the camera model and I can try known paths for that model.")


if __name__ == '__main__':
    main()
