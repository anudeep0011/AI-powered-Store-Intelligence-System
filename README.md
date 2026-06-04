# Store Intelligence & Predictive Analytics System

An end-to-end computer vision and retail analytics pipeline. It processes raw CCTV feeds, tracks unique visitor sessions using appearance Re-ID, filters staff using a rolling majority vote classifier, attributes customer dwell times to POS transactions, forecasts visitor spends using a Random Forest regressor, and streams live telemetry to a Next.js 14 telemetry dashboard.

---

## 🐳 Quick Start with Docker (Run both Backend & Frontend)

Reviewers can clone the repository and spin up the complete production-grade application stack (FastAPI Backend, PostgreSQL Database, and Next.js Frontend Dashboard) with a single command:

```bash
# 1. Clone the repository
git clone https://github.com/anudeep0011/AI-powered-Store-Intelligence-System.git && cd AI-powered-Store-Intelligence-System

# 2. Build and launch all Docker containers
docker compose up --build -d
```
* **Dashboard Frontend:** [http://localhost:3000](http://localhost:3000)
* **FastAPI Interactive API Docs:** [http://localhost:8000/docs](http://localhost:8000/docs)

---

## 📊 Live Production Deployment

* **Live Telemetry Dashboard URL:** [https://ai-powered-store-intelligence-system.vercel.app](https://ai-powered-store-intelligence-system.vercel.app)
* **GitHub Repository URL:** [https://github.com/anudeep0011/AI-powered-Store-Intelligence-System](https://github.com/anudeep0011/AI-powered-Store-Intelligence-System)

---

## 🛠 Decoupled Architecture

The repository is modularly designed into four distinct layers:

1. **`pipeline/` (Detection & Tracking):** Video frame-processing loop featuring YOLOv8 + ByteTrack object tracking and trajectory/color-assisted Re-ID, optimized for CPU.
2. **`app/` (FastAPI REST Analytics Backend):** Highly robust Python backend featuring bulk-deduplicating idempotent ingestion pipelines, rolling anomalies checks, spatiotemporal POS transaction mapping, and Random Forest spend modeling.
3. **`dashboard/` (Next.js Telemetry Frontend):** Modern dashboard visualising metrics, funnel dropoffs, anomalies console, ML feature drivers, and coordinate density hotspots on the floor map.
4. **`tests/` (Pytest Validation Suite):** 19 comprehensive pytest scenarios validating metrics edge cases, staff filtering, re-entry tracking, and spatiotemporal attribution.

---

## 🔗 Local API Endpoint Links

When the backend container is running (via `docker compose up` or local virtual environment), you can query or interact with the REST API directly through these links:

* **Interactive OpenAPI Documentation:** [http://localhost:8000/docs](http://localhost:8000/docs)
* **API Health & Status:** [http://localhost:8000/health](http://localhost:8000/health)
* **Root API Greeting:** [http://localhost:8000/](http://localhost:8000/)

### Store-Specific Telemetry & ML (Replace `{id}` with `ST1008` or `STORE_BLR_002`)
* **Real-time Metrics:** [http://localhost:8000/stores/ST1008/metrics](http://localhost:8000/stores/ST1008/metrics)
* **Customer Funnel stages:** [http://localhost:8000/stores/ST1008/funnel](http://localhost:8000/stores/ST1008/funnel)
* **Store Hotspot Dwell Frequencies:** [http://localhost:8000/stores/ST1008/heatmap](http://localhost:8000/stores/ST1008/heatmap)
* **Operational Anomalies Logs:** [http://localhost:8000/stores/ST1008/anomalies](http://localhost:8000/stores/ST1008/anomalies)
* **Random Forest ML Spend Analytics:** [http://localhost:8000/stores/ST1008/predictive-analytics](http://localhost:8000/stores/ST1008/predictive-analytics)
* **Floor Map Dwell Density Hotspots:** [http://localhost:8000/stores/ST1008/hotspots](http://localhost:8000/stores/ST1008/hotspots)

---

## 🧪 Local Execution (Alternative manual run)

### 1. Run the FastAPI Backend
```bash
cd app
python -m venv venv
source venv/bin/activate       # On Windows: venv\Scripts\activate
pip install -r requirements.txt
python seed.py                 # Seed daily store layout metadata & POS baseline
uvicorn main:app --reload
```

### 2. Run the Next.js Dashboard
```bash
cd dashboard
npm install
npm run dev
```

### 3. Run the Video Detection Pipeline
```bash
cd pipeline
python -m venv venv
source venv/bin/activate       # On Windows: venv\Scripts\activate
pip install -r ../app/requirements.txt opencv-python ultralytics supervision
python detect.py CAM_4 "path/to/CAM 4.mp4"
```
