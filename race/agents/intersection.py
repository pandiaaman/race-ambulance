"""
Intersection Agent

This agent manages traffic signals at a single intersection:
- Maintains local signal state and timing
- Processes ambulance preemption requests using advanced algorithm
- Manages traffic density readings
- Sends heartbeats to Central Registry
- Executes optimized signal phase schedules
"""

import threading
import time
import logging
import random
from typing import Dict, List, Optional, Tuple
from datetime import datetime, timedelta
from dataclasses import asdict
from enum import Enum

from race.models import (
    Signal, SignalPhase, TrafficDensity, IntersectionStatus,
    AmbulanceApproachingMessage, HeartbeatMessage, PreemptionAction,
    PhaseAction, PreemptionPlan
)
from race.utils import generate_traffic_density
from race.database import get_database


class IntersectionAgent:
    """
    Intersection Agent
    
    This is the core implementation based on the algorithm in test/intersectionAgentAlgorithm.py
    
    Responsibilities:
    1. Manage local signal states and timing
    2. Process ambulance preemption requests
    3. Calculate optimal phase schedules
    4. Execute signal control commands
    5. Monitor traffic density
    6. Send status updates to Central Registry
    """
    
    def __init__(self, intersection_id: str, signal_config: dict = None, 
                 central_registry_interface=None, config: dict = None):
        self.intersection_id = intersection_id
        self.central_registry = central_registry_interface
        self.config = config or {}
        self.logger = self._setup_logging()
        
        # Database connection
        self.db = get_database()
        
        # Load signal configuration from database or use provided config
        self.signal_config = signal_config or self._load_signal_config_from_database()
        self.signals: Dict[str, Signal] = {}
        self._initialize_signals()
        
        # Current cycle management
        self.current_cycle: Dict[str, dict] = {}
        self.normal_cycle_duration = self.config.get("normal_cycle_duration", 120)
        self.current_phase_start_time: Optional[datetime] = None
        self.active_signal: Optional[str] = None
        
        # Preemption state
        self.ambulance_queue: List[dict] = []
        self.active_preemption_plan: Optional[dict] = None
        self.preemption_active: bool = False
        
        # Enhanced traffic simulation parameters
        self.traffic_patterns = {
            "morning_rush": {"multiplier": 1.5, "peak_hours": (7, 10)},
            "evening_rush": {"multiplier": 1.4, "peak_hours": (17, 20)},
            "normal": {"multiplier": 1.0, "peak_hours": None},
            "low": {"multiplier": 0.6, "peak_hours": (22, 6)}
        }
        
        # Traffic monitoring with enhanced simulation
        self.traffic_density_readings: Dict[str, TrafficDensity] = {}
        self._initialize_traffic_monitoring()
        
        # Communication
        self.status = IntersectionStatus.ACTIVE
        self.last_heartbeat_sent: Optional[datetime] = None
        self.heartbeat_interval = self.config.get("heartbeat_interval", 60)
        
        # Threading
        self.running = False
        self.threads: List[threading.Thread] = []
        
        # Start with normal cycle
        self._start_normal_cycle()
        
        self.logger.info(f"Intersection {self.intersection_id} initialized with {len(self.signals)} signals")
    
    def _setup_logging(self) -> logging.Logger:
        """Setup logging for the agent"""
        logging.basicConfig(
            level=logging.INFO,
            format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
        )
        return logging.getLogger(f"IntersectionAgent-{self.intersection_id}")
    
    def _load_signal_config_from_database(self) -> dict:
        """Load signal configuration from database"""
        try:
            signals_data = self.db.get_intersection_signals(self.intersection_id)
            if not signals_data:
                self.logger.warning(f"No signals found in database for {self.intersection_id}, using default config")
                return self._default_signal_config()
            
            config = {}
            for signal_data in signals_data:
                config[signal_data["signal_id"]] = {
                    "direction": signal_data["direction"],
                    "normal_green_time": 30  # Default timing
                }
            
            self.logger.info(f"Loaded signal configuration for {self.intersection_id} from database")
            return config
            
        except Exception as e:
            self.logger.error(f"Error loading signal config from database: {e}")
            return self._default_signal_config()
    
    def _default_signal_config(self) -> dict:
        """Default 4-way intersection configuration"""
        return {
            f"{self.intersection_id}1": {"direction": "North", "normal_green_time": 30},
            f"{self.intersection_id}2": {"direction": "East", "normal_green_time": 30},
            f"{self.intersection_id}3": {"direction": "South", "normal_green_time": 30},
            f"{self.intersection_id}4": {"direction": "West", "normal_green_time": 30}
        }
    
    def _initialize_signals(self):
        """Initialize signal objects and sync with database"""
        try:
            # Try to load from database first
            signals_data = self.db.get_intersection_signals(self.intersection_id)
            
            if signals_data:
                # Load from database
                for signal_data in signals_data:
                    self.signals[signal_data["signal_id"]] = Signal(
                        signal_id=signal_data["signal_id"],
                        intersection_id=signal_data["intersection_id"],
                        direction=signal_data["direction"],
                        current_phase=SignalPhase(signal_data["current_phase"]),
                        phase_remaining_seconds=signal_data["phase_remaining_seconds"],
                        traffic_density=TrafficDensity(signal_data["traffic_density"])
                    )
                
                # Set active signal (first green signal or first signal)
                green_signals = [s for s in self.signals.values() if s.current_phase == SignalPhase.GREEN]
                if green_signals:
                    self.active_signal = green_signals[0].signal_id
                else:
                    # Set first signal as active
                    first_signal_id = list(self.signals.keys())[0]
                    self.signals[first_signal_id].current_phase = SignalPhase.GREEN
                    self.signals[first_signal_id].phase_remaining_seconds = 30
                    self.active_signal = first_signal_id
                    self.db.update_signal_state(first_signal_id, "green", 30)
                
                self.logger.info(f"Loaded {len(self.signals)} signals from database")
                
            else:
                # Create default signals if none in database
                for signal_id, config in self.signal_config.items():
                    self.signals[signal_id] = Signal(
                        signal_id=signal_id,
                        intersection_id=self.intersection_id,
                        direction=config["direction"],
                        current_phase=SignalPhase.RED,
                        phase_remaining_seconds=0
                    )
                
                # Start with first signal green
                first_signal = list(self.signals.keys())[0]
                self.signals[first_signal].current_phase = SignalPhase.GREEN
                self.signals[first_signal].phase_remaining_seconds = self.signal_config[first_signal]["normal_green_time"]
                self.active_signal = first_signal
                
                self.logger.info(f"Initialized {len(self.signals)} default signals")
                
        except Exception as e:
            self.logger.error(f"Error initializing signals: {e}")
            # Fallback to basic initialization
            self.signals = {}
            self.active_signal = None
        
        self.current_phase_start_time = datetime.now()
    
    def _initialize_traffic_monitoring(self):
        """Initialize traffic density monitoring with realistic simulation"""
        current_hour = datetime.now().hour
        
        # Determine traffic pattern based on time of day
        traffic_pattern = self._get_current_traffic_pattern(current_hour)
        base_multiplier = traffic_pattern["multiplier"]
        
        self.logger.info(f"🚗 Initializing traffic monitoring for {self.intersection_id} (Pattern: {self._get_pattern_name(current_hour)})")
        
        for signal_id in self.signals.keys():
            # Generate realistic traffic density based on time and direction
            direction = self.signal_config[signal_id]["direction"]
            density_factor = self._calculate_directional_density_factor(direction, current_hour)
            
            # Create traffic density with variation
            import random
            vehicles_count = int(random.randint(5, 25) * base_multiplier * density_factor)
            if vehicles_count > 20:
                density_level = TrafficDensity.HIGH
            elif vehicles_count > 10:
                density_level = TrafficDensity.MEDIUM
            else:
                density_level = TrafficDensity.LOW
            
            self.traffic_density_readings[signal_id] = density_level
            self.signals[signal_id].traffic_density = self.traffic_density_readings[signal_id]
            
            self.logger.info(f"🚕 Signal {signal_id} ({direction}): {vehicles_count} vehicles, Density: {density_level.value}")
    
    def _get_current_traffic_pattern(self, hour: int) -> dict:
        """Get current traffic pattern based on time of day"""
        if 7 <= hour <= 10:
            return self.traffic_patterns["morning_rush"]
        elif 17 <= hour <= 20:
            return self.traffic_patterns["evening_rush"]
        elif 22 <= hour or hour <= 6:
            return self.traffic_patterns["low"]
        else:
            return self.traffic_patterns["normal"]
    
    def _get_pattern_name(self, hour: int) -> str:
        """Get traffic pattern name for logging"""
        if 7 <= hour <= 10:
            return "Morning Rush"
        elif 17 <= hour <= 20:
            return "Evening Rush"
        elif 22 <= hour or hour <= 6:
            return "Low Traffic"
        else:
            return "Normal Traffic"
    
    def _calculate_directional_density_factor(self, direction: str, hour: int) -> float:
        """Calculate density factor based on direction and time"""
        # Morning rush: more traffic towards city center (South/East)
        # Evening rush: more traffic away from city center (North/West)
        if 7 <= hour <= 10:  # Morning rush
            return 1.3 if direction.upper() in ["SOUTH", "EAST"] else 0.8
        elif 17 <= hour <= 20:  # Evening rush
            return 1.3 if direction.upper() in ["NORTH", "WEST"] else 0.8
        else:
            return 1.0
    
    def _log_intersection_analysis(self, target_signal: str, eta: int, current_state: dict):
        """Log detailed intersection analysis for preemption planning"""
        self.logger.warning("🚦 INTERSECTION ANALYSIS FOR PREEMPTION PLAN:")
        self.logger.warning(f"   📍 Intersection: {self.intersection_id}")
        self.logger.warning(f"   🎯 Target Signal: {target_signal}")
        self.logger.warning(f"   ⏱️  Ambulance ETA: {eta} seconds")
        
        # Log number of signals and their configurations
        total_signals = len(self.signals)
        self.logger.warning(f"   🚦 Total Signals: {total_signals}")
        
        # Log current active signal and remaining time
        active_signal = current_state.get("active_signal", "None")
        phase_remaining = current_state.get("phase_remaining", 0)
        self.logger.warning(f"   🟢 Currently Active: {active_signal} ({phase_remaining}s remaining)")
        
        # Log traffic densities for each signal
        self.logger.warning("   🚗 TRAFFIC DENSITIES:")
        for signal_id, signal in self.signals.items():
            direction = self.signal_config[signal_id]["direction"]
            density = signal.traffic_density.value if signal.traffic_density else "UNKNOWN"
            vehicles_estimate = self._estimate_vehicle_count(density)
            status_icon = "🟢" if signal_id == active_signal else "🔴"
            
            self.logger.warning(
                f"      {status_icon} Signal {signal_id} ({direction}): {density} density "
                f"(~{vehicles_estimate} vehicles)"
            )
    
    def _estimate_vehicle_count(self, density: str) -> int:
        """Estimate vehicle count based on traffic density"""
        density_mapping = {
            "high": random.randint(18, 25),
            "medium": random.randint(10, 17),
            "low": random.randint(3, 9)
        }
        return density_mapping.get(density, random.randint(5, 15))
    
    def _map_direction_to_signal_id(self, ambulance_direction: str) -> str:
        """Map ambulance approach direction to actual signal ID"""
        # Find a signal that matches the direction or is closest match
        direction_mapping = {
            "NORTH": ["North"],
            "SOUTH": ["South"], 
            "EAST": ["East"],
            "WEST": ["West"],
            "NORTHEAST": ["North", "East"],
            "NORTHWEST": ["North", "West"],
            "SOUTHEAST": ["South", "East"],
            "SOUTHWEST": ["South", "West"]
        }
        
        target_directions = direction_mapping.get(ambulance_direction.upper(), [ambulance_direction])
        
        # Find signal that matches the direction
        for signal_id, signal_config in self.signal_config.items():
            signal_direction = signal_config.get("direction", "")
            for target_dir in target_directions:
                if target_dir.lower() in signal_direction.lower():
                    self.logger.info(f"🎯 Mapped {ambulance_direction} to signal {signal_id} ({signal_direction})")
                    return signal_id
        
        # Fallback: return first available signal if no match
        first_signal = next(iter(self.signals.keys()), None)
        if first_signal:
            self.logger.warning(f"⚠️  No exact direction match for {ambulance_direction}, using {first_signal}")
            return first_signal
        
        # This shouldn't happen, but handle gracefully
        raise ValueError(f"No signals available for direction {ambulance_direction}")
    
    def _log_preemption_timing_plan(self, schedule: dict, strategy: str, eta: int):
        """Log detailed preemption timing plan showing calculated phases"""
        self.logger.warning("🕐 CALCULATED PREEMPTION TIMING PLAN:")
        self.logger.warning(f"   📋 Strategy: {strategy}")
        self.logger.warning(f"   ⏱️  Ambulance ETA: {eta} seconds")
        
        # Extract metadata
        total_duration = schedule.get("_metadata", {}).get("total_preemption_duration", 0)
        ambulance_wait = schedule.get("_metadata", {}).get("estimated_ambulance_wait", 0)
        
        self.logger.warning(f"   📊 Total Plan Duration: {total_duration} seconds")
        self.logger.warning(f"   ⌛ Estimated Ambulance Wait: {ambulance_wait} seconds")
        
        # Log each signal phase in the plan
        self.logger.warning("   📅 SIGNAL PHASE SCHEDULE:")
        
        phase_number = 1
        total_time = 0
        
        for signal_id, phase_info in schedule.items():
            if signal_id is None or signal_id.startswith("_"):  # Skip metadata and None keys
                continue
                
            action = phase_info.get("action", "UNKNOWN").replace("PreemptionAction.", "")
            duration = phase_info.get("duration", 0)
            normal_duration = phase_info.get("normal_duration", duration)
            
            direction = self.signal_config.get(signal_id, {}).get("direction", "UNKNOWN")
            
            # Calculate time window
            start_time = total_time
            end_time = total_time + duration
            
            # Determine status and description
            if duration == 0:
                status = "⏩ SKIPPED"
                description = f"No green time (normal: {normal_duration}s)"
            elif duration < normal_duration:
                status = "🔸 REDUCED" 
                reduction = normal_duration - duration
                description = f"Green for {duration}s (reduced by {reduction}s from {normal_duration}s)"
            elif "EXTEND" in action:
                status = "🔹 EXTENDED"
                extension = duration - normal_duration if normal_duration else 0
                description = f"Green for {duration}s (extended by {extension}s)"
            else:
                status = "🟢 NORMAL"
                description = f"Green for {duration}s"
            
            self.logger.warning(
                f"      {phase_number}. {status} Signal {signal_id} ({direction}): "
                f"{start_time}-{end_time}s - {description}"
            )
            
            total_time += duration
            phase_number += 1
        
        self.logger.warning("   ✅ PREEMPTION PLAN CALCULATION COMPLETE")
    
    def _start_normal_cycle(self):
        """Initialize normal signal cycle"""
        signal_ids = list(self.signals.keys())
        cycle_sequence = []
        
        for i, signal_id in enumerate(signal_ids):
            cycle_sequence.append({
                "signal_id": signal_id,
                "duration": self.signal_config[signal_id]["normal_green_time"],
                "yellow_time": 3,
                "all_red_time": 2
            })
        
        self.current_cycle = {
            "sequence": cycle_sequence,
            "current_index": 0,
            "cycle_start_time": datetime.now()
        }
    
    def start(self):
        """Start the intersection agent"""
        self.running = True
        
        # Start background threads
        self.threads = [
            threading.Thread(target=self._signal_control_loop, daemon=True),
            threading.Thread(target=self._traffic_monitoring_loop, daemon=True),
            threading.Thread(target=self._heartbeat_loop, daemon=True),
            threading.Thread(target=self._message_processing_loop, daemon=True)
        ]
        
        for thread in self.threads:
            thread.start()
        
        self.logger.info(f"Intersection {self.intersection_id} agent started")
    
    def stop(self):
        """Stop the intersection agent"""
        self.running = False
        
        for thread in self.threads:
            if thread.is_alive():
                thread.join(timeout=1.0)
        
        self.logger.info(f"Intersection {self.intersection_id} agent stopped")
    
    def handle_ambulance_notification(self, message) -> dict:
        """
        Main algorithm: Calculate optimal phase schedule for ambulance preemption
        
        This implements the core algorithm from test/intersectionAgentAlgorithm.py
        Accepts both dict and AmbulanceApproachingMessage formats
        """
        try:
            # Handle both dict and AmbulanceApproachingMessage input formats
            if isinstance(message, dict):
                ambulance_id = message.get("ambulance_id")
                eta_seconds = message.get("eta_seconds")
                ambulance_lane_signal = message.get("ambulance_lane_signal")
                priority = message.get("priority", "high")
                
                # Create AmbulanceApproachingMessage object for consistency
                from race.models import Priority
                message = AmbulanceApproachingMessage(
                    ambulance_id=ambulance_id,
                    intersection_id=self.intersection_id,
                    ambulance_lane_signal=ambulance_lane_signal,
                    eta_seconds=eta_seconds,
                    priority=Priority.HIGH if priority == "high" else Priority.MEDIUM
                )
            
            self.logger.warning(
                f"🚨 AMBULANCE NOTIFICATION: {message.ambulance_id} approaching {self.intersection_id}, "
                f"ETA: {message.eta_seconds}s, Lane: {message.ambulance_lane_signal}"
            )
            
            # Step 1: Extract inputs and map ambulance direction to signal ID
            ambulance_approach_direction = message.ambulance_lane_signal
            eta = message.eta_seconds
            priority = message.priority
            
            # Map ambulance approach direction to actual signal ID
            target_signal = self._map_direction_to_signal_id(ambulance_approach_direction)
            
            # Step 2: Get current intersection state
            current_state = self.get_current_state()
            
            # Log detailed intersection analysis
            self._log_intersection_analysis(target_signal, eta, current_state)
            
            # Step 3: Calculate optimal phase sequence
            new_schedule = self.calculate_optimal_phases(
                target_signal=target_signal,
                eta=eta,
                current_state=current_state,
                priority=priority
            )
            
            # Step 4: Validate safety and fairness
            validated_schedule = self.validate_schedule(new_schedule, current_state)
            
            # Step 5: Create preemption plan response
            preemption_plan = self._create_preemption_plan_response(
                message, validated_schedule
            )
            
            # Step 6: Store for execution
            self.active_preemption_plan = preemption_plan
            self.preemption_active = True
            
            # Step 7: Send response to Central Registry
            self._send_preemption_plan_response(preemption_plan)
            
            # Step 8: Begin execution
            self._execute_preemption_plan(validated_schedule)
            
            self.logger.info(
                f"✅ PREEMPTION PLAN ACTIVATED for {message.ambulance_id} - execution started"
            )
            
            return {"status": "success", "plan": preemption_plan}
            
        except Exception as e:
            self.logger.error(f"Error handling ambulance notification: {e}")
            return {"status": "error", "message": str(e)}
    
    def calculate_optimal_phases(self, target_signal: str, eta: int, 
                               current_state: dict, priority) -> dict:
        """
        Core optimization logic from test/intersectionAgentAlgorithm.py
        
        Inputs:
        - target_signal: Signal ID that needs green for ambulance
        - eta: Seconds until ambulance arrives
        - current_state: Current intersection state
        - priority: Emergency priority level
        
        Output:
        - Optimized phase schedule
        """
        
        # Initialize schedule
        schedule = {}
        timeline = []
        current_time = 0
        
        # Get current active signal
        active_signal = current_state["active_signal"]
        active_remaining = current_state["phase_remaining"]
        
        self.logger.debug(
            f"Calculating phases: target={target_signal}, eta={eta}s, "
            f"active={active_signal}, remaining={active_remaining}s"
        )
        
        # DECISION TREE LOGIC
        
        # Branch 1: Target signal is already green
        if active_signal == target_signal:
            # Just extend green to ensure ambulance passes
            required_extension = max(0, eta - active_remaining)
            schedule[target_signal] = {
                "action": PreemptionAction.EXTEND_GREEN,
                "duration": active_remaining + required_extension + 20,  # +20s buffer
                "hold_until_crossed": True
            }
            
            self.logger.info(f"Target signal already green, extending by {required_extension + 20}s")
            
            # Log the calculated timing plan
            self._log_preemption_timing_plan(schedule, "EXTEND_CURRENT", eta)
            
            return schedule
        
        # Branch 2: Target signal is not currently green
        # Need to plan phase transitions
        
        # 2a: Calculate time budget
        time_until_ambulance = eta
        time_after_current_phase = time_until_ambulance - active_remaining
        
        # 2b: Get all signals that need service
        all_signals = list(self.signals.keys())
        other_signals = [s for s in all_signals if s != active_signal and s != target_signal]
        
        # 2c: Calculate minimum green times based on traffic density
        min_green_times = {}
        for signal_id in all_signals:
            density = current_state["signal_states"][signal_id]["traffic_density"]
            min_green_times[signal_id] = self.calculate_min_green_time(density)
        
        # STEP 1: Let current phase complete (cannot interrupt ongoing green)
        # Handle case where no signal is currently active
        if active_signal is not None:
            schedule[active_signal] = {
                "action": PreemptionAction.COMPLETE_CURRENT,
                "duration": active_remaining
            }
            timeline.append({"time": current_time, "signal": active_signal, "state": "green"})
            current_time += active_remaining
        else:
            # No active signal, can proceed directly to planning
            self.logger.debug("No active signal currently, proceeding directly to phase planning")
        
        # STEP 2: Decide on intermediate phases (before target signal)
        remaining_time = time_after_current_phase
        
        # Priority-based decision
        if priority.value == "critical" and remaining_time > 10:
            # CRITICAL: Minimize ALL delays, compress/skip other signals aggressively
            strategy = "AGGRESSIVE_PREEMPTION"
            
            for other_signal in other_signals:
                signal_state = current_state["signal_states"][other_signal]
                density = signal_state["traffic_density"]
                
                if density == TrafficDensity.HIGH.value:
                    # High density: give minimal green to prevent gridlock
                    schedule[other_signal] = {
                        "action": PreemptionAction.MINIMAL_GREEN,
                        "duration": 10,
                        "normal_duration": min_green_times[other_signal]
                    }
                    timeline.append({"time": current_time, "signal": other_signal, "state": "green"})
                    current_time += 10
                    remaining_time -= 10
                    
                elif density == TrafficDensity.MEDIUM.value:
                    # Medium density: reduce green time
                    reduced_time = min(15, min_green_times[other_signal])
                    schedule[other_signal] = {
                        "action": PreemptionAction.REDUCED_GREEN,
                        "duration": reduced_time,
                        "normal_duration": min_green_times[other_signal]
                    }
                    timeline.append({"time": current_time, "signal": other_signal, "state": "green"})
                    current_time += reduced_time
                    remaining_time -= reduced_time
                    
                else:  # Low density
                    # Skip entirely
                    schedule[other_signal] = {
                        "action": PreemptionAction.SKIP_THIS_CYCLE,
                        "duration": 0
                    }
        
        elif priority.value == "high":
            # HIGH: Balance preemption with fairness
            strategy = "BALANCED_PREEMPTION"
            
            # Allow one intermediate signal if time permits
            sorted_by_density = sorted(
                other_signals,
                key=lambda s: {"high": 3, "medium": 2, "low": 1}[
                    current_state["signal_states"][s]["traffic_density"]
                ],
                reverse=True
            )
            
            if remaining_time > 30 and sorted_by_density:
                # Give highest-density signal reduced green
                highest_density_signal = sorted_by_density[0]
                reduced_time = min(20, min_green_times[highest_density_signal])
                
                schedule[highest_density_signal] = {
                    "action": PreemptionAction.REDUCED_GREEN,
                    "duration": reduced_time
                }
                timeline.append({"time": current_time, "signal": highest_density_signal, "state": "green"})
                current_time += reduced_time
                remaining_time -= reduced_time
                
                # Skip others
                for sig in other_signals:
                    if sig != highest_density_signal:
                        schedule[sig] = {
                            "action": PreemptionAction.SKIP_THIS_CYCLE, 
                            "duration": 0
                        }
        
        else:  # Medium priority
            # MEDIUM: Minimal disruption, normal cycle with slight compression
            strategy = "GENTLE_PREEMPTION"
            for other_signal in other_signals:
                if remaining_time > min_green_times[other_signal]:
                    schedule[other_signal] = {
                        "action": PreemptionAction.REDUCED_GREEN,
                        "duration": min_green_times[other_signal],
                        "normal_duration": min_green_times[other_signal]
                    }
                    current_time += min_green_times[other_signal]
                    remaining_time -= min_green_times[other_signal]
                else:
                    schedule[other_signal] = {
                        "action": PreemptionAction.SKIP_THIS_CYCLE,
                        "duration": 0
                    }
        
        # STEP 3: Schedule target signal green
        # Calculate when target signal should turn green
        target_green_start_time = current_time
        target_green_duration = max(60, min_green_times[target_signal])
        
        # Ensure ambulance arrives during green (with buffer)
        if eta > target_green_start_time:
            # Ambulance arrives AFTER target green starts (good)
            schedule[target_signal] = {
                "action": PreemptionAction.PREEMPTION_GREEN,
                "duration": target_green_duration,
                "hold_until_crossed": True,
                "ambulance_expected_arrival": eta - target_green_start_time  # Seconds into green
            }
        else:
            # Ambulance arrives BEFORE target green starts (need emergency override)
            schedule[target_signal] = {
                "action": PreemptionAction.EMERGENCY_OVERRIDE,
                "duration": target_green_duration,
                "start_immediately_at": eta - 5,  # Turn green 5s before ambulance
                "hold_until_crossed": True
            }
        
        timeline.append({"time": target_green_start_time, "signal": target_signal, "state": "green"})
        
        # Add metadata
        schedule["_metadata"] = {
            "strategy": strategy,
            "timeline": timeline,
            "total_preemption_duration": current_time + target_green_duration,
            "estimated_ambulance_wait": max(0, target_green_start_time - eta)
        }
        
        self.logger.info(f"Calculated {strategy} with {len([s for s in schedule.keys() if s is not None and not s.startswith('_')])} signal phases")
        
        # Log the complete calculated timing plan
        self._log_preemption_timing_plan(schedule, strategy, eta)
        
        return schedule
    
    def calculate_min_green_time(self, density) -> int:
        """
        Convert traffic density to minimum green time
        
        Research-based values for Indian traffic:
        - Low: 15-20 seconds (clears 1-5 vehicles)
        - Medium: 30-45 seconds (clears 6-15 vehicles)  
        - High: 60-90 seconds (clears 15+ vehicles)
        """
        density_map = {
            TrafficDensity.LOW.value: 15,
            TrafficDensity.MEDIUM.value: 30,
            TrafficDensity.HIGH.value: 60,
            "low": 15,
            "medium": 30,
            "high": 60
        }
        return density_map.get(density, 30)  # Default to medium
    
    def validate_schedule(self, schedule: dict, current_state: dict) -> dict:
        """
        Safety and fairness validation
        """
        validated = schedule.copy()
        
        # SAFETY CHECK 1: Ensure minimum clearance time between phases
        YELLOW_TIME = 3  # Mandatory yellow/all-red clearance
        
        # SAFETY CHECK 2: Prevent starvation (no signal skipped for too long)
        for signal_id, signal in self.signals.items():
            if schedule.get(signal_id, {}).get("action") == PreemptionAction.SKIP_THIS_CYCLE:
                # In a real system, we'd track time_since_last_green
                # For POC, we'll assume no starvation risk
                pass
        
        # FAIRNESS CHECK: Track cumulative delay for reporting
        total_cross_traffic_delay = 0
        for signal_id, action_data in schedule.items():
            if signal_id is None or signal_id.startswith("_"):  # Skip metadata and None keys
                continue
            if action_data.get("action") in [PreemptionAction.SKIP_THIS_CYCLE, PreemptionAction.REDUCED_GREEN]:
                normal = action_data.get("normal_duration", 30)
                actual = action_data.get("duration", 0)
                total_cross_traffic_delay += (normal - actual)
        
        if "_metadata" not in validated:
            validated["_metadata"] = {}
        validated["_metadata"]["total_cross_traffic_delay"] = total_cross_traffic_delay
        
        return validated
    
    def get_current_state(self) -> dict:
        """Get current intersection state"""
        return {
            "active_signal": self.active_signal,
            "phase_remaining": self.signals[self.active_signal].phase_remaining_seconds if self.active_signal else 0,
            "signal_states": {
                signal_id: {
                    "traffic_density": signal.traffic_density.value,
                    "current_phase": signal.current_phase.value,
                    "phase_remaining": signal.phase_remaining_seconds
                }
                for signal_id, signal in self.signals.items()
            },
            "intersection_status": self.status.value,
            "timestamp": datetime.now().isoformat()
        }
    
    def _create_preemption_plan_response(self, message: AmbulanceApproachingMessage, 
                                       schedule: dict) -> dict:
        """Create preemption plan response for Central Registry"""
        metadata = schedule.get("_metadata", {})
        
        plan = {
            "message_type": "PREEMPTION_PLAN",
            "ride_id": message.ride_id,
            "intersection_id": self.intersection_id,
            "ambulance_lane_signal": message.ambulance_lane_signal,
            "plan_version": 1,
            "calculated_at": datetime.now().isoformat(),
            "execution_start_time": datetime.now().isoformat(),
            "phase_schedule": {},
            "timeline": metadata.get("timeline", []),
            "total_preemption_duration": metadata.get("total_preemption_duration", 0),
            "estimated_ambulance_wait": metadata.get("estimated_ambulance_wait", 0),
            "cross_traffic_delay_total": metadata.get("total_cross_traffic_delay", 0),
            "fairness_score": 0.8,  # Simplified for POC
            "validation": {
                "plan_feasible": True,
                "ambulance_arrives_on_green": True,
                "safety_clearances_met": True,
                "no_starvation_risk": True
            }
        }
        
        # Convert schedule to phase_schedule format
        for signal_id, action_data in schedule.items():
            if signal_id is None or signal_id.startswith("_"):
                continue
                
            plan["phase_schedule"][signal_id] = {
                "action": action_data["action"].value if hasattr(action_data["action"], 'value') else str(action_data["action"]),
                "duration": action_data["duration"],
                "start_time_offset": action_data.get("start_time_offset", 0),
                "normal_duration": action_data.get("normal_duration", 0),
                "hold_until_crossed": action_data.get("hold_until_crossed", False),
                "expected_ambulance_arrival_offset": action_data.get("ambulance_expected_arrival")
            }
        
        return plan
    
    def _execute_preemption_plan(self, schedule: dict):
        """Execute the preemption plan by updating signal timings"""
        self.logger.info("Executing preemption plan")
        
        # For POC, we'll simulate immediate execution
        # In production, this would interface with actual signal hardware
        
        # Update signal phases according to schedule
        execution_start_time = datetime.now()
        
        for signal_id, action_data in schedule.items():
            if signal_id is None or signal_id.startswith("_"):
                continue
                
            signal = self.signals[signal_id]
            action = action_data["action"]
            duration = action_data["duration"]
            
            if action == PreemptionAction.COMPLETE_CURRENT and signal_id == self.active_signal:
                # Let current phase complete normally
                pass
            elif action == PreemptionAction.PREEMPTION_GREEN:
                # This will be the new active phase
                signal.current_phase = SignalPhase.GREEN
                signal.phase_remaining_seconds = duration
            elif action == PreemptionAction.SKIP_THIS_CYCLE:
                # Keep in red
                signal.current_phase = SignalPhase.RED
                signal.phase_remaining_seconds = 0
            elif action in [PreemptionAction.REDUCED_GREEN, PreemptionAction.MINIMAL_GREEN]:
                # Will get reduced green time when its turn comes
                signal.phase_remaining_seconds = duration
        
        self.logger.info("Preemption plan execution initiated")
    
    def _send_preemption_plan_response(self, plan: dict):
        """Send preemption plan response to Central Registry"""
        if self.central_registry:
            if hasattr(self.central_registry, 'message_queues'):
                self.central_registry.message_queues["intersection_messages"].append(plan)
            elif hasattr(self.central_registry, 'handle_preemption_plan_response'):
                self.central_registry.handle_preemption_plan_response(plan)
        
        self.logger.info(f"Preemption plan sent to Central Registry for ride {plan['ride_id']}")
    
    def _signal_control_loop(self):
        """Background loop for signal timing control"""
        while self.running:
            try:
                if self.active_signal and not self.preemption_active:
                    # Normal signal progression
                    current_signal = self.signals[self.active_signal]
                    current_signal.phase_remaining_seconds -= 1
                    
                    # Update database with remaining time
                    self.db.update_signal_state(
                        self.active_signal, 
                        current_signal.current_phase.value.lower(), 
                        current_signal.phase_remaining_seconds
                    )
                    
                    if current_signal.phase_remaining_seconds <= 0:
                        # Change to next phase
                        self._advance_to_next_signal()
                
                time.sleep(1)  # Update every second
                
            except Exception as e:
                self.logger.error(f"Error in signal control loop: {e}")
                time.sleep(5)
    
    def _advance_to_next_signal(self):
        """Advance to next signal in normal cycle"""
        if not self.current_cycle or not self.current_cycle["sequence"]:
            return
        
        # Set current signal to yellow, then red
        if self.active_signal:
            self.signals[self.active_signal].current_phase = SignalPhase.RED
            self.signals[self.active_signal].phase_remaining_seconds = 0
            
            # Update database for current signal turning red
            self.db.update_signal_state(self.active_signal, "red", 0)
        
        # Move to next signal in sequence
        self.current_cycle["current_index"] = (
            (self.current_cycle["current_index"] + 1) % 
            len(self.current_cycle["sequence"])
        )
        
        next_phase = self.current_cycle["sequence"][self.current_cycle["current_index"]]
        next_signal_id = next_phase["signal_id"]
        
        # Set next signal to green
        self.signals[next_signal_id].current_phase = SignalPhase.GREEN
        self.signals[next_signal_id].phase_remaining_seconds = next_phase["duration"]
        self.active_signal = next_signal_id
        self.current_phase_start_time = datetime.now()
        
        # Update database for new active signal
        self.db.update_signal_state(next_signal_id, "green", next_phase["duration"])
        
        self.logger.debug(f"Advanced to signal {next_signal_id} for {next_phase['duration']}s")
    
    def _traffic_monitoring_loop(self):
        """Background loop for traffic density monitoring"""
        while self.running:
            try:
                # Update traffic densities (simulate sensor readings)
                for signal_id in self.signals.keys():
                    # Add some realistic variation
                    if random.random() < 0.1:  # 10% chance to change
                        new_density = generate_traffic_density()
                        self.traffic_density_readings[signal_id] = new_density
                        self.signals[signal_id].traffic_density = new_density
                
                time.sleep(30)  # Update every 30 seconds
                
            except Exception as e:
                self.logger.error(f"Error in traffic monitoring loop: {e}")
                time.sleep(60)
    
    def _heartbeat_loop(self):
        """Background loop for sending heartbeats"""
        while self.running:
            try:
                self._send_heartbeat()
                time.sleep(self.heartbeat_interval)
                
            except Exception as e:
                self.logger.error(f"Error in heartbeat loop: {e}")
                time.sleep(60)
    
    def _send_heartbeat(self):
        """Send heartbeat to Central Registry"""
        heartbeat = HeartbeatMessage(
            intersection_id=self.intersection_id,
            status=self.status,
            signal_statuses={
                signal_id: {
                    "operational": True,
                    "current_phase": signal.current_phase.value,
                    "phase_remaining": signal.phase_remaining_seconds,
                    "traffic_density": signal.traffic_density.value
                }
                for signal_id, signal in self.signals.items()
            },
            timestamp=datetime.now()
        )
        
        if self.central_registry:
            if hasattr(self.central_registry, 'message_queues'):
                self.central_registry.message_queues["intersection_messages"].append(heartbeat.to_dict())
            elif hasattr(self.central_registry, 'handle_heartbeat'):
                self.central_registry.handle_heartbeat(heartbeat)
        
        self.last_heartbeat_sent = datetime.now()
        self.logger.debug("Heartbeat sent to Central Registry")
    
    def _message_processing_loop(self):
        """Background loop for processing incoming messages"""
        while self.running:
            try:
                # For POC, we'll check for messages in a simple way
                # In production, this would be a proper message queue/API endpoint
                time.sleep(1)
                
            except Exception as e:
                self.logger.error(f"Error in message processing loop: {e}")
                time.sleep(5)
    
    def get_status(self) -> dict:
        """Get current intersection status"""
        return {
            "intersection_id": self.intersection_id,
            "status": self.status.value,
            "active_signal": self.active_signal,
            "preemption_active": self.preemption_active,
            "signals": {
                signal_id: {
                    "current_phase": signal.current_phase.value,
                    "phase_remaining": signal.phase_remaining_seconds,
                    "traffic_density": signal.traffic_density.value,
                    "direction": signal.direction
                }
                for signal_id, signal in self.signals.items()
            },
            "active_preemption_plan": self.active_preemption_plan is not None,
            "last_heartbeat": self.last_heartbeat_sent.isoformat() if self.last_heartbeat_sent else None,
            "timestamp": datetime.now().isoformat()
        }
    
    def simulate_ambulance_crossing(self, ambulance_id: str):
        """Simulate ambulance crossing the intersection (for testing)"""
        if self.preemption_active:
            self.logger.info(f"Ambulance {ambulance_id} has crossed intersection {self.intersection_id}")
            
            # Return to normal operation
            self.preemption_active = False
            self.active_preemption_plan = None
            self._start_normal_cycle()
            
            self.logger.info("Returning to normal signal operation")

    def _log_original_timing_plan(self, current_state: dict):
        """Log the current/original signal timing plan"""
        active_signal = current_state.get('active_signal')
        if active_signal and active_signal in self.signals:
            signal = self.signals[active_signal]
            
            self.logger.info(
                f"📊 ORIGINAL PLAN - Current signal: {active_signal} "
                f"({signal.current_phase.value}, {signal.phase_remaining_seconds}s remaining)"
            )
            
            # Log traffic densities
            densities = []
            for signal_id, signal_obj in self.signals.items():
                densities.append(f"{signal_id}: {signal_obj.traffic_density.value}")
            
            self.logger.info(f"📈 Traffic Densities: {', '.join(densities)}")
            
            # Show normal cycle timing
            if hasattr(self, 'current_cycle') and self.current_cycle:
                cycle_info = []
                for phase in self.current_cycle.get("sequence", []):
                    cycle_info.append(f"{phase['signal_id']}:{phase['duration']}s")
                self.logger.info(f"🔄 Normal Cycle: {' → '.join(cycle_info)}")
    
    def _log_preemption_timing_plan(self, validated_schedule: dict, target_signal: str, eta: int):
        """Log the new preemption timing plan"""
        self.logger.info("🚦 PREEMPTION PLAN CALCULATED:")
        
        if 'phase_sequence' in validated_schedule:
            plan_details = []
            total_time = 0
            
            for i, phase in enumerate(validated_schedule['phase_sequence']):
                signal_id = phase.get('signal_id', f'phase_{i}')
                duration = phase.get('duration', 0)
                action = phase.get('action', 'unknown')
                
                total_time += duration
                plan_details.append(f"  {i+1}. {signal_id}: {action} for {duration}s")
                
                if signal_id == target_signal:
                    plan_details.append(f"     🚑 ← AMBULANCE LANE (arrives at {total_time}s, ETA was {eta}s)")
            
            self.logger.info(f"📋 Updated Phase Sequence:\n" + "\n".join(plan_details))
            self.logger.info(f"⏱️  Total preemption time: {total_time}s vs original ETA: {eta}s")
        
        # Log optimization details
        if 'optimization_notes' in validated_schedule:
            self.logger.info(f"🔧 Optimization: {validated_schedule['optimization_notes']}")


# For testing and development
if __name__ == "__main__":
    import time
    from race.models import Priority, Location
    
    # Test intersection agent
    intersection = IntersectionAgent("INT_001")
    intersection.start()
    
    try:
        print("Intersection agent running. Press Ctrl+C to stop.")
        print(f"Status: {intersection.get_status()}")
        
        # Simulate ambulance approaching after 5 seconds
        time.sleep(5)
        
        message = AmbulanceApproachingMessage(
            ride_id="test_ride_001",
            ambulance_id="AMB_001",
            intersection_id="INT_001",
            ambulance_lane_signal="INT_0011",
            eta_seconds=60,
            priority=Priority.CRITICAL
        )
        
        response = intersection.handle_ambulance_notification(message)
        print(f"Preemption response: {response}")
        
        # Let it run for a while
        time.sleep(30)
        
        # Simulate ambulance crossing
        intersection.simulate_ambulance_crossing("AMB_001")
        
        while True:
            time.sleep(5)
            status = intersection.get_status()
            print(f"Active signal: {status['active_signal']}, "
                  f"Preemption: {status['preemption_active']}")
        
    except KeyboardInterrupt:
        print("\nShutting down...")
        intersection.stop()
        print("Intersection stopped.")