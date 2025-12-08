"""
Ambulance Agent

This agent represents an ambulance with GPS tracking and communication capabilities:
- Sends ride initiation requests to Central Registry
- Continuously sends location updates during transit
- Receives navigation guidance and status updates
- Simulates realistic ambulance movement for POC
"""

import threading
import time
import logging
import random
from typing import Optional, Callable
from datetime import datetime, timedelta
from dataclasses import asdict

from race.models import (
    Location, Priority, RideStatus,
    RideStartMessage, LocationUpdateMessage
)
from race.utils import (
    simulate_ambulance_movement, haversine_distance,
    is_within_bangalore_bounds, format_duration
)
from race.database import InMemoryDatabase


class AmbulanceAgent:
    """
    Ambulance Agent
    
    Responsibilities:
    1. Initiate rides with Central Registry
    2. Send periodic location updates
    3. Simulate realistic ambulance movement
    4. Handle navigation responses
    5. Manage emergency state and priority
    """
    
    def __init__(self, ambulance_id: str, central_registry_interface=None, config: dict = None):
        self.ambulance_id = ambulance_id
        self.central_registry = central_registry_interface
        self.config = config or {}
        self.logger = self._setup_logging()
        
        # Database connection
        self.db = InMemoryDatabase()
        
        # Current ride state
        self.current_ride_id: Optional[str] = None
        self.current_location: Optional[Location] = None
        self.destination_location: Optional[Location] = None
        self.ride_status: RideStatus = RideStatus.COMPLETED
        self.priority: Priority = Priority.HIGH
        
        # Movement simulation
        self.speed_kmph: float = 25.0  # Average ambulance speed in Bangalore traffic
        self.heading_degrees: float = 0.0
        self.last_update_time: Optional[datetime] = None
        
        # Configuration
        self.location_update_interval = self.config.get("location_update_interval", 30)  # seconds
        self.speed_variation = self.config.get("speed_variation", 0.2)  # 20% speed variation
        
        # Threading
        self.running = False
        self.location_thread: Optional[threading.Thread] = None
        
        # Callbacks for external monitoring (useful for simulation)
        self.on_location_update: Optional[Callable] = None
        self.on_ride_completed: Optional[Callable] = None
        
        self.logger.info(f"Ambulance {self.ambulance_id} initialized")
    
    def _setup_logging(self) -> logging.Logger:
        """Setup logging for the agent"""
        logging.basicConfig(
            level=logging.INFO,
            format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
        )
        return logging.getLogger(f"AmbulanceAgent-{self.ambulance_id}")
    
    def start_ride(self, source_location: Location, destination_location: Location, 
                   priority: Priority = Priority.HIGH) -> dict:
        """
        Start a new ambulance ride
        
        Args:
            source_location: Patient pickup location
            destination_location: Hospital destination
            priority: Emergency priority level
            
        Returns:
            dict: Response from Central Registry
        """
        try:
            # Validate locations
            if not is_within_bangalore_bounds(source_location):
                return {"status": "error", "message": "Source location outside Bangalore bounds"}
            
            if not is_within_bangalore_bounds(destination_location):
                return {"status": "error", "message": "Destination location outside Bangalore bounds"}
            
            # Check if already on a ride
            if self.ride_status == RideStatus.ACTIVE:
                return {"status": "error", "message": "Ambulance already on active ride"}
            
            # Set initial state
            self.current_location = source_location
            self.destination_location = destination_location
            self.priority = priority
            self.ride_status = RideStatus.ACTIVE
            self.last_update_time = datetime.now()
            self.ride_start_time = datetime.now()  # Track ride start time for duration calculation
            
            # Calculate initial heading
            self.heading_degrees = self._calculate_heading(source_location, destination_location)
            
            # Create ride start message
            message = RideStartMessage(
                ambulance_id=self.ambulance_id,
                source_location=source_location,
                destination_location=destination_location,
                priority=priority,
                timestamp=datetime.now()
            )
            
            # Send to Central Registry
            response = self._send_to_central_registry(message.to_dict())
            
            if response.get("status") == "success":
                self.current_ride_id = response.get("ride_id")
                
                # Log ride start to database
                if self.current_ride_id:
                    self.db.log_ride_event(
                        self.current_ride_id,
                        "ride_started",
                        f"Ambulance {self.ambulance_id} started ride from "
                        f"{source_location.latitude:.4f},{source_location.longitude:.4f} to "
                        f"{destination_location.latitude:.4f},{destination_location.longitude:.4f} "
                        f"with priority {priority.value}"
                    )
                
                # Start location updates
                self._start_location_updates()
                
                self.logger.info(
                    f"Ride {self.current_ride_id} started: "
                    f"{source_location.latitude:.4f},{source_location.longitude:.4f} → "
                    f"{destination_location.latitude:.4f},{destination_location.longitude:.4f}"
                )
            else:
                self.logger.error(f"Failed to start ride: {response.get('message')}")
                self.ride_status = RideStatus.CANCELLED
            
            return response
            
        except Exception as e:
            self.logger.error(f"Error starting ride: {e}")
            self.ride_status = RideStatus.CANCELLED
            return {"status": "error", "message": str(e)}
    
    def _start_location_updates(self):
        """Start the background thread for location updates"""
        if self.running:
            return  # Already running
        
        self.running = True
        self.location_thread = threading.Thread(target=self._location_update_loop, daemon=True)
        self.location_thread.start()
        
        self.logger.info("Location update thread started")
    
    def _stop_location_updates(self):
        """Stop the location update thread"""
        self.running = False
        
        # Only join if we're not in the same thread (avoid self-join error)
        if (self.location_thread and 
            self.location_thread.is_alive() and 
            threading.current_thread() != self.location_thread):
            self.location_thread.join(timeout=1.0)
        
        self.logger.info("Location update thread stopped")
    
    def _location_update_loop(self):
        """Background loop for sending location updates"""
        while self.running and self.ride_status == RideStatus.ACTIVE:
            try:
                # Initialize route if not set
                if not hasattr(self, 'route_intersections'):
                    self._initialize_simple_route()
                
                # Simulate movement progress
                if hasattr(self, 'route_intersections') and self.route_intersections:
                    current_intersection = self.route_intersections[self.current_intersection_index]
                    
                    # Simulate basic movement (just increment coordinates slightly)
                    if self.current_location:
                        # Small coordinate change to show movement
                        import random
                        lat_change = random.uniform(-0.001, 0.001)
                        lon_change = random.uniform(-0.001, 0.001)
                        old_location = self.current_location
                        self.current_location = Location(
                            latitude=self.current_location.latitude + lat_change,
                            longitude=self.current_location.longitude + lon_change
                        )
                        
                        self.last_update_time = datetime.now()
                        
                        # Send location update
                        self._send_location_update()
                    
                    # Check if reached intersection (ETA = 0)
                    eta_info = self._calculate_eta_to_next_intersection()
                    if eta_info.get("eta_seconds", 999) <= 0:
                        self.logger.info(f"🚦 Reached intersection {self.upcoming_intersection_name}")
                        self._move_to_next_intersection()
                
                # Wait for next update
                time.sleep(self.location_update_interval)
                
            except Exception as e:
                self.logger.error(f"Error in location update loop: {e}")
                time.sleep(5)  # Wait before retry
    
    def _calculate_eta_to_next_intersection(self) -> dict:
        """Simulate ETA countdown to next intersection"""
        # Initialize ETA if not set
        if not hasattr(self, 'current_intersection_eta'):
            import random
            # Random initial ETA between 200-400 seconds for demonstration
            self.current_intersection_eta = random.randint(200, 400)
            self.intersection_distance = self.current_intersection_eta * 15  # Approximate distance
        
        # Reduce ETA each update (simulate getting closer)
        if hasattr(self, 'current_intersection_eta') and self.current_intersection_eta > 0:
            # Reduce by 5-15 seconds each update (random variation)
            import random
            reduction = random.randint(5, 15)
            self.current_intersection_eta = max(0, self.current_intersection_eta - reduction)
            self.intersection_distance = self.current_intersection_eta * 15
        
        return {
            "eta_seconds": self.current_intersection_eta if hasattr(self, 'current_intersection_eta') else None,
            "distance_meters": self.intersection_distance if hasattr(self, 'intersection_distance') else None
        }
    
    def _send_location_update(self):
        """Send location update to Central Registry"""
        if not self.current_ride_id or not self.current_location:
            return
        
        try:
            # Calculate ETA to next intersection
            eta_info = self._calculate_eta_to_next_intersection()
            
            message = LocationUpdateMessage(
                ambulance_id=self.ambulance_id,
                ride_id=self.current_ride_id,
                current_location=self.current_location,
                speed_kmph=self._get_current_speed(),
                heading_degrees=self.heading_degrees,
                timestamp=datetime.now()
            )
            
            response = self._send_to_central_registry(message.to_dict())
            
            # DEBUG: Log the response to see what we're getting
            self.logger.info(f"DEBUG: Central Registry response: {response}")
            
            # Safely update upcoming intersection info from response FIRST
            if response and isinstance(response, dict):
                if response.get("upcoming_intersection"):
                    self.upcoming_intersection_name = response.get("upcoming_intersection")
                if response.get("ambulance_lane_signal"):
                    self.ambulance_lane_signal = response.get("ambulance_lane_signal")
                upcoming_loc = response.get("upcoming_intersection_location")
                if upcoming_loc and "latitude" in upcoming_loc and "longitude" in upcoming_loc:
                    self.upcoming_intersection_location = Location(
                        latitude=upcoming_loc["latitude"],
                        longitude=upcoming_loc["longitude"]
                    )
            
            # Enhanced logging with simulated ETA countdown
            eta_info = self._calculate_eta_to_next_intersection()
            if hasattr(self, 'upcoming_intersection_name') and self.upcoming_intersection_name and eta_info.get("eta_seconds") is not None:
                eta_seconds_total = eta_info["eta_seconds"]
                eta_minutes = eta_seconds_total // 60
                eta_seconds_remaining = eta_seconds_total % 60
                distance_m = eta_info.get("distance_meters", 0)
                
                self.logger.info(
                    f"📍 Location: {self.current_location.latitude:.4f},{self.current_location.longitude:.4f} | "
                    f"Speed: {self._get_current_speed():.1f} km/h | "
                    f"Next: {self.upcoming_intersection_name} | "
                    f"ETA: {eta_minutes}m {eta_seconds_remaining}s ({distance_m}m) | "
                    f"Lane: {getattr(self, 'ambulance_lane_signal', 'unknown')}"
                )
                
                # Check if we need to trigger preemption
                if eta_seconds_total <= 180:
                    self._check_preemption_trigger(eta_info)
            else:
                # Fallback logging when intersection info not yet available
                self.logger.info(
                    f"📍 Location: {self.current_location.latitude:.4f},{self.current_location.longitude:.4f} | "
                    f"Speed: {self._get_current_speed():.1f} km/h | Awaiting route info from Central Registry"
                )
            
            # Call callback if set (useful for simulation monitoring)
            if self.on_location_update:
                self.on_location_update(self, message, response)
                
        except Exception as e:
            self.logger.error(f"Error sending location update: {e}")
    
    def _initialize_simple_route(self):
        """Initialize a simple route with random intersections for POC"""
        import random
        from race.database import get_database
        
        # Get available intersections from database
        db = get_database()
        all_intersections = db.get_all_intersections()
        
        # Select 5-10 random intersections for the route
        route_length = random.randint(5, 10)
        self.route_intersections = random.sample(all_intersections, min(route_length, len(all_intersections)))
        self.current_intersection_index = 0
        
        # Set first intersection as upcoming
        if self.route_intersections:
            first_intersection = self.route_intersections[0]
            self.upcoming_intersection_name = first_intersection['intersection_id']
            
            # Set ambulance lane signal for the upcoming intersection (simulated)
            lane_signals = ["NORTH", "SOUTH", "EAST", "WEST", "NORTHEAST", "NORTHWEST", "SOUTHEAST", "SOUTHWEST"]
            self.ambulance_lane_signal = random.choice(lane_signals)
            
        self.logger.info(f"📍 POC Route initialized with {len(self.route_intersections)} intersections: {[i['intersection_id'] for i in self.route_intersections]}")
    
    def _move_to_next_intersection(self):
        """Move to the next intersection in the route"""
        self.current_intersection_index += 1
        
        if self.current_intersection_index < len(self.route_intersections):
            # Move to next intersection
            next_intersection = self.route_intersections[self.current_intersection_index]
            self.upcoming_intersection_name = next_intersection['intersection_id']
            
            # Reset ETA for next intersection
            import random
            self.current_intersection_eta = random.randint(150, 300)
            self.intersection_distance = self.current_intersection_eta * 15
            
            # Set new ambulance lane signal for the upcoming intersection (simulated)
            lane_signals = ["NORTH", "SOUTH", "EAST", "WEST", "NORTHEAST", "NORTHWEST", "SOUTHEAST", "SOUTHWEST"]
            self.ambulance_lane_signal = random.choice(lane_signals)
            
            # Clear preemption request tracking for the new intersection (allow new request)
            if hasattr(self, 'sent_preemption_requests'):
                # Remove any old entries for previous intersections to prevent memory buildup
                current_ride_requests = [req for req in self.sent_preemption_requests if req.startswith(f"{self.current_ride_id}:")]
                # Keep only the last 2 intersections to handle edge cases
                if len(current_ride_requests) > 2:
                    oldest_request = min(current_ride_requests)
                    self.sent_preemption_requests.discard(oldest_request)
            
            self.logger.info(f"✅ Crossed intersection, moving to next: {self.upcoming_intersection_name}")
        else:
            # Reached final destination
            self.logger.info(f"🏁 Reached final destination!")
            self._complete_ride()
    
    def _check_preemption_trigger(self, eta_info: dict):
        """Check if preemption should be triggered (only once per intersection)"""
        if eta_info["eta_seconds"] <= 180 and hasattr(self, 'upcoming_intersection_name'):
            # Check if we've already sent a preemption request for this intersection
            preemption_key = f"{self.current_ride_id}:{self.upcoming_intersection_name}"
            
            if not hasattr(self, 'sent_preemption_requests'):
                self.sent_preemption_requests = set()
            
            if preemption_key not in self.sent_preemption_requests:
                # First time requesting preemption for this intersection
                self.logger.warning(
                    f"⚠️  PREEMPTION TRIGGER: ETA to {self.upcoming_intersection_name} "
                    f"is {eta_info['eta_seconds']}s - requesting signal preemption for lane {getattr(self, 'ambulance_lane_signal', 'unknown')}"
                )
                
                # Send preemption request to central registry
                preemption_request = {
                    "message_type": "PREEMPTION_REQUEST",
                    "ambulance_id": self.ambulance_id,
                    "ride_id": self.current_ride_id,
                    "intersection_id": self.upcoming_intersection_name,
                    "eta_seconds": eta_info["eta_seconds"],
                    "ambulance_lane": getattr(self, 'ambulance_lane_signal', 'unknown'),
                    "priority": self.priority.value if self.priority else "high",
                    "timestamp": datetime.now().isoformat()
                }
                
                self._send_to_central_registry(preemption_request)
                
                # Mark this intersection as having received a preemption request
                self.sent_preemption_requests.add(preemption_key)
                
                self.logger.info(
                    f"📝 Preemption request logged for {self.upcoming_intersection_name} - "
                    f"Central Registry will now manage plan lifecycle"
                )
    
    def _complete_ride(self):
        """Complete the current ride"""
        self.ride_status = RideStatus.COMPLETED
        self._stop_location_updates()
        
        # Calculate ride statistics
        ride_duration = (datetime.now() - self.ride_start_time).total_seconds() if self.ride_start_time else 0
        total_distance = haversine_distance(
            self.current_location, self.destination_location
        ) if self.current_location and self.destination_location else 0
        
        # Log ride completion to database
        if self.current_ride_id:
            self.db.log_ride_event(
                self.current_ride_id,
                "ride_completed",
                f"Ride completed. Duration: {format_duration(int(ride_duration))}, "
                f"Final distance to destination: {total_distance:.1f}m"
            )
        
        self.logger.info(
            f"Ride {self.current_ride_id} completed. "
            f"Duration: {format_duration(int(ride_duration))}, "
            f"Final distance to destination: {total_distance:.1f}m"
        )
        
        # Call callback if set
        if self.on_ride_completed:
            self.on_ride_completed(self, {
                "ride_id": self.current_ride_id,
                "duration_seconds": ride_duration,
                "final_distance_meters": total_distance
            })
        
        # Reset state
        self.current_ride_id = None
        self.destination_location = None
        self.ride_start_time = None
    
    def cancel_ride(self, reason: str = "cancelled") -> dict:
        """
        Cancel the current active ride
        
        Args:
            reason: Reason for cancellation
            
        Returns:
            dict: Cancellation confirmation
        """
        if self.ride_status != RideStatus.ACTIVE:
            return {"status": "error", "message": "No active ride to cancel"}
        
        self.ride_status = RideStatus.CANCELLED
        self._stop_location_updates()
        
        self.logger.info(f"Ride {self.current_ride_id} cancelled: {reason}")
        
        # Reset state
        self.current_ride_id = None
        self.destination_location = None
        self.ride_start_time = None
        
        return {
            "status": "success",
            "message": f"Ride cancelled: {reason}"
        }
    
    def _get_current_speed(self) -> float:
        """
        Get current speed with realistic variation
        
        Returns:
            float: Speed in km/h with random variation
        """
        # Apply speed variation based on traffic conditions
        variation = random.uniform(-self.speed_variation, self.speed_variation)
        speed = self.speed_kmph * (1 + variation)
        
        # Apply time-of-day factor
        current_hour = datetime.now().hour
        if 8 <= current_hour <= 10 or 17 <= current_hour <= 20:
            # Peak hours - slower speeds
            speed *= random.uniform(0.6, 0.8)
        elif 22 <= current_hour or current_hour <= 6:
            # Night time - faster speeds
            speed *= random.uniform(1.1, 1.3)
        
        return max(5.0, min(50.0, speed))  # Clamp between 5-50 km/h
    
    def _calculate_heading(self, from_location: Location, to_location: Location) -> float:
        """
        Calculate heading in degrees from one location to another
        
        Returns:
            float: Heading in degrees (0-360, where 0 is North)
        """
        import math
        
        lat1 = math.radians(from_location.latitude)
        lat2 = math.radians(to_location.latitude)
        dlon = math.radians(to_location.longitude - from_location.longitude)
        
        y = math.sin(dlon) * math.cos(lat2)
        x = (math.cos(lat1) * math.sin(lat2) - 
             math.sin(lat1) * math.cos(lat2) * math.cos(dlon))
        
        heading = math.atan2(y, x)
        heading = math.degrees(heading)
        heading = (heading + 360) % 360
        
        return heading
    
    def _send_to_central_registry(self, message: dict) -> dict:
        """
        Send message to Central Registry
        
        For POC: This uses the direct interface or message queue
        In production: This would be HTTP/WebSocket communication
        """
        if self.central_registry:
            # Direct interface for POC
            if hasattr(self.central_registry, 'message_queues'):
                self.central_registry.message_queues["ambulance_messages"].append(message)
                
                # Simple synchronous response simulation for POC
                time.sleep(0.1)  # Simulate network delay
                
                if message["message_type"] == "RIDE_START":
                    # Simulate successful response
                    return {
                        "status": "success",
                        "ride_id": f"ride_{random.randint(1000, 9999)}",
                        "message": "Ride started successfully"
                    }
                elif message["message_type"] == "LOCATION_UPDATE":
                    return {
                        "status": "success",
                        "eta_seconds": random.randint(30, 300),
                        "message": "Location updated"
                    }
            
            # Try direct method calls
            elif hasattr(self.central_registry, 'handle_ride_start'):
                if message["message_type"] == "RIDE_START":
                    msg_obj = RideStartMessage(**message)
                    return self.central_registry.handle_ride_start(msg_obj)
                elif message["message_type"] == "LOCATION_UPDATE":
                    msg_obj = LocationUpdateMessage(**message)
                    return self.central_registry.handle_location_update(msg_obj)
        
        # Fallback: Log message and return mock response
        self.logger.warning("No central registry interface available, using mock response")
        return {"status": "success", "message": "Mock response (no central registry)"}
    
    def get_status(self) -> dict:
        """Get current ambulance status"""
        return {
            "ambulance_id": self.ambulance_id,
            "ride_id": self.current_ride_id,
            "ride_status": self.ride_status.value if self.ride_status else None,
            "current_location": self.current_location.to_dict() if self.current_location else None,
            "destination_location": self.destination_location.to_dict() if self.destination_location else None,
            "speed_kmph": self._get_current_speed(),
            "heading_degrees": self.heading_degrees,
            "priority": self.priority.value if self.priority else None,
            "last_update": self.last_update_time.isoformat() if self.last_update_time else None,
            "location_updates_running": self.running,
            "timestamp": datetime.now().isoformat()
        }
    
    def set_emergency_priority(self, priority: Priority):
        """Update emergency priority level"""
        self.priority = priority
        self.logger.info(f"Priority updated to {priority.value}")
    
    def set_speed(self, speed_kmph: float):
        """Update ambulance speed (for simulation)"""
        self.speed_kmph = max(5.0, min(60.0, speed_kmph))
        self.logger.info(f"Speed updated to {self.speed_kmph} km/h")
    
    def simulate_delay(self, delay_seconds: int, reason: str = "traffic"):
        """
        Simulate unexpected delay (for testing)
        
        Args:
            delay_seconds: How long to delay in seconds
            reason: Reason for delay
        """
        if self.ride_status == RideStatus.ACTIVE:
            self.logger.info(f"Simulating {delay_seconds}s delay due to {reason}")
            time.sleep(delay_seconds)
    
    def simulate_speed_change(self, new_speed_kmph: float, duration_seconds: int):
        """
        Simulate temporary speed change (for testing scenarios)
        
        Args:
            new_speed_kmph: New speed to use temporarily
            duration_seconds: How long to maintain the new speed
        """
        original_speed = self.speed_kmph
        self.set_speed(new_speed_kmph)
        
        def reset_speed():
            time.sleep(duration_seconds)
            self.set_speed(original_speed)
            self.logger.info(f"Speed reset to {original_speed} km/h after {duration_seconds}s")
        
        threading.Thread(target=reset_speed, daemon=True).start()
    
    def shutdown(self):
        """Gracefully shutdown the ambulance agent"""
        self._stop_location_updates()
        
        if self.ride_status == RideStatus.ACTIVE:
            self.cancel_ride("shutdown")
        
        self.logger.info(f"Ambulance {self.ambulance_id} shutdown complete")


# For testing and development
if __name__ == "__main__":
    import time
    
    # Test ambulance agent
    ambulance = AmbulanceAgent("AMB_001")
    
    # Test ride
    source = Location(latitude=12.9716, longitude=77.5946)  # Koramangala
    destination = Location(latitude=12.9352, longitude=77.6245)  # Electronic City
    
    response = ambulance.start_ride(source, destination, Priority.CRITICAL)
    print(f"Ride response: {response}")
    
    try:
        print("Ambulance running. Press Ctrl+C to stop.")
        print(f"Status: {ambulance.get_status()}")
        
        while ambulance.ride_status == RideStatus.ACTIVE:
            time.sleep(5)
            print(f"Current location: {ambulance.current_location.latitude:.6f}, "
                  f"{ambulance.current_location.longitude:.6f}")
        
    except KeyboardInterrupt:
        print("\nShutting down...")
        ambulance.shutdown()
        print("Ambulance stopped.")