#!/bin/bash
# One command to process all 5 camera feeds sequentially

VIDEO_DIR=${1:-"."}
echo "================================================================="
echo "APEX STORE INTELLIGENCE SYSTEM — DETECT PIPELINE INITIALIZATION"
echo "Store: ST1008 (Brigade Road, Bangalore)"
echo "Target Video Directory: $VIDEO_DIR"
echo "================================================================="

# Clean any old events logs to ensure test idempotency
rm -f events.jsonl
echo "Cleared old events.jsonl log."

# Process all 5 CCTV clips sequentially
# CAM_3: Entry/Exit Threshold
echo "Processing CAM_3 (Entry/Exit Threshold)..."
python pipeline/detect.py CAM_3 "$VIDEO_DIR/CAM 3.mp4"

# CAM_1: Skincare floor zone
echo "Processing CAM_1 (Floor Skincare)..."
python pipeline/detect.py CAM_1 "$VIDEO_DIR/CAM 1.mp4"

# CAM_2: Makeup floor zone
echo "Processing CAM_2 (Floor Makeup)..."
python pipeline/detect.py CAM_2 "$VIDEO_DIR/CAM 2.mp4"

# CAM_4: Stock room (Staff room hard-rule)
echo "Processing CAM_4 (Stock Room / Staff)..."
python pipeline/detect.py CAM_4 "$VIDEO_DIR/CAM 4.mp4"

# CAM_5: Billing Counter
echo "Processing CAM_5 (Billing Counter)..."
python pipeline/detect.py CAM_5 "$VIDEO_DIR/CAM 5.mp4"

echo "================================================================="
echo "PROCESSED ALL FEEDS. Canonical events saved in events.jsonl."
echo "================================================================="
