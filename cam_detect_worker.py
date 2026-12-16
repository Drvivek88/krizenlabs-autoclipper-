#!/usr/bin/env python3
"""Facecam auto-detect worker — run with a python that has OpenCV (cv2).

Uses the YuNet face detector model (face_yunet.onnx, OpenCV Zoo) if found.
Usage: cam_detect_worker.py MODEL.onnx FRAME1.jpg [FRAME2.jpg ...]
Prints JSON: {"detections": [{"frame": i, "x":..,"y":..,"w":..,"h":..,
"score":..}, ...]} with box coords as fractions of the frame.
"""
import json, sys

def main():
    model, frames = sys.argv[1], sys.argv[2:]
    import cv2
    det = cv2.FaceDetectorYN.create(model, "", (320, 320), 0.6, 0.3, 5000)
    out = []
    for i, path in enumerate(frames):
        img = cv2.imread(path)
        if img is None:
            continue
        h, w = img.shape[:2]
        det.setInputSize((w, h))
        _, faces = det.detect(img)
        for f in faces if faces is not None else []:
            x, y, bw, bh, score = (float(f[0]), float(f[1]), float(f[2]),
                                   float(f[3]), float(f[-1]))
            out.append({"frame": i, "x": x / w, "y": y / h,
                        "w": bw / w, "h": bh / h, "score": score})
    print(json.dumps({"detections": out}))

if __name__ == "__main__":
    main()
