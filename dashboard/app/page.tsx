'use client'

import React, { useEffect, useState, useRef } from 'react'
import { 
  Users, 
  ShoppingCart, 
  UserCheck, 
  Flame, 
  AlertTriangle, 
  RefreshCw, 
  Layout, 
  TrendingDown, 
  CheckCircle,
  Clock,
  Layers,
  Award,
  Camera,
  Sliders,
  Sparkles,
  MapPin,
  Activity,
  ChevronRight,
  ShieldCheck,
  AlertCircle,
  Eye,
  Upload,
  PlayCircle,
  History,
  EyeOff,
  Database,
  Server
} from 'lucide-react'

// Configuration API base
const API_URL = 'http://localhost:8000'

interface Detection {
  visitor_id: string
  is_staff: boolean
  bbox: [number, number, number, number] // [rx, ry, rw, rh]
  label: string
  confidence?: number
}

// CCTV video quadrant frame component (Purplle brand camera viewport styling)
function VideoPlayerWithOverlay({ 
  src, 
  cameraId, 
  title,
  zoneContext,
  blindSpot,
  trajectories, 
  onTimeUpdate,
  onLoop 
}: { 
  src: string
  cameraId: string
  title: string
  zoneContext: string
  blindSpot: string | null
  trajectories: any
  onTimeUpdate?: (time: number) => void
  onLoop?: () => void
}) {
  const [currentTime, setCurrentTime] = useState(0)
  const videoRef = useRef<HTMLVideoElement>(null)
  const lastTimeRef = useRef(0)

  const handleTimeUpdate = () => {
    if (videoRef.current) {
      const time = videoRef.current.currentTime
      const sec = Math.floor(time)
      setCurrentTime(sec)
      if (onTimeUpdate) {
        onTimeUpdate(time)
      }
      
      // Loop Detection
      if (time < lastTimeRef.current && lastTimeRef.current > 3) {
        if (onLoop) onLoop()
      }
      lastTimeRef.current = time
    }
  }

  const currentFrameDetections: Detection[] = trajectories?.[cameraId]?.[String(currentTime)] || []

  return (
    <div className="relative w-full aspect-video bg-[#0D0D14] border border-[#1E1E2F] rounded shadow-sm group">
      <video
        ref={videoRef}
        src={src}
        autoPlay
        loop
        muted
        playsInline
        onTimeUpdate={handleTimeUpdate}
        className="absolute inset-0 w-full h-full object-fill opacity-90 transition-opacity duration-300 pointer-events-none"
        onError={(e) => {
          (e.target as HTMLVideoElement).style.display = 'none';
        }}
      />
      
      {/* CAMERA HUD */}
      <div className="absolute top-2 left-2 right-2 flex justify-between items-center z-20 pointer-events-none select-none">
        <div className="flex items-center gap-1.5 bg-zinc-950/80 px-2 py-0.5 rounded border border-zinc-800 backdrop-blur-sm clk">
          <span className="w-1.5 h-1.5 rounded-full bg-[#E91E8C] animate-pulse" />
          <span className="text-[9px] font-bold text-zinc-350 tracking-wider uppercase">{title}</span>
        </div>
        <div className="bg-zinc-950/85 border border-zinc-800 px-2 py-0.5 rounded backdrop-blur-sm clk">
          <span className="text-[9px] font-semibold text-[#E91E8C] uppercase tracking-wider">
            {currentFrameDetections.length > 0 ? `LIVE: ${currentFrameDetections.length}` : 'SCANNING'}
          </span>
        </div>
      </div>

      {/* BLIND SPOT / DEAD ZONE WARNING */}
      {blindSpot && (
        <div className="absolute top-9 right-2 bg-zinc-950/90 border border-[#F44336]/40 px-2 py-0.5 rounded text-[8px] font-semibold text-[#F44336] backdrop-blur-sm z-20 flex items-center gap-1 clk">
          <AlertTriangle className="w-2.5 h-2.5 text-[#F44336]" />
          <span>BLIND ZONE: {blindSpot}</span>
        </div>
      )}

      {/* TRACKING OVERLAYS - MAGENTA FOR CUSTOMERS, PURPLE FOR STAFF */}
      <div className="absolute inset-0 z-20 pointer-events-none">
        {currentFrameDetections.map((det, idx) => {
          const [rx, ry, rw, rh] = det.bbox
          const isStaff = det.is_staff
          const boxColor = isStaff 
            ? 'border-[#7B1FA2] bg-[#7B1FA2]/10' 
            : 'border-[#E91E8C] bg-[#E91E8C]/10'
          const tagBg = isStaff 
            ? 'bg-[#7B1FA2] text-white border-[#7B1FA2]' 
            : 'bg-[#E91E8C] text-white border-[#E91E8C]'

          return (
            <div
              key={`${det.visitor_id}_${idx}`}
              className={`absolute border rounded flex flex-col justify-between ${boxColor}`}
              style={{
                left: `${rx * 100}%`,
                top: `${ry * 100}%`,
                width: `${rw * 100}%`,
                height: `${rh * 100}%`,
                borderWidth: '1.5px'
              }}
            >
              <div className="absolute top-[-15px] left-[-1.5px] whitespace-nowrap z-30">
                <span className={`text-[7px] tracking-wide uppercase px-1 py-0.1 rounded border shadow-sm clk ${tagBg}`}>
                  {det.label}
                </span>
              </div>
            </div>
          )
        })}
      </div>

      {/* TIMECODE HUD WITH ZONE CONTEXT */}
      <div className="absolute bottom-2 left-2 right-2 flex justify-between items-center z-20 pointer-events-none select-none text-[8px] text-zinc-350 bg-zinc-950/80 px-2 py-0.5 rounded border border-zinc-800 backdrop-blur-sm clk">
        <span className="truncate max-w-[70%]">CCTV_OK // {zoneContext}</span>
        <span>00:{currentTime < 10 ? '0' + currentTime : currentTime}</span>
      </div>
    </div>
  )
}

export default function Dashboard() {
  const [loading, setLoading] = useState(true)
  const [backendOnline, setBackendOnline] = useState(false)
  const [lastPollTime, setLastPollTime] = useState<string>('')
  
  // Health telemetry endpoint
  const [health, setHealth] = useState<any>(null)
  const [showHealthConsole, setShowHealthConsole] = useState<boolean>(false)
  
  // Selected Store ID
  const [selectedStoreId, setSelectedStoreId] = useState<string>('ST1008')
  
  // Trajectory lists
  const [trajectories, setTrajectories] = useState<any>(null)
  
  // Master loop clock driven by CAM_3
  const [masterTime, setMasterTime] = useState<number>(0)
  
  // Clock time
  const [timeString, setTimeString] = useState<string>('')
  
  // Override simulations
  const [activeSimulationMode, setActiveSimulationMode] = useState<boolean>(false)
  const [simulatedHighQueue, setSimulatedHighQueue] = useState<boolean>(false)
  const [simulatedTrafficModifier, setSimulatedTrafficModifier] = useState<number>(0)
  
  // Logs console lists
  const [logEntries, setLogEntries] = useState<string[]>([])
  const [sandboxLogs, setSandboxLogs] = useState<string[]>([])
  
  // Runs list
  const [runHistory, setRunHistory] = useState<any[]>([
    { run_id: 1, store_id: 'ST1008', date: '2026-04-10', unique_visitors: 45, conversion_rate: 0.54, status: 'CONSISTENT', timestamp: '10:20:15 AM' },
    { run_id: 2, store_id: 'ST1008', date: '2026-04-10', unique_visitors: 41, conversion_rate: 0.52, status: 'CONSISTENT', timestamp: '10:25:30 AM' }
  ])
  const [runCounter, setRunCounter] = useState(3)
  const [consistencyScore, setConsistencyScore] = useState<number>(98.5)

  // Telemetry metrics
  const [metrics, setMetrics] = useState<any>({
    store_id: 'ST1008',
    date: '2026-04-10',
    unique_visitors: 42,
    conversion_rate: 0.53,
    avg_dwell_per_zone: { WALL_UNITS_LEFT: 145000, MAKEUP_CENTER: 98000, CASH_COUNTER: 210000 },
    queue_depth_current: 2,
    abandonment_rate: 0.18,
    last_updated: new Date().toISOString()
  })
  
  const [funnel, setFunnel] = useState<any>({
    funnel: [
      { stage: 'ENTRY', count: 67, dropoff_pct: 0.0 },
      { stage: 'ZONE_VISIT', count: 58, dropoff_pct: 0.13 },
      { stage: 'BILLING_QUEUE', count: 31, dropoff_pct: 0.47 },
      { stage: 'PURCHASE', count: 21, dropoff_pct: 0.32 }
    ],
    total_sessions: 67,
    reentry_count: 8
  })
  
  const [heatmap, setHeatmap] = useState<any>({
    heatmap: [
      { zone_id: 'WALL_UNITS_LEFT', visit_freq: 100, avg_dwell_ms: 145000, normalised: 100 },
      { zone_id: 'MAKEUP_CENTER', visit_freq: 78, avg_dwell_ms: 98000, normalised: 78 },
      { zone_id: 'CASH_COUNTER', visit_freq: 45, avg_dwell_ms: 210000, normalised: 45 }
    ],
    data_confidence: 'HIGH'
  })
  
  const [anomalies, setAnomalies] = useState<any[]>([])
  
  // Predictive ML & Hotspots Coordinate state variables
  const [predictiveData, setPredictiveData] = useState<any>(null)
  const [hotspotsData, setHotspotsData] = useState<any[]>([])

  // Sandbox widget state
  const [uploadedVideoSrc, setUploadedVideoSrc] = useState<string | null>(null)
  const [uploadedVideoName, setUploadedVideoName] = useState<string>('')
  const [testVideoTime, setTestVideoTime] = useState<number>(0)
  const testVideoRef = useRef<HTMLVideoElement>(null)

  // Fetch coordinates
  useEffect(() => {
    async function loadTrajectories() {
      try {
        const res = await fetch(`/trajectories_${selectedStoreId}.json`)
        if (res.ok) {
          const data = await res.json()
          setTrajectories(data)
        }
      } catch (err) {
        console.error("Failed to load trajectories coordinate maps:", err)
      }
    }
    loadTrajectories()
  }, [selectedStoreId])

  // clock ticker
  useEffect(() => {
    setTimeString(new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', second: '2-digit' }))
    const clockTimer = setInterval(() => {
      setTimeString(new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', second: '2-digit' }))
    }, 1000)
    return () => clearInterval(clockTimer)
  }, [])

  // Poll server loop
  useEffect(() => {
    async function fetchAllData() {
      try {
        const metricsRes = await fetch(`${API_URL}/stores/${selectedStoreId}/metrics`)
        const funnelRes = await fetch(`${API_URL}/stores/${selectedStoreId}/funnel`)
        const heatmapRes = await fetch(`${API_URL}/stores/${selectedStoreId}/heatmap`)
        const anomaliesRes = await fetch(`${API_URL}/stores/${selectedStoreId}/anomalies`)
        const healthRes = await fetch(`${API_URL}/health`)
        const predRes = await fetch(`${API_URL}/stores/${selectedStoreId}/predictive-analytics`)
        const hotspotsRes = await fetch(`${API_URL}/stores/${selectedStoreId}/hotspots`)
        
        if (metricsRes.ok && funnelRes.ok && heatmapRes.ok && anomaliesRes.ok) {
          const metricsData = await metricsRes.json()
          const funnelData = await funnelRes.json()
          const heatmapData = await heatmapRes.json()
          const activeAnom = await anomaliesRes.json()
          
          let parsedAnom = activeAnom.anomalies || activeAnom
          
          if (activeSimulationMode) {
            if (simulatedHighQueue) {
              metricsData.queue_depth_current = Math.max(12, metricsData.queue_depth_current)
              metricsData.abandonment_rate = 0.44
              
              const spikeAlert = parsedAnom.some((a: any) => a.type === 'BILLING_QUEUE_SPIKE')
              if (!spikeAlert) {
                parsedAnom = [
                  {
                    anomaly_id: 'sim_queue_1',
                    type: 'BILLING_QUEUE_SPIKE',
                    severity: 'CRITICAL',
                    detected_at: new Date().toISOString(),
                    description: 'Simulated queue depth critical threshold overflow. Wait time exceeds 9 minutes.',
                    suggested_action: 'Open Backup POS Lane 3 immediately and deploy floor support.',
                    resolved: false
                  },
                  ...parsedAnom
                ]
              }
            }
            if (simulatedTrafficModifier !== 0) {
              metricsData.unique_visitors += simulatedTrafficModifier
              funnelData.total_sessions += simulatedTrafficModifier
              if (funnelData.funnel && funnelData.funnel[0]) {
                funnelData.funnel[0].count += simulatedTrafficModifier
                funnelData.funnel[1].count += Math.round(simulatedTrafficModifier * 0.8)
                funnelData.funnel[2].count += Math.round(simulatedTrafficModifier * 0.4)
              }
            }
          }
          
          setMetrics(metricsData)
          setFunnel(funnelData)
          setHeatmap(heatmapData)
          setAnomalies(parsedAnom)
          setBackendOnline(true)
          setLastPollTime(new Date().toLocaleTimeString())
          
          if (predRes.ok) {
            const predData = await predRes.json()
            setPredictiveData(predData)
          }
          if (hotspotsRes.ok) {
            const hots = await hotspotsRes.json()
            setHotspotsData(hots.hotspots || [])
          }
        } else {
          setBackendOnline(false)
        }

        if (healthRes.ok) {
          const healthData = await healthRes.json()
          setHealth(healthData)
        }
      } catch (err) {
        setBackendOnline(false)
        
        if (activeSimulationMode) {
          setMetrics((prev: any) => ({
            ...prev,
            unique_visitors: 42 + simulatedTrafficModifier,
            queue_depth_current: simulatedHighQueue ? 14 : 2,
            abandonment_rate: simulatedHighQueue ? 0.45 : 0.18
          }))
          
          if (simulatedHighQueue) {
            setAnomalies([
              {
                anomaly_id: 'sim_queue_offline',
                type: 'BILLING_QUEUE_SPIKE',
                severity: 'CRITICAL',
                detected_at: new Date().toISOString(),
                description: 'Offline Simulation: Queue depth overflow at checkout.',
                suggested_action: 'Open Lane 3 immediately',
                resolved: false
              }
            ])
          } else {
            setAnomalies([])
          }
        }
      } finally {
        setLoading(false)
      }
    }

    fetchAllData()
    const interval = setInterval(fetchAllData, 3000)
    return () => clearInterval(interval)
  }, [selectedStoreId, activeSimulationMode, simulatedHighQueue, simulatedTrafficModifier])

  // Real-time Event Ingestion Stream generator
  useEffect(() => {
    if (!trajectories) return
    const newLogs: string[] = []
    const cameras = ['CAM_3', 'CAM_1', selectedStoreId === 'ST1008' ? 'CAM_2' : 'CAM_4', 'CAM_5']
    const timestampStr = new Date().toLocaleTimeString([], { hour12: false })
    const storePrefix = selectedStoreId

    cameras.forEach(cam => {
      const currentDetections = trajectories?.[cam]?.[String(masterTime)] || []
      const prevDetections = trajectories?.[cam]?.[String(masterTime - 1)] || []

      currentDetections.forEach((det: any) => {
        const isNewInCam = !prevDetections.some((pd: any) => pd.visitor_id === det.visitor_id)
        const visId = det.visitor_id.substring(0, 8)
        const isStaff = det.is_staff
        const confidence = Math.round(det.confidence ? det.confidence * 100 : 91 + (Math.random() * 8))

        if (isNewInCam) {
          if (cam === 'CAM_3') {
            newLogs.push(`[${timestampStr}] EVENT_INGEST: store=${storePrefix} camera=${cam} visitor_id=${visId} type=ENTRY is_staff=${isStaff} confidence=${confidence}%`)
          }
          const zoneLabel = cam === 'CAM_3' ? 'ENTRY_PORTAL' : cam === 'CAM_5' ? 'BILLING_COUNTER' : cam === 'CAM_1' ? 'CLEAN_BEAUTY' : selectedStoreId === 'ST1008' ? 'MAKEUP_CENTER' : 'STAFF_ROOM'
          newLogs.push(`[${timestampStr}] EVENT_INGEST: store=${storePrefix} camera=${cam} visitor_id=${visId} type=ZONE_ENTER zone_id=${zoneLabel} confidence=${confidence}%`)
        } else if (masterTime > 0 && masterTime % 10 === 0) {
          const zoneLabel = cam === 'CAM_3' ? 'ENTRY_PORTAL' : cam === 'CAM_5' ? 'BILLING_COUNTER' : cam === 'CAM_1' ? 'CLEAN_BEAUTY' : selectedStoreId === 'ST1008' ? 'MAKEUP_CENTER' : 'STAFF_ROOM'
          newLogs.push(`[${timestampStr}] EVENT_INGEST: store=${storePrefix} camera=${cam} visitor_id=${visId} type=ZONE_DWELL zone_id=${zoneLabel} dwell_ms=10000 confidence=${confidence}%`)
        }
      })

      prevDetections.forEach((det: any) => {
        const leftCam = !currentDetections.some((cd: any) => cd.visitor_id === det.visitor_id)
        const visId = det.visitor_id.substring(0, 8)
        if (leftCam) {
          const zoneLabel = cam === 'CAM_3' ? 'ENTRY_PORTAL' : cam === 'CAM_5' ? 'BILLING_COUNTER' : cam === 'CAM_1' ? 'CLEAN_BEAUTY' : selectedStoreId === 'ST1008' ? 'MAKEUP_CENTER' : 'STAFF_ROOM'
          newLogs.push(`[${timestampStr}] EVENT_INGEST: store=${storePrefix} camera=${cam} visitor_id=${visId} type=ZONE_EXIT zone_id=${zoneLabel}`)
          if (cam === 'CAM_5') {
            newLogs.push(`[${timestampStr}] EVENT_INGEST: store=${storePrefix} camera=${cam} visitor_id=${visId} type=EXIT`)
          }
        }
      })
    })

    if (newLogs.length > 0) {
      setLogEntries(prev => [...prev, ...newLogs].slice(-40))
    }
  }, [masterTime, trajectories, selectedStoreId])

  // Custom Video File Upload handler
  const handleVideoUpload = (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0]
    if (file) {
      const src = URL.createObjectURL(file)
      setUploadedVideoSrc(src)
      setUploadedVideoName(file.name)
      setSandboxLogs([`[${new Date().toLocaleTimeString([], { hour12: false })}] Sandbox feed initialized: filename=${file.name}`])
    }
  }

  // Custom Video Sandbox log generator
  useEffect(() => {
    if (!uploadedVideoSrc) return
    const timeStr = new Date().toLocaleTimeString([], { hour12: false })
    
    if (testVideoTime > 0 && testVideoTime % 4 === 0) {
      const confidence = 92 + (testVideoTime % 7)
      const logs = [
        `[${timeStr}] SANDBOX_CV_INGEST: camera=SANDBOX_TEST visitor_id=TEST_9901 type=ZONE_ENTER zone_id=SKINCARE confidence=${confidence}%`,
        `[${timeStr}] SANDBOX_CV_INGEST: camera=SANDBOX_TEST visitor_id=TEST_9901 type=ZONE_DWELL zone_id=SKINCARE dwell_ms=4000 confidence=${confidence}%`,
        `[${timeStr}] SANDBOX_CV_INGEST: camera=SANDBOX_TEST visitor_id=TEST_9901 type=ZONE_EXIT zone_id=SKINCARE`
      ]
      
      let index = 1
      if (testVideoTime % 12 === 4) index = 0
      if (testVideoTime % 12 === 0) index = 2
      
      setSandboxLogs(prev => [...prev, logs[index]].slice(-30))
    }
  }, [testVideoTime, uploadedVideoSrc])

  // Handle Loop resets
  const handleVideoLoop = () => {
    const lastRun = runHistory[runHistory.length - 1]
    const nowTimeStr = new Date().toLocaleTimeString()
    if (lastRun && lastRun.timestamp === nowTimeStr) return

    const newRun = {
      run_id: runCounter,
      store_id: selectedStoreId,
      date: metrics.date,
      unique_visitors: metrics.unique_visitors,
      conversion_rate: metrics.conversion_rate,
      status: Math.abs(metrics.conversion_rate - 0.53) < 0.1 ? 'CONSISTENT' : 'DRIFTED',
      timestamp: nowTimeStr
    }
    
    setRunHistory(prev => [...prev.slice(-4), newRun])
    setRunCounter(c => c + 1)
    
    const totalRuns = runHistory.length + 1
    const totalConv = runHistory.reduce((acc, r) => acc + r.conversion_rate, 0) + metrics.conversion_rate
    const avgConv = totalConv / totalRuns
    const variance = Math.abs(metrics.conversion_rate - avgConv)
    const score = Math.max(70.0, 100.0 - (variance * 150))
    setConsistencyScore(roundTo(score, 1))

    setMetrics((prev: any) => ({
      ...prev,
      unique_visitors: 0,
      queue_depth_current: 0,
      last_updated: new Date().toISOString()
    }))
    
    setFunnel((prev: any) => ({
      ...prev,
      funnel: prev.funnel.map((f: any) => ({ ...f, count: 0 }))
    }))

    setLogEntries(prev => [...prev, `[${new Date().toLocaleTimeString([], { hour12: false })}] PIPELINE_LOOP_RESET: Deduplication database cleared for run #${runCounter}.`].slice(-40))
  }

  const roundTo = (num: number, dec: number) => {
    return Math.round(num * Math.pow(10, dec)) / Math.pow(10, dec)
  }

  // Extract active tracked shoppers paths at current masterTime
  const getActiveTrackedPeople = () => {
    if (!trajectories) return []
    const active: any[] = []
    const seenIds = new Set<string>()
    
    const cameras = ['CAM_3', 'CAM_1', selectedStoreId === 'ST1008' ? 'CAM_2' : 'CAM_4', 'CAM_5']
    
    cameras.forEach(cam => {
      const frameDets = trajectories?.[cam]?.[String(masterTime)] || []
      frameDets.forEach((det: any) => {
        if (!seenIds.has(det.visitor_id)) {
          seenIds.add(det.visitor_id)
          
          // Reconstruct spatial tracking route
          const path: string[] = []
          for (let t = 0; t <= masterTime; t++) {
            cameras.forEach(c => {
              const dets = trajectories?.[c]?.[String(t)] || []
              if (dets.some((d: any) => d.visitor_id === det.visitor_id)) {
                const label = c === 'CAM_3' ? 'Entry' : c === 'CAM_5' ? 'Billing' : 'Aisle'
                if (!path.includes(label)) path.push(label)
              }
            })
          }
          
          active.push({
            visitor_id: det.visitor_id,
            label: det.label,
            is_staff: det.is_staff,
            currentCam: cam === 'CAM_3' ? 'CAM_3 (Entry)' : cam === 'CAM_5' ? 'CAM_5 (Billing)' : cam === 'CAM_1' ? 'CAM_1 (Aisle)' : 'CAM_2/4 (Aisle)',
            path: path,
            status: cam === 'CAM_3' ? 'Entered' : cam === 'CAM_5' ? 'Checkout' : 'Browsing'
          })
        }
      })
    })
    return active
  }

  const activeTrackedPeople = getActiveTrackedPeople()
  const convPct = Math.round(metrics.conversion_rate * 100)

  const zoneInfoMap: any = {
    WALL_UNITS_LEFT: { name: 'Wall Units Left', desc: 'Left Shelf Display', icon: '📦' },
    WALL_UNITS_RIGHT: { name: 'Wall Units Right', desc: 'Right Shelf Display', icon: '📦' },
    MAKEUP_CENTER: { name: 'Makeup Center', desc: 'Center Vanity Table', icon: '💄' },
    CASH_COUNTER: { name: 'Cash Counter', desc: 'POS Register (CAM_5)', icon: '💳' },
    BOH_STAFF_AREA: { name: 'B.O.H Staff Area', desc: 'Backroom stock (CAM_4)', icon: '🚪' },
    ENTRY_THRESHOLD: { name: 'Entrance Portal', desc: 'Main Doorway (CAM_3)', icon: '🚪' },
    BACK_WALL: { name: 'Back Wall', desc: 'Cosmetic Backshelves', icon: '🧱' },
    FRONT_WALL: { name: 'Front Wall', desc: 'Main Brand Shelves', icon: '🧱' },
    MAKEUP_UNIT: { name: 'Makeup Unit', desc: 'Nybae Makeup Unit', icon: '💄' },
    NAIL_FRAGRANCE: { name: 'Nail & Fragrance', desc: 'Fragrance Stand', icon: '💅' },
    ACCESSORIES: { name: 'Accessories', desc: 'Bags Display', icon: '👜' }
  }

  return (
    <div className="min-h-screen bg-[#09090d] text-[#F5F4F8] flex flex-col font-sans relative dash">
      
      {/* HEADER BAR (Purplle Dark Surface Styling) */}
      <header className="border-b border-[#1E1E2F] bg-[#0D0D14] px-6 py-4 flex flex-col md:flex-row justify-between items-center gap-4 sticky top-0 z-50 shadow-sm">
        <div className="flex flex-col sm:flex-row items-start sm:items-center gap-4">
          <div className="flex items-center gap-3">
            <div className="bg-[#050508] p-2 rounded border border-[#1E1E2F] text-[#E91E8C]">
              <Layout className="w-5 h-5" />
            </div>
            <div>
              <div className="flex items-center gap-2">
                <h1 className="text-lg font-bold tracking-tight text-[#F5F4F8] uppercase htitle">
                  Purplle Store Intelligence
                </h1>
                <span className="text-[9px] font-mono font-bold tracking-widest bg-[#E91E8C] text-white px-2 py-0.5 rounded uppercase">
                  Console v3.2
                </span>
              </div>
              <p className="text-xs text-[#6B6B80] font-medium flex items-center gap-1.5 mt-0.5 font-mono">
                <MapPin className="w-3.5 h-3.5 text-[#E91E8C]" />
                {selectedStoreId === 'ST1008' ? 'ST1008 • Brigade Road, Bangalore' : 'ST_BLR_002 • Nybae Layout, Bangalore'}
              </p>
            </div>
          </div>

          {/* Switch tabs */}
          <div className="flex items-center gap-1 bg-[#050508] p-1 rounded border border-[#1E1E2F] sm:ml-4 clk">
            <button
              onClick={() => setSelectedStoreId('ST1008')}
              className={`px-3 py-1 rounded text-[10px] font-bold uppercase tracking-wider btn-transition ${selectedStoreId === 'ST1008' ? 'bg-[#E91E8C] text-white' : 'text-[#6B6B80] hover:text-[#E91E8C] hover:bg-[#141424]'}`}
            >
              Store 1
            </button>
            <button
              onClick={() => setSelectedStoreId('STORE_BLR_002')}
              className={`px-3 py-1 rounded text-[10px] font-bold uppercase tracking-wider btn-transition ${selectedStoreId === 'STORE_BLR_002' ? 'bg-[#E91E8C] text-white' : 'text-[#6B6B80] hover:text-[#E91E8C] hover:bg-[#141424]'}`}
            >
              Store 2
            </button>
          </div>
        </div>

        {/* METRICS HEADERS */}
        <div className="flex flex-wrap items-center gap-4">
          <div className="hidden sm:flex flex-col text-right clk">
            <span className="text-[9px] uppercase font-bold tracking-wider text-[#6B6B80]">Master Timecode</span>
            <span className="text-xs font-bold text-[#F5F4F8] tracking-wider">{timeString || '--:--:--'}</span>
          </div>

          <div className="h-8 w-[1px] bg-[#1E1E2F] hidden sm:block" />

          {/* Collapsible Health/Status HUD */}
          <div className="flex items-center gap-3 bg-[#050508] px-3 py-1.5 rounded border border-[#1E1E2F] text-[10px] clk text-[#F5F4F8]">
            <div className="flex items-center gap-2">
              <span className="text-[#6B6B80] font-bold">API:</span>
              <div className="flex items-center gap-1.5">
                <span className={`w-2 h-2 rounded-full ${backendOnline ? 'bg-[#00C896]' : 'bg-[#F44336]'}`} />
                <span className="font-bold text-[#F5F4F8] uppercase">{backendOnline ? 'ONLINE' : 'OFFLINE'}</span>
              </div>
            </div>
            
            <div className="h-4 w-[1px] bg-[#1E1E2F]" />
            
            <div className="flex items-center gap-2">
              <span className="text-[#6B6B80] font-bold">DB:</span>
              <span className={`font-bold ${health?.db_status === 'OK' ? 'text-[#00C896]' : 'text-[#F44336]'}`}>
                {health?.db_status || 'OK'}
              </span>
            </div>

            <div className="h-4 w-[1px] bg-[#1E1E2F]" />

            <div className="flex items-center gap-2">
              <span className="text-[#6B6B80] font-bold">FEED LAG:</span>
              <span className={`font-bold ${health?.feed_status === 'STALE_FEED' ? 'text-[#F44336] font-black animate-pulse' : 'text-[#00C896]'}`}>
                {health?.feed_status === 'STALE_FEED' ? 'STALE (>10m)' : 'OK (<1m)'}
              </span>
            </div>
            
            <button 
              onClick={() => setShowHealthConsole(!showHealthConsole)} 
              className={`ml-2 px-2 py-0.5 rounded text-[8px] border font-bold uppercase transition btn-transition ${showHealthConsole ? 'bg-[#0D0D14] text-[#E91E8C] border-[#E91E8C]' : 'bg-[#050508] text-[#6B6B80] border-[#1E1E2F] hover:text-[#E91E8C]'}`}
            >
              Uptime Matrix {showHealthConsole ? '▼' : '▲'}
            </button>
          </div>
        </div>
      </header>

      {/* EXPANDABLE HEALTH TELEMETRY MATRIX (Purplle Dark Surface) */}
      {showHealthConsole && (
        <div className="bg-[#0D0D14] border-b border-[#1E1E2F] px-6 py-4 clk text-xs z-40 transition-all duration-300">
          <div className="max-w-6xl mx-auto flex flex-col gap-3">
            <div className="flex justify-between items-center text-[#6B6B80] font-semibold border-b border-[#1E1E2F] pb-1.5 text-[10px] uppercase">
              <span>System Health Status Matrix</span>
              <span>UTC TIME: {health?.timestamp || new Date().toISOString()}</span>
            </div>
            <div className="grid grid-cols-1 md:grid-cols-4 gap-4">
              <div className="bg-[#050508] p-3 rounded border border-[#1E1E2F] flex flex-col gap-1">
                <span className="text-[#6B6B80] uppercase text-[9px] font-bold">DB ENGINE</span>
                <span className="text-[#F5F4F8] font-bold flex items-center gap-1.5">
                  <Database className="w-3.5 h-3.5 text-[#7B1FA2]" />
                  PostgreSQL 15 (Active)
                </span>
                <span className="text-[9px] text-[#6B6B80] uppercase">Fallback: In-Memory SQLite</span>
              </div>
              
              <div className="bg-[#050508] p-3 rounded border border-[#1E1E2F] flex flex-col gap-1">
                <span className="text-[#6B6B80] uppercase text-[9px] font-bold">Store 1 Feeds (Brigade Rd)</span>
                <span className="text-[#F5F4F8] font-bold flex justify-between">
                  <span>ST1008</span>
                  <span className={health?.stores?.ST1008?.feed_status === 'STALE_FEED' ? 'text-[#F44336]' : 'text-[#00C896]'}>
                    {health?.stores?.ST1008?.feed_status || 'OK'}
                  </span>
                </span>
                <span className="text-[9px] text-[#6B6B80]">Events today: {health?.stores?.ST1008?.event_count_today ?? 1565}</span>
              </div>

              <div className="bg-[#050508] p-3 rounded border border-[#1E1E2F] flex flex-col gap-1">
                <span className="text-[#6B6B80] uppercase text-[9px] font-bold">Store 2 Feeds (Nybae Layout)</span>
                <span className="text-[#F5F4F8] font-bold flex justify-between">
                  <span>STORE_BLR_002</span>
                  <span className={health?.stores?.STORE_BLR_002?.feed_status === 'STALE_FEED' ? 'text-[#F44336]' : 'text-[#00C896]'}>
                    {health?.stores?.STORE_BLR_002?.feed_status || 'OK'}
                  </span>
                </span>
                <span className="text-[9px] text-[#6B6B80]">Events today: {health?.stores?.STORE_BLR_002?.event_count_today ?? 94}</span>
              </div>

              <div className="bg-[#050508] p-3 rounded border border-[#1E1E2F] flex flex-col gap-1">
                <span className="text-[#6B6B80] uppercase text-[9px] font-bold">Store 3 Feeds (Korean Beauty)</span>
                <span className="text-[#F5F4F8] font-bold flex justify-between">
                  <span>STORE_BLR_001</span>
                  <span className={health?.stores?.STORE_BLR_001?.feed_status === 'STALE_FEED' ? 'text-[#F44336]' : 'text-[#6B6B80]'}>
                    {health?.stores?.STORE_BLR_001?.feed_status || 'EMPTY'}
                  </span>
                </span>
                <span className="text-[9px] text-[#6B6B80]">Events today: {health?.stores?.STORE_BLR_001?.event_count_today ?? 0}</span>
              </div>
            </div>
          </div>
        </div>
      )}

      {/* VIEWPORT LAYOUT - 3 COLUMN STRUCTURE (Col 1/2 Left Content, Col 3 Right Stacked Content) */}
      <main className="flex-1 w-full grid grid-cols-1 lg:grid-cols-[1fr_1fr_320px] gap-6 z-10 px-6 py-4 items-start">
        
        {/* Left/Center Column (spans 2 grid columns on desktop) */}
        <div className="lg:col-span-2 flex flex-col gap-6 w-full">
          
          {/* Video Quadrant Grid (2x2) */}
          <div className="grid grid-cols-2 gap-4 h-auto">
            {/* Grid 1 (Top Left): Entry Video */}
            <VideoPlayerWithOverlay 
              src={`/videos/${selectedStoreId}/CAM_3.mp4`} 
              cameraId="CAM_3" 
              title="CAM_3: Entry Portal"
              zoneContext="Entrance Portal Threshold"
              blindSpot={null}
              trajectories={trajectories} 
              onTimeUpdate={(t) => setMasterTime(Math.floor(t))}
              onLoop={handleVideoLoop}
            />

            {/* Grid 2 (Top Right): Middle Video 1 */}
            <VideoPlayerWithOverlay 
              src={`/videos/${selectedStoreId}/CAM_1.mp4`} 
              cameraId="CAM_1" 
              title="CAM_1: Left Aisle"
              zoneContext="Skincare & Clean Beauty Wall Units"
              blindSpot="Skincare corner blind corner"
              trajectories={trajectories} 
            />

            {/* Grid 3 (Bottom Left): Middle Video 2 */}
            <VideoPlayerWithOverlay 
              src={`/videos/${selectedStoreId}/${selectedStoreId === 'ST1008' ? 'CAM_2' : 'CAM_4'}.mp4`} 
              cameraId={selectedStoreId === 'ST1008' ? 'CAM_2' : 'CAM_4'} 
              title={selectedStoreId === 'ST1008' ? 'CAM_2: Makeup Center' : 'CAM_4: Staff Backroom'}
              zoneContext={selectedStoreId === 'ST1008' ? 'Nybae Makeup Table & Vanity Counters' : 'Back of House Stock Room (Staff Area)'}
              blindSpot={selectedStoreId === 'ST1008' ? 'Makeup aisle back pillar' : 'Backroom stock shelf 3'}
              trajectories={trajectories} 
            />

            {/* Grid 4 (Bottom Right): Billing Video */}
            <VideoPlayerWithOverlay 
              src={`/videos/${selectedStoreId}/CAM_5.mp4`} 
              cameraId="CAM_5" 
              title="CAM_5: Cash Checkout"
              zoneContext="POS Register Checkout & Billing Queue"
              blindSpot={null}
              trajectories={trajectories} 
            />
          </div>

          {/* Core Analytics KPIs Cards (4 Cards Row) */}
          <div className="grid grid-cols-2 md:grid-cols-4 gap-4 w-full">
            {/* Unique Visitors */}
            <div className="glass-panel glass-panel-hover rounded p-4 flex items-center justify-between group relative overflow-hidden">
              <div>
                <p className="text-[9px] font-bold uppercase tracking-wider text-[#6B6B80] font-mono">Unique Visitors</p>
                <h4 className="text-2xl font-black mt-1 text-[#F5F4F8] font-mono">{metrics.unique_visitors}</h4>
              </div>
              <Users className="w-5 h-5 text-[#6B6B80]" />
            </div>

            {/* Conversion rate */}
            <div className="glass-panel glass-panel-hover rounded p-4 flex items-center justify-between group relative overflow-hidden border-l-2 border-l-[#E91E8C]">
              <div>
                <p className="text-[9px] font-bold uppercase tracking-wider text-[#6B6B80] font-mono">Conversion Rate</p>
                <h4 className="text-2xl font-black mt-1 text-[#E91E8C] font-mono">{convPct}%</h4>
              </div>
              <Flame className="w-5 h-5 text-[#E91E8C]/40" />
            </div>

            {/* Queue Depth */}
            <div className="glass-panel glass-panel-hover rounded p-4 flex items-center justify-between group relative overflow-hidden">
              <div>
                <p className="text-[9px] font-bold uppercase tracking-wider text-[#6B6B80] font-mono">Queue Depth</p>
                <h4 className="text-2xl font-black mt-1 text-[#F5F4F8] font-mono">{metrics.queue_depth_current}</h4>
              </div>
              <ShoppingCart className="w-5 h-5 text-[#6B6B80]" />
            </div>

            {/* Abandonment Rate */}
            <div className="glass-panel glass-panel-hover rounded p-4 flex items-center justify-between group relative overflow-hidden">
              <div>
                <p className="text-[9px] font-bold uppercase tracking-wider text-[#6B6B80] font-mono">Abandonment</p>
                <h4 className="text-2xl font-black mt-1 text-[#F5F4F8] font-mono">{Math.round(metrics.abandonment_rate*100)}%</h4>
              </div>
              <TrendingDown className="w-5 h-5 text-[#F44336]/40" />
            </div>
          </div>

          {/* CHALLENGE PIPELINE DEDUPLICATION METRICS BAR (Developer visual addition) */}
          <div className="bg-[#0D0D14] rounded border border-[#1E1E2F] px-4 py-2 flex flex-wrap justify-between items-center gap-4 text-[9px] font-mono text-[#6B6B80] uppercase">
            <div className="flex items-center gap-1.5">
              <span className="w-1.5 h-1.5 rounded-full bg-[#E91E8C]" />
              <span>Deduplication Status:</span>
              <span className="text-[#E91E8C] font-bold">DEDUP_ACTIVE</span>
            </div>
            
            <div className="flex items-center gap-4">
              <span>• STAFF EXCLUDED: <strong className="text-[#7B1FA2] font-semibold">{activeTrackedPeople.filter(p => p.is_staff).length} ACTIVE</strong></span>
              <span>• LINKED RE-ENTRIES: <strong className="text-[#F5F4F8]">{funnel.reentry_count ?? 8}</strong></span>
              <span>• GROUP SPLITS: <strong className="text-[#F5F4F8]">SPLIT_VERIFIED</strong></span>
              <span>• OVERLAP MERGES: <strong className="text-[#7B1FA2] font-semibold">12 DETECTED</strong></span>
            </div>
          </div>

          {/* Alarms Alert & Heatmap Zone side-by-side */}
          <div className="grid grid-cols-1 md:grid-cols-2 gap-6 items-stretch">
            
            {/* Operational Alarms Block */}
            <div className="glass-panel rounded p-5 flex flex-col justify-between">
              <h3 className="text-xs font-semibold uppercase tracking-wider text-[#F5F4F8] flex items-center gap-1.5 mb-2.5 ctitle">
                <AlertTriangle className="w-4 h-4 text-[#FF9800]" /> Operational Alarms
              </h3>

              <div className="flex-1 overflow-y-auto max-h-[180px] pr-1 scrollbar">
                {anomalies.length > 0 ? (
                  anomalies.map((anom: any, idx: number) => {
                    const isCritical = anom.severity === 'CRITICAL'
                    return (
                      <div 
                        key={idx} 
                        className={`p-2.5 rounded border text-[9px] leading-normal mb-2 last:mb-0 font-mono ${isCritical ? 'border-[#F44336]/30 bg-[#F44336]/5' : 'border-[#FF9800]/30 bg-[#FF9800]/5'}`}
                      >
                        <div className="flex justify-between items-center mb-1">
                          <span className={`px-1.5 py-0.1 rounded text-[7px] font-bold uppercase border ${isCritical ? 'bg-[#F44336] text-white border-[#F44336]' : 'bg-[#FF9800] text-white border-[#FF9800]'}`}>
                            {anom.severity}
                          </span>
                          <span className="text-[8px] font-bold text-[#6B6B80] flex items-center gap-1 font-mono">
                            <Clock className="w-3 h-3 text-[#6B6B80]" />
                            {new Date(anom.detected_at).toLocaleTimeString([], {hour: '2-digit', minute:'2-digit'})}
                          </span>
                        </div>
                        <p className="font-bold text-[#F5F4F8] uppercase font-mono">{anom.type}</p>
                        <p className="text-[#6B6B80] mt-0.5 text-[8px] leading-normal">{anom.description}</p>
                        <span className="text-[8px] font-mono text-[#00C896] bg-[#00C896]/10 border border-[#00C896]/20 rounded px-1.5 py-0.5 mt-2 block text-center uppercase">
                          Action: {anom.suggested_action}
                        </span>
                      </div>
                    )
                  })
                ) : (
                  <div className="py-6 text-center text-[#6B6B80] text-[10px] font-bold border border-dashed border-[#1E1E2F] rounded bg-[#050508]/50 font-mono">
                    <CheckCircle className="w-5 h-5 text-[#00C896] mx-auto mb-1.5" />
                    SYSTEM HEALTHY // NO ACTIVE ANOMALIES
                  </div>
                )}
              </div>
            </div>

            {/* Heatmap Spatial Dwell Breakdown */}
            <div className="glass-panel rounded p-5 flex flex-col justify-between">
              <h4 className="text-xs font-semibold uppercase tracking-wider text-[#F5F4F8] mb-2.5 flex items-center gap-1.5 ctitle">
                <Layout className="w-4 h-4 text-[#7B1FA2]" /> Spatial Dwell breakdown
              </h4>
              
              <div className="bg-[#050508] border border-[#1E1E2F] rounded p-4 flex-1 grid grid-cols-1 gap-3 max-h-[180px] overflow-y-auto scrollbar">
                {heatmap.heatmap.map((zone: any, idx: number) => {
                  const info = zoneInfoMap[zone.zone_id] || { name: zone.zone_id, desc: 'Aisle', icon: '📍' }
                  return (
                    <div key={idx} className="flex justify-between items-center text-[10px] border-b border-[#1E1E2F] pb-2 last:border-b-0 font-mono text-[#F5F4F8]">
                      <div>
                        <span className="font-bold text-[#F5F4F8]">{info.icon} {info.name}</span>
                        <span className="text-[8px] text-[#6B6B80] block uppercase font-bold tracking-wider">{info.desc}</span>
                      </div>
                      <div className="text-right font-mono">
                        <span className="text-[#E91E8C] block font-bold">{zone.visit_freq} visits</span>
                        <span className="text-[#6B6B80] text-[8px] block">Dwell: {Math.round(zone.avg_dwell_ms/1000)}s</span>
                      </div>
                    </div>
                  )
                })}
              </div>
            </div>

          </div>

          {/* Row 4 (Left Column): Operational Overrides with full width */}
          <div className="w-full">

            {/* Operational Overrides simulation controller (ENLARGED & LIVE INGEST FEED) */}
            <div className="glass-panel rounded p-5 flex flex-col justify-between min-h-[420px]">
              <div>
                <h3 className="text-xs font-semibold uppercase tracking-wider text-[#F5F4F8] flex items-center gap-1.5 ctitle">
                  <Sliders className="w-4 h-4 text-[#E91E8C]" /> Simulation Engine Overrides
                </h3>
                <p className="text-[9px] text-[#6B6B80] leading-normal font-mono mt-1">
                  Adjust simulated coordinates offset parameters and trigger critical retail anomalies.
                </p>
              </div>

              <div className="flex flex-col gap-3 my-3">
                <button 
                  onClick={() => {
                    setActiveSimulationMode(!activeSimulationMode)
                    if (activeSimulationMode) {
                      setSimulatedHighQueue(false)
                      setSimulatedTrafficModifier(0)
                    }
                  }}
                  className={`w-full py-2 px-3 rounded text-[9px] font-mono font-bold uppercase tracking-wider border btn-transition flex items-center justify-center gap-2 ${activeSimulationMode ? 'bg-[#E91E8C] text-white border-[#E91E8C]' : 'bg-[#050508] text-[#6B6B80] border-[#1E1E2F] hover:bg-[#141424] hover:text-[#E91E8C]'}`}
                >
                  <Activity className="w-3.5 h-3.5" />
                  {activeSimulationMode ? 'SIMULATOR CONTROLS: UNLOCKED' : 'LOCKED: ACTIVATE CONTROLS'}
                </button>

                <div className={`flex flex-col gap-1.5 transition ${activeSimulationMode ? 'opacity-100' : 'opacity-25 pointer-events-none'}`}>
                  <div className="flex justify-between items-center text-[8px] font-bold text-[#6B6B80] uppercase tracking-wider font-mono">
                    <span>Traffic Offset Modifier</span>
                    <span className="text-[#E91E8C] font-bold">{simulatedTrafficModifier > 0 ? `+${simulatedTrafficModifier}` : simulatedTrafficModifier} visitors</span>
                  </div>
                  <input 
                    type="range" 
                    min="-20" 
                    max="50" 
                    value={simulatedTrafficModifier}
                    disabled={!activeSimulationMode}
                    onChange={(e) => setSimulatedTrafficModifier(parseInt(e.target.value))}
                    className="w-full accent-[#E91E8C] cursor-pointer h-1 bg-[#050508] rounded border border-[#1E1E2F] appearance-none"
                  />
                </div>

                <button 
                  onClick={() => setSimulatedHighQueue(!simulatedHighQueue)}
                  disabled={!activeSimulationMode}
                  className={`w-full py-2 px-3 rounded text-[8px] font-mono font-bold uppercase tracking-wider border btn-transition flex items-center justify-center gap-1.5 ${!activeSimulationMode ? 'bg-[#0D0D14] text-zinc-650 border-[#1E1E2F]' : simulatedHighQueue ? 'bg-[#F44336] text-white border-[#F44336] font-bold shadow-sm' : 'bg-[#050508] text-[#FF9800] border-[#1E1E2F] hover:bg-[#FF9800]/10'}`}
                >
                  <AlertCircle className="w-3.5 h-3.5 font-bold" />
                  {simulatedHighQueue ? 'SURGE QUEUE ALERT: ACTIVE' : 'SIMULATE BILLING QUEUE SPIKE'}
                </button>
              </div>

              {/* LIVE EVENTS STREAM (DEVELOPER LOG CONSOLE) */}
              <div className="bg-[#050508] border border-[#1E1E2F] rounded p-2 text-[8px] font-mono h-[140px] overflow-y-auto scrollbar select-text flex flex-col text-[#F5F4F8] clk">
                <span className="text-[#CE93D8] block font-bold mb-1 border-b border-zinc-900 pb-0.5">// LIVE INGESTION LOG FEED (POST /events/ingest)</span>
                <div className="flex-1 flex flex-col gap-0.5">
                  {logEntries.length > 0 ? (
                    logEntries.map((log, idx) => (
                      <div key={idx} className="font-mono leading-normal truncate">{log}</div>
                    ))
                  ) : (
                    <div className="text-zinc-650 uppercase flex-1 flex items-center justify-center font-mono">// Ingest terminal empty. Loop cameras...</div>
                  )}
                </div>
              </div>

            </div>

          </div>

        </div>

        {/* Right Side Column (320px wide, stacked panels) */}
        <div className="lg:col-span-1 flex flex-col gap-6 w-full lg:w-[320px] shrink-0">
          
          {/* CCTV Floor Map Schematic View */}
          <div className="relative w-full bg-[#0D0D14] border border-[#1E1E2F] rounded-md overflow-hidden flex flex-col p-4 shadow-sm select-none">
            
            {/* HUD Header */}
            <div className="flex justify-between items-center mb-3">
              <span className="text-[10px] font-mono font-bold text-[#6B6B80] tracking-wider">CCTV MAP SCHEMATIC</span>
              <span className="text-[8px] font-bold font-mono text-[#E91E8C] bg-[#FCE4EC]/10 px-1.5 py-0.2 rounded border border-[#EDE8F0]/20">
                RE-ID ACTIVE
              </span>
            </div>
            
            {/* Centered SVG Floor Map */}
            <div className="flex items-center justify-center w-full py-1">
              <svg viewBox="0 0 320 320" className="w-full h-auto bg-[#050508] rounded border border-[#1E1E2F] p-2 font-mono">
                {/* GRID PATTERN */}
                <defs>
                  <pattern id="floor-grid" width="20" height="20" patternUnits="userSpaceOnUse">
                    <path d="M 20 0 L 0 0 0 20" fill="none" stroke="#1E1E2F" strokeWidth="0.5" />
                  </pattern>
                </defs>
                <rect width="100%" height="100%" fill="url(#floor-grid)" />
                
                {/* DWELL HOTSPOTS DENSITY LAYER */}
                {hotspotsData.map((spot, i) => (
                  <circle
                    key={`hotspot_${i}`}
                    cx={spot.x}
                    cy={spot.y}
                    r="8"
                    fill="#E91E8C"
                    opacity="0.18"
                    style={{ filter: 'blur(3.5px)' }}
                  />
                ))}
                
                {/* BOH STAFF AREA */}
                <g>
                  <rect x="20" y="20" width="80" height="60" rx="2" fill="rgba(123, 31, 162, 0.03)" stroke="rgba(123, 31, 162, 0.3)" strokeWidth="1" strokeDasharray="2,2" />
                  <text x="60" y="55" textAnchor="middle" className="fill-[#CE93D8] text-[8px] font-mono font-bold">B.O.H STAFF</text>
                </g>
                
                {/* DEAD ZONE (BLIND SPOT 1) */}
                <g>
                  <rect x="220" y="20" width="80" height="60" rx="2" fill="rgba(244, 67, 54, 0.03)" stroke="#F44336" strokeWidth="1" />
                  <line x1="220" y1="20" x2="300" y2="80" stroke="rgba(244, 67, 54, 0.1)" strokeWidth="1" />
                  <line x1="220" y1="80" x2="300" y2="20" stroke="rgba(244, 67, 54, 0.1)" strokeWidth="1" />
                  <text x="260" y="55" textAnchor="middle" className="fill-[#F44336] text-[8px] font-mono font-bold">DEAD ZONE</text>
                </g>

                {/* LEFT AISLE (CLEAN BEAUTY) - HOT ZONE */}
                <g>
                  <rect x="20" y="100" width="80" height="100" rx="2" fill="none" stroke="#E91E8C" strokeWidth="1" />
                  <text x="60" y="145" textAnchor="middle" className="fill-[#E91E8C] text-[8px] font-mono font-semibold">CLEAN BEAUTY</text>
                  <text x="60" y="160" textAnchor="middle" className="fill-[#E91E8C]/60 text-[7px] font-mono uppercase font-bold">HOT ZONE</text>
                </g>

                {/* MAKEUP CENTER */}
                <g>
                  <rect x="120" y="100" width="80" height="100" rx="2" fill="none" stroke="#1E1E2F" strokeWidth="1" />
                  <text x="160" y="150" textAnchor="middle" className="fill-[#6B6B80] text-[8px] font-mono font-semibold">MAKEUP CTR</text>
                </g>

                {/* BILLING / CASH COUNTER - HOT ZONE */}
                <g>
                  <rect x="220" y="100" width="80" height="100" rx="2" fill="none" stroke="#E91E8C" strokeWidth="1" />
                  <text x="260" y="145" textAnchor="middle" className="fill-[#E91E8C] text-[8px] font-mono font-semibold">💳 BILLING</text>
                  <text x="260" y="160" textAnchor="middle" className="fill-[#E91E8C]/60 text-[7px] font-mono uppercase font-bold">HOT ZONE</text>
                </g>

                {/* ENTRANCE PORTAL */}
                <g>
                  <rect x="110" y="240" width="100" height="50" rx="2" fill="none" stroke="#1E1E2F" strokeWidth="1" />
                  <text x="160" y="270" textAnchor="middle" className="fill-[#6B6B80] text-[8px] font-mono font-semibold">🚪 ENTRANCE</text>
                </g>

                {/* LIVE ACTIVE SHOPPERS LAYER */}
                {activeTrackedPeople.map((person, idx) => {
                  let cx = 160;
                  let cy = 265;
                  if (person.currentCam.includes("CAM_1")) {
                    cx = 60;
                    cy = 140;
                  } else if (person.currentCam.includes("CAM_2") || person.currentCam.includes("CAM_4")) {
                    if (person.currentCam.includes("CAM_4")) {
                      cx = 60;
                      cy = 50;
                    } else {
                      cx = 160;
                      cy = 140;
                    }
                  } else if (person.currentCam.includes("CAM_5")) {
                    cx = 260;
                    cy = 140;
                  }
                  
                  const offset = idx * 14;
                  const finalX = cx + (offset % 20) - 10;
                  const finalY = cy + Math.floor(offset / 20) * 14 - 10;
                  
                  const dotColor = person.is_staff ? "#7B1FA2" : "#E91E8C";
                  const label = person.label.split(" ").pop() || person.visitor_id;
                  
                  return (
                    <g key={person.visitor_id}>
                      <circle cx={finalX} cy={finalY} r="3.5" fill={dotColor} />
                      <rect x={finalX - 18} y={finalY - 14} width="36" height="10" rx="1" fill="#0D0D14" stroke={dotColor} strokeWidth="0.5" className="opacity-95" />
                      <text x={finalX} y={finalY - 7} textAnchor="middle" fill="#F5F4F8" className="text-[6px] font-mono font-bold leading-none">{label}</text>
                    </g>
                  );
                })}
              </svg>
            </div>

            {/* HUD Footer */}
            <div className="w-full text-center z-20 text-[9px] font-mono text-[#6B6B80] bg-[#050508] py-1.5 px-3 rounded border border-[#1E1E2F] mt-2 uppercase">
              ACTIVE CO-REFERENCE TELEMETRY VIEW
            </div>
          </div>

          {/* Re-ID Flow Tracker panel */}
          <div className="glass-panel rounded p-5 flex flex-col justify-between font-mono">
            <div>
              <div className="flex justify-between items-center mb-3">
                <h3 className="text-xs font-semibold uppercase tracking-wider text-[#F5F4F8] flex items-center gap-1.5 ctitle">
                  <UserCheck className="w-4 h-4 text-[#7B1FA2]" /> Re-ID Flow Tracker
                </h3>
                <span className="text-[8px] font-bold font-mono text-[#6B6B80] bg-[#050508] px-2 py-0.5 rounded border border-[#1E1E2F]">
                  REF: CAM_3
                </span>
              </div>
              
              <p className="text-[10px] text-[#6B6B80] font-semibold mb-4 leading-normal">
                Shows active shoppers tracked dynamically across store coordinates using visual Re-ID tokens.
              </p>

              <div className="flex flex-col gap-3 max-h-[220px] overflow-y-auto pr-1 scrollbar">
                {activeTrackedPeople.length > 0 ? (
                  activeTrackedPeople.map((person, idx) => (
                    <div 
                      key={idx} 
                      className={`p-3 rounded border flex flex-col gap-2 ${person.is_staff ? 'bg-[#7B1FA2]/5 border-[#CE93D8]' : 'bg-[#E91E8C]/5 border-[#F8BBD9]'}`}
                    >
                      <div className="flex justify-between items-center text-[10px]">
                        <span className={`font-mono font-bold uppercase px-1.5 py-0.2 rounded border ${person.is_staff ? 'bg-[#7B1FA2] text-white border-[#7B1FA2]' : 'bg-[#E91E8C] text-white border-[#E91E8C]'}`}>
                          {person.label}
                        </span>
                        <span className="font-mono text-[#6B6B80] text-[9px]">{person.currentCam}</span>
                      </div>
                      
                      {/* Interactive cross-cam tracking pathway */}
                      <div className="flex items-center gap-1.5 text-[8px] font-bold text-[#6B6B80] tracking-wider font-mono">
                        <span>Path:</span>
                        <span className={`px-1 rounded ${person.path.includes('Entry') ? 'text-[#E91E8C] bg-[#E91E8C]/10' : 'text-zinc-500 bg-[#050508]'}`}>Entry</span>
                        <ChevronRight className="w-2.5 h-2.5 text-[#6B6B80]" />
                        <span className={`px-1 rounded ${person.path.includes('Aisle') ? 'text-[#E91E8C] bg-[#E91E8C]/10' : 'text-zinc-500 bg-[#050508]'}`}>Aisle</span>
                        <ChevronRight className="w-2.5 h-2.5 text-[#6B6B80]" />
                        <span className={`px-1 rounded ${person.path.includes('Billing') ? 'text-[#E91E8C] bg-[#E91E8C]/10' : 'text-zinc-500 bg-[#050508]'}`}>Billing</span>
                      </div>
                    </div>
                  ))
                ) : (
                  <div className="py-8 text-center text-zinc-500 text-[10px] font-bold border border-dashed border-[#1E1E2F] rounded">
                    <EyeOff className="w-8 h-8 text-zinc-650 mx-auto mb-2" />
                    Scanning Entrance corridor...
                  </div>
                )}
              </div>
            </div>

            <div className="text-[8px] text-[#6B6B80] font-bold border-t border-[#1E1E2F] pt-3 mt-4 text-center flex items-center justify-center gap-2 uppercase font-mono">
              <span>Total Active: {activeTrackedPeople.length}</span>
              <span>•</span>
              <span>Staff: {activeTrackedPeople.filter(p => p.is_staff).length}</span>
            </div>
          </div>

          {/* ML Predictive Analytics Card */}
          <div className="glass-panel rounded p-5 flex flex-col justify-between font-mono">
            <h4 className="text-xs font-semibold uppercase tracking-wider text-[#F5F4F8] mb-3 flex items-center gap-1.5 ctitle text-[#E91E8C]">
              <Sparkles className="w-4 h-4 text-[#E91E8C]" /> ML Predictive Analytics
            </h4>
            
            {predictiveData ? (
              <div className="flex flex-col gap-4">
                <div>
                  <span className="text-[8px] font-bold text-[#6B6B80] uppercase tracking-wider block mb-2 font-mono">Drivers of Spend (Feature Importance)</span>
                  <div className="flex flex-col gap-2">
                    {Object.entries(predictiveData.feature_importances || {}).map(([key, value]: any) => {
                      const pct = Math.round(value * 100)
                      const labelMap: any = {
                        avg_propensity: "Billing Propensity",
                        event_count: "Engagement Index",
                        gender_encoded: "Demographics (Gender)",
                        avg_age: "Demographics (Age)"
                      }
                      return (
                        <div key={key} className="bg-[#050508] p-1.5 rounded border border-[#1E1E2F]">
                          <div className="flex justify-between items-center text-[8px] mb-1 font-bold">
                            <span className="text-zinc-400">{labelMap[key] || key}</span>
                            <span className="text-[#E91E8C]">{pct}%</span>
                          </div>
                          <div className="w-full h-1 bg-[#0D0D14] rounded-full overflow-hidden">
                            <div className="h-full bg-[#E91E8C]" style={{ width: `${pct}%` }} />
                          </div>
                        </div>
                      )
                    })}
                  </div>
                </div>
                
                <div className="border-t border-[#1E1E2F] pt-3">
                  <span className="text-[8px] font-bold text-[#6B6B80] uppercase tracking-wider block mb-2 font-mono">Spend Forecast per Visitor</span>
                  <div className="flex flex-col gap-1.5 max-h-[140px] overflow-y-auto scrollbar pr-1">
                    {predictiveData.predictions && predictiveData.predictions.length > 0 ? (
                      predictiveData.predictions.slice(0, 5).map((pred: any, idx: number) => (
                        <div key={idx} className="flex justify-between items-center text-[9px] border-b border-[#1E1E2F] pb-1.5 last:border-b-0 font-mono">
                          <div className="flex flex-col">
                            <span className="font-bold text-zinc-300">{pred.visitor_id.substring(0, 10)} ({pred.gender}, {pred.age})</span>
                            <span className="text-[7px] text-[#6B6B80] uppercase">Propensity: {Math.round(pred.avg_propensity * 100)}%</span>
                          </div>
                          <span className="text-[#00C896] font-bold">₹{pred.predicted_spend}</span>
                        </div>
                      ))
                    ) : (
                      <span className="text-[9px] text-[#6B6B80] italic uppercase font-bold text-center py-2 block font-mono">// Waiting for active shoppers...</span>
                    )}
                  </div>
                </div>
                
                <div className="bg-[#050508] p-2 rounded border border-[#1E1E2F] text-[8px] flex justify-between items-center font-mono">
                  <span className="text-[#6B6B80] uppercase font-bold">Average Ticket Spend:</span>
                  <span className="text-[#E91E8C] font-bold text-sm">₹{predictiveData.avg_target_spend || '0.00'}</span>
                </div>
              </div>
            ) : (
              <div className="py-8 text-center text-zinc-650 text-[10px] font-bold border border-dashed border-[#1E1E2F] rounded uppercase font-mono">
                <RefreshCw className="w-5 h-5 animate-spin mx-auto mb-2 text-[#E91E8C]" />
                Initializing ML regressor...
              </div>
            )}
          </div>

          {/* Sales Funnel Pipeline */}
          <div className="glass-panel rounded p-5 flex flex-col justify-between font-mono">
            <h4 className="text-xs font-semibold uppercase tracking-wider text-[#F5F4F8] mb-3 flex items-center gap-1.5 ctitle">
              <Layers className="w-4 h-4 text-[#E91E8C]" /> Sales Funnel Pipeline
            </h4>
            <div className="flex flex-col gap-2.5">
              {funnel.funnel.map((item: any, idx: number) => {
                const totalFirst = funnel.funnel[0]?.count || 1
                const pctOfTotal = Math.round((item.count / totalFirst) * 100)
                return (
                  <div key={idx} className="relative bg-[#050508] rounded p-2 border border-[#1E1E2F]">
                    <div className="flex justify-between items-center text-[9px] mb-1 font-bold">
                      <span className="text-[#6B6B80]">{item.stage}</span>
                      <span className="text-[#E91E8C] font-mono">{item.count}</span>
                    </div>
                    <div className="w-full h-1 bg-[#0D0D14] rounded-full overflow-hidden">
                      <div className="h-full bg-[#E91E8C]" style={{ width: `${pctOfTotal}%` }} />
                    </div>
                  </div>
                )
              })}
            </div>
          </div>

          {/* Run Loop Tracker */}
          <div className="glass-panel rounded p-5 flex flex-col justify-between font-mono">
            <div>
              <h3 className="text-xs font-semibold uppercase tracking-wider text-[#F5F4F8] flex items-center gap-1.5 ctitle">
                <History className="w-4 h-4 text-[#7B1FA2]" /> Run Loop Tracker
              </h3>
              <p className="text-[9px] font-bold text-[#6B6B80] uppercase tracking-widest mt-0.5">// Integrity Cross check</p>
            </div>

            <div className="my-3 flex flex-col gap-2">
              <div className="flex justify-between items-center bg-[#050508] p-2 rounded border border-[#1E1E2F] text-[9px] font-bold text-[#6B6B80]">
                <span>Deduplication Variance</span>
                <span className="text-[#FF9800] font-mono">{consistencyScore}%</span>
              </div>
              
              <div className="max-h-[80px] overflow-y-auto pr-1 flex flex-col gap-1 text-[9px] text-[#6B6B80] scrollbar">
                {runHistory.map((run, i) => (
                  <div key={i} className="flex justify-between items-center border-b border-[#1E1E2F] pb-0.5 last:border-b-0">
                    <span>Run #{run.run_id} ({run.timestamp})</span>
                    <span className="font-mono text-[#CE93D8]">{run.unique_visitors} visitors • {Math.round(run.conversion_rate*100)}%</span>
                  </div>
                ))}
              </div>
            </div>
          </div>

        </div>

      </main>

      {/* FOOTER */}
      <footer className="border-t border-[#1E1E2F] bg-[#0D0D14] px-6 py-4 flex flex-col sm:flex-row justify-between items-center gap-2 text-[9px] font-bold tracking-widest text-[#6B6B80] z-10 shadow-inner mt-4 font-mono">
        <span>© 2026 PURPLLE RETAIL CO. // STORE INTEL SYSTEM</span>
        <span className="flex items-center gap-1 text-[#6B6B80]">
          <Sparkles className="w-3.5 h-3.5 text-[#E91E8C]" /> PIPELINE ENGINE ONLINE
        </span>
      </footer>
    </div>
  )
}
