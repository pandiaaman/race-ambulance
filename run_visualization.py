#!/usr/bin/env python3
"""
Emergency Vehicle Visualization Launcher

This script lets you choose between different visualization options
for the emergency vehicle preemption system.
"""

import subprocess
import sys
import os

def print_banner():
    print("\n" + "="*70)
    print("  🚑 EMERGENCY VEHICLE PREEMPTION SYSTEM VISUALIZATION")
    print("="*70)
    print("  Choose your visualization experience:")
    print()

def show_menu():
    print("  1. 🌐 Web-based Simple Demo")
    print("     - Standalone web visualization")
    print("     - Works on any browser")
    print("     - No external dependencies")
    print("     - Perfect for testing")
    print()
    print("  2. 🚦 Enhanced Multi-Lane Intersection View")
    print("     - Complete 4-way intersections (N/S/E/W)")
    print("     - All signal lanes visible with coordination")
    print("     - Ambulance approach lane highlighted")
    print("     - Advanced traffic signal management")
    print()
    print("  3. 🚀 Integrated Live Simulation")
    print("     - Connects to actual simulation")
    print("     - Real-time data from agents")
    print("     - Advanced metrics and performance")
    print("     - Full system integration")
    print()
    print("  4. ❌ Exit")
    print()

def run_simple_demo():
    print("🌐 Starting Simple Web Visualization...")
    print("📊 This will open in your browser at http://localhost:8889")
    print("🛑 Press Ctrl+C in terminal to stop")
    print()
    
    try:
        subprocess.run([sys.executable, "web_visualization_demo.py"], 
                      cwd=os.path.dirname(os.path.abspath(__file__)))
    except KeyboardInterrupt:
        print("\n✅ Simple visualization stopped")
    except Exception as e:
        print(f"❌ Error running simple demo: {e}")

def run_enhanced_multi_lane():
    print("🚦 Starting Enhanced Multi-Lane Intersection Visualization...")
    print("📊 This will open in your browser at http://localhost:8891")
    print("🔄 Shows complete 4-way intersections with signal coordination")
    print("🛑 Press Ctrl+C in terminal to stop")
    print()
    
    try:
        subprocess.run([sys.executable, "enhanced_multi_lane_visualization.py"], 
                      cwd=os.path.dirname(os.path.abspath(__file__)))
    except KeyboardInterrupt:
        print("\n✅ Enhanced multi-lane visualization stopped")
    except Exception as e:
        print(f"❌ Error running enhanced visualization: {e}")

def run_integrated_simulation():
    print("🚀 Starting Integrated Live Simulation...")
    print("📊 This will open in your browser at http://localhost:8890")
    print("🔄 Connecting to actual simulation agents...")
    print("🛑 Press Ctrl+C in terminal to stop")
    print()
    
    try:
        subprocess.run([sys.executable, "integrated_visualization.py"], 
                      cwd=os.path.dirname(os.path.abspath(__file__)))
    except KeyboardInterrupt:
        print("\n✅ Integrated simulation stopped")
    except Exception as e:
        print(f"❌ Error running integrated simulation: {e}")

def main():
    while True:
        print_banner()
        show_menu()
        
        try:
            choice = input("  Enter your choice (1-4): ").strip()
            print()
            
            if choice == "1":
                run_simple_demo()
            elif choice == "2":
                run_enhanced_multi_lane()
            elif choice == "3":
                run_integrated_simulation()
            elif choice == "4":
                print("👋 Thank you for using Emergency Vehicle Visualization!")
                break
            else:
                print("❌ Invalid choice. Please enter 1, 2, 3, or 4.")
                input("Press Enter to continue...")
                
        except KeyboardInterrupt:
            print("\n\n👋 Goodbye!")
            break
        except Exception as e:
            print(f"❌ Unexpected error: {e}")
            input("Press Enter to continue...")

if __name__ == "__main__":
    main()