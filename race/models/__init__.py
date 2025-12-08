"""
Data models for the Emergency Vehicle Preemption System
"""

from dataclasses import dataclass, field
from typing import List, Dict, Optional, Any
from datetime import datetime
from enum import Enum
import uuid
import json


class IntersectionStatus(Enum):
    ACTIVE = "active"
    INACTIVE = "inactive"
    MAINTENANCE = "maintenance"


class SignalPhase(Enum):
    RED = "red"
    YELLOW = "yellow"
    GREEN = "green"


class TrafficDensity(Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"


class RideStatus(Enum):
    ACTIVE = "active"
    COMPLETED = "completed"
    CANCELLED = "cancelled"


class Priority(Enum):
    CRITICAL = "critical"
    HIGH = "high"
    MEDIUM = "medium"


class PreemptionAction(Enum):
    COMPLETE_CURRENT = "COMPLETE_CURRENT"
    PREEMPTION_GREEN = "PREEMPTION_GREEN"
    REDUCED_GREEN = "REDUCED_GREEN"
    MINIMAL_GREEN = "MINIMAL_GREEN"
    SKIP_THIS_CYCLE = "SKIP_THIS_CYCLE"
    EMERGENCY_OVERRIDE = "EMERGENCY_OVERRIDE"
    EXTEND_GREEN = "EXTEND_GREEN"


@dataclass
class Location:
    """Geographic location with latitude and longitude"""
    latitude: float
    longitude: float
    
    def to_dict(self) -> dict:
        return {"latitude": self.latitude, "longitude": self.longitude}


@dataclass
class Signal:
    """Traffic signal information"""
    signal_id: str
    intersection_id: str
    direction: str  # North, South, East, West
    current_phase: SignalPhase = SignalPhase.RED
    phase_remaining_seconds: int = 0
    last_updated: datetime = field(default_factory=datetime.now)
    traffic_density: TrafficDensity = TrafficDensity.MEDIUM


@dataclass
class Intersection:
    """Intersection with its signals and status"""
    intersection_id: str
    location: Location
    signal_count: int
    status: IntersectionStatus = IntersectionStatus.ACTIVE
    last_heartbeat: datetime = field(default_factory=datetime.now)
    signals: List[Signal] = field(default_factory=list)
    
    def to_dict(self) -> dict:
        return {
            "intersection_id": self.intersection_id,
            "location": self.location.to_dict(),
            "signal_count": self.signal_count,
            "status": self.status.value,
            "last_heartbeat": self.last_heartbeat.isoformat(),
            "signals": [
                {
                    "signal_id": s.signal_id,
                    "direction": s.direction,
                    "current_phase": s.current_phase.value,
                    "phase_remaining_seconds": s.phase_remaining_seconds,
                    "traffic_density": s.traffic_density.value
                }
                for s in self.signals
            ]
        }


@dataclass
class PhaseAction:
    """Individual signal phase action in a preemption plan"""
    action: PreemptionAction
    duration: int
    start_time_offset: int = 0
    normal_duration: int = 0
    hold_until_crossed: bool = False
    expected_ambulance_arrival_offset: Optional[int] = None


@dataclass
class PreemptionPlan:
    """Complete preemption plan for an intersection"""
    ride_id: str
    intersection_id: str
    ambulance_lane_signal: str
    plan_version: int
    calculated_at: datetime
    execution_start_time: datetime
    phase_schedule: Dict[str, PhaseAction]
    total_preemption_duration: int
    estimated_ambulance_wait: int = 0
    cross_traffic_delay_total: int = 0
    fairness_score: float = 0.0
    
    def to_dict(self) -> dict:
        return {
            "ride_id": self.ride_id,
            "intersection_id": self.intersection_id,
            "ambulance_lane_signal": self.ambulance_lane_signal,
            "plan_version": self.plan_version,
            "calculated_at": self.calculated_at.isoformat(),
            "execution_start_time": self.execution_start_time.isoformat(),
            "phase_schedule": {
                signal_id: {
                    "action": action.action.value,
                    "duration": action.duration,
                    "start_time_offset": action.start_time_offset,
                    "normal_duration": action.normal_duration,
                    "hold_until_crossed": action.hold_until_crossed,
                    "expected_ambulance_arrival_offset": action.expected_ambulance_arrival_offset
                }
                for signal_id, action in self.phase_schedule.items()
            },
            "total_preemption_duration": self.total_preemption_duration,
            "estimated_ambulance_wait": self.estimated_ambulance_wait,
            "cross_traffic_delay_total": self.cross_traffic_delay_total,
            "fairness_score": self.fairness_score
        }


@dataclass
class AmbulanceRide:
    """Active ambulance ride information"""
    ride_id: str = field(default_factory=lambda: str(uuid.uuid4()))
    ambulance_id: str = ""
    source_location: Optional[Location] = None
    destination_location: Optional[Location] = None
    intersection_list: List[str] = field(default_factory=list)
    current_intersection_index: int = 0
    upcoming_intersection: Optional[str] = None
    ambulance_lane_signal: Optional[str] = None
    upcoming_intersection_plan: Optional[PreemptionPlan] = None
    last_location: Optional[Location] = None
    last_location_timestamp: Optional[datetime] = None
    last_eta_seconds: Optional[int] = None
    status: RideStatus = RideStatus.ACTIVE
    priority: Priority = Priority.HIGH
    created_at: datetime = field(default_factory=datetime.now)
    
    def to_dict(self) -> dict:
        return {
            "ride_id": self.ride_id,
            "ambulance_id": self.ambulance_id,
            "source_location": self.source_location.to_dict() if self.source_location else None,
            "destination_location": self.destination_location.to_dict() if self.destination_location else None,
            "intersection_list": self.intersection_list,
            "current_intersection_index": self.current_intersection_index,
            "upcoming_intersection": self.upcoming_intersection,
            "ambulance_lane_signal": self.ambulance_lane_signal,
            "upcoming_intersection_plan": self.upcoming_intersection_plan.to_dict() if self.upcoming_intersection_plan else None,
            "last_location": self.last_location.to_dict() if self.last_location else None,
            "last_location_timestamp": self.last_location_timestamp.isoformat() if self.last_location_timestamp else None,
            "last_eta_seconds": self.last_eta_seconds,
            "status": self.status.value,
            "priority": self.priority.value,
            "created_at": self.created_at.isoformat()
        }


# Message classes for inter-agent communication

@dataclass
class RideStartMessage:
    """Message sent by ambulance to start a ride"""
    message_type: str = "RIDE_START"
    ambulance_id: str = ""
    source_location: Optional[Location] = None
    destination_location: Optional[Location] = None
    priority: Priority = Priority.HIGH
    timestamp: datetime = field(default_factory=datetime.now)
    
    def to_dict(self) -> dict:
        return {
            "message_type": self.message_type,
            "ambulance_id": self.ambulance_id,
            "source_location": self.source_location.to_dict() if self.source_location else None,
            "destination_location": self.destination_location.to_dict() if self.destination_location else None,
            "priority": self.priority.value,
            "timestamp": self.timestamp.isoformat()
        }


@dataclass
class LocationUpdateMessage:
    """Message sent by ambulance with location updates"""
    message_type: str = "LOCATION_UPDATE"
    ambulance_id: str = ""
    ride_id: str = ""
    current_location: Optional[Location] = None
    speed_kmph: float = 0.0
    heading_degrees: float = 0.0
    timestamp: datetime = field(default_factory=datetime.now)
    
    def to_dict(self) -> dict:
        return {
            "message_type": self.message_type,
            "ambulance_id": self.ambulance_id,
            "ride_id": self.ride_id,
            "current_location": self.current_location.to_dict() if self.current_location else None,
            "speed_kmph": self.speed_kmph,
            "heading_degrees": self.heading_degrees,
            "timestamp": self.timestamp.isoformat()
        }


@dataclass
class AmbulanceApproachingMessage:
    """Message sent from central registry to intersection agent"""
    message_type: str = "AMBULANCE_APPROACHING"
    ride_id: str = ""
    ambulance_id: str = ""
    intersection_id: str = ""
    ambulance_lane_signal: str = ""
    eta_seconds: int = 0
    priority: Priority = Priority.HIGH
    current_speed_kmph: float = 0.0
    timestamp: datetime = field(default_factory=datetime.now)
    
    def to_dict(self) -> dict:
        return {
            "message_type": self.message_type,
            "ride_id": self.ride_id,
            "ambulance_id": self.ambulance_id,
            "intersection_id": self.intersection_id,
            "ambulance_lane_signal": self.ambulance_lane_signal,
            "eta_seconds": self.eta_seconds,
            "priority": self.priority.value,
            "current_speed_kmph": self.current_speed_kmph,
            "timestamp": self.timestamp.isoformat()
        }


@dataclass
class HeartbeatMessage:
    """Heartbeat message from intersection agent"""
    message_type: str = "HEARTBEAT"
    intersection_id: str = ""
    status: IntersectionStatus = IntersectionStatus.ACTIVE
    signal_statuses: Dict[str, dict] = field(default_factory=dict)
    timestamp: datetime = field(default_factory=datetime.now)
    
    def to_dict(self) -> dict:
        return {
            "message_type": self.message_type,
            "intersection_id": self.intersection_id,
            "status": self.status.value,
            "signal_statuses": self.signal_statuses,
            "timestamp": self.timestamp.isoformat()
        }