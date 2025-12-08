#!/usr/bin/env python3
"""
Simple Emergency Vehicle Visualization Demo

This creates a standalone visualization of ambulance movement through intersections
without running the full simulation. Perfect for testing visualization capabilities.
"""

import matplotlib
# Set backend before importing pyplot
matplotlib.use('TkAgg')
import matplotlib.pyplot as plt
import matplotlib.patches as patches
import numpy as np
import time
from matplotlib.animation import FuncAnimation

class SimpleAmbulanceVisualizer:
    def __init__(self):
        # Setup figure and axis
        self.fig, self.ax = plt.subplots(figsize=(14, 8))
        self.ax.set_xlim(0, 10)
        self.ax.set_ylim(-1, 2)
        self.ax.set_aspect('equal')
        
        # Route setup - 5 intersections on a straight line
        self.intersections = [
            {"name": "Start", "x": 1, "signal_state": "green", "countdown": 30},
            {"name": "Richmond Circle", "x": 3, "signal_state": "red", "countdown": 25},
            {"name": "Brigade Road", "x": 5, "signal_state": "red", "countdown": 15},
            {"name": "MG Road", "x": 7, "signal_state": "green", "countdown": 40},
            {"name": "Hospital", "x": 9, "signal_state": "green", "countdown": 35}
        ]
        
        # Ambulance properties
        self.ambulance_x = 0.5
        self.ambulance_speed = 0.05  # units per frame
        self.ambulance_stopped = False
        self.current_intersection = 0
        
        # Animation frame counter
        self.frame_count = 0
        
        self.setup_visualization()
        
    def setup_visualization(self):
        """Initialize the visualization elements"""
        self.ax.set_title("🚑 Emergency Vehicle Preemption System - Live Visualization", 
                         fontsize=16, fontweight='bold', pad=20)
        
        # Draw road as a thick gray line
        self.ax.plot([0, 10], [0, 0], color='gray', linewidth=20, alpha=0.7)
        self.ax.plot([0, 10], [0, 0], color='yellow', linewidth=2, linestyle='--', alpha=0.8)
        
        # Initialize intersection circles and labels
        self.intersection_circles = []
        self.intersection_labels = []
        self.countdown_texts = []
        
        for i, intersection in enumerate(self.intersections):
            # Main intersection circle
            circle = patches.Circle((intersection["x"], 0), 0.3, 
                                  color=intersection["signal_state"], 
                                  alpha=0.8, linewidth=3, edgecolor='black')
            self.ax.add_patch(circle)
            self.intersection_circles.append(circle)
            
            # Intersection name
            label = self.ax.text(intersection["x"], 0.6, intersection["name"], 
                               ha='center', va='center', fontsize=10, fontweight='bold')
            self.intersection_labels.append(label)
            
            # Countdown timer
            countdown_text = self.ax.text(intersection["x"], 0, str(intersection["countdown"]), 
                                        ha='center', va='center', fontsize=12, 
                                        fontweight='bold', color='white')
            self.countdown_texts.append(countdown_text)
        
        # Initialize ambulance
        self.ambulance = patches.Rectangle((self.ambulance_x-0.15, -0.1), 0.3, 0.2, 
                                         color='red', alpha=0.9)
        self.ax.add_patch(self.ambulance)
        
        # Add ambulance emoji/symbol
        self.ambulance_symbol = self.ax.text(self.ambulance_x, 0, '🚑', 
                                           ha='center', va='center', fontsize=20)
        
        # Status panel
        self.status_text = self.ax.text(0.5, 1.5, "", fontsize=11, 
                                       bbox=dict(boxstyle="round,pad=0.3", 
                                               facecolor="lightblue", alpha=0.7))
        
        # Speed indicator
        self.speed_text = self.ax.text(9.5, 1.5, "Speed: Normal", fontsize=10,
                                     bbox=dict(boxstyle="round,pad=0.3", 
                                             facecolor="lightgreen", alpha=0.7))
        
        # Remove axis ticks and labels for cleaner look
        self.ax.set_xticks([])
        self.ax.set_yticks([])
        
    def update_animation(self, frame):
        """Update animation for each frame"""
        self.frame_count += 1
        
        # Update intersection countdowns and signal states
        for i, intersection in enumerate(self.intersections):
            intersection["countdown"] -= 1
            if intersection["countdown"] <= 0:
                # Toggle signal state
                if intersection["signal_state"] == "red":
                    intersection["signal_state"] = "green"
                    intersection["countdown"] = np.random.randint(25, 45)
                else:
                    intersection["signal_state"] = "red"
                    intersection["countdown"] = np.random.randint(15, 35)
            
            # Update visual elements
            self.intersection_circles[i].set_color(intersection["signal_state"])
            self.countdown_texts[i].set_text(str(intersection["countdown"]))
        
        # Check if ambulance should stop at current intersection
        if self.current_intersection < len(self.intersections):
            next_intersection = self.intersections[self.current_intersection]
            distance_to_intersection = abs(self.ambulance_x - next_intersection["x"])
            
            # If close to intersection and signal is red
            if distance_to_intersection < 0.4 and next_intersection["signal_state"] == "red":
                self.ambulance_stopped = True
                # Trigger preemption after 2 seconds of waiting
                if self.frame_count % 40 == 0:  # Every 2 seconds
                    next_intersection["signal_state"] = "green"
                    next_intersection["countdown"] = 30
                    self.ambulance_stopped = False
                    self.status_text.set_text(f"✅ Preemption activated at {next_intersection['name']}")
            else:
                self.ambulance_stopped = False
        
        # Move ambulance if not stopped
        if not self.ambulance_stopped:
            self.ambulance_x += self.ambulance_speed
            
            # Check if passed an intersection
            if (self.current_intersection < len(self.intersections) and 
                self.ambulance_x > self.intersections[self.current_intersection]["x"] + 0.4):
                self.current_intersection += 1
                if self.current_intersection < len(self.intersections):
                    next_name = self.intersections[self.current_intersection]["name"]
                    self.status_text.set_text(f"🚑 Approaching {next_name}")
        
        # Update ambulance position
        self.ambulance.set_x(self.ambulance_x - 0.15)
        self.ambulance_symbol.set_position((self.ambulance_x, 0))
        
        # Update speed indicator
        if self.ambulance_stopped:
            self.speed_text.set_text("Speed: STOPPED")
            self.speed_text.set_bbox(dict(boxstyle="round,pad=0.3", 
                                        facecolor="red", alpha=0.7))
        else:
            self.speed_text.set_text("Speed: Normal")
            self.speed_text.set_bbox(dict(boxstyle="round,pad=0.3", 
                                        facecolor="lightgreen", alpha=0.7))
        
        # Check if ambulance reached hospital
        if self.ambulance_x >= 9.5:
            self.status_text.set_text("🏥 Ambulance reached Hospital! Mission Complete!")
            # Stop animation
            return []
        
        return [self.ambulance, self.ambulance_symbol, self.status_text, self.speed_text] + \
               self.intersection_circles + self.countdown_texts

def main():
    """Run the simple visualization demo"""
    print("🚑 Starting Emergency Vehicle Visualization Demo...")
    print("Close the window to stop the simulation.")
    
    try:
        # Create visualizer
        viz = SimpleAmbulanceVisualizer()
        
        # Run animation
        anim = FuncAnimation(viz.fig, viz.update_animation, frames=1000, 
                           interval=200, blit=False, repeat=False)
        
        plt.tight_layout()
        plt.show()
        
    except KeyboardInterrupt:
        print("\nVisualization stopped by user")
    except Exception as e:
        print(f"Error running visualization: {e}")
        import traceback
        traceback.print_exc()

if __name__ == "__main__":
    main()