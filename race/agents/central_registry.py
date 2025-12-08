"""
Central Registry Server Agent

This agent orchestrates the entire Emergency Vehicle Preemption system:
- Manages ambulance rides and tracks their progress
- Maintains registry of intersections and their status
- Coordinates communication between ambulances and intersection agents
- Validates preemption plans and handles plan revisions
"""

import json
import threading
import time
import logging
from typing import Dict, List, Optional
from datetime import datetime, timedelta
from dataclasses import asdict

from race.models import (
    Intersection, AmbulanceRide, Location, RideStatus, IntersectionStatus,
    RideStartMessage, LocationUpdateMessage, AmbulanceApproachingMessage,
    HeartbeatMessage, PreemptionPlan, Priority, Signal, SignalPhase, TrafficDensity
)
from race.utils import (
    generate_bangalore_intersections, generate_ambulance_route,
    calculate_eta_seconds, determine_ambulance_lane_signal,
    haversine_distance, add_realistic_noise_to_eta, 
    get_time_of_day_traffic_multiplier
)
from race.database import get_database


class CentralRegistryServer:
    """
    Central Registry Server Agent
    
    Responsibilities:
    1. Maintain intersection registry and health monitoring
    2. Track active ambulance rides
    3. Calculate ETAs and coordinate preemption requests
    4. Validate and manage preemption plans
    5. Handle communication with intersection and ambulance agents
    """
    
    def __init__(self, config: dict = None):
        self.config = config or {}
        self.logger = self._setup_logging()
        
        # Database connection
        self.db = get_database()
        
        # In-memory caches for performance (synchronized with database)
        self.intersections: Dict[str, Intersection] = {}
        self.active_rides: Dict[str, AmbulanceRide] = {}
        self.ride_events: List[dict] = []
        
        # Smart preemption plan management
        self.active_preemption_plans: Dict[str, dict] = {}  # Key: "ride_id:intersection_id"
        self.plan_eta_tolerance_seconds = 30  # Tolerance for ETA deviation before re-calculation
        
        # Performance tracking
        self.intersections_preempted = 0  # Counter for successfully preempted intersections
        
        # Communication interfaces (for POC, we'll use in-memory message queues)
        self.message_queues = {
            "ambulance_messages": [],
            "intersection_messages": [],
            "outbound_messages": []
        }
        
        # Intersection agent interfaces for communication
        self.intersection_interfaces: Dict[str, 'IntersectionAgent'] = {}
        
        # Configuration
        self.eta_threshold_seconds = self.config.get("eta_threshold_seconds", 180)
        self.location_update_interval = self.config.get("location_update_interval", 30)
        self.heartbeat_interval = self.config.get("heartbeat_interval", 60)
        self.heartbeat_timeout = self.config.get("heartbeat_timeout", 120)
        
        # Threading
        self.running = False
        self.threads = []
        
        # Initialize with database data and sync to memory cache
        self._load_intersections_from_database()
        
        self.logger.info("Central Registry Server initialized")
    
    def register_intersection_agent(self, intersection_id: str, intersection_agent):
        """Register an intersection agent for communication"""
        self.intersection_interfaces[intersection_id] = intersection_agent
        self.logger.info(f"📡 Registered intersection agent: {intersection_id}")
    
    def _setup_logging(self) -> logging.Logger:
        """Setup logging for the agent"""
        logging.basicConfig(
            level=logging.INFO,
            format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
        )
        return logging.getLogger("CentralRegistryServer")
    
    def _load_intersections_from_database(self):
        """Load intersections from database into memory cache"""
        try:
            intersection_data = self.db.get_all_intersections("active")
            
            for data in intersection_data:
                location = Location(data["latitude"], data["longitude"])
                intersection = Intersection(
                    intersection_id=data["intersection_id"],
                    location=location,
                    signal_count=data["signal_count"],
                    status=IntersectionStatus.ACTIVE,
                    last_heartbeat=datetime.fromisoformat(data["last_heartbeat_timestamp"])
                )
                
                # Load signals for this intersection
                signals_data = self.db.get_intersection_signals(data["intersection_id"])
                for signal_data in signals_data:
                    signal = Signal(
                        signal_id=signal_data["signal_id"],
                        intersection_id=signal_data["intersection_id"],
                        direction=signal_data["direction"],
                        current_phase=SignalPhase(signal_data["current_phase"]),
                        phase_remaining_seconds=signal_data["phase_remaining_seconds"],
                        traffic_density=TrafficDensity(signal_data["traffic_density"])
                    )
                    intersection.signals.append(signal)
                
                self.intersections[intersection.intersection_id] = intersection
            
            # Print database summary
            summary = self.db.get_database_summary()
            self.logger.info(
                f"Loaded {summary['intersections']['total']} intersections "
                f"with {summary['signals']} signals from database"
            )
            
        except Exception as e:
            self.logger.error(f"Error loading intersections from database: {e}")
            # Fallback to empty initialization
            self.intersections = {}
    
    def start(self):
        """Start the central registry server"""
        self.running = True
        
        # Start background threads
        self.threads = [
            threading.Thread(target=self._process_ambulance_messages, daemon=True),
            threading.Thread(target=self._process_intersection_messages, daemon=True),
            threading.Thread(target=self._monitor_active_rides, daemon=True),
            threading.Thread(target=self._heartbeat_monitor, daemon=True)
        ]
        
        for thread in self.threads:
            thread.start()
        
        self.logger.info("Central Registry Server started")
    
    def stop(self):
        """Stop the central registry server"""
        self.running = False
        
        for thread in self.threads:
            if thread.is_alive():
                thread.join(timeout=1.0)
        
        self.logger.info("Central Registry Server stopped")
    
    def handle_ride_start(self, message: RideStartMessage) -> dict:
        """
        Handle new ambulance ride initiation
        
        Returns:
            dict: Response with ride_id and initial route information
        """
        try:
            # Create new ride
            ride = AmbulanceRide(
                ambulance_id=message.ambulance_id,
                source_location=message.source_location,
                destination_location=message.destination_location,
                priority=message.priority,
                status=RideStatus.ACTIVE,
                created_at=message.timestamp
            )
            
            # Generate route through intersections
            available_intersections = [
                {"intersection_id": int_id, **intersection.to_dict()}
                for int_id, intersection in self.intersections.items()
                if intersection.status == IntersectionStatus.ACTIVE
            ]
            
            ride.intersection_list = generate_ambulance_route(
                ride.source_location,
                ride.destination_location,
                available_intersections
            )
            
            # Set first intersection as upcoming
            if ride.intersection_list:
                ride.upcoming_intersection = ride.intersection_list[0]
                ride.current_intersection_index = 0
                
                # Determine which signal the ambulance will approach
                intersection = self.intersections[ride.upcoming_intersection]
                ride.ambulance_lane_signal = determine_ambulance_lane_signal(
                    ride.upcoming_intersection,
                    ride.source_location,
                    intersection.location
                )
            
            # Store the ride in database and memory cache
            if self.db.create_ambulance_ride(ride):
                self.active_rides[ride.ride_id] = ride
                
                # Log ride event in database
                self.db.log_ride_event(ride.ride_id, "ride_started", None, {
                    "ambulance_id": ride.ambulance_id,
                    "source": ride.source_location.to_dict(),
                    "destination": ride.destination_location.to_dict(),
                    "intersection_count": len(ride.intersection_list),
                    "priority": ride.priority.value
                })
            else:
                self.logger.error("Failed to store ride in database")
                return {"status": "error", "message": "Failed to store ride data"}
            
            self.logger.info(
                f"New ride started: {ride.ride_id} for ambulance {ride.ambulance_id}, "
                f"route through {len(ride.intersection_list)} intersections"
            )
            
            response = {
                "status": "success",
                "ride_id": ride.ride_id,
                "intersection_list": ride.intersection_list,
                "upcoming_intersection": ride.upcoming_intersection,
                "message": f"Route planned through {len(ride.intersection_list)} intersections"
            }
            
            return response
            
        except Exception as e:
            self.logger.error(f"Error handling ride start: {e}")
            return {"status": "error", "message": str(e)}
    
    def handle_location_update(self, message: LocationUpdateMessage) -> dict:
        """
        Handle ambulance location update
        
        Returns:
            dict: Response with navigation instructions
        """
        try:
            ride = self.active_rides.get(message.ride_id)
            if not ride:
                return {"status": "error", "message": "Ride not found"}
            
            if ride.status != RideStatus.ACTIVE:
                return {"status": "error", "message": "Ride not active"}
            
            # Update ride location in database and cache
            ride.last_location = message.current_location
            ride.last_location_timestamp = message.timestamp
            
            # Initialize eta_seconds
            eta_seconds = None
            
            # Check if we need to process upcoming intersection
            if ride.upcoming_intersection:
                intersection = self.intersections.get(ride.upcoming_intersection)
                if not intersection:
                    self.logger.warning(f"Intersection {ride.upcoming_intersection} not found")
                    return {"status": "warning", "message": "Intersection not found"}
                
                # Calculate ETA to upcoming intersection
                eta_seconds = calculate_eta_seconds(
                    message.current_location,
                    intersection.location,
                    message.speed_kmph,
                    get_time_of_day_traffic_multiplier()
                )
                
                # Add realistic noise
                eta_seconds = add_realistic_noise_to_eta(eta_seconds)
                ride.last_eta_seconds = eta_seconds
                
                # Update database with calculated ETA
                self.db.update_ambulance_location(
                    message.ride_id,
                    message.current_location,
                    eta_seconds,
                    ride.upcoming_intersection
                )
                
                # Check if ambulance is within threshold distance
                if eta_seconds <= self.eta_threshold_seconds:
                    plan_key = f"{ride.ride_id}:{ride.upcoming_intersection}"
                    existing_plan = self.active_preemption_plans.get(plan_key)
                    
                    if not existing_plan:
                        # No active plan for this intersection - create new one
                        self.logger.warning(
                            f"⚠️  PREEMPTION TRIGGER: {ride.ambulance_id} requesting preemption at "
                            f"{ride.upcoming_intersection} (ETA: {eta_seconds}s, Lane: {ride.ambulance_lane_signal})"
                        )
                        self._send_preemption_request(ride, eta_seconds)
                    else:
                        # Validate if existing plan is still viable
                        if self._should_recalculate_plan(existing_plan, eta_seconds, ride.ambulance_lane_signal):
                            self.logger.warning(
                                f"🔄 PLAN RECALCULATION: {ride.ambulance_id} ETA deviation detected for "
                                f"{ride.upcoming_intersection} - Expected: {existing_plan['expected_eta']}s, "
                                f"Actual: {eta_seconds}s (Δ{abs(eta_seconds - existing_plan['expected_eta'])}s)"
                            )
                            self._send_plan_revision_request(ride, eta_seconds, existing_plan)
                        else:
                            # Plan is still valid - no action needed
                            self.logger.info(
                                f"✅ PLAN VALID: {ride.ambulance_id} on track for {ride.upcoming_intersection} "
                                f"- Expected: {existing_plan['expected_eta']}s, Current: {eta_seconds}s "
                                f"(Δ{abs(eta_seconds - existing_plan['expected_eta'])}s within tolerance)"
                            )
                
                # Check if ambulance has passed the intersection (simplified)
                distance_to_intersection = haversine_distance(
                    message.current_location, intersection.location
                )
                if distance_to_intersection < 50:  # Within 50 meters, consider passed
                    self._handle_intersection_crossed(ride)
            
            response = {
                "status": "success",
                "ride_id": ride.ride_id,
                "upcoming_intersection": ride.upcoming_intersection,
                "ambulance_lane_signal": ride.ambulance_lane_signal,
                "upcoming_intersection_location": {
                    "latitude": intersection.location.latitude,
                    "longitude": intersection.location.longitude
                } if intersection else None,
                "eta_seconds": ride.last_eta_seconds,
                "message": f"Approaching {ride.upcoming_intersection} on {ride.ambulance_lane_signal}, ETA: {ride.last_eta_seconds}s"
            }
            
            return response
            
        except Exception as e:
            self.logger.error(f"Error handling location update: {e}")
            return {"status": "error", "message": str(e)}
    
    def handle_preemption_request(self, message_data: dict) -> dict:
        """Handle preemption request from ambulance"""
        try:
            ambulance_id = message_data.get("ambulance_id")
            intersection_id = message_data.get("intersection_id")
            eta_seconds = message_data.get("eta_seconds")
            ambulance_lane = message_data.get("ambulance_lane")
            
            self.logger.warning(
                f"⚠️  PREEMPTION REQUEST: {ambulance_id} requesting preemption at {intersection_id} "
                f"(ETA: {eta_seconds}s, Lane: {ambulance_lane})"
            )
            
            # Find the intersection and send preemption request
            if intersection_id in self.intersection_interfaces:
                # Send to intersection agent
                intersection_response = self.intersection_interfaces[intersection_id].handle_ambulance_notification({
                    "ambulance_id": ambulance_id,
                    "eta_seconds": eta_seconds,
                    "ambulance_lane_signal": ambulance_lane,
                    "priority": Priority(message_data.get("priority", "high"))
                })
                
                # Update intersections preempted counter for successful preemption
                if intersection_response.get("status") == "success":
                    self.intersections_preempted += 1
                    self.logger.info(
                        f"✅ Intersection {intersection_id} preempted successfully "
                        f"(Total preempted: {self.intersections_preempted})"
                    )
                
                self.logger.info(f"📨 Sent preemption request to {intersection_id}: {intersection_response}")
                return {"status": "success", "intersection_response": intersection_response}
            else:
                self.logger.error(f"Intersection {intersection_id} not found")
                return {"status": "error", "message": f"Intersection {intersection_id} not found"}
                
        except Exception as e:
            self.logger.error(f"Error handling preemption request: {e}")
            return {"status": "error", "message": str(e)}
    
    def _send_preemption_request(self, ride: AmbulanceRide, eta_seconds: int):
        """Send preemption request to intersection agent"""
        message = AmbulanceApproachingMessage(
            ride_id=ride.ride_id,
            ambulance_id=ride.ambulance_id,
            intersection_id=ride.upcoming_intersection,
            ambulance_lane_signal=ride.ambulance_lane_signal,
            eta_seconds=eta_seconds,
            priority=ride.priority,
            timestamp=datetime.now()
        )
        
        # Store the preemption request details for future validation
        plan_key = f"{ride.ride_id}:{ride.upcoming_intersection}"
        self.active_preemption_plans[plan_key] = {
            "ride_id": ride.ride_id,
            "intersection_id": ride.upcoming_intersection,
            "ambulance_lane_signal": ride.ambulance_lane_signal,
            "expected_eta": eta_seconds,
            "requested_at": datetime.now(),
            "plan_status": "requested",
            "plan_data": None  # Will be populated when plan is received
        }
        
        # For POC, add to outbound message queue
        self.message_queues["outbound_messages"].append({
            "target": "intersection",
            "intersection_id": ride.upcoming_intersection,
            "message": message.to_dict()
        })
        
        self._log_ride_event(ride.ride_id, "preemption_requested", {
            "intersection_id": ride.upcoming_intersection,
            "eta_seconds": eta_seconds,
            "signal_id": ride.ambulance_lane_signal
        })
        
        self.logger.info(
            f"📨 Preemption request sent for ride {ride.ride_id} "
            f"to intersection {ride.upcoming_intersection}, ETA: {eta_seconds}s"
        )
    
    def _send_plan_revision_request(self, ride: AmbulanceRide, eta_seconds: int, existing_plan: dict):
        """Send plan revision request when ETA changes significantly"""
        previous_eta = existing_plan["expected_eta"]
        
        message = {
            "message_type": "AMBULANCE_APPROACHING_DELAYED",
            "ride_id": ride.ride_id,
            "ambulance_id": ride.ambulance_id,
            "intersection_id": ride.upcoming_intersection,
            "ambulance_lane_signal": ride.ambulance_lane_signal,
            "eta_seconds": eta_seconds,
            "previous_eta": previous_eta,
            "eta_delta": eta_seconds - previous_eta,
            "priority": ride.priority.value,
            "reason": "traffic_condition_change",
            "timestamp": datetime.now().isoformat()
        }
        
        # Update stored plan with new ETA expectation
        plan_key = f"{ride.ride_id}:{ride.upcoming_intersection}"
        if plan_key in self.active_preemption_plans:
            self.active_preemption_plans[plan_key]["expected_eta"] = eta_seconds
            self.active_preemption_plans[plan_key]["plan_status"] = "revision_requested"
            self.active_preemption_plans[plan_key]["revised_at"] = datetime.now()
        
        # Add to outbound message queue
        self.message_queues["outbound_messages"].append({
            "target": "intersection",
            "intersection_id": ride.upcoming_intersection,
            "message": message
        })
        
        self._log_ride_event(ride.ride_id, "plan_revision_requested", {
            "intersection_id": ride.upcoming_intersection,
            "eta_seconds": eta_seconds,
            "previous_eta": previous_eta,
            "eta_delta": eta_seconds - previous_eta
        })
        
        self.logger.info(
            f"📝 Plan revision requested for ride {ride.ride_id}, "
            f"new ETA: {eta_seconds}s (was {previous_eta}s)"
        )
    
    def _should_recalculate_plan(self, existing_plan: dict, current_eta: int, ambulance_lane: str) -> bool:
        """
        Determine if preemption plan should be recalculated based on ETA deviation
        
        Args:
            existing_plan: Stored plan data
            current_eta: Current ETA to intersection
            ambulance_lane: Current ambulance lane signal
            
        Returns:
            bool: True if plan should be recalculated, False if current plan is still valid
        """
        if not existing_plan or existing_plan["plan_status"] not in ["active", "requested"]:
            return True
            
        expected_eta = existing_plan["expected_eta"]
        eta_deviation = abs(current_eta - expected_eta)
        
        # Recalculate if ETA deviation exceeds tolerance
        if eta_deviation > self.plan_eta_tolerance_seconds:
            self.logger.debug(
                f"🎯 ETA deviation {eta_deviation}s exceeds tolerance {self.plan_eta_tolerance_seconds}s"
            )
            return True
            
        # Recalculate if ambulance changed lanes
        if existing_plan["ambulance_lane_signal"] != ambulance_lane:
            self.logger.debug(f"🛣️  Lane change detected: {existing_plan['ambulance_lane_signal']} → {ambulance_lane}")
            return True
            
        # If we have detailed plan data, check timing compatibility
        if existing_plan.get("plan_data") and "phase_schedule" in existing_plan["plan_data"]:
            plan_data = existing_plan["plan_data"]
            if ambulance_lane in plan_data["phase_schedule"]:
                signal_phase = plan_data["phase_schedule"][ambulance_lane]
                signal_start = signal_phase.get("start_time_offset", 0)
                signal_duration = signal_phase.get("duration", 60)
                signal_end = signal_start + signal_duration
                
                # Check if ambulance will arrive during the planned green phase
                arrival_window_buffer = 10  # 10-second buffer
                if not (signal_start - arrival_window_buffer <= current_eta <= signal_end + arrival_window_buffer):
                    self.logger.debug(
                        f"⏰ Ambulance will arrive at {current_eta}s, but green phase is {signal_start}s-{signal_end}s"
                    )
                    return True
        
        return False
    
    def _handle_intersection_crossed(self, ride: AmbulanceRide):
        """Handle ambulance crossing an intersection"""
        current_intersection = ride.upcoming_intersection
        
        # Clean up active preemption plan for crossed intersection
        plan_key = f"{ride.ride_id}:{current_intersection}"
        if plan_key in self.active_preemption_plans:
            completed_plan = self.active_preemption_plans.pop(plan_key)
            self.logger.info(
                f"🏁 Preemption plan completed for {current_intersection} - "
                f"Plan was active for {(datetime.now() - completed_plan['requested_at']).total_seconds():.1f}s"
            )
        
        # Move to next intersection
        ride.current_intersection_index += 1
        
        if ride.current_intersection_index < len(ride.intersection_list):
            # Set next intersection
            ride.upcoming_intersection = ride.intersection_list[ride.current_intersection_index]
            ride.upcoming_intersection_plan = None  # Clear previous plan
            
            # Determine signal for new intersection
            intersection = self.intersections[ride.upcoming_intersection]
            ride.ambulance_lane_signal = determine_ambulance_lane_signal(
                ride.upcoming_intersection,
                ride.last_location,
                intersection.location
            )
        else:
            # Reached destination
            ride.upcoming_intersection = None
            ride.upcoming_intersection_plan = None
            ride.status = RideStatus.COMPLETED
        
        self._log_ride_event(ride.ride_id, "intersection_crossed", {
            "intersection_id": current_intersection,
            "next_intersection": ride.upcoming_intersection
        })
        
        self.logger.info(
            f"Ride {ride.ride_id} crossed intersection {current_intersection}, "
            f"next: {ride.upcoming_intersection}"
        )
    
    def handle_preemption_plan_response(self, plan_data: dict):
        """Handle preemption plan response from intersection agent"""
        try:
            ride_id = plan_data.get("ride_id")
            intersection_id = plan_data.get("intersection_id")
            ride = self.active_rides.get(ride_id)
            
            if not ride:
                self.logger.warning(f"Received plan for unknown ride: {ride_id}")
                return
            
            # Update stored preemption plan with received plan data
            plan_key = f"{ride_id}:{intersection_id}"
            if plan_key in self.active_preemption_plans:
                self.active_preemption_plans[plan_key]["plan_data"] = plan_data
                self.active_preemption_plans[plan_key]["plan_status"] = "active"
                self.active_preemption_plans[plan_key]["plan_received_at"] = datetime.now()
                
                self.logger.info(
                    f"📋 Preemption plan activated for {intersection_id} - "
                    f"Ambulance {ride.ambulance_id} expected in {self.active_preemption_plans[plan_key]['expected_eta']}s"
                )
            
            # Create PreemptionPlan object (simplified for POC)
            ride.upcoming_intersection_plan = plan_data
            
            self._log_ride_event(ride_id, "plan_received", {
                "intersection_id": plan_data.get("intersection_id"),
                "plan_version": plan_data.get("plan_version"),
                "total_duration": plan_data.get("total_preemption_duration"),
                "ambulance_wait": plan_data.get("estimated_ambulance_wait")
            })
            
            self.logger.info(
                f"Preemption plan received for ride {ride_id}, "
                f"duration: {plan_data.get('total_preemption_duration')}s"
            )
            
        except Exception as e:
            self.logger.error(f"Error handling preemption plan response: {e}")
    
    def handle_heartbeat(self, heartbeat: HeartbeatMessage):
        """Handle heartbeat from intersection agent"""
        try:
            intersection = self.intersections.get(heartbeat.intersection_id)
            if intersection:
                intersection.last_heartbeat = heartbeat.timestamp
                intersection.status = heartbeat.status
                
                self.logger.debug(
                    f"Heartbeat received from intersection {heartbeat.intersection_id}"
                )
            else:
                self.logger.warning(
                    f"Heartbeat from unknown intersection: {heartbeat.intersection_id}"
                )
        
        except Exception as e:
            self.logger.error(f"Error handling heartbeat: {e}")
    
    def _process_ambulance_messages(self):
        """Background thread to process messages from ambulances"""
        while self.running:
            try:
                # Process ambulance messages from queue
                if self.message_queues["ambulance_messages"]:
                    message_data = self.message_queues["ambulance_messages"].pop(0)
                    message_type = message_data.get("message_type")
                    
                    if message_type == "RIDE_START":
                        # Reconstruct Location objects from dict data
                        if message_data.get("source_location") and isinstance(message_data["source_location"], dict):
                            message_data["source_location"] = Location(**message_data["source_location"])
                        if message_data.get("destination_location") and isinstance(message_data["destination_location"], dict):
                            message_data["destination_location"] = Location(**message_data["destination_location"])
                        if message_data.get("priority") and isinstance(message_data["priority"], str):
                            message_data["priority"] = Priority(message_data["priority"])
                        if message_data.get("timestamp") and isinstance(message_data["timestamp"], str):
                            message_data["timestamp"] = datetime.fromisoformat(message_data["timestamp"])
                            
                        message = RideStartMessage(**message_data)
                        response = self.handle_ride_start(message)
                        self.logger.info(f"Processed RIDE_START: {response}")
                    
                    elif message_type == "LOCATION_UPDATE":
                        # Reconstruct Location object from dict data
                        if message_data.get("current_location") and isinstance(message_data["current_location"], dict):
                            message_data["current_location"] = Location(**message_data["current_location"])
                        if message_data.get("timestamp") and isinstance(message_data["timestamp"], str):
                            message_data["timestamp"] = datetime.fromisoformat(message_data["timestamp"])
                            
                        message = LocationUpdateMessage(**message_data)
                        response = self.handle_location_update(message)
                        self.logger.debug(f"Processed LOCATION_UPDATE: {response}")
                    
                    elif message_type == "PREEMPTION_REQUEST":
                        response = self.handle_preemption_request(message_data)
                        self.logger.info(f"Processed PREEMPTION_REQUEST: {response}")
                
                time.sleep(0.1)  # Short sleep to prevent busy waiting
                
            except Exception as e:
                self.logger.error(f"Error processing ambulance messages: {e}")
                time.sleep(1)
    
    def _process_intersection_messages(self):
        """Background thread to process messages from intersection agents"""
        while self.running:
            try:
                # Process intersection messages from queue
                if self.message_queues["intersection_messages"]:
                    message_data = self.message_queues["intersection_messages"].pop(0)
                    message_type = message_data.get("message_type")
                    
                    if message_type == "PREEMPTION_PLAN":
                        self.handle_preemption_plan_response(message_data)
                    
                    elif message_type == "HEARTBEAT":
                        heartbeat = HeartbeatMessage(**message_data)
                        self.handle_heartbeat(heartbeat)
                
                time.sleep(0.1)
                
            except Exception as e:
                self.logger.error(f"Error processing intersection messages: {e}")
                time.sleep(1)
    
    def _monitor_active_rides(self):
        """Background thread to monitor active rides"""
        while self.running:
            try:
                current_time = datetime.now()
                
                # Check for stale rides (no location update for 5 minutes)
                stale_threshold = timedelta(minutes=5)
                
                for ride_id, ride in list(self.active_rides.items()):
                    if ride.status == RideStatus.ACTIVE:
                        if (ride.last_location_timestamp and 
                            current_time - ride.last_location_timestamp > stale_threshold):
                            
                            self.logger.warning(f"Ride {ride_id} appears stale, marking as cancelled")
                            ride.status = RideStatus.CANCELLED
                            self._log_ride_event(ride_id, "ride_cancelled", {
                                "reason": "stale_location_updates"
                            })
                
                time.sleep(30)  # Check every 30 seconds
                
            except Exception as e:
                self.logger.error(f"Error monitoring rides: {e}")
                time.sleep(60)
    
    def _heartbeat_monitor(self):
        """Background thread to monitor intersection agent health"""
        while self.running:
            try:
                current_time = datetime.now()
                timeout_threshold = timedelta(seconds=self.heartbeat_timeout)
                
                for intersection_id, intersection in self.intersections.items():
                    if (current_time - intersection.last_heartbeat > timeout_threshold and
                        intersection.status == IntersectionStatus.ACTIVE):
                        
                        self.logger.warning(
                            f"Intersection {intersection_id} heartbeat timeout, "
                            f"marking as inactive"
                        )
                        intersection.status = IntersectionStatus.INACTIVE
                
                time.sleep(self.heartbeat_interval)
                
            except Exception as e:
                self.logger.error(f"Error in heartbeat monitor: {e}")
                time.sleep(60)
    
    def _log_ride_event(self, ride_id: str, event_type: str, event_data: dict):
        """Log ride event for analytics"""
        event = {
            "ride_id": ride_id,
            "event_type": event_type,
            "event_data": event_data,
            "timestamp": datetime.now().isoformat()
        }
        self.ride_events.append(event)
    
    def get_status(self) -> dict:
        """Get current server status"""
        return {
            "server_status": "running" if self.running else "stopped",
            "active_rides": len([r for r in self.active_rides.values() 
                               if r.status == RideStatus.ACTIVE]),
            "total_intersections": len(self.intersections),
            "active_intersections": len([i for i in self.intersections.values() 
                                       if i.status == IntersectionStatus.ACTIVE]),
            "total_events": len(self.ride_events),
            "timestamp": datetime.now().isoformat()
        }
    
    def get_active_rides(self) -> List[dict]:
        """Get list of active rides"""
        return [ride.to_dict() for ride in self.active_rides.values() 
                if ride.status == RideStatus.ACTIVE]
    
    def get_intersection_status(self) -> List[dict]:
        """Get status of all intersections"""
        return [intersection.to_dict() for intersection in self.intersections.values()]


# For testing and development
if __name__ == "__main__":
    import time
    
    # Create and start central registry server
    server = CentralRegistryServer()
    server.start()
    
    try:
        print("Central Registry Server running. Press Ctrl+C to stop.")
        print(f"Server status: {server.get_status()}")
        
        while True:
            time.sleep(1)
            
    except KeyboardInterrupt:
        print("\nShutting down...")
        server.stop()
        print("Server stopped.")