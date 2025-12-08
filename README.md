# race-ambulance

Emergency Vehicle Preemption System - Complete Technical Documentation
System Overview

This document details a Multi-Agent Emergency Vehicle Preemption (EVP) System designed to reduce ambulance response times in urban Indian traffic by intelligently coordinating traffic signals along ambulance routes.

Key Components:

    Central Registry Server Agent - Orchestrates communication, tracks ambulances, validates plans

    Intersection Agents - Autonomous controllers managing traffic signals at each intersection

    Ambulance Agents - GPS-enabled units broadcasting position and route information

1. Database Schema Design
1.1 Intersection Registry Table

Table Name: intersections
Column Name	Data Type	Constraints	Description
intersection_id	VARCHAR(10)	PRIMARY KEY	Unique identifier (e.g., "A", "B", "INT_001")
location	GEOGRAPHY(POINT)	NOT NULL	PostGIS geography type storing lat/long
latitude	DECIMAL(10,8)	NOT NULL	Latitude (-90 to 90)
longitude	DECIMAL(11,8)	NOT NULL	Longitude (-180 to 180)
signal_count	INTEGER	NOT NULL, CHECK (signal_count BETWEEN 1 AND 4)	Number of signals at intersection
status	ENUM('active', 'inactive', 'maintenance')	DEFAULT 'active'	Operational status
last_heartbeat_timestamp	TIMESTAMP	NOT NULL	Last successful health check
created_at	TIMESTAMP	DEFAULT CURRENT_TIMESTAMP	Record creation time
updated_at	TIMESTAMP	DEFAULT CURRENT_TIMESTAMP ON UPDATE	Last modification time

Indexes:

    Primary: intersection_id

    Spatial: location (for proximity queries)

    Index on status for filtering active intersections

Sample Data:

sql
INSERT INTO intersections VALUES
('A', ST_GeogFromText('POINT(77.5946 12.9716)'), 12.9716, 77.5946, 4, 'active', '2025-12-06 21:30:00'),
('B', ST_GeogFromText('POINT(77.6028 12.9784)'), 12.9784, 77.6028, 3, 'active', '2025-12-06 21:30:15');

1.2 Signals Table

Table Name: signals
Column Name	Data Type	Constraints	Description
signal_id	VARCHAR(15)	PRIMARY KEY	Unique identifier (e.g., "A1", "B3")
intersection_id	VARCHAR(10)	FOREIGN KEY REFERENCES intersections(intersection_id)	Parent intersection
direction	ENUM('North', 'South', 'East', 'West')	NOT NULL	Lane direction controlled
current_phase	ENUM('red', 'yellow', 'green')	DEFAULT 'red'	Current signal state
phase_remaining_seconds	INTEGER	DEFAULT 0	Time left in current phase
last_updated	TIMESTAMP	DEFAULT CURRENT_TIMESTAMP ON UPDATE	Last state change

Composite Index: (intersection_id, direction) for fast lookups

Sample Data:

sql
INSERT INTO signals VALUES
('A1', 'A', 'North', 'red', 35, '2025-12-06 21:30:00'),
('A2', 'A', 'East', 'green', 12, '2025-12-06 21:30:00'),
('A3', 'A', 'South', 'red', 0, '2025-12-06 21:30:00'),
('A4', 'A', 'West', 'red', 0, '2025-12-06 21:30:00');

1.3 Active Ambulance Rides Table

Table Name: ambulance_rides
Column Name	Data Type	Constraints	Description
ride_id	UUID	PRIMARY KEY	Unique ride identifier
ambulance_id	VARCHAR(20)	NOT NULL, INDEXED	Ambulance unit identifier
source_location	GEOGRAPHY(POINT)	NOT NULL	Pickup location
source_lat	DECIMAL(10,8)	NOT NULL	Source latitude
source_lon	DECIMAL(11,8)	NOT NULL	Source longitude
destination_location	GEOGRAPHY(POINT)	NOT NULL	Hospital location
destination_lat	DECIMAL(10,8)	NOT NULL	Destination latitude
destination_lon	DECIMAL(11,8)	NOT NULL	Destination longitude
path_hash	VARCHAR(64)	NULL	MD5 hash of path (for caching)
intersection_list	JSON	NOT NULL	Array of intersection_ids (ordered)
current_intersection_index	INTEGER	DEFAULT 0	Position in intersection_list
upcoming_intersection	VARCHAR(10)	NULL, FOREIGN KEY REFERENCES intersections	Next intersection to cross
ambulance_lane_signal	VARCHAR(15)	NULL, FOREIGN KEY REFERENCES signals	Target signal at upcoming intersection
upcoming_intersection_plan	JSONB	NULL	Cached preemption plan from intersection agent
last_location	GEOGRAPHY(POINT)	NULL	Most recent GPS position
last_location_lat	DECIMAL(10,8)	NULL	Last reported latitude
last_location_lon	DECIMAL(11,8)	NULL	Last reported longitude
last_location_timestamp	TIMESTAMP	NULL	When last GPS update received
last_eta_seconds	INTEGER	NULL	Most recent ETA to upcoming_intersection
status	ENUM('active', 'completed', 'cancelled')	DEFAULT 'active'	Ride status
created_at	TIMESTAMP	DEFAULT CURRENT_TIMESTAMP	Ride start time
completed_at	TIMESTAMP	NULL	Ride end time

Indexes:

    Primary: ride_id

    Index on (ambulance_id, status) for active ride queries

    Index on upcoming_intersection for intersection-specific queries

    Spatial index on last_location

Sample Entry:

json
{
  "ride_id": "550e8400-e29b-41d4-a716-446655440000",
  "ambulance_id": "AMB_001",
  "source_lat": 12.9716,
  "source_lon": 77.5946,
  "destination_lat": 12.9352,
  "destination_lon": 77.6245,
  "intersection_list": ["A", "B", "C", "D", "E", "F"],
  "current_intersection_index": 0,
  "upcoming_intersection": "A",
  "ambulance_lane_signal": "A1",
  "upcoming_intersection_plan": {...},
  "status": "active"
}

1.4 Ride Event Log Table (for analytics)

Table Name: ride_events
Column Name	Data Type	Description
event_id	BIGSERIAL	Primary key
ride_id	UUID	Foreign key to ambulance_rides
event_type	VARCHAR(50)	'ride_started', 'intersection_approached', 'plan_calculated', 'plan_revised', 'intersection_crossed', 'ride_completed'
intersection_id	VARCHAR(10)	Null if not intersection-specific
event_data	JSONB	Event-specific metadata
timestamp	TIMESTAMP	Event occurrence time
2. Message Structures
2.1 Ambulance → Central Registry: Ride Initiation

Message Type: RIDE_START

json
{
  "message_type": "RIDE_START",
  "ambulance_id": "AMB_001",
  "source_location": {
    "latitude": 12.9716,
    "longitude": 77.5946
  },
  "destination_location": {
    "latitude": 12.9352,
    "longitude": 77.6245
  },
  "path_to_traverse": {
    "encoded_polyline": "u{~iH}wpjMxD@jD...",  // Google Maps encoded polyline
    "distance_meters": 8500,
    "estimated_duration_seconds": 780
  },
  "priority": "critical",  // critical / high / medium
  "timestamp": "2025-12-06T21:30:00.000Z"
}

2.2 Ambulance → Central Registry: Location Update

Message Type: LOCATION_UPDATE

json
{
  "message_type": "LOCATION_UPDATE",
  "ambulance_id": "AMB_001",
  "ride_id": "550e8400-e29b-41d4-a716-446655440000",
  "current_location": {
    "latitude": 12.9745,
    "longitude": 77.5978
  },
  "speed_kmph": 28,
  "heading_degrees": 135,  // 0-360, where 0 is North
  "timestamp": "2025-12-06T21:30:30.000Z"
}

Frequency: Every 30 seconds (configurable: 15-60s range)
2.3 Central Registry → Intersection Agent: Preemption Request

Message Type: AMBULANCE_APPROACHING

json
{
  "message_type": "AMBULANCE_APPROACHING",
  "ride_id": "550e8400-e29b-41d4-a716-446655440000",
  "ambulance_id": "AMB_001",
  "intersection_id": "A",
  "ambulance_lane_signal": "A1",
  "eta_seconds": 145,
  "priority": "critical",
  "current_speed_kmph": 28,
  "timestamp": "2025-12-06T21:30:00.000Z"
}

Trigger Condition: ETA ≤ 180 seconds AND upcoming_intersection_plan IS NULL
2.4 Central Registry → Intersection Agent: Plan Revision Request

Message Type: AMBULANCE_APPROACHING_DELAYED

json
{
  "message_type": "AMBULANCE_APPROACHING_DELAYED",
  "ride_id": "550e8400-e29b-41d4-a716-446655440000",
  "ambulance_id": "AMB_001",
  "intersection_id": "A",
  "ambulance_lane_signal": "A1",
  "eta_seconds": 165,  // Updated ETA (increased from 145s)
  "previous_eta": 145,
  "eta_delta": 20,  // How much ETA changed
  "priority": "critical",
  "reason": "traffic_slowdown",  // traffic_slowdown / route_deviation / signal_malfunction
  "timestamp": "2025-12-06T21:31:00.000Z"
}

Trigger Condition:

    ETA ≤ 180 seconds AND

    upcoming_intersection_plan IS NOT NULL AND

    Plan validation fails (ambulance won't arrive during green phase)

2.5 Intersection Agent → Central Registry: Preemption Plan Response

Message Type: PREEMPTION_PLAN

json
{
  "message_type": "PREEMPTION_PLAN",
  "ride_id": "550e8400-e29b-41d4-a716-446655440000",
  "intersection_id": "A",
  "ambulance_lane_signal": "A1",
  "plan_version": 1,  // Increments on each recalculation
  "calculated_at": "2025-12-06T21:30:01.500Z",
  "execution_start_time": "2025-12-06T21:30:05.000Z",
  
  "phase_schedule": {
    "A1": {
      "action": "PREEMPTION_GREEN",
      "start_time_offset": 27,  // Seconds from execution_start_time
      "duration": 100,
      "hold_until_crossed": true,
      "expected_ambulance_arrival_offset": 40  // Ambulance arrives 40s into A1 green
    },
    "A2": {
      "action": "COMPLETE_CURRENT",
      "duration": 12,
      "normal_duration": 30
    },
    "A3": {
      "action": "REDUCED_GREEN",
      "start_time_offset": 12,
      "duration": 15,
      "normal_duration": 90,
      "compression_ratio": 0.167
    },
    "A4": {
      "action": "SKIP_THIS_CYCLE",
      "duration": 0,
      "normal_duration": 60
    }
  },
  
  "timeline": [
    {"time_offset": 0, "signal": "A2", "state": "green", "duration": 12},
    {"time_offset": 12, "signal": "A2", "state": "yellow", "duration": 3},
    {"time_offset": 15, "signal": "A3", "state": "green", "duration": 15},
    {"time_offset": 30, "signal": "A3", "state": "yellow", "duration": 3},
    {"time_offset": 33, "signal": "A1", "state": "green", "duration": 100}
  ],
  
  "metrics": {
    "total_preemption_duration": 133,
    "estimated_ambulance_wait": 0,
    "cross_traffic_delay_total": 135,  // A3: 75s, A4: 60s
    "fairness_score": 0.72  // 0-1, higher is more fair to cross-traffic
  },
  
  "validation": {
    "plan_feasible": true,
    "ambulance_arrives_on_green": true,
    "safety_clearances_met": true,
    "no_starvation_risk": true
  },
  
  "timestamp": "2025-12-06T21:30:01.500Z"
}

2.6 Intersection Agent → Central Registry: Heartbeat

Message Type: HEARTBEAT

json
{
  "message_type": "HEARTBEAT",
  "intersection_id": "A",
  "status": "active",  // active / degraded / maintenance
  "signal_statuses": {
    "A1": {"operational": true, "current_phase": "red"},
    "A2": {"operational": true, "current_phase": "green"},
    "A3": {"operational": true, "current_phase": "red"},
    "A4": {"operational": false, "fault_reason": "sensor_malfunction"}
  },
  "active_preemption": false,  // true if currently executing preemption plan
  "last_preemption_ride_id": null,
  "cpu_usage_percent": 23,
  "memory_usage_mb": 156,
  "timestamp": "2025-12-06T21:30:00.000Z"
}

Frequency: Every 30 seconds
2.7 Central Registry → Intersection Agent: Heartbeat Acknowledgment

Message Type: HEARTBEAT_ACK

json
{
  "message_type": "HEARTBEAT_ACK",
  "intersection_id": "A",
  "received_at": "2025-12-06T21:30:00.100Z",
  "status_acknowledged": "active",
  "next_heartbeat_expected": "2025-12-06T21:30:30.000Z"
}

3. Detailed Process Flow
Phase 1: System Initialization

Step 1.1: Central Registry Startup

python
def initialize_central_registry():
    """
    Central Registry initialization on system boot
    """
    # Load intersection registry from database
    intersections = db.query("SELECT * FROM intersections WHERE status = 'active'")
    
    # Initialize in-memory cache
    intersection_cache = {
        row['intersection_id']: {
            'location': (row['latitude'], row['longitude']),
            'signal_count': row['signal_count'],
            'status': row['status']
        }
        for row in intersections
    }
    
    # Start heartbeat monitoring thread
    heartbeat_monitor = HeartbeatMonitor(interval_seconds=30)
    heartbeat_monitor.start()
    
    # Start GPS update processor
    location_processor = LocationUpdateProcessor()
    location_processor.start()
    
    return CentralRegistryAgent(intersection_cache, heartbeat_monitor, location_processor)

Step 1.2: Intersection Agent Startup

python
def initialize_intersection_agent(intersection_id):
    """
    Intersection Agent initialization
    """
    # Load signal configuration
    signals = db.query(
        "SELECT * FROM signals WHERE intersection_id = ?", 
        intersection_id
    )
    
    # Initialize traffic density sensors
    density_sensors = {
        signal['signal_id']: TrafficDensitySensor(signal['signal_id'])
        for signal in signals
    }
    
    # Load current signal states
    signal_controller = SignalController(signals)
    
    # Register with Central Registry
    register_with_central_registry(intersection_id)
    
    # Start heartbeat sender
    heartbeat_sender = HeartbeatSender(intersection_id, interval_seconds=30)
    heartbeat_sender.start()
    
    return IntersectionAgent(intersection_id, signal_controller, density_sensors)

Phase 2: Ambulance Ride Initiation

Step 2.1: Ambulance Activates Severe Rush Mode

python
def ambulance_start_ride(ambulance_id, source, destination, route_polyline):
    """
    Ambulance Agent sends ride start notification
    """
    message = {
        "message_type": "RIDE_START",
        "ambulance_id": ambulance_id,
        "source_location": source,
        "destination_location": destination,
        "path_to_traverse": {
            "encoded_polyline": route_polyline,
            "distance_meters": calculate_distance(route_polyline),
            "estimated_duration_seconds": calculate_duration(route_polyline)
        },
        "priority": "critical",
        "timestamp": get_current_timestamp()
    }
    
    send_to_central_registry(message)

Step 2.2: Central Registry Processes Ride Start

python
def handle_ride_start(message):
    """
    Central Registry Agent processes ride initiation
    """
    # Generate unique ride ID
    ride_id = generate_uuid()
    
    # Extract intersection list from route
    intersection_list = extract_intersections_from_route(
        message['path_to_traverse']['encoded_polyline'],
        intersection_cache
    )
    
    # Determine first intersection and entry signal
    first_intersection = intersection_list[0]
    entry_signal = determine_entry_signal(
        message['source_location'],
        first_intersection
    )
    
    # Store ride in database
    db.execute("""
        INSERT INTO ambulance_rides (
            ride_id, ambulance_id, source_lat, source_lon,
            destination_lat, destination_lon,
            intersection_list, current_intersection_index,
            upcoming_intersection, ambulance_lane_signal,
            status, created_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, 
        ride_id, message['ambulance_id'],
        message['source_location']['latitude'],
        message['source_location']['longitude'],
        message['destination_location']['latitude'],
        message['destination_location']['longitude'],
        json.dumps(intersection_list),
        0,  # current_intersection_index
        first_intersection,
        entry_signal,
        'active',
        get_current_timestamp()
    )
    
    # Log event
    log_ride_event(ride_id, 'ride_started', message)
    
    # Send acknowledgment to ambulance
    send_to_ambulance(message['ambulance_id'], {
        "message_type": "RIDE_START_ACK",
        "ride_id": ride_id,
        "intersection_count": len(intersection_list),
        "first_intersection": first_intersection
    })
    
    # Send initial heartbeat checks to all intersections in route
    for intersection_id in intersection_list:
        send_heartbeat_request(intersection_id)

Step 2.3: Intersection List Extraction (POC Implementation)

python
def extract_intersections_from_route(polyline, intersection_cache):
    """
    POC Version: Generate random intersection list
    
    Production Version: Use spatial query to find intersections along polyline
    """
    import random
    
    # POC: Random generation
    num_intersections = random.randint(5, 15)
    
    # Select random intersections (ensuring they're active)
    active_intersections = [
        int_id for int_id, data in intersection_cache.items() 
        if data['status'] == 'active'
    ]
    
    selected = random.sample(active_intersections, min(num_intersections, len(active_intersections)))
    
    return selected
    
    # PRODUCTION VERSION (commented out for POC):
    """
    # Decode polyline to lat/lon coordinates
    route_points = polyline.decode(polyline)
    
    # Create route linestring
    route_line = f"LINESTRING({', '.join(f'{lon} {lat}' for lat, lon in route_points)})"
    
    # Query intersections within buffer of route (e.g., 50 meters)
    intersections = db.query('''
        SELECT intersection_id, latitude, longitude,
               ST_Distance(location, ST_GeogFromText(?)) as distance
        FROM intersections
        WHERE ST_DWithin(location, ST_GeogFromText(?), 50)
          AND status = 'active'
        ORDER BY 
            -- Order by sequence along route using ST_LineLocatePoint
            ST_LineLocatePoint(ST_GeogFromText(?), location)
    ''', route_line, route_line, route_line)
    
    return [row['intersection_id'] for row in intersections]
    """

Step 2.4: Entry Signal Determination

python
def determine_entry_signal(source_location, intersection_id):
    """
    Determine which signal the ambulance will approach from
    
    Logic: Calculate bearing from source to intersection,
           map to closest cardinal direction
    """
    intersection_data = intersection_cache[intersection_id]
    int_lat, int_lon = intersection_data['location']
    
    # Calculate bearing from source to intersection
    bearing = calculate_bearing(
        source_location['latitude'], source_location['longitude'],
        int_lat, int_lon
    )
    
    # Map bearing to direction (0° = North, 90° = East, 180° = South, 270° = West)
    if 315 <= bearing or bearing < 45:
        direction = 'North'
    elif 45 <= bearing < 135:
        direction = 'East'
    elif 135 <= bearing < 225:
        direction = 'South'
    else:
        direction = 'West'
    
    # Query signal facing this direction
    signal = db.query_one("""
        SELECT signal_id FROM signals 
        WHERE intersection_id = ? AND direction = ?
    """, intersection_id, direction)
    
    return signal['signal_id']

def calculate_bearing(lat1, lon1, lat2, lon2):
    """
    Calculate bearing between two geographic points
    Returns: Bearing in degrees (0-360)
    """
    import math
    
    lat1_rad = math.radians(lat1)
    lat2_rad = math.radians(lat2)
    delta_lon = math.radians(lon2 - lon1)
    
    x = math.sin(delta_lon) * math.cos(lat2_rad)
    y = math.cos(lat1_rad) * math.sin(lat2_rad) - \
        math.sin(lat1_rad) * math.cos(lat2_rad) * math.cos(delta_lon)
    
    bearing = math.atan2(x, y)
    bearing_degrees = (math.degrees(bearing) + 360) % 360
    
    return bearing_degrees

Phase 3: Continuous Location Tracking

Step 3.1: Ambulance Sends Location Updates

python
class AmbulanceGPSModule:
    def __init__(self, ambulance_id):
        self.ambulance_id = ambulance_id
        self.current_ride_id = None
        self.update_interval = 30  # seconds
        
    def start_tracking(self, ride_id):
        """Start GPS tracking loop for active ride"""
        self.current_ride_id = ride_id
        
        while self.current_ride_id:
            location = self.get_gps_location()
            speed = self.get_speed()
            heading = self.get_heading()
            
            message = {
                "message_type": "LOCATION_UPDATE",
                "ambulance_id": self.ambulance_id,
                "ride_id": self.current_ride_id,
                "current_location": {
                    "latitude": location['lat'],
                    "longitude": location['lon']
                },
                "speed_kmph": speed,
                "heading_degrees": heading,
                "timestamp": get_current_timestamp()
            }
            
            send_to_central_registry(message)
            time.sleep(self.update_interval)

Step 3.2: Central Registry Processes Location Update

python
def handle_location_update(message):
    """
    Central Registry processes GPS update and triggers preemption if needed
    """
    ride_id = message['ride_id']
    
    # Update ride record
    db.execute("""
        UPDATE ambulance_rides
        SET last_location_lat = ?,
            last_location_lon = ?,
            last_location_timestamp = ?
        WHERE ride_id = ?
    """, 
        message['current_location']['latitude'],
        message['current_location']['longitude'],
        message['timestamp'],
        ride_id
    )
    
    # Fetch ride details
    ride = db.query_one("""
        SELECT * FROM ambulance_rides WHERE ride_id = ?
    """, ride_id)
    
    if ride['status'] != 'active':
        return  # Ride already completed
    
    upcoming_intersection = ride['upcoming_intersection']
    
    if not upcoming_intersection:
        # No more intersections, mark ride complete
        complete_ride(ride_id)
        return
    
    # Calculate ETA to upcoming intersection
    eta_seconds = calculate_eta(
        message['current_location'],
        intersection_cache[upcoming_intersection]['location'],
        message.get('speed_kmph', 30)  # Default 30 kmph if not provided
    )
    
    # Update ETA in database
    db.execute("""
        UPDATE ambulance_rides
        SET last_eta_seconds = ?
        WHERE ride_id = ?
    """, eta_seconds, ride_id)
    
    # Decision tree for preemption triggering
    if eta_seconds <= 180:
        existing_plan = ride['upcoming_intersection_plan']
        
        if existing_plan is None:
            # First time within threshold - request plan
            trigger_preemption_request(ride, eta_seconds)
        else:
            # Plan exists - validate it
            if validate_existing_plan(existing_plan, eta_seconds):
                # Plan still valid, do nothing
                log_ride_event(ride_id, 'plan_validated', {
                    'eta': eta_seconds,
                    'plan_version': existing_plan['plan_version']
                })
            else:
                # Plan invalid - request revision
                trigger_plan_revision(ride, eta_seconds, existing_plan)
    
    # Check if ambulance crossed the intersection
    if has_crossed_intersection(
        message['current_location'],
        intersection_cache[upcoming_intersection]['location'],
        ride['last_location_lat'],
        ride['last_location_lon']
    ):
        handle_intersection_crossed(ride_id, upcoming_intersection)

Step 3.3: ETA Calculation

python
def calculate_eta(current_location, target_location, current_speed_kmph):
    """
    Calculate estimated time of arrival
    
    Method 1 (POC): Simple distance / speed
    Method 2 (Production): Google Maps Directions API with live traffic
    """
    # POC METHOD: Haversine distance + speed
    from math import radians, sin, cos, sqrt, atan2
    
    lat1 = radians(current_location['latitude'])
    lon1 = radians(current_location['longitude'])
    lat2 = radians(target_location[0])
    lon2 = radians(target_location[1])
    
    dlat = lat2 - lat1
    dlon = lon2 - lon1
    
    a = sin(dlat/2)**2 + cos(lat1) * cos(lat2) * sin(dlon/2)**2
    c = 2 * atan2(sqrt(a), sqrt(1-a))
    
    distance_km = 6371 * c  # Earth radius in km
    
    # Adjust speed for urban traffic (assume 70% of current speed due to intersections)
    adjusted_speed = current_speed_kmph * 0.7
    
    if adjusted_speed < 5:  # Prevent division by zero
        adjusted_speed = 20  # Default urban speed
    
    eta_hours = distance_km / adjusted_speed
    eta_seconds = int(eta_hours * 3600)
    
    return eta_seconds
    
    # PRODUCTION METHOD (commented for POC):
    """
    import requests
    
    response = requests.get(
        'https://maps.googleapis.com/maps/api/directions/json',
        params={
            'origin': f"{current_location['latitude']},{current_location['longitude']}",
            'destination': f"{target_location[0]},{target_location[1]}",
            'departure_time': 'now',
            'traffic_model': 'best_guess',
            'key': GOOGLE_MAPS_API_KEY
        }
    )
    
    data = response.json()
    if data['status'] == 'OK':
        return data['routes'][0]['legs'][0]['duration_in_traffic']['value']
    else:
        # Fallback to simple calculation
        return simple_eta_calculation(...)
    """

Phase 4: Preemption Plan Calculation

Step 4.1: Triggering Initial Preemption Request

python
def trigger_preemption_request(ride, eta_seconds):
    """
    Send AMBULANCE_APPROACHING message to intersection agent
    """
    message = {
        "message_type": "AMBULANCE_APPROACHING",
        "ride_id": ride['ride_id'],
        "ambulance_id": ride['ambulance_id'],
        "intersection_id": ride['upcoming_intersection'],
        "ambulance_lane_signal": ride['ambulance_lane_signal'],
        "eta_seconds": eta_seconds,
        "priority": "critical",  # Could be from ride metadata
        "current_speed_kmph": calculate_speed_from_history(ride),
        "timestamp": get_current_timestamp()
    }
    
    send_to_intersection_agent(ride['upcoming_intersection'], message)
    
    log_ride_event(ride['ride_id'], 'preemption_requested', {
        'intersection_id': ride['upcoming_intersection'],
        'eta': eta_seconds
    })

Step 4.2: Intersection Agent Calculates Plan

python
class IntersectionAgent:
    def handle_ambulance_approaching(self, message):
        """
        Process preemption request and calculate optimal phase schedule
        """
        intersection_id = message['intersection_id']
        ambulance_lane_signal = message['ambulance_lane_signal']
        eta_seconds = message['eta_seconds']
        
        # Get current signal states
        current_states = self.signal_controller.get_all_states()
        
        # Get traffic densities from sensors
        traffic_densities = {
            signal_id: self.density_sensors[signal_id].get_density()
            for signal_id in self.density_sensors.keys()
        }
        
        # Run optimization algorithm
        plan = self.calculate_preemption_plan(
            ambulance_lane_signal=ambulance_lane_signal,
            eta_seconds=eta_seconds,
            traffic_densities=traffic_densities,
            current_states=current_states,
            priority=message.get('priority', 'high')
        )
        
        # Validate plan
        validation_result = self.validate_plan(plan, eta_seconds)
        
        # Store plan locally
        self.active_plan = plan
        self.active_plan_ride_id = message['ride_id']
        
        # Send response to Central Registry
        response = {
            "message_type": "PREEMPTION_PLAN",
            "ride_id": message['ride_id'],
            "intersection_id": intersection_id,
            "ambulance_lane_signal": ambulance_lane_signal,
            "plan_version": 1,
            "calculated_at": get_current_timestamp(),
            "execution_start_time": calculate_execution_start_time(),
            "phase_schedule": plan['phase_schedule'],
            "timeline": plan['timeline'],
            "metrics": plan['metrics'],
            "validation": validation_result,
            "timestamp": get_current_timestamp()
        }
        
        send_to_central_registry(response)
        
        # Schedule plan execution
        self.schedule_plan_execution(plan, message['ride_id'])
    
    
    def calculate_preemption_plan(self, ambulance_lane_signal, eta_seconds, 
                                   traffic_densities, current_states, priority):
        """
        IMPROVED ALGORITHM: Dynamic phase optimization with safety constraints
        
        Inputs:
        - ambulance_lane_signal: "A1" (target signal)
        - eta_seconds: 145 (seconds until ambulance arrival)
        - traffic_densities: {"A1": "high", "A2": "medium", "A3": "low", "A4": "low"}
        - current_states: {"A2": {"phase": "green", "remaining": 12}, ...}
        - priority: "critical" / "high" / "medium"
        
        Returns:
        - Optimized phase schedule with timeline
        """
        
        # Constants
        YELLOW_TIME = 3  # All-red clearance time
        MIN_GREEN_TIMES = {"low": 15, "medium": 30, "high": 60}
        SAFETY_BUFFER = 10  # Extra seconds for ambulance to cross
        
        # Initialize
        all_signals = list(traffic_densities.keys())
        target_signal = ambulance_lane_signal
        phase_schedule = {}
        timeline = []
        current_time = 0
        
        # Step 1: Identify currently active signal
        active_signal = None
        active_remaining = 0
        for sig_id, state in current_states.items():
            if state['phase'] == 'green':
                active_signal = sig_id
                active_remaining = state['remaining']
                break
        
        # Edge Case 1: Target signal is already green
        if active_signal == target_signal:
            extension_needed = max(0, eta_seconds - active_remaining + SAFETY_BUFFER)
            phase_schedule[target_signal] = {
                "action": "EXTEND_GREEN",
                "duration": active_remaining + extension_needed,
                "hold_until_crossed": True,
                "expected_ambulance_arrival_offset": eta_seconds
            }
            
            # All other signals remain red
            for sig in all_signals:
                if sig != target_signal:
                    phase_schedule[sig] = {"action": "HOLD_RED", "duration": 0}
            
            return {
                "phase_schedule": phase_schedule,
                "timeline": [{"time_offset": 0, "signal": target_signal, "state": "green"}],
                "metrics": self._calculate_metrics(phase_schedule, eta_seconds)
            }
        
        # Step 2: Calculate minimum green times for all signals
        min_green_times = {
            sig_id: MIN_GREEN_TIMES[traffic_densities[sig_id]]
            for sig_id in all_signals
        }
        
        # Step 3: Let active signal complete (cannot interrupt)
        if active_signal:
            phase_schedule[active_signal] = {
                "action": "COMPLETE_CURRENT",
                "duration": active_remaining,
                "normal_duration": min_green_times.get(active_signal, 30)
            }
            timeline.append({
                "time_offset": current_time,
                "signal": active_signal,
                "state": "green",
                "duration": active_remaining
            })
            current_time += active_remaining
            timeline.append({
                "time_offset": current_time,
                "signal": active_signal,
                "state": "yellow",
                "duration": YELLOW_TIME
            })
            current_time += YELLOW_TIME
        
        # Step 4: Determine intermediate signals (non-target, non-active)
        other_signals = [s for s in all_signals if s != target_signal and s != active_signal]
        
        # Step 5: Priority-based scheduling strategy
        remaining_time_budget = eta_seconds - current_time
        
        if priority == "critical":
            # AGGRESSIVE: Minimize ALL delays
            for sig in other_signals:
                density = traffic_densities[sig]
                
                if density == "high":
                    # High traffic: minimal green to prevent gridlock
                    compressed_time = min(10, min_green_times[sig] * 0.2)
                    phase_schedule[sig] = {
                        "action": "MINIMAL_GREEN",
                        "start_time_offset": current_time,
                        "duration": compressed_time,
                        "normal_duration": min_green_times[sig],
                        "compression_ratio": compressed_time / min_green_times[sig]
                    }
                    timeline.append({"time_offset": current_time, "signal": sig, "state": "green", "duration": compressed_time})
                    current_time += compressed_time + YELLOW_TIME
                    timeline.append({"time_offset": current_time - YELLOW_TIME, "signal": sig, "state": "yellow", "duration": YELLOW_TIME})
                    
                elif density == "medium" and remaining_time_budget > 30:
                    # Medium traffic: reduced green
                    compressed_time = min(15, min_green_times[sig] * 0.5)
                    phase_schedule[sig] = {
                        "action": "REDUCED_GREEN",
                        "start_time_offset": current_time,
                        "duration": compressed_time,
                        "normal_duration": min_green_times[sig],
                        "compression_ratio": compressed_time / min_green_times[sig]
                    }
                    timeline.append({"time_offset": current_time, "signal": sig, "state": "green", "duration": compressed_time})
                    current_time += compressed_time + YELLOW_TIME
                    timeline.append({"time_offset": current_time - YELLOW_TIME, "signal": sig, "state": "yellow", "duration": YELLOW_TIME})
                    remaining_time_budget -= (compressed_time + YELLOW_TIME)
                    
                else:
                    # Low traffic or no time: skip entirely
                    phase_schedule[sig] = {
                        "action": "SKIP_THIS_CYCLE",
                        "duration": 0,
                        "normal_duration": min_green_times[sig]
                    }
        
        elif priority == "high":
            # BALANCED: Allow highest-density signal partial green
            sorted_signals = sorted(
                other_signals,
                key=lambda s: {"high": 3, "medium": 2, "low": 1}[traffic_densities[s]],
                reverse=True
            )
            
            if remaining_time_budget > 30 and sorted_signals:
                top_signal = sorted_signals[0]
                reduced_time = min(25, min_green_times[top_signal] * 0.6)
                
                phase_schedule[top_signal] = {
                    "action": "REDUCED_GREEN",
                    "start_time_offset": current_time,
                    "duration": reduced_time,
                    "normal_duration": min_green_times[top_signal]
                }
                timeline.append({"time_offset": current_time, "signal": top_signal, "state": "green", "duration": reduced_time})
                current_time += reduced_time + YELLOW_TIME
                timeline.append({"time_offset": current_time - YELLOW_TIME, "signal": top_signal, "state": "yellow", "duration": YELLOW_TIME})
                
                # Skip others
                for sig in sorted_signals[1:]:
                    phase_schedule[sig] = {"action": "SKIP_THIS_CYCLE", "duration": 0, "normal_duration": min_green_times[sig]}
        
        # Step 6: Schedule target signal green
        target_green_duration = max(
            min_green_times[target_signal],
            60  # Minimum preemption green
        ) + SAFETY_BUFFER
        
        # Check if ambulance will arrive during target green
        target_green_start = current_time
        ambulance_arrival_offset = eta_seconds - target_green_start
        
        if ambulance_arrival_offset < 0:
            # Ambulance arrives BEFORE target green starts
            # Emergency: Force immediate green
            phase_schedule[target_signal] = {
                "action": "EMERGENCY_OVERRIDE",
                "start_time_offset": max(0, eta_seconds - 5),
                "duration": target_green_duration,
                "hold_until_crossed": True,
                "expected_ambulance_arrival_offset": 5
            }
        else:
            # Normal case: Ambulance arrives during target green
            phase_schedule[target_signal] = {
                "action": "PREEMPTION_GREEN",
                "start_time_offset": target_green_start,
                "duration": target_green_duration,
                "hold_until_crossed": True,
                "expected_ambulance_arrival_offset": ambulance_arrival_offset
            }
        
        timeline.append({
            "time_offset": phase_schedule[target_signal]["start_time_offset"],
            "signal": target_signal,
            "state": "green",
            "duration": target_green_duration
        })
        
        # Step 7: Apply safety constraints
        phase_schedule = self._apply_safety_constraints(phase_schedule, traffic_densities)
        
        # Step 8: Calculate metrics
        metrics = self._calculate_metrics(phase_schedule, eta_seconds)
        
        return {
            "phase_schedule": phase_schedule,
            "timeline": timeline,
            "metrics": metrics
        }
    
    
    def _apply_safety_constraints(self, phase_schedule, traffic_densities):
        """
        Validate and adjust plan for safety
        """
        # Constraint 1: Prevent signal starvation (no signal skipped too long)
        for sig_id, action in phase_schedule.items():
            if action.get("action") == "SKIP_THIS_CYCLE":
                time_since_last_green = self.signal_controller.get_time_since_last_green(sig_id)
                
                if time_since_last_green > 180:  # 3 minutes
                    # Override skip, give minimal green
                    phase_schedule[sig_id] = {
                        "action": "MINIMAL_GREEN",
                        "duration": 10,
                        "reason": "starvation_prevention"
                    }
        
        # Constraint 2: High-density signals must get minimum service
        for sig_id, density in traffic_densities.items():
            if density == "high" and phase_schedule[sig_id].get("action") == "SKIP_THIS_CYCLE":
                # Force minimal green for high-density lanes
                phase_schedule[sig_id] = {
                    "action": "MINIMAL_GREEN",
                    "duration": 15,
                    "reason": "high_density_override"
                }
        
        return phase_schedule
    
    
    def _calculate_metrics(self, phase_schedule, eta_seconds):
        """
        Calculate performance metrics for the plan
        """
        total_cross_traffic_delay = 0
        target_signal = None
        
        for sig_id, action_data in phase_schedule.items():
            if action_data.get("action") in ["PREEMPTION_GREEN", "EXTEND_GREEN", "EMERGENCY_OVERRIDE"]:
                target_signal = sig_id
            elif action_data.get("action") in ["SKIP_THIS_CYCLE", "REDUCED_GREEN", "MINIMAL_GREEN"]:
                normal_duration = action_data.get("normal_duration", 30)
                actual_duration = action_data.get("duration", 0)
                total_cross_traffic_delay += (normal_duration - actual_duration)
        
        # Calculate ambulance wait time
        if target_signal:
            target_start = phase_schedule[target_signal].get("start_time_offset", 0)
            ambulance_wait = max(0, target_start - eta_seconds)
        else:
            ambulance_wait = 0
        
        # Fairness score (0-1, higher is better)
        fairness_score = 1.0 - min(1.0, total_cross_traffic_delay / 300.0)
        
        return {
            "total_preemption_duration": sum(a.get("duration", 0) for a in phase_schedule.values()),
            "estimated_ambulance_wait": ambulance_wait,
            "cross_traffic_delay_total": total_cross_traffic_delay,
            "fairness_score": round(fairness_score, 2)
        }
    
    
    def validate_plan(self, plan, current_eta):
        """
        Validate plan feasibility
        """
        target_signal = None
        for sig_id, action in plan['phase_schedule'].items():
            if action.get("action") in ["PREEMPTION_GREEN", "EXTEND_GREEN"]:
                target_signal = sig_id
                break
        
        if not target_signal:
            return {"plan_feasible": False, "reason": "no_target_signal_identified"}
        
        target_start = plan['phase_schedule'][target_signal].get("start_time_offset", 0)
        target_duration = plan['phase_schedule'][target_signal].get("duration", 0)
        target_end = target_start + target_duration
        
        ambulance_arrives_on_green = (target_start <= current_eta <= target_end)
        
        return {
            "plan_feasible": True,
            "ambulance_arrives_on_green": ambulance_arrives_on_green,
            "safety_clearances_met": True,  # Simplified for POC
            "no_starvation_risk": True
        }

Phase 5: Plan Validation and Execution

Step 5.1: Central Registry Receives Plan

python
def handle_preemption_plan(message):
    """
    Central Registry receives plan from Intersection Agent
    """
    ride_id = message['ride_id']
    
    # Store plan in database
    db.execute("""
        UPDATE ambulance_rides
        SET upcoming_intersection_plan = ?
        WHERE ride_id = ?
    """, json.dumps(message), ride_id)
    
    log_ride_event(ride_id, 'plan_calculated', {
        'intersection_id': message['intersection_id'],
        'plan_version': message['plan_version'],
        'metrics': message['metrics']
    })

Step 5.2: Continuous Plan Validation

python
def validate_existing_plan(existing_plan, current_eta):
    """
    Check if existing plan will still work with updated ETA
    
    Returns: True if plan valid, False if revision needed
    """
    if not existing_plan:
        return False
    
    phase_schedule = existing_plan['phase_schedule']
    
    # Find target signal (ambulance lane)
    target_signal = None
    for sig_id, action in phase_schedule.items():
        if action.get("action") in ["PREEMPTION_GREEN", "EXTEND_GREEN", "EMERGENCY_OVERRIDE"]:
            target_signal = sig_id
            break
    
    if not target_signal:
        return False
    
    target_start = phase_schedule[target_signal].get("start_time_offset", 0)
    target_duration = phase_schedule[target_signal].get("duration", 0)
    target_end = target_start + target_duration
    
    # Calculate time since plan was created
    plan_age = time.time() - parse_timestamp(existing_plan['calculated_at'])
    adjusted_start = target_start - plan_age
    adjusted_end = target_end - plan_age
    
    # Check if ambulance will arrive during green window (with 10s tolerance)
    margin = 10
    will_arrive_on_green = (adjusted_start - margin <= current_eta <= adjusted_end + margin)
    
    # Also check if ETA changed significantly (>20 seconds)
    previous_eta = existing_plan.get('eta_at_calculation', current_eta)
    eta_deviation = abs(current_eta - previous_eta)
    
    if eta_deviation > 20:
        return False  # Significant deviation, need new plan
    
    return will_arrive_on_green

Step 5.3: Triggering Plan Revision

python
def trigger_plan_revision(ride, new_eta, existing_plan):
    """
    Request intersection agent to recalculate plan
    """
    previous_eta = existing_plan.get('eta_at_calculation', new_eta)
    
    message = {
        "message_type": "AMBULANCE_APPROACHING_DELAYED",
        "ride_id": ride['ride_id'],
        "ambulance_id": ride['ambulance_id'],
        "intersection_id": ride['upcoming_intersection'],
        "ambulance_lane_signal": ride['ambulance_lane_signal'],
        "eta_seconds": new_eta,
        "previous_eta": previous_eta,
        "eta_delta": new_eta - previous_eta,
        "priority": "critical",
        "reason": "eta_deviation" if new_eta > previous_eta else "eta_improvement",
        "timestamp": get_current_timestamp()
    }
    
    send_to_intersection_agent(ride['upcoming_intersection'], message)
    
    log_ride_event(ride['ride_id'], 'plan_revision_requested', {
        'intersection_id': ride['upcoming_intersection'],
        'new_eta': new_eta,
        'previous_eta': previous_eta
    })

Step 5.4: Intersection Agent Executes Plan

python
class IntersectionAgent:
    def schedule_plan_execution(self, plan, ride_id):
        """
        Schedule signal timing changes according to plan
        """
        execution_start = parse_timestamp(plan.get('execution_start_time', get_current_timestamp()))
        delay = (execution_start - time.time())
        
        if delay > 0:
            time.sleep(delay)
        
        # Execute each phase in timeline
        for phase in plan['timeline']:
            signal_id = phase['signal']
            state = phase['state']
            duration = phase['duration']
            time_offset = phase['time_offset']
            
            # Wait until this phase's scheduled time
            wait_time = time_offset - (time.time() - execution_start)
            if wait_time > 0:
                time.sleep(wait_time)
            
            # Change signal state
            self.signal_controller.set_signal_state(signal_id, state, duration)
            
            logger.info(f"Executed: {signal_id} → {state} for {duration}s (Ride: {ride_id})")
        
        # Monitor for ambulance crossing
        self.monitor_ambulance_crossing(ride_id, plan)

Phase 6: Intersection Crossing Detection

Critical Question: How do we know the ambulance has crossed?
Solution: Geofence-Based Crossing Detection

python
def has_crossed_intersection(current_location, intersection_location, 
                             previous_lat, previous_lon):
    """
    Detect if ambulance crossed intersection using geofence approach
    
    Method: Check if ambulance moved from "approaching" zone to "departed" zone
    
    Zones:
    - Approaching: Within 100m, coming toward intersection
    - Intersection: Within 30m of intersection center
    - Departed: Beyond 100m on opposite side
    """
    
    current_lat = current_location['latitude']
    current_lon = current_location['longitude']
    int_lat, int_lon = intersection_location
    
    # Calculate distances
    current_distance = haversine_distance(current_lat, current_lon, int_lat, int_lon)
    previous_distance = haversine_distance(previous_lat, previous_lon, int_lat, int_lon)
    
    # Crossing detection logic
    INTERSECTION_RADIUS = 30  # meters
    DEPARTED_THRESHOLD = 100  # meters
    
    # Case 1: Ambulance was approaching (distance decreasing)
    was_approaching = previous_distance > current_distance
    
    # Case 2: Ambulance was very close (< 30m)
    was_in_intersection = previous_distance < INTERSECTION_RADIUS
    
    # Case 3: Ambulance is now far away (> 100m)
    is_departed = current_distance > DEPARTED_THRESHOLD
    
    # Crossing detected if: was close, now far
    if was_in_intersection and is_departed:
        return True
    
    # Alternative: Check if ambulance crossed intersection center line
    # (more accurate but complex - requires bearing calculation)
    bearing_to_prev = calculate_bearing(int_lat, int_lon, previous_lat, previous_lon)
    bearing_to_current = calculate_bearing(int_lat, int_lon, current_lat, current_lon)
    
    # If bearing changed by ~180°, ambulance crossed
    bearing_change = abs(bearing_to_current - bearing_to_prev)
    if bearing_change > 150 and bearing_change < 210:  # Approximately opposite direction
        if previous_distance < 50 and current_distance < 50:
            return True
    
    return False

def haversine_distance(lat1, lon1, lat2, lon2):
    """
    Calculate distance between two points in meters
    """
    from math import radians, sin, cos, sqrt, atan2
    
    R = 6371000  # Earth radius in meters
    
    lat1_rad = radians(lat1)
    lat2_rad = radians(lat2)
    delta_lat = radians(lat2 - lat1)
    delta_lon = radians(lon2 - lon1)
    
    a = sin(delta_lat/2)**2 + cos(lat1_rad) * cos(lat2_rad) * sin(delta_lon/2)**2
    c = 2 * atan2(sqrt(a), sqrt(1-a))
    
    distance = R * c
    return distance

Alternative Method: Explicit Crossing Confirmation

python
class AmbulanceGPSModule:
    def check_crossing_geofences(self):
        """
        Ambulance proactively detects crossing and sends confirmation
        """
        if not self.upcoming_intersection:
            return
        
        int_location = get_intersection_location(self.upcoming_intersection)
        current_location = self.get_gps_location()
        
        distance_to_intersection = haversine_distance(
            current_location['lat'], current_location['lon'],
            int_location[0], int_location[1]
        )
        
        # Entering intersection zone
        if distance_to_intersection < 30 and not self.in_intersection_zone:
            self.in_intersection_zone = True
            send_to_central_registry({
                "message_type": "ENTERING_INTERSECTION",
                "ambulance_id": self.ambulance_id,
                "ride_id": self.current_ride_id,
                "intersection_id": self.upcoming_intersection,
                "timestamp": get_current_timestamp()
            })
        
        # Exiting intersection zone (crossed)
        if distance_to_intersection > 80 and self.in_intersection_zone:
            self.in_intersection_zone = False
            send_to_central_registry({
                "message_type": "CROSSED_INTERSECTION",
                "ambulance_id": self.ambulance_id,
                "ride_id": self.current_ride_id,
                "intersection_id": self.upcoming_intersection,
                "timestamp": get_current_timestamp()
            })

Recommended Approach for POC: Geofence-based detection in Central Registry (simpler, doesn't require ambulance-side logic changes)
Phase 7: Post-Crossing Updates

Step 7.1: Handling Intersection Crossing

python
def handle_intersection_crossed(ride_id, crossed_intersection_id):
    """
    Update ride state after ambulance crosses intersection
    """
    # Fetch current ride state
    ride = db.query_one("SELECT * FROM ambulance_rides WHERE ride_id = ?", ride_id)
    
    intersection_list = json.loads(ride['intersection_list'])
    current_index = ride['current_intersection_index']
    
    # Move to next intersection
    next_index = current_index + 1
    
    if next_index >= len(intersection_list):
        # No more intersections - ride complete
        complete_ride(ride_id)
        return
    
    next_intersection_id = intersection_list[next_index]
    
    # Determine entry signal for next intersection
    # (based on bearing from crossed intersection to next intersection)
    next_entry_signal = determine_entry_signal_between_intersections(
        crossed_intersection_id,
        next_intersection_id
    )
    
    # Update database
    db.execute("""
        UPDATE ambulance_rides
        SET current_intersection_index = ?,
            upcoming_intersection = ?,
            ambulance_lane_signal = ?,
            upcoming_intersection_plan = NULL,
            last_eta_seconds = NULL
        WHERE ride_id = ?
    """, next_index, next_intersection_id, next_entry_signal, ride_id)
    
    # Log event
    log_ride_event(ride_id, 'intersection_crossed', {
        'crossed_intersection': crossed_intersection_id,
        'next_intersection': next_intersection_id
    })
    
    # Notify intersection agent that ambulance crossed (release hold)
    send_to_intersection_agent(crossed_intersection_id, {
        "message_type": "AMBULANCE_CROSSED",
        "ride_id": ride_id,
        "intersection_id": crossed_intersection_id,
        "timestamp": get_current_timestamp()
    })
    
    logger.info(f"Ride {ride_id}: Crossed {crossed_intersection_id}, next is {next_intersection_id}")

def determine_entry_signal_between_intersections(from_intersection_id, to_intersection_id):
    """
    Calculate which signal ambulance will approach at next intersection
    """
    from_location = intersection_cache[from_intersection_id]['location']
    to_location = intersection_cache[to_intersection_id]['location']
    
    bearing = calculate_bearing(
        from_location[0], from_location[1],
        to_location[0], to_location[1]
    )
    
    # Map bearing to direction
    if 315 <= bearing or bearing < 45:
        direction = 'North'
    elif 45 <= bearing < 135:
        direction = 'East'
    elif 135 <= bearing < 225:
        direction = 'South'
    else:
        direction = 'West'
    
    # Get signal facing this direction
    signal = db.query_one("""
        SELECT signal_id FROM signals 
        WHERE intersection_id = ? AND direction = ?
    """, to_intersection_id, direction)
    
    return signal['signal_id']

Step 7.2: Intersection Agent Releases Hold

python
class IntersectionAgent:
    def handle_ambulance_crossed(self, message):
        """
        Release signal hold after ambulance crosses
        """
        ride_id = message['ride_id']
        
        if self.active_plan_ride_id == ride_id:
            # Release hold on target signal
            target_signal = self._find_target_signal_in_plan(self.active_plan)
            
            if target_signal:
                self.signal_controller.release_hold(target_signal)
                self.signal_controller.resume_normal_cycle()
            
            # Clear active plan
            self.active_plan = None
            self.active_plan_ride_id = None
            
            logger.info(f"Released preemption hold for ride {ride_id}")

Step 7.3: Ride Completion

python
def complete_ride(ride_id):
    """
    Mark ride as completed
    """
    db.execute("""
        UPDATE ambulance_rides
        SET status = 'completed',
            completed_at = ?,
            upcoming_intersection = NULL,
            ambulance_lane_signal = NULL
        WHERE ride_id = ?
    """, get_current_timestamp(), ride_id)
    
    log_ride_event(ride_id, 'ride_completed', {})
    
    # Calculate and log performance metrics
    ride = db.query_one("SELECT * FROM ambulance_rides WHERE ride_id = ?", ride_id)
    total_duration = (
        parse_timestamp(ride['completed_at']) - 
        parse_timestamp(ride['created_at'])
    )
    
    intersection_count = len(json.loads(ride['intersection_list']))
    
    logger.info(f"Ride {ride_id} completed: {intersection_count} intersections in {total_duration}s")
    
    # Notify ambulance
    send_to_ambulance(ride['ambulance_id'], {
        "message_type": "RIDE_COMPLETED",
        "ride_id": ride_id,
        "total_duration_seconds": total_duration,
        "intersections_cleared": intersection_count
    })

4. System Improvements and Recommendations
4.1 Crossing Detection Improvements

Current POC Method: Geofence-based distance calculation
Limitations:

    May miss crossing if GPS updates are infrequent

    Bearing calculations can be noisy with GPS jitter

Production Improvements:

    Dual Confirmation System:

python
def enhanced_crossing_detection(current_loc, prev_loc, intersection_loc, intersection_id):
    """
    Combine multiple signals for robust detection
    """
    # Method 1: Geofence
    geofence_crossed = has_crossed_intersection(current_loc, intersection_loc, prev_loc)
    
    # Method 2: Intersection agent's camera/sensor
    sensor_confirmation = query_intersection_sensor(intersection_id)
    
    # Method 3: Signal timing validation
    # (if signal was green for ambulance and is now returning to normal)
    timing_matches = check_signal_timing_consistency(intersection_id)
    
    # Require 2 out of 3 confirmations
    confirmations = sum([geofence_crossed, sensor_confirmation, timing_matches])
    
    return confirmations >= 2

    Predictive Crossing:

python
def predict_crossing_time(ambulance_speed, distance_to_intersection):
    """
    Pre-calculate expected crossing time, trigger based on that
    """
    expected_crossing_time = distance_to_intersection / (ambulance_speed / 3.6)  # Convert kmph to m/s
    return time.time() + expected_crossing_time

4.2 Multi-Ambulance Conflict Resolution

python
def detect_route_conflicts(ride_id):
    """
    Check if multiple ambulances will reach same intersection
    """
    ride = db.query_one("SELECT * FROM ambulance_rides WHERE ride_id = ?", ride_id)
    upcoming_int = ride['upcoming_intersection']
    
    # Find other active rides approaching same intersection
    conflicts = db.query("""
        SELECT ride_id, ambulance_id, last_eta_seconds
        FROM ambulance_rides
        WHERE upcoming_intersection = ?
          AND status = 'active'
          AND ride_id != ?
          AND last_eta_seconds IS NOT NULL
          AND last_eta_seconds < 300  -- Within 5 minutes
    """, upcoming_int, ride_id)
    
    if conflicts:
        resolve_intersection_conflict(ride, conflicts)

def resolve_intersection_conflict(primary_ride, conflicting_rides):
    """
    Arbitrate when multiple ambulances approach same intersection
    """
    all_rides = [primary_ride] + conflicting_rides
    
    # Sort by ETA (earliest arrival gets priority)
    sorted_rides = sorted(all_rides, key=lambda r: r['last_eta_seconds'])
    
    # Assign sequential time slots
    time_offset = 0
    for ride in sorted_rides:
        send_to_intersection_agent(ride['upcoming_intersection'], {
            "message_type": "AMBULANCE_APPROACHING_SEQUENCED",
            "ride_id": ride['ride_id'],
            "sequence_position": sorted_rides.index(ride) + 1,
            "time_offset": time_offset,
            "total_ambulances": len(sorted_rides)
        })
        
        time_offset += 60  # 60 second buffer between ambulances

4.3 Adaptive Learning

python
def learn_from_completed_rides():
    """
    Analyze historical data to improve future predictions
    """
    recent_rides = db.query("""
        SELECT ride_id, intersection_list, created_at, completed_at
        FROM ambulance_rides
        WHERE status = 'completed'
          AND completed_at > NOW() - INTERVAL '7 days'
    """)
    
    for ride in recent_rides:
        intersection_count = len(json.loads(ride['intersection_list']))
        actual_duration = (ride['completed_at'] - ride['created_at']).total_seconds()
        
        avg_time_per_intersection = actual_duration / intersection_count
        
        # Update prediction model
        update_eta_model(intersection_count, avg_time_per_intersection)

4.4 Fault Tolerance

python
def handle_intersection_agent_failure(intersection_id):
    """
    Graceful degradation when intersection agent fails
    """
    # Mark intersection as inactive
    db.execute("""
        UPDATE intersections
        SET status = 'inactive'
        WHERE intersection_id = ?
    """, intersection_id)
    
    # Find affected rides
    affected_rides = db.query("""
        SELECT ride_id, ambulance_id, intersection_list
        FROM ambulance_rides
        WHERE status = 'active'
          AND intersection_list LIKE ?
    """, f'%"{intersection_id}"%')
    
    for ride in affected_rides:
        # Notify ambulance to use siren/manual override
        send_to_ambulance(ride['ambulance_id'], {
            "message_type": "INTERSECTION_AGENT_OFFLINE",
            "intersection_id": intersection_id,
            "fallback_action": "MANUAL_OVERRIDE_REQUIRED"
        })
        
        # Attempt to reroute if possible
        attempt_reroute(ride['ride_id'], intersection_id)

5. Complete Message Flow Diagram

text
TIME: T=0s - Ambulance Activates Severe Rush
┌─────────────┐
│  Ambulance  │──[RIDE_START]──────────────►┌──────────────────┐
└─────────────┘                              │ Central Registry │
                                             └──────────────────┘
                                                      │
                                                      │ Store ride, extract intersections
                                                      │ Send heartbeat checks
                                                      ▼
                                             ┌─────────────────┐
                                             │  Intersection A │◄─[HEARTBEAT_REQ]
                                             │  Intersection B │
                                             │  Intersection C │
                                             └─────────────────┘
                                                      │
                                                      └─[HEARTBEAT_ACK]──►

TIME: T=30s - First GPS Update
┌─────────────┐
│  Ambulance  │──[LOCATION_UPDATE]─────────►┌──────────────────┐
└─────────────┘                              │ Central Registry │
                                             └──────────────────┘
                                                      │
                                                      │ Calculate ETA = 145s
                                                      │ ETA < 180s → Trigger preemption
                                                      ▼
                                             ┌─────────────────┐
                                             │  Intersection A │◄─[AMBULANCE_APPROACHING]
                                             └─────────────────┘
                                                      │
                                                      │ Calculate preemption plan
                                                      ▼
                                             [Plan: A2 finish, A3 reduce, A1 green]
                                                      │
                                                      └─[PREEMPTION_PLAN]──►┌──────────────────┐
                                                                             │ Central Registry │
                                                                             └──────────────────┘
                                                                                      │
                                                                                      │ Store plan
                                                                                      ▼

TIME: T=60s - Second GPS Update
┌─────────────┐
│  Ambulance  │──[LOCATION_UPDATE]─────────►┌──────────────────┐
└─────────────┘                              │ Central Registry │
                                             └──────────────────┘
                                                      │
                                                      │ New ETA = 150s (delayed)
                                                      │ Validate plan → FAILS
                                                      ▼
                                             ┌─────────────────┐
                                             │  Intersection A │◄─[AMBULANCE_APPROACHING_DELAYED]
                                             └─────────────────┘
                                                      │
                                                      │ Recalculate plan (v2)
                                                      └─[PREEMPTION_PLAN v2]──►

TIME: T=180s - Ambulance Crosses Intersection A
┌─────────────┐
│  Ambulance  │──[LOCATION_UPDATE]─────────►┌──────────────────┐
└─────────────┘                              │ Central Registry │
                                             └──────────────────┘
                                                      │
                                                      │ Detect crossing (geofence)
                                                      │ Update: upcoming_intersection = B
                                                      ▼
                                             ┌─────────────────┐
                                             │  Intersection A │◄─[AMBULANCE_CROSSED]
                                             └─────────────────┘
                                                      │
                                                      │ Release hold, resume normal

TIME: T=210s - Next Intersection Approached
                                             ┌──────────────────┐
                                             │ Central Registry │
                                             └──────────────────┘
                                                      │
                                                      │ ETA to B = 120s
                                                      ▼
                                             ┌─────────────────┐
                                             │  Intersection B │◄─[AMBULANCE_APPROACHING]
                                             └─────────────────┘
                                                      ... (repeat)

6. POC Implementation Checklist