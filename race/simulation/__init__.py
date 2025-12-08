"""
Simulation Framework for Emergency Vehicle Preemption System

This module provides comprehensive simulation capabilities for POC demonstration:
- Multi-agent coordination simulation
- Realistic traffic and timing simulation  
- Event-driven and real-time simulation modes
- Comprehensive logging and monitoring
- Bangalore-specific scenarios
"""

import json
import time
import threading
import logging
import random
from typing import List, Dict, Optional, Callable
from datetime import datetime, timedelta
from dataclasses import asdict

from race.models import Location, Priority, RideStatus, IntersectionStatus
from race.agents.central_registry import CentralRegistryServer
from race.agents.ambulance import AmbulanceAgent  
from race.agents.intersection import IntersectionAgent
from race.utils import (
    generate_bangalore_intersections, haversine_distance,
    format_duration, is_within_bangalore_bounds
)


class SimulationEvent:
    """Represents a simulation event"""
    def __init__(self, timestamp: datetime, event_type: str, data: dict):
        self.timestamp = timestamp
        self.event_type = event_type
        self.data = data
    
    def __lt__(self, other):
        return self.timestamp < other.timestamp


class SimulationScenario:
    """Predefined simulation scenarios for POC demonstration"""
    
    @staticmethod
    def bangalore_rush_hour():
        """Peak traffic scenario in Bangalore"""
        return {
            "name": "Bangalore Rush Hour Emergency",
            "description": "Critical ambulance during peak traffic hours",
            "start_time": datetime.now(),
            "duration_minutes": 15,
            "ambulances": [
                {
                    "ambulance_id": "AMB_001",
                    "source": Location(12.9716, 77.5946),  # Koramangala
                    "destination": Location(12.9698, 77.7500),  # Whitefield Hospital
                    "priority": Priority.CRITICAL,
                    "delay_minutes": 0
                }
            ],
            "intersections": 15,
            "traffic_density": "high",
            "special_events": [
                {"time_offset": 300, "type": "traffic_jam", "intersection": "KORAMANGALA"},
                {"time_offset": 600, "type": "signal_malfunction", "intersection": "MARATHAHALLI"}
            ]
        }
    
    @staticmethod
    def multiple_ambulances():
        """Multiple ambulances scenario"""
        return {
            "name": "Multiple Emergency Response",
            "description": "Two ambulances with overlapping routes",
            "start_time": datetime.now(),
            "duration_minutes": 20,
            "ambulances": [
                {
                    "ambulance_id": "AMB_001", 
                    "source": Location(12.9173, 77.6220),  # Silk Board
                    "destination": Location(12.9352, 77.6245),  # Electronic City
                    "priority": Priority.CRITICAL,
                    "delay_minutes": 0
                },
                {
                    "ambulance_id": "AMB_002",
                    "source": Location(12.9784, 77.6408),  # Indiranagar
                    "destination": Location(12.9249, 77.5751),  # Banashankari
                    "priority": Priority.HIGH, 
                    "delay_minutes": 3
                }
            ],
            "intersections": 20,
            "traffic_density": "medium",
            "special_events": []
        }
    
    @staticmethod
    def night_emergency():
        """Low traffic night scenario"""
        return {
            "name": "Night Emergency Response",
            "description": "Emergency during low traffic hours",
            "start_time": datetime.now(),
            "duration_minutes": 10,
            "ambulances": [
                {
                    "ambulance_id": "AMB_003",
                    "source": Location(12.9096, 77.5853),  # JP Nagar
                    "destination": Location(12.9246, 77.5837),  # Jayanagar Hospital
                    "priority": Priority.HIGH,
                    "delay_minutes": 0
                }
            ],
            "intersections": 8,
            "traffic_density": "low",
            "special_events": []
        }


class EmergencySimulation:
    """
    Comprehensive simulation engine for the Emergency Vehicle Preemption System
    """
    
    def __init__(self, scenario: dict = None, config: dict = None):
        self.scenario = scenario or SimulationScenario.bangalore_rush_hour()
        self.config = config or {}
        self.logger = self._setup_logging()
        
        # Simulation state
        self.running = False
        self.simulation_start_time: Optional[datetime] = None
        self.simulation_end_time: Optional[datetime] = None
        self.current_simulation_time: Optional[datetime] = None
        
        # Agents
        self.central_registry: Optional[CentralRegistryServer] = None
        self.ambulances: Dict[str, AmbulanceAgent] = {}
        self.intersections: Dict[str, IntersectionAgent] = {}
        
        # Event tracking
        self.simulation_events: List[SimulationEvent] = []
        self.performance_metrics: Dict = {}
        
        # Configuration
        self.real_time_factor = self.config.get("real_time_factor", 1.0)  # 1.0 = real time
        self.enable_logging = self.config.get("enable_logging", True)
        self.enable_real_time_display = self.config.get("enable_real_time_display", True)
        
        # Callbacks for monitoring
        self.on_ride_started: Optional[Callable] = None
        self.on_intersection_preempted: Optional[Callable] = None
        self.on_ambulance_crossed: Optional[Callable] = None
        self.on_ride_completed: Optional[Callable] = None
        
        self.logger.info(f"Emergency Simulation initialized: {self.scenario['name']}")
    
    def _setup_logging(self) -> logging.Logger:
        """Setup logging for the simulation"""
        logging.basicConfig(
            level=logging.INFO,
            format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
        )
        return logging.getLogger("EmergencySimulation")
    
    def setup(self):
        """Setup all simulation components"""
        try:
            self.logger.info("Setting up simulation components...")
            
            # Initialize Central Registry
            self._setup_central_registry()
            
            # Initialize Intersections  
            self._setup_intersections()
            
            # Initialize Ambulances
            self._setup_ambulances()
            
            # Setup monitoring
            self._setup_monitoring()
            
            self.logger.info("Simulation setup complete")
            
        except Exception as e:
            self.logger.error(f"Error during simulation setup: {e}")
            raise
    
    def _setup_central_registry(self):
        """Initialize Central Registry Server"""
        config = {
            "eta_threshold_seconds": 180,
            "location_update_interval": 30,
            "heartbeat_interval": 30
        }
        
        self.central_registry = CentralRegistryServer(config=config)
        self.logger.info("Central Registry Server initialized")
    
    def _setup_intersections(self):
        """Initialize intersection agents using database intersection IDs"""
        intersection_count = self.scenario.get("intersections", 10)
        
        # Generate intersections for the scenario
        intersection_data = generate_bangalore_intersections(intersection_count)
        
        for i, data in enumerate(intersection_data[:intersection_count]):
            # Use the actual intersection_id from the database instead of INT_XXX
            intersection_id = data["intersection_id"]
            
            # Create signal configuration
            signal_config = {}
            for j in range(data["signal_count"]):
                signal_id = f"{intersection_id}_{j+1}"
                directions = ["North", "East", "South", "West"]
                signal_config[signal_id] = {
                    "direction": directions[j % len(directions)],
                    "normal_green_time": random.randint(25, 45)
                }
            
            # Create intersection agent with database intersection_id
            intersection_agent = IntersectionAgent(
                intersection_id=intersection_id,
                signal_config=signal_config,
                central_registry_interface=self.central_registry
            )
            
            # Register intersection agent with central registry
            self.central_registry.register_intersection_agent(intersection_id, intersection_agent)
            
            self.intersections[intersection_id] = intersection_agent
        
        self.logger.info(f"Initialized {len(self.intersections)} intersection agents")
    
    def _setup_ambulances(self):
        """Initialize ambulance agents"""
        for ambulance_config in self.scenario["ambulances"]:
            ambulance_id = ambulance_config["ambulance_id"]
            
            config = {
                "location_update_interval": 5,  # Reduced from 30 to see enhanced logging quickly
                "speed_variation": 0.2
            }
            
            ambulance_agent = AmbulanceAgent(
                ambulance_id=ambulance_id,
                central_registry_interface=self.central_registry,
                config=config
            )
            
            # Setup callbacks for monitoring
            ambulance_agent.on_location_update = self._on_ambulance_location_update
            ambulance_agent.on_ride_completed = self._on_ambulance_ride_completed
            
            self.ambulances[ambulance_id] = ambulance_agent
        
        self.logger.info(f"Initialized {len(self.ambulances)} ambulance agents")
    
    def _setup_monitoring(self):
        """Setup simulation monitoring and metrics collection"""
        self.performance_metrics = {
            "simulation_start": None,
            "simulation_end": None,
            "total_rides": 0,
            "completed_rides": 0,
            "total_intersections_preempted": 0,
            "average_response_time": 0,
            "total_travel_time": 0,
            "total_expected_time": 0,  # Without preemption system
            "total_time_saved": 0,
            "preemption_effectiveness": 0
        }
    
    def start(self):
        """Start the simulation"""
        try:
            self.logger.info(f"Starting simulation: {self.scenario['name']}")
            
            self.running = True
            self.simulation_start_time = datetime.now()
            self.current_simulation_time = self.simulation_start_time
            self.performance_metrics["simulation_start"] = self.simulation_start_time
            
            # Start all agents
            self.central_registry.start()
            
            for intersection in self.intersections.values():
                intersection.start()
            
            # Start ambulance rides with delays
            self._schedule_ambulance_rides()
            
            # Start simulation monitoring thread
            if self.enable_real_time_display:
                threading.Thread(target=self._real_time_display_loop, daemon=True).start()
            
            # Start event processing
            threading.Thread(target=self._event_processing_loop, daemon=True).start()
            
            # Add simulation events
            self._schedule_scenario_events()
            
            self.logger.info("Simulation started successfully")
            
        except Exception as e:
            self.logger.error(f"Error starting simulation: {e}")
            self.stop()
            raise
    
    def _schedule_ambulance_rides(self):
        """Schedule ambulance rides based on scenario"""
        for ambulance_config in self.scenario["ambulances"]:
            delay_seconds = ambulance_config.get("delay_minutes", 0) * 60
            
            def start_ride(config=ambulance_config):
                time.sleep(delay_seconds)
                if self.running:
                    ambulance = self.ambulances[config["ambulance_id"]]
                    response = ambulance.start_ride(
                        config["source"],
                        config["destination"], 
                        config["priority"]
                    )
                    
                    if response.get("status") == "success":
                        self.performance_metrics["total_rides"] += 1
                        self._log_simulation_event("ride_started", {
                            "ambulance_id": config["ambulance_id"],
                            "source": config["source"].to_dict(),
                            "destination": config["destination"].to_dict(),
                            "priority": config["priority"].value,
                            "response": response
                        })
                        
                        if self.on_ride_started:
                            self.on_ride_started(config["ambulance_id"], response)
                    
                    self.logger.info(f"Started ride for {config['ambulance_id']}: {response}")
            
            threading.Thread(target=start_ride, daemon=True).start()
    
    def _schedule_scenario_events(self):
        """Schedule special scenario events"""
        for event_config in self.scenario.get("special_events", []):
            delay_seconds = event_config["time_offset"]
            
            def trigger_event(config=event_config):
                time.sleep(delay_seconds)
                if self.running:
                    self._handle_special_event(config)
            
            threading.Thread(target=trigger_event, daemon=True).start()
    
    def _handle_special_event(self, event_config: dict):
        """Handle special scenario events"""
        event_type = event_config["type"]
        
        if event_type == "traffic_jam":
            intersection_id = event_config["intersection"]
            if intersection_id in self.intersections:
                # Simulate traffic jam by increasing signal timings
                intersection = self.intersections[intersection_id]
                self.logger.warning(f"Traffic jam simulated at {intersection_id}")
                
        elif event_type == "signal_malfunction":
            intersection_id = event_config["intersection"]
            if intersection_id in self.intersections:
                intersection = self.intersections[intersection_id]
                intersection.status = IntersectionStatus.MAINTENANCE
                self.logger.warning(f"Signal malfunction simulated at {intersection_id}")
        
        self._log_simulation_event("special_event", event_config)
    
    def _real_time_display_loop(self):
        """Real-time display of simulation status"""
        while self.running:
            try:
                self._print_simulation_status()
                time.sleep(5)  # Update every 5 seconds
                
            except Exception as e:
                self.logger.error(f"Error in real-time display: {e}")
                time.sleep(10)
    
    def _event_processing_loop(self):
        """Process simulation events"""
        while self.running:
            try:
                # Check for ride completions and update metrics
                for ambulance_id, ambulance in self.ambulances.items():
                    if (ambulance.ride_status == RideStatus.COMPLETED and 
                        ambulance.current_ride_id):
                        # Ride completed
                        pass
                
                time.sleep(1)
                
            except Exception as e:
                self.logger.error(f"Error in event processing: {e}")
                time.sleep(5)
    
    def _print_simulation_status(self):
        """Print current simulation status"""
        if not self.enable_real_time_display:
            return
        
        elapsed = datetime.now() - self.simulation_start_time
        
        print("\n" + "="*60)
        print(f"EMERGENCY VEHICLE PREEMPTION SIMULATION")
        print(f"Scenario: {self.scenario['name']}")
        print(f"Elapsed Time: {format_duration(int(elapsed.total_seconds()))}")
        print("="*60)
        
        # Central Registry Status
        registry_status = self.central_registry.get_status()
        print(f"Central Registry: {registry_status['active_rides']} active rides, "
              f"{registry_status['active_intersections']} active intersections")
        
        # Ambulance Status
        print("\nAMBULANCES:")
        for ambulance_id, ambulance in self.ambulances.items():
            status = ambulance.get_status()
            if status["current_location"]:
                print(f"  {ambulance_id}: {status['ride_status']} - "
                      f"Loc: {status['current_location']['latitude']:.4f},"
                      f"{status['current_location']['longitude']:.4f} - "
                      f"Speed: {status['speed_kmph']:.1f} km/h")
            else:
                print(f"  {ambulance_id}: {status['ride_status']}")
        
        # Intersection Status (show a few)
        active_intersections = [i for i in self.intersections.values() 
                              if i.preemption_active or i.status == IntersectionStatus.ACTIVE]
        if active_intersections:
            print("\nINTERSECTIONS (Sample):")
            for intersection in active_intersections[:3]:
                status = intersection.get_status()
                preemption = "PREEMPTION" if status["preemption_active"] else "NORMAL"
                print(f"  {intersection.intersection_id}: {preemption} - "
                      f"Active: {status['active_signal']} - "
                      f"Status: {status['status']}")
        
        # Performance Metrics
        print(f"\nPERFORMANCE:")
        print(f"  Total Rides: {self.performance_metrics['total_rides']}")
        print(f"  Completed: {self.performance_metrics['completed_rides']}")
        print(f"  Intersections Preempted: {self.performance_metrics['total_intersections_preempted']}")
        print("="*60)
    
    def _on_ambulance_location_update(self, ambulance_agent, message, response):
        """Callback for ambulance location updates"""
        # Track metrics and events
        if response.get("eta_seconds"):
            self._log_simulation_event("location_update", {
                "ambulance_id": ambulance_agent.ambulance_id,
                "location": message.current_location.to_dict(),
                "eta_seconds": response.get("eta_seconds"),
                "upcoming_intersection": response.get("upcoming_intersection")
            })
    
    def _on_ambulance_ride_completed(self, ambulance_agent, ride_data):
        """Callback for ride completion"""
        duration_seconds = ride_data.get("duration_seconds", 0)
        
        # Calculate expected time without preemption system (estimate 40-60% longer in traffic)
        # Based on number of intersections and typical delays
        intersections_passed = len(ambulance_agent.route_intersections) if hasattr(ambulance_agent, 'route_intersections') else 6
        expected_delay_per_intersection = 45  # Average 45s delay per intersection without preemption
        expected_extra_time = intersections_passed * expected_delay_per_intersection
        expected_total_time = duration_seconds + expected_extra_time
        
        time_saved = expected_total_time - duration_seconds
        
        # Update metrics
        self.performance_metrics["completed_rides"] += 1
        self.performance_metrics["total_travel_time"] += duration_seconds
        self.performance_metrics["total_expected_time"] += expected_total_time
        self.performance_metrics["total_time_saved"] += time_saved
        
        self.logger.info(
            f"🎯 RIDE COMPLETED: {ambulance_agent.ambulance_id} - "
            f"Actual: {self._format_duration(int(duration_seconds))}, "
            f"Expected without system: {self._format_duration(int(expected_total_time))}, "
            f"Time saved: {self._format_duration(int(time_saved))}"
        )
        
        self._log_simulation_event("ride_completed", {
            "ambulance_id": ambulance_agent.ambulance_id,
            "ride_id": ride_data.get("ride_id"),
            "duration_seconds": duration_seconds,
            "expected_duration_seconds": expected_total_time,
            "time_saved_seconds": time_saved,
            "intersections_passed": intersections_passed,
            "final_distance_meters": ride_data.get("final_distance_meters"),
        })
        
        if self.on_ride_completed:
            self.on_ride_completed(ambulance_agent, ride_data)
        
        self.logger.info(f"Ride completed for {ambulance_agent.ambulance_id}")
    
    def _log_simulation_event(self, event_type: str, data: dict):
        """Log simulation event"""
        event = SimulationEvent(
            timestamp=datetime.now(),
            event_type=event_type,
            data=data
        )
        self.simulation_events.append(event)
    
    def stop(self):
        """Stop the simulation"""
        self.running = False
        self.simulation_end_time = datetime.now()
        self.performance_metrics["simulation_end"] = self.simulation_end_time
        
        # Stop all agents
        if self.central_registry:
            self.central_registry.stop()
        
        for ambulance in self.ambulances.values():
            ambulance.shutdown()
        
        for intersection in self.intersections.values():
            intersection.stop()
        
        # Calculate final metrics
        self._calculate_final_metrics()
        
        self.logger.info("Simulation stopped")
    
    def _format_duration(self, seconds: int) -> str:
        """Format duration in human readable format"""
        if seconds < 60:
            return f"{seconds}s"
        elif seconds < 3600:
            return f"{seconds//60}m {seconds%60}s"
        else:
            return f"{seconds//3600}h {(seconds%3600)//60}m {seconds%60}s"
    
    def _calculate_final_metrics(self):
        """Calculate final performance metrics"""
        if self.performance_metrics["completed_rides"] > 0:
            self.performance_metrics["average_response_time"] = (
                self.performance_metrics["total_travel_time"] / 
                self.performance_metrics["completed_rides"]
            )
        
        # Count preemption events
        preemption_events = [e for e in self.simulation_events 
                           if e.event_type in ["preemption_started", "intersection_preempted"]]
        self.performance_metrics["total_intersections_preempted"] = len(preemption_events)
        
        # Calculate preemption effectiveness (simplified)
        if self.performance_metrics["total_rides"] > 0:
            self.performance_metrics["preemption_effectiveness"] = (
                self.performance_metrics["total_intersections_preempted"] / 
                self.performance_metrics["total_rides"]
            )
    
    def get_simulation_report(self) -> dict:
        """Generate comprehensive simulation report"""
        return {
            "scenario": self.scenario,
            "performance_metrics": self.performance_metrics,
            "total_events": len(self.simulation_events),
            "event_summary": self._get_event_summary(),
            "agent_status": {
                "central_registry": self.central_registry.get_status() if self.central_registry else None,
                "ambulances": {aid: amb.get_status() for aid, amb in self.ambulances.items()},
                "intersections": {iid: inter.get_status() for iid, inter in self.intersections.items()}
            }
        }
    
    def _get_event_summary(self) -> dict:
        """Get summary of simulation events"""
        event_counts = {}
        for event in self.simulation_events:
            event_counts[event.event_type] = event_counts.get(event.event_type, 0) + 1
        
        return event_counts
    
    def save_results(self, filename: str):
        """Save simulation results to file"""
        report = self.get_simulation_report()
        
        with open(filename, 'w') as f:
            json.dump(report, f, indent=2, default=str)
        
        self.logger.info(f"Simulation results saved to {filename}")


# Convenience functions for running predefined scenarios

def run_bangalore_rush_hour_demo():
    """Run Bangalore rush hour demonstration"""
    scenario = SimulationScenario.bangalore_rush_hour()
    
    simulation = EmergencySimulation(
        scenario=scenario,
        config={
            "real_time_factor": 1.0,
            "enable_real_time_display": True
        }
    )
    
    try:
        simulation.setup()
        simulation.start()
        
        # Run for scenario duration
        duration_seconds = scenario["duration_minutes"] * 60
        time.sleep(duration_seconds)
        
        simulation.stop()
        
        # Print final report
        report = simulation.get_simulation_report()
        print("\n\nSIMULATION COMPLETE!")
        print("="*50)
        print(f"Scenario: {scenario['name']}")
        print(f"Total Rides: {report['performance_metrics']['total_rides']}")
        print(f"Completed Rides: {report['performance_metrics']['completed_rides']}")
        print(f"Average Response Time: {format_duration(int(report['performance_metrics']['average_response_time']))}")
        print(f"Intersections Preempted: {report['performance_metrics']['total_intersections_preempted']}")
        print(f"Preemption Effectiveness: {report['performance_metrics']['preemption_effectiveness']:.2f}")
        
        # Save results
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        filename = f"simulation_results_{timestamp}.json"
        simulation.save_results(filename)
        
        return report
        
    except Exception as e:
        simulation.logger.error(f"Simulation error: {e}")
        simulation.stop()
        raise


def run_multiple_ambulances_demo():
    """Run multiple ambulances demonstration"""
    scenario = SimulationScenario.multiple_ambulances()
    
    simulation = EmergencySimulation(scenario=scenario)
    
    try:
        simulation.setup()
        simulation.start()
        
        duration_seconds = scenario["duration_minutes"] * 60
        time.sleep(duration_seconds)
        
        simulation.stop()
        return simulation.get_simulation_report()
        
    except Exception as e:
        simulation.logger.error(f"Simulation error: {e}")
        simulation.stop()
        raise


# For testing and development
if __name__ == "__main__":
    print("Emergency Vehicle Preemption System - Simulation Demo")
    print("="*60)
    
    try:
        print("Starting Bangalore Rush Hour scenario...")
        report = run_bangalore_rush_hour_demo()
        print("Simulation completed successfully!")
        
    except KeyboardInterrupt:
        print("\nSimulation interrupted by user")
    except Exception as e:
        print(f"Simulation failed: {e}")