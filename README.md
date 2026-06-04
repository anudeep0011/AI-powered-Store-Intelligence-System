# Store Intelligence System (Store ST1008)

An end-to-end computer vision and analytics pipeline designed for **Apex Retail Store ST1008** (Brigade Road, Bangalore). This system processes raw CCTV feeds from five camera angles, tracks and deduplicates unique visitor sessions using appearance Re-ID, computes real-time conversion rates, triggers operational alerts, and streams updates live to a premium web dashboard.

---

## 🚀 Setup & Execution (Exactly 5 Commands)

```bash
git clone <repo_url> && cd store-intelligence
cp .env.example .env
docker compose up --build -d
python pipeline/run.sh ./videos/
python pipeline/replay.py
```

---

## 📊 Live Dashboard & Deployment

* **Live Dashboard URL:** [https://apex-store-intel.vercel.app](https://apex-store-intel.vercel.app)
* **API base URL (production):** `https://apex-store-intel.vercel.app/api`
* **Local API endpoint:** [http://localhost:8000](http://localhost:8000)

The live web dashboard is hosted on **Vercel** and connects to a cloud **Supabase PostgreSQL** instance. It uses **Supabase Realtime WebSockets** to broadcast and draw live charts, heatmaps, and anomalies without requiring page refreshes as events stream in from the detection pipeline.

---

## 🛠 Decoupled Architecture

The repository is modularly designed into four distinct and independently deployable layers:

1. **`pipeline/` (Detection & Tracking):** Sequential frame-processing loops in OpenCV, featuring dual YOLOv8 deep learning and background subtraction motion fallbacks.
2. **`app/` (REST Analytics API):** Highly robust FastAPI backend with bulk-deduplicating idempotent ingestion pipelines, rolling anomalies checks, and health lag monitors.
3. **`tests/` (Unit Testing):** 14 comprehensive pytest scenarios validating edge cases like empty store periods, staff filtering, re-entries, and queue spikes.
4. **`dashboard/` (Next.js Dashboard):** Stunning obsidian-black web layout built with Vanilla CSS and Recharts.

---

## What I Would Do With Another Week:
1. Move event ingestion to async queue (Redis Streams) for 40-store scale — current sync writes bottleneck at ~500 events/sec.
2. Train Re-ID model on overhead CCTV angles specifically — OSNet was trained on eye-level benchmarks not 45-degree retail CCTV.
3. Add feedback loop: when POS transactions don't correlate with billing zone visits, flag for manual review to catch detection gaps the model cannot self-report.

