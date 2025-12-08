"""
Emergency Vehicle Preemption System - Package Initialization

This package implements a smart, multi-agent system for Indian traffic
to manage and maintain a rolling green corridor for ambulances.
"""

__version__ = "1.0.0"
__author__ = "Emergency Vehicle Preemption Team"
__description__ = "Smart Emergency Vehicle Preemption System for Indian Traffic"

from .models import (
    Location, Priority, RideStatus, IntersectionStatus,
    SignalPhase, TrafficDensity, PreemptionAction,
    Intersection, Signal, AmbulanceRide, PreemptionPlan,
    RideStartMessage, LocationUpdateMessage, AmbulanceApproachingMessage,
    HeartbeatMessage
)

from .agents import (
    CentralRegistryServer, AmbulanceAgent, IntersectionAgent
)

from .simulation import EmergencySimulation, SimulationScenario

from .utils import (
    haversine_distance, calculate_eta_seconds,
    generate_bangalore_intersections, generate_ambulance_route,
    determine_ambulance_lane_signal, generate_traffic_density
)

__all__ = [
    # Models
    "Location", "Priority", "RideStatus", "IntersectionStatus",
    "SignalPhase", "TrafficDensity", "PreemptionAction",
    "Intersection", "Signal", "AmbulanceRide", "PreemptionPlan",
    "RideStartMessage", "LocationUpdateMessage", "AmbulanceApproachingMessage",
    "HeartbeatMessage",
    
    # Agents
    "CentralRegistryServer", "AmbulanceAgent", "IntersectionAgent",
    
    # Simulation
    "EmergencySimulation", "SimulationScenario",
    
    # Utilities
    "haversine_distance", "calculate_eta_seconds",
    "generate_bangalore_intersections", "generate_ambulance_route",
    "determine_ambulance_lane_signal", "generate_traffic_density"
]