"""
Utility functions for the Emergency Vehicle Preemption System
"""

import math
import random
from typing import List, Tuple, Optional
from datetime import datetime, timedelta
from race.models import Location, TrafficDensity


def haversine_distance(loc1: Location, loc2: Location) -> float:
    """
    Calculate the great circle distance between two points 
    on the earth (specified in decimal degrees)
    
    Returns distance in meters
    """
    # Convert decimal degrees to radians
    lat1_rad = math.radians(loc1.latitude)
    lon1_rad = math.radians(loc1.longitude)
    lat2_rad = math.radians(loc2.latitude)
    lon2_rad = math.radians(loc2.longitude)
    
    # Haversine formula
    dlat = lat2_rad - lat1_rad
    dlon = lon2_rad - lon1_rad
    
    a = (math.sin(dlat/2) ** 2 + 
         math.cos(lat1_rad) * math.cos(lat2_rad) * 
         math.sin(dlon/2) ** 2)
    
    c = 2 * math.asin(math.sqrt(a))
    
    # Radius of earth in meters
    earth_radius = 6371000
    
    return c * earth_radius


def calculate_eta_seconds(current_location: Location, 
                         destination_location: Location,
                         speed_kmph: float = 25.0,
                         traffic_factor: float = 1.2) -> int:
    """
    Calculate estimated time of arrival in seconds
    
    Args:
        current_location: Current GPS position
        destination_location: Target destination
        speed_kmph: Average speed in km/h (default 25 km/h for Bangalore traffic)
        traffic_factor: Factor to account for traffic delays (1.0 = no delay, 1.5 = 50% delay)
        
    Returns:
        ETA in seconds
    """
    distance_meters = haversine_distance(current_location, destination_location)
    
    # Convert speed to m/s
    speed_mps = speed_kmph * 1000 / 3600
    
    # Calculate base travel time
    travel_time_seconds = distance_meters / speed_mps
    
    # Apply traffic factor
    adjusted_time = travel_time_seconds * traffic_factor
    
    return int(adjusted_time)


def generate_bangalore_intersections(count: int = 20) -> List[dict]:
    """
    Generate intersection data using actual database intersection IDs
    
    Returns list of intersection data for the central registry
    """
    # Import here to avoid circular imports
    from race.database import get_database
    
    # Get actual intersection data from database
    db = get_database()
    db_intersections = db.get_all_intersections()
    
    # Convert database data to expected format
    intersections = []
    for i, intersection in enumerate(db_intersections[:count]):
        intersections.append({
            "intersection_id": intersection["intersection_id"], 
            "location": {"latitude": intersection["latitude"], "longitude": intersection["longitude"]},
            "signal_count": intersection["signal_count"],
            "status": "active",
            "last_heartbeat": datetime.now()
        })
        
    # If we need more intersections than in database, fall back to generated ones
    # with proper bounds
    if len(intersections) < count:
        bangalore_bounds = {
            "min_lat": 12.8000,
            "max_lat": 13.1500,
            "min_lon": 77.4000,
            "max_lon": 77.8000
        }
        
        for i in range(len(intersections), count):
            intersection_id = f"INT_{i+1:03d}"
            lat = random.uniform(bangalore_bounds["min_lat"], bangalore_bounds["max_lat"])
            lon = random.uniform(bangalore_bounds["min_lon"], bangalore_bounds["max_lon"])
            signal_count = random.choices([3, 4], weights=[0.2, 0.8])[0]
            
            intersections.append({
                "intersection_id": intersection_id,
                "location": {"latitude": lat, "longitude": lon},
                "signal_count": signal_count,
                "status": "active",
                "last_heartbeat": datetime.now()
            })
            
    return intersections


def generate_ambulance_route(source: Location, 
                           destination: Location, 
                           available_intersections: List[dict]) -> List[str]:
    """
    Generate a realistic ambulance route through intersections
    
    For POC: Select 5-15 random intersections that are roughly on the path
    In production: This would use Google Maps Directions API
    """
    # Calculate rough distance
    total_distance = haversine_distance(source, destination)
    
    # Estimate number of intersections based on distance
    # Assuming average intersection spacing of 800m in Bangalore
    avg_intersection_spacing = 800  # meters
    estimated_intersections = max(5, min(15, int(total_distance / avg_intersection_spacing)))
    
    # Add some randomness
    num_intersections = random.randint(
        max(5, estimated_intersections - 3), 
        min(15, estimated_intersections + 3)
    )
    
    # For POC, just randomly select intersections
    # In production, this would be a proper route planning
    selected_intersections = random.sample(
        [intersection["intersection_id"] for intersection in available_intersections],
        min(num_intersections, len(available_intersections))
    )
    
    return selected_intersections


def determine_ambulance_lane_signal(intersection_id: str, 
                                  ambulance_source: Location,
                                  intersection_location: Location) -> str:
    """
    Determine which signal controls the lane the ambulance is approaching from
    
    This is simplified for POC - in production would use detailed intersection geometry
    """
    # Calculate bearing from ambulance to intersection
    lat1 = math.radians(ambulance_source.latitude)
    lat2 = math.radians(intersection_location.latitude)
    dlon = math.radians(intersection_location.longitude - ambulance_source.longitude)
    
    y = math.sin(dlon) * math.cos(lat2)
    x = (math.cos(lat1) * math.sin(lat2) - 
         math.sin(lat1) * math.cos(lat2) * math.cos(dlon))
    
    bearing = math.atan2(y, x)
    bearing = math.degrees(bearing)
    bearing = (bearing + 360) % 360
    
    # Map bearing to signal direction (simplified)
    if 315 <= bearing < 45:
        direction_from = "South"  # Approaching from South, going North
        signal_id = f"{intersection_id}1"  # North signal
    elif 45 <= bearing < 135:
        direction_from = "West"   # Approaching from West, going East
        signal_id = f"{intersection_id}2"  # East signal
    elif 135 <= bearing < 225:
        direction_from = "North"  # Approaching from North, going South
        signal_id = f"{intersection_id}3"  # South signal
    else:
        direction_from = "East"   # Approaching from East, going West
        signal_id = f"{intersection_id}4"  # West signal
    
    return signal_id


def generate_traffic_density() -> TrafficDensity:
    """
    Generate random traffic density for simulation
    
    Weights based on typical Bangalore traffic patterns:
    - High: 40% (peak hours, major roads)
    - Medium: 45% (moderate traffic)
    - Low: 15% (off-peak, side roads)
    """
    return random.choices(
        [TrafficDensity.HIGH, TrafficDensity.MEDIUM, TrafficDensity.LOW],
        weights=[0.4, 0.45, 0.15]
    )[0]


def generate_signal_timing_for_density(density: TrafficDensity) -> int:
    """
    Generate appropriate signal timing based on traffic density
    
    Returns green time in seconds
    """
    base_times = {
        TrafficDensity.LOW: 20,
        TrafficDensity.MEDIUM: 45,
        TrafficDensity.HIGH: 75
    }
    
    base_time = base_times[density]
    # Add some randomness
    variation = random.randint(-5, 10)
    return max(15, base_time + variation)  # Minimum 15 seconds


def simulate_ambulance_movement(current_location: Location, 
                              destination_location: Location,
                              speed_kmph: float = 25.0,
                              time_step_seconds: int = 30) -> Location:
    """
    Simulate ambulance movement for the next time step
    
    Returns new location after time_step_seconds
    """
    # Calculate distance that can be covered in time_step
    speed_mps = speed_kmph * 1000 / 3600  # Convert to m/s
    distance_to_cover = speed_mps * time_step_seconds
    
    # Calculate total distance to destination
    total_distance = haversine_distance(current_location, destination_location)
    
    if distance_to_cover >= total_distance:
        # Reached destination
        return destination_location
    
    # Calculate fraction of journey completed in this step
    fraction = distance_to_cover / total_distance
    
    # Linear interpolation (simplified - in reality would follow roads)
    new_lat = current_location.latitude + fraction * (destination_location.latitude - current_location.latitude)
    new_lon = current_location.longitude + fraction * (destination_location.longitude - current_location.longitude)
    
    return Location(latitude=new_lat, longitude=new_lon)


def add_realistic_noise_to_eta(base_eta: int, noise_factor: float = 0.1) -> int:
    """
    Add realistic noise to ETA calculations to simulate real-world uncertainties
    
    Args:
        base_eta: Base ETA in seconds
        noise_factor: Amount of noise as fraction of base_eta (0.1 = 10% noise)
        
    Returns:
        ETA with noise added
    """
    noise_range = int(base_eta * noise_factor)
    noise = random.randint(-noise_range, noise_range)
    return max(5, base_eta + noise)  # Minimum 5 seconds


def format_duration(seconds: int) -> str:
    """
    Format duration in seconds to human-readable string
    """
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


def is_within_bangalore_bounds(location: Location) -> bool:
    """
    Check if a location is within Bangalore city bounds
    """
    bangalore_bounds = {
        "min_lat": 12.8000,
        "max_lat": 13.1500,
        "min_lon": 77.4000,
        "max_lon": 77.8000
    }
    
    return (bangalore_bounds["min_lat"] <= location.latitude <= bangalore_bounds["max_lat"] and
            bangalore_bounds["min_lon"] <= location.longitude <= bangalore_bounds["max_lon"])


def get_time_of_day_traffic_multiplier() -> float:
    """
    Get traffic multiplier based on current time of day
    
    Returns:
        Multiplier for travel times (1.0 = normal, 1.5 = 50% slower)
    """
    current_hour = datetime.now().hour
    
    # Peak hours in Bangalore
    if 8 <= current_hour <= 10 or 17 <= current_hour <= 20:
        return random.uniform(1.4, 1.8)  # Peak traffic
    elif 6 <= current_hour <= 8 or 10 <= current_hour <= 17 or 20 <= current_hour <= 22:
        return random.uniform(1.1, 1.4)  # Moderate traffic
    else:
        return random.uniform(0.8, 1.1)  # Light traffic