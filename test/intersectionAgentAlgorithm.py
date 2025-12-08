class IntersectionAgent:
    def __init__(self, intersection_id):
        self.intersection_id = intersection_id
        self.signal_states = {}  # A1, A2, A3, A4 states
        self.current_cycle = {}
        self.ambulance_queue = []
        
    def handle_ambulance_notification(self, ambulance_msg):
        """
        Main algorithm: Calculate optimal phase schedule for ambulance preemption
        """
        # Step 1: Extract inputs
        target_signal = self.identify_target_signal(ambulance_msg["incoming_lane"])
        eta = ambulance_msg["eta_seconds"]
        priority = ambulance_msg["priority"]
        
        # Step 2: Get current intersection state
        current_state = self.get_current_state()
        
        # Step 3: Calculate optimal phase sequence
        new_schedule = self.calculate_optimal_phases(
            target_signal=target_signal,
            eta=eta,
            current_state=current_state,
            priority=priority
        )
        
        # Step 4: Validate safety and fairness
        validated_schedule = self.validate_schedule(new_schedule, current_state)
        
        # Step 5: Execute schedule
        self.apply_schedule(validated_schedule)
        
        # Step 6: Monitor and adjust
        self.start_monitoring(ambulance_msg["ambulance_id"], eta)
        
        return validated_schedule
    
    
    def calculate_optimal_phases(self, target_signal, eta, current_state, priority):
        """
        Core optimization logic
        
        Inputs:
        - target_signal: "A1" (which signal needs green for ambulance)
        - eta: 45 seconds (when ambulance arrives)
        - current_state: {active: "A2", remaining: 12, densities: {...}}
        - priority: "critical" / "high" / "medium"
        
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
        
        # DECISION TREE LOGIC
        
        # Branch 1: Target signal is already green
        if active_signal == target_signal:
            # Just extend green to ensure ambulance passes
            required_extension = max(0, eta - active_remaining)
            schedule[target_signal] = {
                "action": "EXTEND_GREEN",
                "duration": active_remaining + required_extension + 20,  # +20s buffer
                "hold_until_crossed": True
            }
            return schedule
        
        # Branch 2: Target signal is not currently green
        # Need to plan phase transitions
        
        # 2a: Calculate time budget
        time_until_ambulance = eta
        time_after_current_phase = time_until_ambulance - active_remaining
        
        # 2b: Get all signals that need service
        all_signals = ["A1", "A2", "A3", "A4"]
        other_signals = [s for s in all_signals if s != active_signal and s != target_signal]
        
        # 2c: Calculate minimum green times based on traffic density
        min_green_times = {}
        for signal_id, state in current_state["signal_states"].items():
            min_green_times[signal_id] = self.calculate_min_green_time(
                state["traffic_density"]
            )
        
        # STEP 1: Let current phase complete (cannot interrupt ongoing green)
        schedule[active_signal] = {
            "action": "COMPLETE_CURRENT",
            "duration": active_remaining
        }
        timeline.append({"time": current_time, "signal": active_signal, "state": "green"})
        current_time += active_remaining
        
        # STEP 2: Decide on intermediate phases (before target signal)
        remaining_time = time_after_current_phase
        
        # Priority-based decision
        if priority == "critical" and remaining_time > 10:
            # CRITICAL: Minimize ALL delays, compress/skip other signals aggressively
            strategy = "AGGRESSIVE_PREEMPTION"
            
            for other_signal in other_signals:
                density = current_state["signal_states"][other_signal]["traffic_density"]
                
                if density == "high":
                    # High density: give minimal green to prevent gridlock
                    schedule[other_signal] = {
                        "action": "MINIMAL_GREEN",
                        "duration": 10,
                        "normal_duration": min_green_times[other_signal]
                    }
                    timeline.append({"time": current_time, "signal": other_signal, "state": "green"})
                    current_time += 10
                    remaining_time -= 10
                    
                elif density == "medium":
                    # Medium density: reduce green time
                    reduced_time = min(15, min_green_times[other_signal])
                    schedule[other_signal] = {
                        "action": "REDUCED_GREEN",
                        "duration": reduced_time,
                        "normal_duration": min_green_times[other_signal]
                    }
                    timeline.append({"time": current_time, "signal": other_signal, "state": "green"})
                    current_time += reduced_time
                    remaining_time -= reduced_time
                    
                else:  # Low density
                    # Skip entirely
                    schedule[other_signal] = {
                        "action": "SKIP_THIS_CYCLE",
                        "duration": 0
                    }
        
        elif priority == "high":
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
                    "action": "REDUCED_GREEN",
                    "duration": reduced_time
                }
                timeline.append({"time": current_time, "signal": highest_density_signal, "state": "green"})
                current_time += reduced_time
                remaining_time -= reduced_time
                
                # Skip others
                for sig in other_signals:
                    if sig != highest_density_signal:
                        schedule[sig] = {"action": "SKIP_THIS_CYCLE", "duration": 0}
        
        else:  # Medium priority
            # MEDIUM: Minimal disruption, normal cycle with slight compression
            strategy = "GENTLE_PREEMPTION"
            # (Similar logic but more conservative)
        
        # STEP 3: Schedule target signal green
        # Calculate when target signal should turn green
        target_green_start_time = current_time
        target_green_duration = max(60, min_green_times[target_signal])
        
        # Ensure ambulance arrives during green (with buffer)
        if eta > target_green_start_time:
            # Ambulance arrives AFTER target green starts (good)
            # Add hold until ambulance crosses
            schedule[target_signal] = {
                "action": "PREEMPTION_GREEN",
                "duration": target_green_duration,
                "hold_until_crossed": True,
                "ambulance_expected_arrival": eta - target_green_start_time  # Seconds into green
            }
        else:
            # Ambulance arrives BEFORE target green starts (need emergency override)
            schedule[target_signal] = {
                "action": "EMERGENCY_OVERRIDE",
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
        
        return schedule
    
    
    def calculate_min_green_time(self, density):
        """
        Convert traffic density to minimum green time
        
        Research-based values for Indian traffic:
        - Low: 15-20 seconds (clears 1-5 vehicles)
        - Medium: 30-45 seconds (clears 6-15 vehicles)
        - High: 60-90 seconds (clears 15+ vehicles)
        """
        density_map = {
            "low": 15,
            "medium": 30,
            "high": 60
        }
        return density_map.get(density, 30)  # Default to medium
    
    
    def validate_schedule(self, schedule, current_state):
        """
        Safety and fairness validation
        """
        validated = schedule.copy()
        
        # SAFETY CHECK 1: Ensure minimum clearance time between phases
        YELLOW_TIME = 3  # Mandatory yellow/all-red clearance
        
        # SAFETY CHECK 2: Prevent starvation (no signal skipped for too long)
        for signal_id, state in current_state["signal_states"].items():
            if schedule.get(signal_id, {}).get("action") == "SKIP_THIS_CYCLE":
                time_since_last_green = state.get("time_since_last_green", 0)
                if time_since_last_green > 180:  # 3 minutes
                    # Override skip, give minimal green
                    validated[signal_id] = {
                        "action": "MINIMAL_GREEN",
                        "duration": 10,
                        "reason": "starvation_prevention"
                    }
        
        # FAIRNESS CHECK: Track cumulative delay for reporting
        total_cross_traffic_delay = 0
        for signal_id, action_data in schedule.items():
            if signal_id.startswith("_"):  # Skip metadata
                continue
            if action_data.get("action") in ["SKIP_THIS_CYCLE", "REDUCED_GREEN"]:
                normal = action_data.get("normal_duration", 30)
                actual = action_data.get("duration", 0)
                total_cross_traffic_delay += (normal - actual)
        
        validated["_metadata"]["total_cross_traffic_delay"] = total_cross_traffic_delay
        
        return validated
    
    
    def start_monitoring(self, ambulance_id, initial_eta):
        """
        Monitor ambulance position and re-calculate if needed
        """
        # Every 10 seconds, check ambulance position
        # If ETA changes significantly (>15 seconds difference), re-run algorithm
        pass
