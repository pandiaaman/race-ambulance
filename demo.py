#!/usr/bin/env python3
"""
Emergency Vehicle Preemption System - Main Demo Script

This script demonstrates the complete multi-agent emergency vehicle preemption system
for Indian traffic management, specifically designed for Bangalore traffic conditions.

Features demonstrated:
- Three-agent architecture (Central Registry, Ambulance, Intersection)
- Smart preemption algorithm with priority-based decision making
- Real-time traffic simulation and monitoring
- Multiple emergency scenarios
- Performance metrics and analytics

Usage:
    python demo.py [--scenario SCENARIO] [--duration MINUTES] [--verbose]
    
Scenarios:
    - rush_hour: Bangalore rush hour emergency (default)
    - multiple: Multiple ambulances with overlapping routes
    - night: Low traffic night emergency
    - custom: Interactive custom scenario setup
"""

import argparse
import time
import signal
import sys
from datetime import datetime, timedelta

from race import (
    EmergencySimulation, SimulationScenario, Location, Priority
)


def signal_handler(sig, frame):
    """Handle Ctrl+C gracefully"""
    print("\n\nSimulation interrupted by user. Stopping gracefully...")
    sys.exit(0)


def print_banner():
    """Print system banner"""
    print("\n" + "="*80)
    print("    EMERGENCY VEHICLE PREEMPTION SYSTEM - BANGALORE TRAFFIC DEMO")
    print("    Smart Multi-Agent System for Ambulance Green Corridor Management")
    print("="*80)
    print(f"    Version: 1.0.0")
    print(f"    Start Time: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print("="*80 + "\n")


def print_scenario_info(scenario):
    """Print scenario information"""
    print(f"SCENARIO: {scenario['name']}")
    print(f"Description: {scenario['description']}")
    print(f"Duration: {scenario['duration_minutes']} minutes")
    print(f"Ambulances: {len(scenario['ambulances'])}")
    print(f"Intersections: {scenario['intersections']}")
    print(f"Traffic Level: {scenario['traffic_density']}")
    
    print("\nAmbulance Details:")
    for i, amb in enumerate(scenario['ambulances'], 1):
        print(f"  {i}. {amb['ambulance_id']} - Priority: {amb['priority'].value}")
        print(f"     Route: ({amb['source'].latitude:.4f}, {amb['source'].longitude:.4f}) →")
        print(f"            ({amb['destination'].latitude:.4f}, {amb['destination'].longitude:.4f})")
        if amb['delay_minutes'] > 0:
            print(f"     Delay: {amb['delay_minutes']} minutes")
    
    if scenario['special_events']:
        print(f"\nSpecial Events: {len(scenario['special_events'])}")
        for event in scenario['special_events']:
            print(f"  - {event['type']} at {event.get('intersection', 'N/A')} "
                  f"after {event['time_offset']}s")
    
    print("\n" + "-"*80 + "\n")


def create_custom_scenario():
    """Create a custom scenario interactively"""
    print("Creating Custom Scenario")
    print("=" * 30)
    
    name = input("Scenario name [Custom Emergency]: ").strip() or "Custom Emergency"
    description = input("Description [Custom emergency scenario]: ").strip() or "Custom emergency scenario"
    duration = int(input("Duration in minutes [10]: ").strip() or "10")
    
    # Get ambulance details
    ambulances = []
    num_ambulances = int(input("Number of ambulances [1]: ").strip() or "1")
    
    # Known Bangalore locations
    locations = {
        "1": ("Koramangala", Location(12.9716, 77.5946)),
        "2": ("Whitefield", Location(12.9698, 77.7500)),
        "3": ("Electronic City", Location(12.8456, 77.6603)),
        "4": ("Silk Board", Location(12.9173, 77.6220)),
        "5": ("Indiranagar", Location(12.9784, 77.6408)),
        "6": ("Banashankari", Location(12.9249, 77.5751)),
        "7": ("JP Nagar", Location(12.9096, 77.5853)),
        "8": ("Jayanagar", Location(12.9246, 77.5837))
    }
    
    print("\nAvailable Locations:")
    for key, (name_loc, _) in locations.items():
        print(f"  {key}. {name_loc}")
    
    for i in range(num_ambulances):
        print(f"\nAmbulance {i+1} Configuration:")
        amb_id = input(f"Ambulance ID [AMB_{i+1:03d}]: ").strip() or f"AMB_{i+1:03d}"
        
        source_choice = input("Source location (1-8): ").strip()
        dest_choice = input("Destination location (1-8): ").strip()
        
        source = locations.get(source_choice, ("Koramangala", Location(12.9716, 77.5946)))[1]
        destination = locations.get(dest_choice, ("Whitefield", Location(12.9698, 77.7500)))[1]
        
        priority_choice = input("Priority (1=Critical, 2=High, 3=Medium) [2]: ").strip() or "2"
        priority_map = {"1": Priority.CRITICAL, "2": Priority.HIGH, "3": Priority.MEDIUM}
        priority = priority_map.get(priority_choice, Priority.HIGH)
        
        delay = int(input("Delay in minutes [0]: ").strip() or "0")
        
        ambulances.append({
            "ambulance_id": amb_id,
            "source": source,
            "destination": destination,
            "priority": priority,
            "delay_minutes": delay
        })
    
    intersections = int(input("Number of intersections [15]: ").strip() or "15")
    traffic_map = {"1": "low", "2": "medium", "3": "high"}
    traffic_choice = input("Traffic density (1=Low, 2=Medium, 3=High) [2]: ").strip() or "2"
    traffic_density = traffic_map.get(traffic_choice, "medium")
    
    return {
        "name": name,
        "description": description,
        "start_time": datetime.now(),
        "duration_minutes": duration,
        "ambulances": ambulances,
        "intersections": intersections,
        "traffic_density": traffic_density,
        "special_events": []
    }


def run_demo(scenario_name: str, duration: int, verbose: bool):
    """Run the main demonstration"""
    
    # Get scenario
    if scenario_name == "rush_hour":
        scenario = SimulationScenario.bangalore_rush_hour()
    elif scenario_name == "multiple":
        scenario = SimulationScenario.multiple_ambulances()
    elif scenario_name == "night":
        scenario = SimulationScenario.night_emergency()
    elif scenario_name == "custom":
        scenario = create_custom_scenario()
    else:
        print(f"Unknown scenario: {scenario_name}")
        return
    
    # Override duration if specified
    if duration:
        scenario["duration_minutes"] = duration
    
    print_scenario_info(scenario)
    
    # Ask for confirmation
    response = input("Start simulation? [Y/n]: ").strip().lower()
    if response and response[0] == 'n':
        print("Simulation cancelled.")
        return
    
    # Create and configure simulation
    config = {
        "real_time_factor": 1.0,
        "enable_real_time_display": True,
        "enable_logging": verbose
    }
    
    simulation = EmergencySimulation(scenario=scenario, config=config)
    
    try:
        print("Setting up simulation...")
        simulation.setup()
        
        print("Starting simulation...\n")
        simulation.start()
        
        # Run simulation for specified duration
        duration_seconds = scenario["duration_minutes"] * 60
        start_time = datetime.now()
        
        try:
            # Main simulation loop
            while datetime.now() - start_time < timedelta(seconds=duration_seconds):
                time.sleep(1)
                
                # Check if all rides completed early
                report = simulation.get_simulation_report()
                active_rides = sum(1 for amb_status in report["agent_status"]["ambulances"].values()
                                 if amb_status["ride_status"] == "active")
                
                if active_rides == 0:
                    print("\n" + "="*60)
                    print("All ambulance rides completed! Ending simulation early.")
                    break
                    
        except KeyboardInterrupt:
            print("\n" + "="*60)
            print("Simulation interrupted by user.")
        
        print("\nStopping simulation...")
        simulation.stop()
        
        # Generate and display final report
        print("\n" + "="*80)
        print("                           SIMULATION COMPLETE")
        print("="*80)
        
        report = simulation.get_simulation_report()
        metrics = report["performance_metrics"]
        
        print(f"\nSCENARIO SUMMARY:")
        print(f"  Name: {scenario['name']}")
        print(f"  Duration: {format_duration(int((metrics['simulation_end'] - metrics['simulation_start']).total_seconds()))}")
        
        print(f"\nPERFORMANCE METRICS:")
        print(f"  Total Rides: {metrics['total_rides']}")
        print(f"  Completed Rides: {metrics['completed_rides']}")
        print(f"  Success Rate: {(metrics['completed_rides']/max(1,metrics['total_rides'])*100):.1f}%")
        print(f"  Average Response Time: {format_duration(int(metrics['average_response_time']))}")
        
        # Show time savings if available
        if metrics.get('total_time_saved', 0) > 0 and metrics.get('completed_rides', 0) > 0:
            total_saved = int(metrics['total_time_saved'])
            avg_saved = total_saved // metrics['completed_rides']
            print(f"  Total Time Saved: {format_duration(total_saved)}")
            print(f"  Average Time Saved per Ride: {format_duration(avg_saved)}")
            print(f"  Time Efficiency Gain: {metrics['preemption_effectiveness']*100:.1f}%")
        
        print(f"  Intersections Preempted: {metrics['total_intersections_preempted']}")
        print(f"  Preemption Events per Ride: {metrics['preemption_effectiveness']:.2f}" if metrics.get('total_time_saved', 0) == 0 else "")
        
        print(f"\nSYSTEM STATUS:")
        registry_status = report["agent_status"]["central_registry"]
        if registry_status:
            print(f"  Central Registry: {registry_status['active_intersections']} active intersections")
            print(f"  Total Events Logged: {registry_status['total_events']}")
        
        # Event summary
        event_summary = report["event_summary"]
        if event_summary:
            print(f"\nEVENT SUMMARY:")
            for event_type, count in event_summary.items():
                print(f"  {event_type.replace('_', ' ').title()}: {count}")
        
        # Save detailed results
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        filename = f"simulation_results_{timestamp}.json"
        simulation.save_results(filename)
        print(f"\nDetailed results saved to: {filename}")
        
        print("\n" + "="*80)
        print("Thank you for using the Emergency Vehicle Preemption System!")
        print("="*80 + "\n")
        
    except Exception as e:
        print(f"\nSimulation error: {e}")
        simulation.stop()
        raise


def format_duration(seconds):
    """Format duration in human-readable format"""
    if seconds < 60:
        return f"{seconds}s"
    elif seconds < 3600:
        minutes = seconds // 60
        remaining_seconds = seconds % 60
        return f"{minutes}m {remaining_seconds}s"
    else:
        hours = seconds // 3600
        remaining_minutes = (seconds % 3600) // 60
        return f"{hours}h {remaining_minutes}m"


def main():
    """Main entry point"""
    parser = argparse.ArgumentParser(
        description="Emergency Vehicle Preemption System Demo",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Scenarios:
  rush_hour  - Bangalore rush hour emergency (default)
  multiple   - Multiple ambulances with overlapping routes  
  night      - Low traffic night emergency
  custom     - Interactive custom scenario setup

Examples:
  python demo.py                                    # Run default rush hour scenario
  python demo.py --scenario multiple --duration 10  # Multiple ambulances for 10 minutes
  python demo.py --scenario custom --verbose        # Custom scenario with detailed logging
        """
    )
    
    parser.add_argument(
        "--scenario", 
        choices=["rush_hour", "multiple", "night", "custom"],
        default="rush_hour",
        help="Simulation scenario to run (default: rush_hour)"
    )
    
    parser.add_argument(
        "--duration",
        type=int,
        help="Simulation duration in minutes (overrides scenario default)"
    )
    
    parser.add_argument(
        "--verbose",
        action="store_true",
        help="Enable verbose logging"
    )
    
    args = parser.parse_args()
    
    # Setup signal handling
    signal.signal(signal.SIGINT, signal_handler)
    
    # Print banner
    print_banner()
    
    # Run demonstration
    run_demo(args.scenario, args.duration, args.verbose)


if __name__ == "__main__":
    main()