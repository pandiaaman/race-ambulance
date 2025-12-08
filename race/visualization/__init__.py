"""
Real-time Emergency Vehicle Preemption System Visualization

This module provides comprehensive visualization capabilities for the emergency
vehicle preemption system, including:

- Real-time ambulance position tracking
- Traffic signal state visualization with countdown timers  
- Preemption event indicators
- Performance metrics display
- Integration with existing simulation without code changes

Usage:
    # Simple visualization demo
    from race.visualization import demo_visualization
    demo_visualization()
    
    # Integrate with existing simulation
    from race.visualization import run_simulation_with_visualization
    route = ['KORAMANGALA', 'SILK_BOARD', 'ELECTRONIC_CITY']
    run_simulation_with_visualization(route, duration_minutes=15)
"""

from .realtime_viz import (
    EmergencyVehicleVisualizer,
    SimulationEventHook, 
    SignalState,
    create_visualization_for_simulation,
    demo_visualization
)

from .simulation_integration import (
    VisualizationIntegrator,
    create_visualized_simulation,
    run_simulation_with_visualization,
    demo_bangalore_visualization
)

__all__ = [
    'EmergencyVehicleVisualizer',
    'SimulationEventHook',
    'SignalState', 
    'VisualizationIntegrator',
    'create_visualization_for_simulation',
    'create_visualized_simulation',
    'run_simulation_with_visualization',
    'demo_visualization',
    'demo_bangalore_visualization'
]