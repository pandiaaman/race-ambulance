"""
Real-time Emergency Vehicle Preemption System Visualization

This module provides live visualization of ambulance movement and traffic signal
states without modifying the existing simulation logic. It hooks into the 
existing simulation events to provide real-time visual feedback.

Features:
- Ambulance movement along route path
- Traffic signal state visualization with countdown timers
- Preemption plan activation indicators
- Speed and ETA information display
- Performance metrics tracking
"""

import matplotlib
# Force interactive backend for macOS
import os
if os.environ.get('DISPLAY') is None and 'MPLBACKEND' not in os.environ:
    matplotlib.use('TkAgg')

import matplotlib.pyplot as plt
import matplotlib.patches as patches
from matplotlib.animation import FuncAnimation
import numpy as np
import threading
import time
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Tuple
from dataclasses import dataclass
from enum import Enum

class SignalState(Enum):
    RED = "red"
    GREEN = "green" 
    YELLOW = "yellow"
    PREEMPTION = "orange"  # Special preemption state

@dataclass
class AmbulanceState:
    """Current ambulance state for visualization"""
    position: float  # 0.0 to 1.0 along route
    speed_kmph: float
    current_intersection_idx: int
    eta_seconds: int
    is_stopped: bool
    lane_signal: str
    
@dataclass 
class IntersectionState:
    """Current intersection state for visualization"""
    intersection_id: str
    signal_state: SignalState
    countdown_seconds: int
    is_preempted: bool
    ambulance_lane: str
    traffic_density: str

class EmergencyVehicleVisualizer:
    """Real-time visualization of emergency vehicle preemption system"""
    
    def __init__(self, route_intersections: List[str], simulation_duration_minutes: int = 15):
        """
        Initialize the visualizer
        
        Args:
            route_intersections: List of intersection IDs in order
            simulation_duration_minutes: Duration of simulation
        """
        self.route_intersections = route_intersections
        self.simulation_duration = simulation_duration_minutes * 60
        self.start_time = datetime.now()
        
        # Visualization state
        self.ambulance_state = AmbulanceState(
            position=0.0, speed_kmph=0.0, current_intersection_idx=0,
            eta_seconds=0, is_stopped=False, lane_signal=""
        )
        
        self.intersection_states = {
            intersection_id: IntersectionState(
                intersection_id=intersection_id,
                signal_state=SignalState.RED,
                countdown_seconds=30,
                is_preempted=False,
                ambulance_lane="",
                traffic_density="medium"
            )
            for intersection_id in route_intersections
        }
        
        # Performance metrics
        self.metrics = {
            "intersections_preempted": 0,
            "total_time_saved": 0,
            "current_speed": 0.0,
            "distance_covered": 0.0
        }
        
        # Setup matplotlib
        plt.style.use('dark_background')
        self.fig, (self.ax_main, self.ax_metrics) = plt.subplots(2, 1, figsize=(16, 10), 
                                                                gridspec_kw={'height_ratios': [3, 1]})
        self.fig.suptitle("🚑 EMERGENCY VEHICLE PREEMPTION SYSTEM - LIVE VISUALIZATION", 
                         fontsize=16, fontweight='bold', color='white')
        
        # Threading for real-time updates
        self.update_thread = None
        self.is_running = False
        
    def setup_visualization(self):
        """Setup the main visualization components"""
        
        # Main route visualization
        self.ax_main.set_xlim(-0.1, 1.1)
        self.ax_main.set_ylim(-0.3, 0.8)
        self.ax_main.set_aspect('equal')
        self.ax_main.set_title("Ambulance Route Progress", fontsize=14, pad=20)
        self.ax_main.axis('off')
        
        # Draw route line
        route_x = np.linspace(0, 1, len(self.route_intersections))
        self.ax_main.plot([0, 1], [0, 0], 'white', linewidth=4, alpha=0.7, label='Route')
        
        # Initialize intersection circles
        self.intersection_circles = {}
        self.intersection_labels = {}
        self.signal_indicators = {}
        
        for i, intersection_id in enumerate(self.route_intersections):
            x = route_x[i]
            
            # Main intersection circle
            circle = plt.Circle((x, 0), 0.05, color='gray', alpha=0.8)
            self.ax_main.add_patch(circle)
            self.intersection_circles[intersection_id] = circle
            
            # Intersection label
            label = self.ax_main.text(x, -0.15, intersection_id.replace('_', '\n'), 
                                    ha='center', va='center', fontsize=8, color='white')
            self.intersection_labels[intersection_id] = label
            
            # Signal state indicators (4 small circles around main circle for directions)
            signal_positions = [(x, 0.08), (x+0.05, 0), (x, -0.08), (x-0.05, 0)]  # N, E, S, W
            signal_labels = ['N', 'E', 'S', 'W']
            
            signals = {}
            for j, (sx, sy) in enumerate(signal_positions):
                signal_circle = plt.Circle((sx, sy), 0.015, color='red', alpha=0.9)
                self.ax_main.add_patch(signal_circle)
                
                # Countdown text
                countdown_text = self.ax_main.text(sx, sy, '30', ha='center', va='center', 
                                                 fontsize=6, color='white', fontweight='bold')
                
                signals[signal_labels[j]] = {
                    'circle': signal_circle,
                    'text': countdown_text
                }
                
            self.signal_indicators[intersection_id] = signals
        
        # Initialize ambulance
        self.ambulance_marker = plt.Circle((0, 0), 0.03, color='red', zorder=10)
        self.ax_main.add_patch(self.ambulance_marker)
        
        # Ambulance info text
        self.ambulance_info = self.ax_main.text(0.5, 0.6, '', ha='center', va='center', 
                                              fontsize=12, color='cyan', fontweight='bold',
                                              bbox=dict(boxstyle="round,pad=0.5", facecolor="black", alpha=0.8))
        
        # Setup metrics display
        self.ax_metrics.set_xlim(0, 10)
        self.ax_metrics.set_ylim(0, 4)
        self.ax_metrics.axis('off')
        self.ax_metrics.set_title("Performance Metrics", fontsize=12, color='white')
        
        # Metrics text elements
        self.metrics_texts = {
            'preempted': self.ax_metrics.text(1, 3, 'Intersections Preempted: 0', fontsize=10, color='lime'),
            'time_saved': self.ax_metrics.text(1, 2.5, 'Time Saved: 0s', fontsize=10, color='yellow'),
            'speed': self.ax_metrics.text(1, 2, 'Current Speed: 0 km/h', fontsize=10, color='orange'),
            'distance': self.ax_metrics.text(1, 1.5, 'Distance Covered: 0m', fontsize=10, color='cyan'),
            'eta': self.ax_metrics.text(5, 3, 'ETA to Next: --', fontsize=10, color='magenta'),
            'status': self.ax_metrics.text(5, 2.5, 'Status: Standby', fontsize=10, color='white'),
            'elapsed': self.ax_metrics.text(5, 2, 'Elapsed Time: 0:00', fontsize=10, color='gray'),
            'efficiency': self.ax_metrics.text(5, 1.5, 'Efficiency: 100%', fontsize=10, color='green')
        }
        
        # Legend
        legend_elements = [
            plt.Line2D([0], [0], marker='o', color='red', markersize=8, label='Ambulance', linestyle='None'),
            plt.Line2D([0], [0], marker='o', color='red', markersize=6, label='Red Signal', linestyle='None'),
            plt.Line2D([0], [0], marker='o', color='green', markersize=6, label='Green Signal', linestyle='None'),
            plt.Line2D([0], [0], marker='o', color='orange', markersize=6, label='Preempted Signal', linestyle='None'),
        ]
        self.ax_main.legend(handles=legend_elements, loc='upper right', bbox_to_anchor=(1.0, 1.0))
        
        plt.tight_layout()
    
    def update_ambulance_position(self, position: float, speed_kmph: float, 
                                current_intersection: str, eta_seconds: int, 
                                is_stopped: bool = False, lane_signal: str = ""):
        """Update ambulance position and state"""
        self.ambulance_state.position = position
        self.ambulance_state.speed_kmph = speed_kmph
        self.ambulance_state.current_intersection_idx = (
            self.route_intersections.index(current_intersection) 
            if current_intersection in self.route_intersections else 0
        )
        self.ambulance_state.eta_seconds = eta_seconds
        self.ambulance_state.is_stopped = is_stopped
        self.ambulance_state.lane_signal = lane_signal
        
        # Update metrics
        self.metrics["current_speed"] = speed_kmph
        self.metrics["distance_covered"] += speed_kmph * (5/3600) * 1000  # Approximate distance in meters
    
    def update_intersection_state(self, intersection_id: str, signal_state: SignalState,
                                countdown_seconds: int, is_preempted: bool = False,
                                ambulance_lane: str = "", traffic_density: str = "medium"):
        """Update intersection signal state"""
        if intersection_id in self.intersection_states:
            state = self.intersection_states[intersection_id]
            state.signal_state = signal_state
            state.countdown_seconds = countdown_seconds
            state.is_preempted = is_preempted
            state.ambulance_lane = ambulance_lane
            state.traffic_density = traffic_density
    
    def trigger_preemption(self, intersection_id: str, ambulance_lane: str = ""):
        """Trigger preemption visualization for an intersection"""
        if intersection_id in self.intersection_states:
            self.intersection_states[intersection_id].is_preempted = True
            self.intersection_states[intersection_id].ambulance_lane = ambulance_lane
            self.metrics["intersections_preempted"] += 1
            self.metrics["total_time_saved"] += 45  # Estimate 45 seconds saved per preemption
    
    def update_display(self):
        """Update the visual display with current state"""
        
        # Update ambulance position
        if len(self.route_intersections) > 1:
            route_x = np.linspace(0, 1, len(self.route_intersections))
            ambulance_x = route_x[min(self.ambulance_state.current_intersection_idx, len(route_x)-1)]
            
            # Interpolate position between current and next intersection
            if self.ambulance_state.current_intersection_idx < len(route_x) - 1:
                next_x = route_x[self.ambulance_state.current_intersection_idx + 1]
                # Use ETA to determine interpolated position (simplified)
                if self.ambulance_state.eta_seconds > 0:
                    progress = max(0, min(1, 1 - (self.ambulance_state.eta_seconds / 180)))  # Assume 3 min max between intersections
                    ambulance_x = ambulance_x + (next_x - ambulance_x) * progress
            
            self.ambulance_marker.center = (ambulance_x, 0)
            
            # Update ambulance color based on state
            if self.ambulance_state.is_stopped:
                self.ambulance_marker.set_color('darkred')
            else:
                self.ambulance_marker.set_color('red')
        
        # Update ambulance info
        next_intersection = (
            self.route_intersections[self.ambulance_state.current_intersection_idx] 
            if self.ambulance_state.current_intersection_idx < len(self.route_intersections) 
            else "DESTINATION"
        )
        
        ambulance_info_text = (
            f"🚑 Speed: {self.ambulance_state.speed_kmph:.1f} km/h\n"
            f"Next: {next_intersection}\n"
            f"ETA: {self.ambulance_state.eta_seconds}s\n"
            f"Lane: {self.ambulance_state.lane_signal}"
        )
        self.ambulance_info.set_text(ambulance_info_text)
        
        # Update intersection states
        for intersection_id, state in self.intersection_states.items():
            if intersection_id in self.intersection_circles:
                
                # Update main intersection circle color
                if state.is_preempted:
                    self.intersection_circles[intersection_id].set_color('orange')
                    self.intersection_circles[intersection_id].set_alpha(1.0)
                else:
                    density_colors = {'low': 'green', 'medium': 'yellow', 'high': 'red'}
                    self.intersection_circles[intersection_id].set_color(density_colors.get(state.traffic_density, 'gray'))
                    self.intersection_circles[intersection_id].set_alpha(0.6)
                
                # Update signal indicators
                if intersection_id in self.signal_indicators:
                    for direction, signal_info in self.signal_indicators[intersection_id].items():
                        
                        # Determine signal color
                        if state.is_preempted and direction in state.ambulance_lane:
                            color = 'orange'  # Preempted signal
                            countdown = state.countdown_seconds
                        elif state.signal_state == SignalState.GREEN:
                            color = 'green'
                            countdown = state.countdown_seconds
                        elif state.signal_state == SignalState.YELLOW:
                            color = 'yellow' 
                            countdown = state.countdown_seconds
                        else:
                            color = 'red'
                            countdown = state.countdown_seconds
                        
                        signal_info['circle'].set_color(color)
                        signal_info['text'].set_text(str(countdown))
        
        # Update metrics
        elapsed_time = (datetime.now() - self.start_time).total_seconds()
        elapsed_minutes = int(elapsed_time // 60)
        elapsed_seconds = int(elapsed_time % 60)
        
        self.metrics_texts['preempted'].set_text(f"Intersections Preempted: {self.metrics['intersections_preempted']}")
        self.metrics_texts['time_saved'].set_text(f"Time Saved: {self.metrics['total_time_saved']}s")
        self.metrics_texts['speed'].set_text(f"Current Speed: {self.metrics['current_speed']:.1f} km/h")
        self.metrics_texts['distance'].set_text(f"Distance Covered: {self.metrics['distance_covered']:.0f}m")
        self.metrics_texts['eta'].set_text(f"ETA to Next: {self.ambulance_state.eta_seconds}s")
        
        status = "🛑 Stopped" if self.ambulance_state.is_stopped else "🚨 Moving"
        self.metrics_texts['status'].set_text(f"Status: {status}")
        self.metrics_texts['elapsed'].set_text(f"Elapsed Time: {elapsed_minutes}:{elapsed_seconds:02d}")
        
        # Calculate efficiency (simplified)
        expected_time = elapsed_time
        actual_time_with_savings = elapsed_time - self.metrics['total_time_saved']
        efficiency = min(100, (expected_time / max(actual_time_with_savings, 1)) * 100)
        self.metrics_texts['efficiency'].set_text(f"Efficiency: {efficiency:.1f}%")
        
        # Force redraw
        self.fig.canvas.draw_idle()
    
    def start_visualization(self):
        """Start the real-time visualization"""
        self.setup_visualization()
        self.is_running = True
        
        # Start update thread
        self.update_thread = threading.Thread(target=self._update_loop, daemon=True)
        self.update_thread.start()
        
        # Show the plot
        plt.show(block=False)
        
        return self
    
    def _update_loop(self):
        """Main update loop running in separate thread"""
        while self.is_running:
            self.update_display()
            time.sleep(0.5)  # Update every 500ms
    
    def stop_visualization(self):
        """Stop the visualization"""
        self.is_running = False
        if self.update_thread:
            self.update_thread.join(timeout=1.0)
        plt.close(self.fig)

class SimulationEventHook:
    """
    Hook into existing simulation events to feed the visualizer
    This class can be integrated with the existing simulation without
    modifying the core simulation logic.
    """
    
    def __init__(self, visualizer: EmergencyVehicleVisualizer):
        self.visualizer = visualizer
        self.last_ambulance_update = datetime.now()
    
    def on_ambulance_location_update(self, ambulance_id: str, location_data: dict):
        """Called when ambulance location is updated"""
        
        # Extract ambulance data
        speed_kmph = location_data.get('speed_kmph', 0)
        upcoming_intersection = location_data.get('upcoming_intersection', '')
        eta_seconds = location_data.get('eta_seconds', 0)
        lane_signal = location_data.get('ambulance_lane_signal', '')
        
        # Calculate approximate position based on ETA
        # This is a simplified calculation - in reality you'd use GPS coordinates
        max_eta = 180  # Assume 3 minutes max between intersections
        position_progress = max(0, min(1, 1 - (eta_seconds / max_eta)))
        
        self.visualizer.update_ambulance_position(
            position=position_progress,
            speed_kmph=speed_kmph,
            current_intersection=upcoming_intersection,
            eta_seconds=eta_seconds,
            is_stopped=(speed_kmph < 5),  # Consider stopped if very slow
            lane_signal=lane_signal
        )
        
        self.last_ambulance_update = datetime.now()
    
    def on_preemption_triggered(self, intersection_id: str, ambulance_lane: str = ""):
        """Called when preemption is triggered at an intersection"""
        self.visualizer.trigger_preemption(intersection_id, ambulance_lane)
        
        # Set intersection to preempted state
        self.visualizer.update_intersection_state(
            intersection_id=intersection_id,
            signal_state=SignalState.PREEMPTION,
            countdown_seconds=60,  # Typical preemption duration
            is_preempted=True,
            ambulance_lane=ambulance_lane
        )
    
    def on_signal_state_change(self, intersection_id: str, signal_direction: str, 
                             new_state: str, countdown_seconds: int):
        """Called when traffic signal state changes"""
        
        # Map string state to enum
        state_mapping = {
            'red': SignalState.RED,
            'green': SignalState.GREEN,
            'yellow': SignalState.YELLOW,
            'preemption': SignalState.PREEMPTION
        }
        
        signal_state = state_mapping.get(new_state.lower(), SignalState.RED)
        
        self.visualizer.update_intersection_state(
            intersection_id=intersection_id,
            signal_state=signal_state,
            countdown_seconds=countdown_seconds,
            is_preempted=(signal_state == SignalState.PREEMPTION)
        )

# Example usage and integration functions
def create_visualization_for_simulation(route_intersections: List[str], 
                                      duration_minutes: int = 15) -> Tuple[EmergencyVehicleVisualizer, SimulationEventHook]:
    """
    Create visualization and event hook for integration with existing simulation
    
    Returns:
        Tuple of (visualizer, event_hook) that can be used to feed simulation events
    """
    
    visualizer = EmergencyVehicleVisualizer(route_intersections, duration_minutes)
    event_hook = SimulationEventHook(visualizer)
    
    return visualizer, event_hook

# Demo function to test visualization
def demo_visualization():
    """Demo the visualization with simulated data"""
    
    # Sample route
    route = ['KORAMANGALA', 'SILK_BOARD', 'ELECTRONIC_CITY', 'HSR_LAYOUT', 'BTM_LAYOUT']
    
    visualizer, event_hook = create_visualization_for_simulation(route, 10)
    visualizer.start_visualization()
    
    print("🚑 Emergency Vehicle Preemption Visualization Started!")
    print("   - Red circles = Red signals with countdown")
    print("   - Green circles = Green signals") 
    print("   - Orange circles = Preempted signals")
    print("   - Red ambulance = Moving ambulance")
    print("   - Dark red ambulance = Stopped ambulance")
    print("\nRunning demo simulation...")
    
    try:
        # Simulate ambulance movement and preemption
        for i in range(100):
            time.sleep(1)
            
            # Simulate ambulance approaching intersections
            intersection_idx = i // 20
            if intersection_idx < len(route):
                intersection = route[intersection_idx]
                eta = 180 - ((i % 20) * 9)  # Decreasing ETA
                speed = 25 + (i % 10)  # Varying speed
                
                # Simulate location update
                event_hook.on_ambulance_location_update('AMB_001', {
                    'speed_kmph': speed,
                    'upcoming_intersection': intersection,
                    'eta_seconds': max(0, eta),
                    'ambulance_lane_signal': 'NORTH'
                })
                
                # Trigger preemption when close
                if eta <= 60 and eta > 55:
                    event_hook.on_preemption_triggered(intersection, 'NORTH')
                    print(f"🚨 Preemption triggered at {intersection}")
        
        input("\nPress Enter to close visualization...")
        
    except KeyboardInterrupt:
        print("\n⏹️  Demo interrupted by user")
    finally:
        visualizer.stop_visualization()
        print("✅ Visualization stopped")

if __name__ == "__main__":
    demo_visualization()