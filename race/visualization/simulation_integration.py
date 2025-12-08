"""
Integration module for real-time visualization of emergency vehicle preemption system.

This module provides seamless integration with the existing simulation by wrapping
the simulation components with visualization hooks. No changes to existing code required.
"""

import threading
import time
from typing import Dict, List, Optional, Any
from datetime import datetime
import logging

from race.visualization.realtime_viz import (
    EmergencyVehicleVisualizer, 
    SimulationEventHook,
    SignalState,
    create_visualization_for_simulation
)
from race.simulation import EmergencySimulation
from race.database import InMemoryDatabase
from race.models import Location
from race.utils import haversine_distance

class VisualizationIntegrator:
    """
    Integrates real-time visualization with existing emergency vehicle simulation
    without modifying the core simulation logic.
    """
    
    def __init__(self, simulation: EmergencySimulation):
        """Initialize with existing simulation instance"""
        self.simulation = simulation
        self.visualizer = None
        self.event_hook = None
        self.is_visualizing = False
        
        # Monitoring thread
        self.monitor_thread = None
        self.stop_monitoring = False
        
        # State tracking
        self.last_ambulance_states = {}
        self.last_intersection_states = {}
        
    def setup_visualization(self, ambulance_route: List[str], duration_minutes: int = 15):
        """
        Setup visualization for a specific ambulance route
        
        Args:
            ambulance_route: List of intersection IDs in route order
            duration_minutes: Expected simulation duration
        """
        
        self.visualizer, self.event_hook = create_visualization_for_simulation(
            ambulance_route, duration_minutes
        )
        
        # Initialize intersection states from database
        self._initialize_intersection_states()
        
        print(f"🎯 Visualization setup complete for route: {' → '.join(ambulance_route)}")
        
    def start_visualization(self):
        """Start the real-time visualization"""
        if not self.visualizer:
            raise ValueError("Must call setup_visualization first")
        
        # Start visualization display
        self.visualizer.start_visualization()
        self.is_visualizing = True
        
        # Start monitoring thread
        self.stop_monitoring = False
        self.monitor_thread = threading.Thread(target=self._monitor_simulation, daemon=True)
        self.monitor_thread.start()
        
        print("🚑 Real-time visualization started!")
        print("   📊 Monitoring simulation events...")
        
    def stop_visualization(self):
        """Stop the visualization"""
        self.is_visualizing = False
        self.stop_monitoring = True
        
        if self.monitor_thread:
            self.monitor_thread.join(timeout=2.0)
            
        if self.visualizer:
            self.visualizer.stop_visualization()
            
        print("⏹️  Visualization stopped")
        
    def _initialize_intersection_states(self):
        """Initialize intersection states from database"""
        try:
            db = InMemoryDatabase()
            cursor = db.connection.cursor()
            
            # Get all intersections
            cursor.execute('SELECT intersection_id FROM intersections')
            intersections = [row[0] for row in cursor.fetchall()]
            
            # Initialize with default states
            for intersection_id in intersections:
                self.last_intersection_states[intersection_id] = {
                    'signal_state': 'red',
                    'countdown': 30,
                    'is_preempted': False,
                    'last_update': datetime.now()
                }
                
        except Exception as e:
            print(f"⚠️  Could not initialize intersection states: {e}")
            
    def _monitor_simulation(self):
        """Monitor simulation state and update visualization"""
        
        print("🔍 Starting simulation monitoring...")
        
        while not self.stop_monitoring and self.is_visualizing:
            try:
                # Monitor ambulance states
                self._monitor_ambulances()
                
                # Monitor intersection states  
                self._monitor_intersections()
                
                # Monitor preemption events
                self._monitor_preemption_events()
                
                time.sleep(0.5)  # Update every 500ms
                
            except Exception as e:
                logging.error(f"Error in visualization monitoring: {e}")
                time.sleep(1.0)
        
        print("🔍 Simulation monitoring stopped")
        
    def _monitor_ambulances(self):
        """Monitor ambulance positions and states"""
        
        # Get ambulance agents from simulation
        if hasattr(self.simulation, 'agents'):
            ambulance_agents = [
                agent for agent in self.simulation.agents.values() 
                if hasattr(agent, 'vehicle_type') and agent.vehicle_type == 'ambulance'
            ]
            
            for ambulance_agent in ambulance_agents:
                ambulance_id = ambulance_agent.aid
                
                try:
                    # Get current ambulance state
                    current_state = self._extract_ambulance_state(ambulance_agent)
                    
                    # Check if state changed significantly
                    if self._ambulance_state_changed(ambulance_id, current_state):
                        
                        # Update visualization
                        self.event_hook.on_ambulance_location_update(ambulance_id, current_state)
                        
                        # Store state
                        self.last_ambulance_states[ambulance_id] = current_state.copy()
                        
                        # Log significant events
                        if current_state.get('speed_kmph', 0) < 5:
                            print(f"🛑 Ambulance {ambulance_id} stopped at {current_state.get('upcoming_intersection', 'unknown')}")
                        
                except Exception as e:
                    logging.debug(f"Could not extract ambulance state for {ambulance_id}: {e}")
    
    def _monitor_intersections(self):
        """Monitor intersection signal states"""
        
        # Get intersection agents from simulation
        if hasattr(self.simulation, 'agents'):
            intersection_agents = [
                agent for agent in self.simulation.agents.values()
                if hasattr(agent, 'intersection_id')
            ]
            
            for intersection_agent in intersection_agents:
                intersection_id = intersection_agent.intersection_id
                
                try:
                    # Extract current intersection state
                    current_state = self._extract_intersection_state(intersection_agent)
                    
                    # Check if state changed
                    if self._intersection_state_changed(intersection_id, current_state):
                        
                        # Update visualization
                        self.event_hook.on_signal_state_change(
                            intersection_id=intersection_id,
                            signal_direction=current_state.get('direction', 'NORTH'),
                            new_state=current_state.get('signal_state', 'red'),
                            countdown_seconds=current_state.get('countdown', 30)
                        )
                        
                        # Store state
                        self.last_intersection_states[intersection_id] = current_state.copy()
                        
                except Exception as e:
                    logging.debug(f"Could not extract intersection state for {intersection_id}: {e}")
    
    def _monitor_preemption_events(self):
        """Monitor for preemption events"""
        
        # Check central registry for preemption events
        if hasattr(self.simulation, 'agents'):
            central_registry_agents = [
                agent for agent in self.simulation.agents.values()
                if hasattr(agent, 'active_preemption_plans')
            ]
            
            for registry_agent in central_registry_agents:
                try:
                    # Check for new preemption plans
                    if hasattr(registry_agent, 'active_preemption_plans'):
                        for vehicle_id, plan_data in registry_agent.active_preemption_plans.items():
                            
                            # Check if this is a new preemption
                            plan_key = f"{vehicle_id}_{plan_data.get('intersection_id', '')}"
                            if plan_key not in getattr(self, '_reported_preemptions', set()):
                                
                                intersection_id = plan_data.get('intersection_id', '')
                                ambulance_lane = plan_data.get('ambulance_lane', 'NORTH')
                                
                                # Trigger preemption visualization
                                self.event_hook.on_preemption_triggered(intersection_id, ambulance_lane)
                                
                                # Mark as reported
                                if not hasattr(self, '_reported_preemptions'):
                                    self._reported_preemptions = set()
                                self._reported_preemptions.add(plan_key)
                                
                                print(f"🚨 Preemption activated: {intersection_id} for vehicle {vehicle_id}")
                                
                except Exception as e:
                    logging.debug(f"Could not monitor preemption events: {e}")
    
    def _extract_ambulance_state(self, ambulance_agent) -> Dict[str, Any]:
        """Extract ambulance state for visualization"""
        
        state = {
            'speed_kmph': 0,
            'upcoming_intersection': '',
            'eta_seconds': 0,
            'ambulance_lane_signal': 'NORTH'
        }
        
        try:
            # Get speed from agent
            if hasattr(ambulance_agent, 'vehicle') and hasattr(ambulance_agent.vehicle, 'speed_kmph'):
                state['speed_kmph'] = ambulance_agent.vehicle.speed_kmph
            elif hasattr(ambulance_agent, 'speed_kmph'):
                state['speed_kmph'] = ambulance_agent.speed_kmph
                
            # Get upcoming intersection
            if hasattr(ambulance_agent, 'route') and ambulance_agent.route:
                route = ambulance_agent.route
                current_idx = getattr(ambulance_agent, 'current_route_index', 0)
                if current_idx < len(route):
                    state['upcoming_intersection'] = route[current_idx]
                    
            # Get ETA (simplified calculation)
            if hasattr(ambulance_agent, 'vehicle') and hasattr(ambulance_agent.vehicle, 'location'):
                # This would require more complex calculation with actual coordinates
                state['eta_seconds'] = getattr(ambulance_agent, 'eta_to_next_intersection', 120)
            
            # Get ambulance lane
            state['ambulance_lane_signal'] = getattr(ambulance_agent, 'ambulance_lane', 'NORTH')
            
        except Exception as e:
            logging.debug(f"Error extracting ambulance state: {e}")
            
        return state
    
    def _extract_intersection_state(self, intersection_agent) -> Dict[str, Any]:
        """Extract intersection state for visualization"""
        
        state = {
            'signal_state': 'red',
            'countdown': 30,
            'direction': 'NORTH',
            'is_preempted': False,
            'last_update': datetime.now()
        }
        
        try:
            # Get signal state
            if hasattr(intersection_agent, 'current_signal_state'):
                state['signal_state'] = intersection_agent.current_signal_state
                
            # Get countdown
            if hasattr(intersection_agent, 'signal_timer'):
                state['countdown'] = max(0, int(intersection_agent.signal_timer))
                
            # Check if preempted
            if hasattr(intersection_agent, 'is_preempted'):
                state['is_preempted'] = intersection_agent.is_preempted
                
        except Exception as e:
            logging.debug(f"Error extracting intersection state: {e}")
            
        return state
    
    def _ambulance_state_changed(self, ambulance_id: str, current_state: Dict) -> bool:
        """Check if ambulance state changed significantly"""
        
        if ambulance_id not in self.last_ambulance_states:
            return True
            
        last_state = self.last_ambulance_states[ambulance_id]
        
        # Check for significant changes
        speed_change = abs(current_state.get('speed_kmph', 0) - last_state.get('speed_kmph', 0))
        intersection_change = current_state.get('upcoming_intersection') != last_state.get('upcoming_intersection')
        eta_change = abs(current_state.get('eta_seconds', 0) - last_state.get('eta_seconds', 0))
        
        return speed_change > 5 or intersection_change or eta_change > 10
    
    def _intersection_state_changed(self, intersection_id: str, current_state: Dict) -> bool:
        """Check if intersection state changed"""
        
        if intersection_id not in self.last_intersection_states:
            return True
            
        last_state = self.last_intersection_states[intersection_id]
        
        # Check for state changes
        signal_change = current_state.get('signal_state') != last_state.get('signal_state')
        preemption_change = current_state.get('is_preempted') != last_state.get('is_preempted')
        
        # Check countdown change (update every 5 seconds to avoid too frequent updates)
        time_since_update = (datetime.now() - last_state.get('last_update', datetime.now())).total_seconds()
        countdown_update = time_since_update > 5
        
        return signal_change or preemption_change or countdown_update

# Convenient wrapper functions
def create_visualized_simulation(route_intersections: List[str], 
                               duration_minutes: int = 15) -> VisualizationIntegrator:
    """
    Create a simulation with integrated visualization
    
    Args:
        route_intersections: List of intersection IDs for ambulance route
        duration_minutes: Expected simulation duration
        
    Returns:
        VisualizationIntegrator instance ready to run
    """
    
    # Create simulation
    simulation = EmergencySimulation()
    
    # Create integrator
    integrator = VisualizationIntegrator(simulation)
    integrator.setup_visualization(route_intersections, duration_minutes)
    
    return integrator

def run_simulation_with_visualization(route_intersections: List[str],
                                    duration_minutes: int = 15,
                                    scenario_name: str = "emergency_response"):
    """
    Run emergency vehicle simulation with real-time visualization
    
    Args:
        route_intersections: Ambulance route as list of intersection IDs
        duration_minutes: Simulation duration
        scenario_name: Name of the scenario
    """
    
    print(f"🚑 Starting Emergency Vehicle Simulation with Visualization")
    print(f"   📍 Route: {' → '.join(route_intersections)}")
    print(f"   ⏱️  Duration: {duration_minutes} minutes")
    print(f"   🎯 Scenario: {scenario_name}")
    
    integrator = None
    
    try:
        # Create integrated simulation
        integrator = create_visualized_simulation(route_intersections, duration_minutes)
        
        # Start visualization
        integrator.start_visualization()
        
        print("\n🎮 Controls:")
        print("   • Close the matplotlib window to stop")
        print("   • Press Ctrl+C in terminal to interrupt")
        print("   • Watch real-time ambulance movement and signal preemption!")
        
        # Keep simulation running
        while integrator.is_visualizing:
            time.sleep(1)
            
    except KeyboardInterrupt:
        print("\n⏹️  Simulation interrupted by user")
        
    except Exception as e:
        print(f"\n❌ Simulation error: {e}")
        import traceback
        traceback.print_exc()
        
    finally:
        if integrator:
            integrator.stop_visualization()
        print("✅ Simulation completed")

# Example usage
def demo_bangalore_visualization():
    """Demo visualization with Bangalore intersections"""
    
    # Sample Bangalore route
    bangalore_route = [
        'KORAMANGALA', 'BTM_LAYOUT', 'SILK_BOARD', 
        'HSR_LAYOUT', 'ELECTRONIC_CITY'
    ]
    
    run_simulation_with_visualization(
        route_intersections=bangalore_route,
        duration_minutes=10,
        scenario_name="bangalore_emergency_response"
    )

if __name__ == "__main__":
    demo_bangalore_visualization()