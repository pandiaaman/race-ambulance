#!/usr/bin/env python3
"""
Enhanced Multi-Lane Emergency Vehicle Visualization Demo

This shows complete 4-way intersections with all signal lanes (N/S/E/W) 
and their coordination, highlighting the ambulance's approach lane.
"""

import http.server
import socketserver
import threading
import webbrowser
import time
import json
import os

class EnhancedIntersectionVisualizer:
    def __init__(self):
        self.port = 8891
        self.intersections = [
            {
                "name": "Start Point", "x": 100, 
                "lanes": {"north": {"state": "green", "countdown": 30}, "south": {"state": "green", "countdown": 30}, 
                         "east": {"state": "red", "countdown": 25}, "west": {"state": "red", "countdown": 25}},
                "current_phase": "north_south",
                "ambulance_approach": "east"
            },
            {
                "name": "Richmond Circle", "x": 250, 
                "lanes": {"north": {"state": "red", "countdown": 20}, "south": {"state": "red", "countdown": 20}, 
                         "east": {"state": "green", "countdown": 15}, "west": {"state": "green", "countdown": 15}},
                "current_phase": "east_west",
                "ambulance_approach": "east"
            },
            {
                "name": "Brigade Road", "x": 400, 
                "lanes": {"north": {"state": "green", "countdown": 25}, "south": {"state": "green", "countdown": 25}, 
                         "east": {"state": "red", "countdown": 18}, "west": {"state": "red", "countdown": 18}},
                "current_phase": "north_south",
                "ambulance_approach": "east"
            },
            {
                "name": "Commercial St", "x": 550, 
                "lanes": {"north": {"state": "red", "countdown": 12}, "south": {"state": "red", "countdown": 12}, 
                         "east": {"state": "green", "countdown": 35}, "west": {"state": "green", "countdown": 35}},
                "current_phase": "east_west",
                "ambulance_approach": "east"
            },
            {
                "name": "Hospital", "x": 700, 
                "lanes": {"north": {"state": "green", "countdown": 40}, "south": {"state": "green", "countdown": 40}, 
                         "east": {"state": "red", "countdown": 15}, "west": {"state": "red", "countdown": 15}},
                "current_phase": "north_south",
                "ambulance_approach": "east"
            }
        ]
        self.ambulance_x = 80
        self.frame_count = 0
        self.running = True
        self.preemption_count = 0
        self.preemption_history = set()  # Track which intersections have been preempted
        
    def get_simulation_state(self):
        """Get current state for enhanced visualization"""
        if not self.running:
            return {"ambulance_x": self.ambulance_x, "intersections": self.intersections, "status": "Stopped"}
            
        # Update all lane countdowns and signal states with proper phase logic
        for intersection in self.intersections:
            # Find the minimum countdown for current green phase
            current_phase = intersection.get("current_phase", "north_south")
            
            if current_phase == "north_south":
                active_lanes = ["north", "south"]
                inactive_lanes = ["east", "west"]
            else:  # east_west
                active_lanes = ["east", "west"]
                inactive_lanes = ["north", "south"]
            
            # Update countdowns
            min_countdown = min([intersection["lanes"][lane]["countdown"] for lane in active_lanes])
            
            # Decrease countdown for active lanes
            for lane in active_lanes:
                intersection["lanes"][lane]["countdown"] -= 1
            
            # If phase should change
            if min_countdown <= 1:
                # Switch phases
                if current_phase == "north_south":
                    intersection["current_phase"] = "east_west"
                    # Set new green phase
                    for lane in ["east", "west"]:
                        intersection["lanes"][lane]["state"] = "green"
                        intersection["lanes"][lane]["countdown"] = 25
                    # Set old phase to red
                    for lane in ["north", "south"]:
                        intersection["lanes"][lane]["state"] = "red"
                        intersection["lanes"][lane]["countdown"] = 25
                else:
                    intersection["current_phase"] = "north_south"
                    # Set new green phase
                    for lane in ["north", "south"]:
                        intersection["lanes"][lane]["state"] = "green"
                        intersection["lanes"][lane]["countdown"] = 30
                    # Set old phase to red
                    for lane in ["east", "west"]:
                        intersection["lanes"][lane]["state"] = "red"
                        intersection["lanes"][lane]["countdown"] = 30
        
        # Ambulance movement and preemption logic
        ambulance_stopped = False
        status = "🚑 Moving normally"
        preemption_activated = False
        
        # PROACTIVE PREEMPTION: Check if ambulance is approaching and clear path in advance
        for intersection in self.intersections:
            distance = abs(self.ambulance_x - intersection["x"])
            approach_lane = intersection["ambulance_approach"]
            
            if distance < 120 and self.ambulance_x < intersection["x"]:
                approach_signal = intersection["lanes"][approach_lane]
                
                # Calculate ETA in frames (2.5 pixels per frame)
                eta_frames = distance / 2.5
                
                # PROACTIVE PREEMPTION: Trigger signal clearing BEFORE ambulance arrives
                if approach_signal["state"] == "red":
                    # Emergency preemption: Set proper phase for ambulance approach IMMEDIATELY
                    opposite_lane = self.get_opposite_lane(approach_lane)
                    
                    if approach_lane in ["east", "west"]:
                        intersection["current_phase"] = "east_west"
                        # Set east-west to green IMMEDIATELY
                        intersection["lanes"]["east"]["state"] = "green"
                        intersection["lanes"]["west"]["state"] = "green"
                        intersection["lanes"]["east"]["countdown"] = max(25, int(eta_frames + 10))
                        intersection["lanes"]["west"]["countdown"] = max(25, int(eta_frames + 10))
                        # Set north-south to red
                        intersection["lanes"]["north"]["state"] = "red"
                        intersection["lanes"]["south"]["state"] = "red"
                        intersection["lanes"]["north"]["countdown"] = 25
                        intersection["lanes"]["south"]["countdown"] = 25
                    else:
                        intersection["current_phase"] = "north_south"
                        # Set north-south to green IMMEDIATELY
                        intersection["lanes"]["north"]["state"] = "green"
                        intersection["lanes"]["south"]["state"] = "green"
                        intersection["lanes"]["north"]["countdown"] = max(30, int(eta_frames + 10))
                        intersection["lanes"]["south"]["countdown"] = max(30, int(eta_frames + 10))
                        # Set east-west to red
                        intersection["lanes"]["east"]["state"] = "red"
                        intersection["lanes"]["west"]["state"] = "red"
                        intersection["lanes"]["east"]["countdown"] = 30
                        intersection["lanes"]["west"]["countdown"] = 30
                    
                    status = f"✅ EMERGENCY PREEMPTION ACTIVATED at {intersection['name']} - Path cleared in advance"
                    preemption_activated = True
                    
                    # Track preemption for this intersection
                    intersection_id = f"{intersection['name']}_{approach_lane}"
                    if intersection_id not in self.preemption_history:
                        self.preemption_count += 1
                        self.preemption_history.add(intersection_id)
                    
                elif approach_signal["state"] == "green":
                    # Already green, but extend time to ensure safe passage
                    if approach_signal["countdown"] < eta_frames + 5:
                        approach_signal["countdown"] = max(approach_signal["countdown"], int(eta_frames + 10))
                        # Also extend opposite direction
                        opposite_lane = self.get_opposite_lane(approach_lane)
                        intersection["lanes"][opposite_lane]["countdown"] = approach_signal["countdown"]
                        status = f"⏰ Extended green time at {intersection['name']} for ambulance passage"
                        preemption_activated = True
                        
                        # Track extension as a form of preemption
                        intersection_id = f"{intersection['name']}_{approach_lane}_extension"
                        if intersection_id not in self.preemption_history:
                            self.preemption_count += 1
                            self.preemption_history.add(intersection_id)
                
                break  # Only process the first approaching intersection
        
        # Move ambulance if not stopped
        if not ambulance_stopped and self.ambulance_x < 950:
            self.ambulance_x += 2.5  # Realistic speed for better intersection planning
            
        return {
            "ambulance_x": self.ambulance_x,
            "ambulance_stopped": ambulance_stopped,
            "intersections": self.intersections,
            "status": status,
            "preemption_activated": preemption_activated,
            "preemption_count": self.preemption_count,
            "mission_complete": self.ambulance_x >= 950
        }
    
    def reset_simulation(self):
        """Reset the simulation to initial state"""
        self.ambulance_x = 80
        self.frame_count = 0
        self.preemption_count = 0
        self.preemption_history.clear()
        self.running = True
        
        # Reset all intersections to initial states
        initial_intersections = [
            {
                "name": "Start Point", "x": 100, 
                "lanes": {"north": {"state": "green", "countdown": 30}, "south": {"state": "green", "countdown": 30}, 
                         "east": {"state": "red", "countdown": 25}, "west": {"state": "red", "countdown": 25}},
                "current_phase": "north_south",
                "ambulance_approach": "east"
            },
            {
                "name": "Richmond Circle", "x": 250, 
                "lanes": {"north": {"state": "red", "countdown": 20}, "south": {"state": "red", "countdown": 20}, 
                         "east": {"state": "green", "countdown": 15}, "west": {"state": "green", "countdown": 15}},
                "current_phase": "east_west",
                "ambulance_approach": "east"
            },
            {
                "name": "Brigade Road", "x": 400, 
                "lanes": {"north": {"state": "green", "countdown": 25}, "south": {"state": "green", "countdown": 25}, 
                         "east": {"state": "red", "countdown": 18}, "west": {"state": "red", "countdown": 18}},
                "current_phase": "north_south",
                "ambulance_approach": "east"
            },
            {
                "name": "Commercial St", "x": 550, 
                "lanes": {"north": {"state": "red", "countdown": 12}, "south": {"state": "red", "countdown": 12}, 
                         "east": {"state": "green", "countdown": 35}, "west": {"state": "green", "countdown": 35}},
                "current_phase": "east_west",
                "ambulance_approach": "east"
            },
            {
                "name": "Hospital", "x": 700, 
                "lanes": {"north": {"state": "green", "countdown": 40}, "south": {"state": "green", "countdown": 40}, 
                         "east": {"state": "red", "countdown": 15}, "west": {"state": "red", "countdown": 15}},
                "current_phase": "north_south",
                "ambulance_approach": "east"
            }
        ]
        self.intersections = initial_intersections
        
    def get_opposite_lane(self, lane):
        """Get the opposite lane direction"""
        opposites = {"north": "south", "south": "north", "east": "west", "west": "east"}
        return opposites.get(lane, lane)
        
    def create_html_page(self):
        """Create enhanced HTML page with 4-way intersections"""
        html_content = """<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>🚑 Enhanced Multi-Lane Emergency Vehicle System</title>
    <style>
        body {
            font-family: 'Segoe UI', Tahoma, Geneva, Verdana, sans-serif;
            margin: 0;
            padding: 15px;
            background: linear-gradient(135deg, #1e3c72 0%, #2a5298 100%);
            color: white;
            min-height: 100vh;
        }
        
        .header {
            text-align: center;
            margin-bottom: 20px;
            padding: 20px;
            background: rgba(0,0,0,0.4);
            border-radius: 15px;
            backdrop-filter: blur(10px);
        }
        
        .header h1 {
            margin: 0 0 10px 0;
            font-size: 2.2em;
            text-shadow: 2px 2px 4px rgba(0,0,0,0.5);
        }
        
        .badge {
            display: inline-block;
            background: #e74c3c;
            color: white;
            padding: 5px 15px;
            border-radius: 20px;
            font-size: 12px;
            font-weight: bold;
            margin: 5px;
        }
        
        .simulation-container {
            background: rgba(255,255,255,0.95);
            border-radius: 15px;
            padding: 25px;
            margin: 15px auto;
            max-width: 1200px;
            box-shadow: 0 15px 35px rgba(0,0,0,0.3);
            backdrop-filter: blur(10px);
        }
        
        .road {
            position: relative;
            height: 150px;
            background: linear-gradient(180deg, #444 0%, #666 50%, #444 100%);
            border-radius: 15px;
            margin: 60px 0;
            border: 4px solid #222;
            overflow: visible;
        }
        
        .road-markings {
            position: absolute;
            top: 73px;
            left: 0;
            right: 0;
            height: 4px;
            background: repeating-linear-gradient(
                90deg,
                #ffeb3b 0px,
                #ffeb3b 25px,
                transparent 25px,
                transparent 50px
            );
            animation: roadAnimation 3s linear infinite;
        }
        
        @keyframes roadAnimation {
            0% { background-position: 0px 0px; }
            100% { background-position: 50px 0px; }
        }
        
        .intersection-complex {
            position: absolute;
            top: -60px;
            width: 120px;
            height: 120px;
            left: 50%;
            transform: translateX(-50%);
        }
        
        .intersection-center {
            position: absolute;
            top: 50%;
            left: 50%;
            transform: translate(-50%, -50%);
            width: 40px;
            height: 40px;
            background: #34495e;
            border-radius: 50%;
            border: 3px solid #2c3e50;
            display: flex;
            align-items: center;
            justify-content: center;
            font-size: 20px;
            z-index: 5;
        }
        
        .lane-signal {
            position: absolute;
            width: 25px;
            height: 25px;
            border-radius: 50%;
            border: 2px solid #333;
            display: flex;
            align-items: center;
            justify-content: center;
            font-weight: bold;
            color: white;
            font-size: 10px;
            transition: all 0.3s ease;
            box-shadow: 0 2px 8px rgba(0,0,0,0.3);
        }
        
        .lane-signal.red { 
            background: radial-gradient(circle, #e74c3c 0%, #c0392b 100%);
            box-shadow: 0 2px 8px rgba(231,76,60,0.6);
        }
        .lane-signal.green { 
            background: radial-gradient(circle, #27ae60 0%, #229954 100%);
            box-shadow: 0 2px 8px rgba(39,174,96,0.6);
        }
        
        .lane-signal.ambulance-lane {
            border: 3px solid #f39c12;
            transform: scale(1.2);
            box-shadow: 0 4px 15px rgba(243,156,18,0.8);
        }
        
        /* Position lane signals around intersection */
        .lane-signal.north { top: 5px; left: 50%; transform: translateX(-50%); }
        .lane-signal.south { bottom: 5px; left: 50%; transform: translateX(-50%); }
        .lane-signal.east { right: 5px; top: 50%; transform: translateY(-50%); }
        .lane-signal.west { left: 5px; top: 50%; transform: translateY(-50%); }
        
        .lane-signal.ambulance-lane.north { transform: translateX(-50%) scale(1.2); }
        .lane-signal.ambulance-lane.south { transform: translateX(-50%) scale(1.2); }
        .lane-signal.ambulance-lane.east { transform: translateY(-50%) scale(1.2); }
        .lane-signal.ambulance-lane.west { transform: translateY(-50%) scale(1.2); }
        
        .intersection-name {
            position: absolute;
            top: 140px;
            left: 50%;
            transform: translateX(-50%);
            font-weight: bold;
            color: #2c3e50;
            text-align: center;
            font-size: 13px;
            width: 120px;
            background: rgba(255,255,255,0.9);
            padding: 8px;
            border-radius: 8px;
            box-shadow: 0 2px 5px rgba(0,0,0,0.2);
        }
        
        .lane-labels {
            position: absolute;
            color: #7f8c8d;
            font-size: 9px;
            font-weight: bold;
        }
        
        .lane-labels.north { top: -5px; left: 50%; transform: translateX(-50%); }
        .lane-labels.south { bottom: -5px; left: 50%; transform: translateX(-50%); }
        .lane-labels.east { right: -15px; top: 50%; transform: translateY(-50%); }
        .lane-labels.west { left: -15px; top: 50%; transform: translateY(-50%); }
        
        .ambulance {
            position: absolute;
            top: 35px;
            width: 80px;
            height: 80px;
            background: linear-gradient(135deg, #e74c3c 0%, #c0392b 100%);
            border-radius: 15px;
            display: flex;
            align-items: center;
            justify-content: center;
            font-size: 30px;
            transition: left 0.8s ease-in-out;
            box-shadow: 0 6px 25px rgba(231, 76, 60, 0.8);
            border: 4px solid white;
            z-index: 10;
        }
        
        .ambulance::after {
            content: '';
            position: absolute;
            top: -10px;
            left: -10px;
            right: -10px;
            bottom: -10px;
            border: 2px solid #e74c3c;
            border-radius: 20px;
            animation: emergencyPulse 1.5s ease-in-out infinite;
        }
        
        @keyframes emergencyPulse {
            0% { transform: scale(1); opacity: 1; }
            100% { transform: scale(1.2); opacity: 0; }
        }
        
        .dashboard {
            display: grid;
            grid-template-columns: 1fr 1fr 1fr;
            gap: 15px;
            margin-top: 25px;
        }
        
        .dashboard-card {
            padding: 20px;
            border-radius: 12px;
            text-align: center;
            font-weight: bold;
            box-shadow: 0 4px 15px rgba(0,0,0,0.1);
            transition: transform 0.2s ease;
        }
        
        .dashboard-card:hover {
            transform: translateY(-2px);
        }
        
        .status-card {
            background: linear-gradient(135deg, #3498db 0%, #2980b9 100%);
            color: white;
        }
        
        .metrics-card {
            background: linear-gradient(135deg, #27ae60 0%, #229954 100%);
            color: white;
        }
        
        .time-card {
            background: linear-gradient(135deg, #f39c12 0%, #e67e22 100%);
            color: white;
        }
        
        .legend {
            margin-top: 20px;
            padding: 15px;
            background: rgba(0,0,0,0.1);
            border-radius: 8px;
            color: #333;
        }
        
        .legend-item {
            display: inline-block;
            margin: 5px 15px 5px 0;
            font-size: 12px;
        }
        
        .legend-color {
            display: inline-block;
            width: 15px;
            height: 15px;
            border-radius: 50%;
            margin-right: 5px;
            vertical-align: middle;
        }
        
        .controls {
            text-align: center;
            margin-top: 20px;
        }
        
        .control-btn {
            background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
            color: white;
            border: none;
            padding: 12px 25px;
            border-radius: 8px;
            font-size: 14px;
            font-weight: bold;
            cursor: pointer;
            margin: 0 8px;
            transition: all 0.3s ease;
            box-shadow: 0 4px 15px rgba(0,0,0,0.2);
        }
        
        .control-btn:hover {
            transform: translateY(-2px);
            box-shadow: 0 6px 20px rgba(0,0,0,0.3);
        }
        
        .emergency-alert {
            background: #e74c3c;
            color: white;
            padding: 15px;
            border-radius: 8px;
            margin-bottom: 20px;
            text-align: center;
            font-weight: bold;
            animation: alertPulse 2s ease-in-out infinite;
        }
        
        @keyframes alertPulse {
            0%, 100% { opacity: 1; }
            50% { opacity: 0.8; }
        }
    </style>
</head>
<body>
    <div class="emergency-alert">
        🚨 ENHANCED MULTI-LANE INTERSECTION VISUALIZATION 🚨
    </div>
    
    <div class="header">
        <h1>🚑 Enhanced Emergency Vehicle Preemption System</h1>
        <p><strong>Complete 4-Way Intersection Signal Management</strong></p>
        <span class="badge">MULTI-LANE SIGNALS</span>
        <span class="badge">REAL-TIME COORDINATION</span>
        <span class="badge">PREEMPTION LOGIC</span>
    </div>
    
    <div class="simulation-container">
        <div class="road">
            <div class="road-markings"></div>
            <div id="ambulance" class="ambulance">🚑</div>
        </div>
        
        <div class="dashboard">
            <div class="dashboard-card status-card">
                <h3>📊 Current Status</h3>
                <p id="current-status">Moving through intersections...</p>
            </div>
            <div class="dashboard-card metrics-card">
                <h3>🚦 Signal Coordination</h3>
                <p id="signal-info">All lanes operating</p>
            </div>
            <div class="dashboard-card time-card">
                <h3>⚡ Preemption Status</h3>
                <p id="preemption-status">Monitoring</p>
                <p id="preemption-count" style="font-size: 14px; color: #666;">0 signals preempted</p>
            </div>
        </div>
        
        <div class="legend">
            <h3>🎯 Signal Legend & Traffic Safety</h3>
            <div class="legend-item">
                <span class="legend-color" style="background: #27ae60;"></span>Green Light (GO) - Only one direction at a time
            </div>
            <div class="legend-item">
                <span class="legend-color" style="background: #e74c3c;"></span>Red Light (STOP) - All other directions when one is green
            </div>
            <div class="legend-item">
                <span class="legend-color" style="background: #f39c12; border: 2px solid #f39c12;"></span>Ambulance Approach Lane (Highlighted)
            </div>
            <div style="margin-top: 8px; font-size: 11px; color: #666;">
                <strong>Traffic Safety:</strong> Only North-South OR East-West can be green simultaneously, never both<br>
                <strong>Directions:</strong> N=North, S=South, E=East, W=West | 
                <strong>Numbers:</strong> Countdown timers in seconds<br>
                <strong>Preemption:</strong> Emergency vehicles can switch signal phases for safe passage
            </div>
        </div>
        
        <div class="controls">
            <button class="control-btn" onclick="resetSimulation()">🔄 Reset Simulation</button>
            <button class="control-btn" onclick="toggleFullscreen()">🖥️ Fullscreen</button>
        </div>
    </div>

    <script>
        function updateSimulation() {
            fetch('/api/enhanced-state')
                .then(response => response.json())
                .then(data => {
                    // Update ambulance position
                    const ambulance = document.getElementById('ambulance');
                    ambulance.style.left = `${Math.min(data.ambulance_x, 750)}px`;
                    
                    // Update intersections with all lane signals
                    updateIntersections(data.intersections);
                    
                    // Update status
                    document.getElementById('current-status').textContent = data.status || 'Moving normally';
                    
                    // Update signal coordination info
                    const activeSignals = data.intersections.reduce((acc, int) => {
                        const greenCount = Object.values(int.lanes).filter(lane => lane.state === 'green').length;
                        return acc + greenCount;
                    }, 0);
                    document.getElementById('signal-info').textContent = `${activeSignals} green signals active`;
                    
                    // Update preemption status and count
                    document.getElementById('preemption-count').textContent = `${data.preemption_count} signals preempted`;
                    
                    if (data.preemption_activated) {
                        document.getElementById('preemption-status').textContent = 'PREEMPTION ACTIVE';
                    } else if (data.ambulance_stopped) {
                        document.getElementById('preemption-status').textContent = 'Waiting for preemption';
                    } else {
                        document.getElementById('preemption-status').textContent = 'Normal operation';
                    }
                    
                    // Check mission complete
                    if (data.mission_complete) {
                        document.getElementById('current-status').textContent = '🏥 Mission Complete!';
                        document.getElementById('preemption-status').textContent = 'ARRIVED AT HOSPITAL';
                    }
                })
                .catch(error => {
                    console.log('Update error:', error);
                });
        }
        
        function updateIntersections(intersections) {
            const road = document.querySelector('.road');
            
            // Clear existing intersection complexes
            const existingComplexes = road.querySelectorAll('.intersection-complex, .intersection-name');
            existingComplexes.forEach(el => el.remove());
            
            // Create complete intersection complexes
            intersections.forEach((intersection, i) => {
                // Main intersection complex container
                const complexDiv = document.createElement('div');
                complexDiv.className = 'intersection-complex';
                complexDiv.style.left = `${intersection.x}px`;
                
                // Center circle
                const centerDiv = document.createElement('div');
                centerDiv.className = 'intersection-center';
                centerDiv.textContent = '🚦';
                complexDiv.appendChild(centerDiv);
                
                // Create all 4 lane signals
                const directions = ['north', 'south', 'east', 'west'];
                const directionLabels = ['N', 'S', 'E', 'W'];
                
                directions.forEach((direction, idx) => {
                    const lane = intersection.lanes[direction];
                    
                    // Lane signal
                    const signalDiv = document.createElement('div');
                    signalDiv.className = `lane-signal ${lane.state} ${direction}`;
                    if (direction === intersection.ambulance_approach) {
                        signalDiv.classList.add('ambulance-lane');
                    }
                    signalDiv.textContent = lane.countdown || '';
                    complexDiv.appendChild(signalDiv);
                    
                    // Lane label
                    const labelDiv = document.createElement('div');
                    labelDiv.className = `lane-labels ${direction}`;
                    labelDiv.textContent = directionLabels[idx];
                    complexDiv.appendChild(labelDiv);
                });
                
                road.appendChild(complexDiv);
                
                // Intersection name below
                const nameDiv = document.createElement('div');
                nameDiv.className = 'intersection-name';
                nameDiv.style.left = `${intersection.x}px`;
                nameDiv.textContent = intersection.name;
                road.appendChild(nameDiv);
            });
        }
        
        function toggleFullscreen() {
            if (!document.fullscreenElement) {
                document.documentElement.requestFullscreen();
            } else {
                document.exitFullscreen();
            }
        }
        
        function resetSimulation() {
            fetch('/api/reset')
                .then(response => response.json())
                .then(data => {
                    console.log('Simulation reset:', data.status);
                    // Force immediate update after reset
                    updateSimulation();
                })
                .catch(error => {
                    console.error('Reset error:', error);
                    alert('Error resetting simulation. Please refresh the page.');
                });
        }
        
        // Start real-time updates
        setInterval(updateSimulation, 1000);
        updateSimulation(); // Initial call
        
        console.log('🚑 Enhanced Multi-Lane Emergency Vehicle Visualization Ready');
    </script>
</body>
</html>"""
        return html_content

class EnhancedVisualizationHandler(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *args, server=None, **kwargs):
        self.server_instance = server
        super().__init__(*args, **kwargs)
    
    def do_GET(self):
        if self.path == '/':
            self.send_response(200)
            self.send_header('Content-type', 'text/html')
            self.end_headers()
            self.wfile.write(self.server_instance.create_html_page().encode())
        elif self.path == '/api/enhanced-state':
            self.send_response(200)
            self.send_header('Content-type', 'application/json')
            self.send_header('Access-Control-Allow-Origin', '*')
            self.end_headers()
            state = self.server_instance.get_simulation_state()
            self.wfile.write(json.dumps(state).encode())
        elif self.path == '/api/reset':
            self.send_response(200)
            self.send_header('Content-type', 'application/json')
            self.send_header('Access-Control-Allow-Origin', '*')
            self.end_headers()
            self.server_instance.reset_simulation()
            self.wfile.write(json.dumps({"status": "reset_complete"}).encode())
        else:
            self.send_error(404)

def main():
    """Run the enhanced multi-lane visualization"""
    print("🚑 Starting Enhanced Multi-Lane Emergency Vehicle Visualization...")
    print("🚦 Shows complete 4-way intersections with all signal lanes")
    print("⚡ Highlights ambulance approach lane with coordination logic\n")
    
    server = EnhancedIntersectionVisualizer()
    
    # Create HTTP handler
    handler = lambda *args, **kwargs: EnhancedVisualizationHandler(*args, server=server, **kwargs)
    
    try:
        with socketserver.TCPServer(("", server.port), handler) as httpd:
            print(f"🌐 Enhanced visualization server started at http://localhost:{server.port}")
            print("📱 Opening browser automatically...")
            print("🛑 Press Ctrl+C to stop\n")
            
            # Open browser
            webbrowser.open(f"http://localhost:{server.port}")
            
            # Start server
            httpd.serve_forever()
            
    except KeyboardInterrupt:
        print("\n🛑 Enhanced visualization stopped by user")
        server.running = False
    except Exception as e:
        print(f"❌ Error: {e}")

if __name__ == "__main__":
    main()