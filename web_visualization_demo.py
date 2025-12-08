#!/usr/bin/env python3
"""
Web-based Emergency Vehicle Visualization Demo

This creates a simple web-based visualization that works on any system
without requiring GUI libraries or display configuration.
"""

import http.server
import socketserver
import threading
import webbrowser
import time
import json
import os

class AmbulanceWebVisualizer:
    def __init__(self):
        self.port = 8889
        self.intersections = [
            {"name": "Start", "x": 150, "signal_state": "green", "countdown": 30, "phase": "ns_green"},
            {"name": "Richmond Circle", "x": 350, "signal_state": "red", "countdown": 25, "phase": "ew_green"},
            {"name": "Brigade Road", "x": 550, "signal_state": "green", "countdown": 15, "phase": "ns_green"},
            {"name": "MG Road", "x": 750, "signal_state": "red", "countdown": 40, "phase": "ew_green"},
            {"name": "Hospital", "x": 950, "signal_state": "green", "countdown": 35, "phase": "ns_green"}
        ]
        self.ambulance_x = 80
        self.frame_count = 0
        self.running = True
        
    def create_html_page(self):
        """Create the HTML visualization page"""
        html_content = """<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>🚑 Emergency Vehicle Preemption System</title>
    <style>
        body {
            font-family: Arial, sans-serif;
            margin: 0;
            padding: 20px;
            background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
            color: white;
            min-height: 100vh;
        }
        
        .header {
            text-align: center;
            margin-bottom: 30px;
            padding: 20px;
            background: rgba(0,0,0,0.3);
            border-radius: 10px;
        }
        
        .header h1 {
            margin: 0 0 10px 0;
            font-size: 2.5em;
            text-shadow: 2px 2px 4px rgba(0,0,0,0.5);
        }
        
        .visualization-container {
            background: white;
            border-radius: 15px;
            padding: 30px;
            margin: 20px auto;
            max-width: 900px;
            box-shadow: 0 10px 30px rgba(0,0,0,0.3);
        }
        
        .road {
            position: relative;
            height: 100px;
            background: #555;
            border-radius: 10px;
            margin: 50px 0;
            border: 3px solid #333;
        }
        
        .road-line {
            position: absolute;
            top: 48px;
            left: 0;
            right: 0;
            height: 4px;
            background: repeating-linear-gradient(
                90deg,
                yellow 0px,
                yellow 20px,
                transparent 20px,
                transparent 40px
            );
        }
        
        .intersection {
            position: absolute;
            top: -30px;
            width: 60px;
            height: 60px;
            border-radius: 50%;
            border: 4px solid #333;
            display: flex;
            align-items: center;
            justify-content: center;
            font-weight: bold;
            color: white;
            font-size: 18px;
            transition: all 0.3s ease;
            box-shadow: 0 4px 10px rgba(0,0,0,0.3);
        }
        
        .intersection.red { background-color: #e74c3c; }
        .intersection.green { background-color: #27ae60; }
        .intersection.yellow { background-color: #f39c12; }
        
        .intersection-name {
            position: absolute;
            top: 80px;
            left: 50%;
            transform: translateX(-50%);
            font-weight: bold;
            color: #333;
            text-align: center;
            font-size: 14px;
            width: 100px;
        }
        
        .ambulance {
            position: absolute;
            top: 25px;
            width: 50px;
            height: 50px;
            background: #e74c3c;
            border-radius: 8px;
            display: flex;
            align-items: center;
            justify-content: center;
            font-size: 25px;
            transition: left 0.5s ease;
            box-shadow: 0 4px 15px rgba(231, 76, 60, 0.6);
            border: 3px solid white;
        }
        
        .ambulance.stopped {
            animation: pulse 1s infinite;
        }
        
        @keyframes pulse {
            0% { box-shadow: 0 4px 15px rgba(231, 76, 60, 0.6); }
            50% { box-shadow: 0 4px 25px rgba(231, 76, 60, 1); }
            100% { box-shadow: 0 4px 15px rgba(231, 76, 60, 0.6); }
        }
        
        .status-panel {
            display: flex;
            justify-content: space-between;
            margin-top: 30px;
            gap: 20px;
        }
        
        .status-box {
            flex: 1;
            padding: 15px;
            border-radius: 8px;
            text-align: center;
            font-weight: bold;
        }
        
        .status-info {
            background: #3498db;
            color: white;
        }
        
        .status-speed {
            background: #27ae60;
            color: white;
        }
        
        .status-speed.stopped {
            background: #e74c3c;
        }
        
        .controls {
            text-align: center;
            margin-top: 20px;
        }
        
        .control-btn {
            background: #667eea;
            color: white;
            border: none;
            padding: 12px 24px;
            border-radius: 6px;
            font-size: 16px;
            cursor: pointer;
            margin: 0 10px;
            transition: background 0.3s ease;
        }
        
        .control-btn:hover {
            background: #5a6edb;
        }
        
        .metrics {
            margin-top: 20px;
            padding: 15px;
            background: rgba(0,0,0,0.1);
            border-radius: 8px;
            color: #333;
        }
    </style>
</head>
<body>
    <div class="header">
        <h1>🚑 Emergency Vehicle Preemption System</h1>
        <p>Real-time Ambulance Movement & Traffic Signal Control Visualization</p>
        <p><strong>Bangalore Traffic Management Demo</strong></p>
    </div>
    
    <div class="visualization-container">
        <div class="road">
            <div class="road-line"></div>
            
            <!-- Ambulance -->
            <div id="ambulance" class="ambulance">🚑</div>
            
            <!-- Intersections will be generated here -->
        </div>
        
        <div class="status-panel">
            <div class="status-box status-info" id="status-info">
                🚑 Starting journey...
            </div>
            <div class="status-box status-speed" id="status-speed">
                Speed: Normal
            </div>
        </div>
        
        <div class="controls">
            <button class="control-btn" onclick="toggleSimulation()">⏯️ Pause/Resume</button>
            <button class="control-btn" onclick="resetSimulation()">🔄 Reset</button>
        </div>
        
        <div class="metrics">
            <h3>📊 Performance Metrics</h3>
            <div id="metrics-content">
                <p><strong>Intersections Preempted:</strong> <span id="preempted-count">0</span></p>
                <p><strong>Time Saved:</strong> <span id="time-saved">0</span> seconds</p>
                <p><strong>Current Status:</strong> <span id="current-status">En route</span></p>
            </div>
        </div>
    </div>

    <script>
        let simulationData = {};
        let isRunning = true;
        let preemptedCount = 0;
        let timeSaved = 0;
        
        function initializeIntersections() {
            const road = document.querySelector('.road');
            const intersections = [
                {name: "Start", x: 150, state: "green", countdown: 30},
                {name: "Richmond Circle", x: 350, state: "red", countdown: 25},
                {name: "Brigade Road", x: 550, state: "red", countdown: 15},
                {name: "MG Road", x: 750, state: "green", countdown: 40},
                {name: "Hospital", x: 950, state: "green", countdown: 35}
            ];
            
            intersections.forEach((intersection, i) => {
                const intersectionDiv = document.createElement('div');
                intersectionDiv.className = `intersection ${intersection.state}`;
                intersectionDiv.id = `intersection-${i}`;
                intersectionDiv.style.left = `${intersection.x}px`;
                intersectionDiv.textContent = intersection.countdown;
                road.appendChild(intersectionDiv);
                
                const nameDiv = document.createElement('div');
                nameDiv.className = 'intersection-name';
                nameDiv.style.left = `${intersection.x}px`;
                nameDiv.textContent = intersection.name;
                road.appendChild(nameDiv);
            });
        }
        
        function updateSimulation() {
            fetch('/api/update')
                .then(response => response.json())
                .then(data => {
                    if (!isRunning) return;
                    
                    // Update ambulance position
                    const ambulance = document.getElementById('ambulance');
                    ambulance.style.left = `${data.ambulance_x}px`;
                    
                    if (data.ambulance_stopped) {
                        ambulance.classList.add('stopped');
                    } else {
                        ambulance.classList.remove('stopped');
                    }
                    
                    // Update intersections
                    data.intersections.forEach((intersection, i) => {
                        const intersectionElement = document.getElementById(`intersection-${i}`);
                        intersectionElement.className = `intersection ${intersection.signal_state}`;
                        intersectionElement.textContent = intersection.countdown;
                    });
                    
                    // Update status
                    document.getElementById('status-info').textContent = data.status;
                    
                    const speedElement = document.getElementById('status-speed');
                    if (data.ambulance_stopped) {
                        speedElement.textContent = 'Speed: STOPPED';
                        speedElement.className = 'status-box status-speed stopped';
                    } else {
                        speedElement.textContent = 'Speed: Normal';
                        speedElement.className = 'status-box status-speed';
                    }
                    
                    // Update metrics
                    if (data.preemption_activated) {
                        preemptedCount++;
                        timeSaved += 15; // Estimate 15 seconds saved per preemption
                    }
                    
                    document.getElementById('preempted-count').textContent = preemptedCount;
                    document.getElementById('time-saved').textContent = timeSaved;
                    document.getElementById('current-status').textContent = data.current_status;
                    
                    // Check if reached hospital
                    if (data.ambulance_x >= 950) {
                        document.getElementById('status-info').textContent = '🏥 Mission Complete!';
                        document.getElementById('current-status').textContent = 'Arrived at Hospital';
                        return;
                    }
                })
                .catch(error => {
                    console.log('Simulation ended or error:', error);
                });
        }
        
        function toggleSimulation() {
            isRunning = !isRunning;
            if (isRunning) {
                setInterval(updateSimulation, 1000);
            }
        }
        
        function resetSimulation() {
            fetch('/api/reset')
                .then(() => {
                    preemptedCount = 0;
                    timeSaved = 0;
                    location.reload();
                });
        }
        
        // Initialize
        initializeIntersections();
        
        // Start simulation updates
        setInterval(updateSimulation, 1000);
        
    </script>
</body>
</html>"""
        return html_content
    
    def get_simulation_state(self):
        """Get current simulation state"""
        # Update intersection countdowns and signal states with proper 2-phase logic
        for i, intersection in enumerate(self.intersections):
            intersection["countdown"] -= 1
            
            if intersection["countdown"] <= 0:
                # Switch phases - alternate between north-south and east-west
                if intersection["phase"] == "ns_green":
                    intersection["phase"] = "ew_green"
                    # For ambulance route (east-west), this means green for ambulance
                    intersection["signal_state"] = "green"
                    intersection["countdown"] = 25
                else:
                    intersection["phase"] = "ns_green" 
                    # For ambulance route (east-west), this means red for ambulance
                    intersection["signal_state"] = "red" 
                    intersection["countdown"] = 30
        
        # PROACTIVE Emergency preemption logic - clear path BEFORE ambulance arrives
        ambulance_stopped = False
        status = "🚑 Moving normally"
        current_status = "En route"
        preemption_activated = False
        
        # Check for approaching intersections and trigger preemption proactively
        for intersection in self.intersections:
            distance = abs(self.ambulance_x - intersection["x"])
            if distance < 80 and self.ambulance_x < intersection["x"]:  # Ambulance approaching from east
                # Calculate ETA based on current speed (3px per frame)
                eta_frames = distance / 3
                
                # PROACTIVE PREEMPTION: Clear the path BEFORE ambulance arrives
                if intersection["phase"] == "ns_green":  # North-south is green, need to switch immediately
                    # Switch to east-west green NOW to clear path
                    intersection["phase"] = "ew_green"  
                    intersection["signal_state"] = "green"
                    intersection["countdown"] = max(25, int(eta_frames + 10))  # Ensure enough time for passage
                    status = f"✅ Emergency Preemption activated at {intersection['name']} - Path cleared in advance"
                    preemption_activated = True
                    
                elif intersection["phase"] == "ew_green":
                    # Already green, but extend time to ensure safe passage
                    if intersection["countdown"] < eta_frames + 5:
                        intersection["countdown"] = max(intersection["countdown"], int(eta_frames + 10))
                        status = f"⏰ Extended green time at {intersection['name']} for ambulance passage"
                        preemption_activated = True
                    # Show green for ambulance direction
                    intersection["signal_state"] = "green"
                
                break  # Only process the first approaching intersection
        
        if not ambulance_stopped and self.ambulance_x < 950:
            self.ambulance_x += 3  # Realistic speed for better intersection coordination
            if self.ambulance_x >= 950:
                status = "🏥 Arrived at Hospital!"
                current_status = "Mission Complete"
        
        return {
            "ambulance_x": self.ambulance_x,
            "ambulance_stopped": ambulance_stopped,
            "intersections": self.intersections,
            "status": status,
            "current_status": current_status,
            "preemption_activated": preemption_activated
        }

class VisualizationHandler(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *args, visualizer=None, **kwargs):
        self.visualizer = visualizer
        super().__init__(*args, **kwargs)
    
    def do_GET(self):
        if self.path == '/':
            self.send_response(200)
            self.send_header('Content-type', 'text/html')
            self.end_headers()
            self.wfile.write(self.visualizer.create_html_page().encode())
        elif self.path == '/api/update':
            self.send_response(200)
            self.send_header('Content-type', 'application/json')
            self.send_header('Access-Control-Allow-Origin', '*')
            self.end_headers()
            state = self.visualizer.get_simulation_state()
            self.wfile.write(json.dumps(state).encode())
        elif self.path == '/api/reset':
            self.send_response(200)
            self.send_header('Content-type', 'application/json')
            self.end_headers()
            # Reset simulation
            self.visualizer.ambulance_x = 50
            self.visualizer.frame_count = 0
            self.wfile.write(json.dumps({"status": "reset"}).encode())
        else:
            self.send_error(404)

def main():
    """Run the web-based visualization"""
    print("🚑 Starting Emergency Vehicle Web Visualization...")
    
    visualizer = AmbulanceWebVisualizer()
    
    # Create a custom handler with the visualizer instance
    handler = lambda *args, **kwargs: VisualizationHandler(*args, visualizer=visualizer, **kwargs)
    
    try:
        with socketserver.TCPServer(("", visualizer.port), handler) as httpd:
            print(f"📊 Visualization server started at http://localhost:{visualizer.port}")
            print("🌐 Opening browser... (Close this terminal to stop)")
            
            # Open browser
            webbrowser.open(f"http://localhost:{visualizer.port}")
            
            # Start server
            httpd.serve_forever()
            
    except KeyboardInterrupt:
        print("\n🛑 Visualization stopped by user")
    except Exception as e:
        print(f"❌ Error running visualization: {e}")

if __name__ == "__main__":
    main()