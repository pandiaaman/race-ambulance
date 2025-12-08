# Race - Emergency Vehicle Preemption System Implementation

This folder contains the complete implementation of the smart, multi-agent Emergency Vehicle Preemption System for Indian traffic management.

## System Architecture

The system consists of three main agents:

### 1. Central Registry Server Agent (`agents/central_registry.py`)
- Orchestrates communication between all agents
- Manages ambulance rides and tracks their progress  
- Maintains registry of intersections and their status
- Calculates ETAs and coordinates preemption requests
- Validates preemption plans and handles revisions

### 2. Ambulance Agent (`agents/ambulance.py`)
- Represents GPS-enabled ambulances
- Sends ride initiation requests and location updates
- Simulates realistic ambulance movement
- Handles navigation guidance and status updates

### 3. Intersection Agent (`agents/intersection.py`)
- Manages traffic signals at individual intersections
- Implements the advanced preemption algorithm from `../test/intersectionAgentAlgorithm.py`
- Handles traffic density monitoring
- Executes optimized signal phase schedules
- Sends status updates to Central Registry

## Key Components

### Models (`models/__init__.py`)
- Comprehensive data models with type safety
- Message structures for inter-agent communication
- Enums for status types, priorities, and actions
- Serialization and validation methods

### Utilities (`utils/__init__.py`)
- Geographic calculations (Haversine distance, ETA calculation)
- Bangalore-specific location and intersection generation
- Traffic simulation and timing utilities
- Realistic data generation for POC

### Simulation Framework (`simulation/__init__.py`)
- Full-featured simulation engine
- Predefined scenarios (rush hour, multiple ambulances, night emergency)
- Real-time monitoring and performance metrics
- Event logging and analytics

## Usage Examples

### Basic Demo
```python
python ../demo.py --scenario rush_hour
```

### Multiple Ambulances
```python
python ../demo.py --scenario multiple --duration 10
```

### Custom Scenario
```python
python ../demo.py --scenario custom --verbose
```

### Direct Agent Usage
```python
from race import CentralRegistryServer, AmbulanceAgent, IntersectionAgent
from race import Location, Priority

# Create agents
registry = CentralRegistryServer()
ambulance = AmbulanceAgent("AMB_001", registry)
intersection = IntersectionAgent("INT_001", central_registry_interface=registry)

# Start agents
registry.start()
intersection.start()

# Start ambulance ride
source = Location(12.9716, 77.5946)  # Koramangala
destination = Location(12.9698, 77.7500)  # Whitefield
ambulance.start_ride(source, destination, Priority.CRITICAL)
```

## Key Features

- **Real-time Traffic Simulation**: Bangalore-specific traffic patterns and timing
- **Priority-based Preemption**: Critical, High, and Medium priority handling
- **Safety & Fairness**: Comprehensive validation and cross-traffic consideration
- **Multiple Emergency Handling**: Queue management and conflict resolution
- **Performance Monitoring**: Comprehensive metrics and analytics
- **Configurable Parameters**: Flexible configuration for different scenarios

## Architecture Improvements

See `../improvements.md` for detailed documentation of enhancements made over the original design:

- Enhanced data models with type safety
- Modular agent architecture
- Production-ready intersection algorithm
- Comprehensive simulation framework
- Bangalore-specific optimizations
- Robust communication and error handling
- Extensive monitoring and observability

## Testing

The system includes comprehensive testing capabilities:

- Predefined realistic scenarios
- Performance benchmarking
- Component integration testing
- End-to-end system validation
- Interactive demo capabilities

## Dependencies

The implementation uses only Python standard library modules for maximum compatibility:
- `threading` - Concurrent agent operations
- `logging` - Comprehensive logging
- `datetime` - Time and timing management
- `json` - Data serialization
- `dataclasses` - Type-safe data models
- `enum` - Status and action enums
- `random` - Simulation randomness
- `math` - Geographic calculations

## Configuration

Each agent supports configuration through dictionaries:

```python
config = {
    "eta_threshold_seconds": 180,
    "location_update_interval": 30,
    "heartbeat_interval": 60,
    "real_time_factor": 1.0,
    "enable_logging": True
}
```

## Performance

The system is designed for both demonstration and production use:
- Efficient multi-threaded operation
- Minimal memory footprint
- Scalable to hundreds of intersections
- Real-time performance capabilities
- Comprehensive error handling and recovery