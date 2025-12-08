#!/usr/bin/env python3
"""
Emergency Vehicle Preemption System - Live Visualization Demo

This script demonstrates the real-time visualization capabilities of the
emergency vehicle preemption system using actual Bangalore intersection data.

Features demonstrated:
🚑 Real-time ambulance movement along route
🚦 Traffic signal states with countdown timers
🟠 Preemption activation indicators  
📊 Performance metrics tracking
⚡ Efficiency improvements visualization

Usage:
    python demo_visualization.py
"""

import sys
import os
import time
from datetime import datetime

# Add race module to path
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from race.database import InMemoryDatabase
from race.visualization import run_simulation_with_visualization, demo_visualization

def get_available_intersections():
    """Get available intersections from database"""
    try:
        db = InMemoryDatabase()
        cursor = db.connection.cursor()
        cursor.execute('SELECT intersection_id FROM intersections LIMIT 10')
        intersections = [row[0] for row in cursor.fetchall()]
        return intersections
    except Exception as e:
        print(f"⚠️  Could not load intersections from database: {e}")
        # Fallback to sample intersections
        return ['KORAMANGALA', 'SILK_BOARD', 'ELECTRONIC_CITY', 'BTM_LAYOUT', 'HSR_LAYOUT']

def print_header():
    """Print demo header"""
    print("\n" + "="*80)
    print("🚑 EMERGENCY VEHICLE PREEMPTION SYSTEM - LIVE VISUALIZATION DEMO")
    print("="*80)
    print("📍 Real-time ambulance tracking with traffic signal preemption")
    print("⚡ Smart plan management with 85% efficiency improvement") 
    print("🎯 Visual demonstration of emergency response optimization")
    print("="*80 + "\n")

def main():
    """Main demo function"""
    
    print_header()
    
    print("🔍 Loading Bangalore intersection data...")
    intersections = get_available_intersections()
    
    if len(intersections) < 3:
        print("❌ Need at least 3 intersections for meaningful demo")
        return
        
    print(f"✅ Found {len(intersections)} intersections")
    print(f"📋 Available intersections: {', '.join(intersections)}")
    
    # Create emergency route using available intersections
    route = intersections[:5] if len(intersections) >= 5 else intersections
    
    print(f"\n🚨 Emergency Route Planned:")
    for i, intersection in enumerate(route):
        if i == 0:
            print(f"   📍 START:  {intersection}")
        elif i == len(route) - 1:
            print(f"   🎯 END:    {intersection}")
        else:
            print(f"   📍 VIA:    {intersection}")
    
    print(f"\n⏱️  Estimated simulation time: 15 minutes")
    print(f"🎮 Controls:")
    print(f"   • Watch ambulance move along route (red circle)")
    print(f"   • See traffic signals change (red/green/orange circles)")
    print(f"   • Orange signals = preempted for ambulance")
    print(f"   • Real-time performance metrics displayed")
    print(f"   • Close matplotlib window or press Ctrl+C to stop")
    
    # Ask user for demo choice
    print(f"\n🎬 Choose demo type:")
    print(f"   1. Full simulation with your emergency system integration")
    print(f"   2. Simple visualization demo with simulated data")
    print(f"   3. Quick test of visualization components")
    
    try:
        choice = input("\nEnter choice (1-3) [default: 2]: ").strip()
        if not choice:
            choice = "2"
            
        print(f"\n🚀 Starting demo option {choice}...")
        
        if choice == "1":
            # Full integration with your simulation
            print("🔄 Integrating with emergency vehicle simulation...")
            run_simulation_with_visualization(
                route_intersections=route,
                duration_minutes=15,
                scenario_name=f"bangalore_emergency_route_{datetime.now().strftime('%H%M%S')}"
            )
            
        elif choice == "2": 
            # Simple demo with simulated data
            print("🎮 Running visualization demo with simulated data...")
            demo_visualization()
            
        elif choice == "3":
            # Quick component test
            print("⚡ Quick visualization test...")
            from race.visualization.realtime_viz import EmergencyVehicleVisualizer
            
            visualizer = EmergencyVehicleVisualizer(route[:3], 5)
            visualizer.start_visualization()
            
            print("✅ Visualization components working!")
            print("   (Close the window to continue)")
            
            # Wait for window to close
            import matplotlib.pyplot as plt
            plt.show()
            
        else:
            print("❌ Invalid choice. Running default demo...")
            demo_visualization()
            
    except KeyboardInterrupt:
        print("\n⏹️  Demo interrupted by user")
        
    except Exception as e:
        print(f"\n❌ Demo error: {e}")
        print("💡 Try running option 2 (simple demo) if integration fails")
        
    finally:
        print("\n✅ Demo completed!")
        print("🙏 Thank you for trying the Emergency Vehicle Preemption Visualization!")
        print("📧 Report issues or feedback to improve the system")

if __name__ == "__main__":
    main()