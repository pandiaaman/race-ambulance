"""
In-Memory Database Implementation for Emergency Vehicle Preemption System

This module provides SQLite-based in-memory database implementation
for storing intersection, signal, and ambulance ride data as specified
in the original architecture documents.
"""

import sqlite3
import json
import threading
from typing import Dict, List, Optional, Any
from datetime import datetime
from contextlib import contextmanager

from race.models import (
    Intersection, Signal, AmbulanceRide, Location,
    IntersectionStatus, SignalPhase, TrafficDensity, RideStatus
)


class InMemoryDatabase:
    """
    In-memory SQLite database implementation for the EVP system
    
    Implements all tables as specified in dataStore.md:
    - intersections (central registry)
    - signals (per intersection, but centrally queryable)
    - ambulance_rides (central registry)
    - ride_events (audit log)
    """
    
    def __init__(self):
        self.connection = sqlite3.connect(":memory:", check_same_thread=False)
        self.lock = threading.Lock()
        self._setup_database()
        self._insert_sample_bangalore_data()
    
    def _setup_database(self):
        """Create all database tables"""
        cursor = self.connection.cursor()
        
        # Intersections table (central registry)
        cursor.execute("""
            CREATE TABLE intersections (
                intersection_id TEXT PRIMARY KEY,
                latitude REAL NOT NULL,
                longitude REAL NOT NULL,
                signal_count INTEGER NOT NULL CHECK (signal_count BETWEEN 2 AND 4),
                status TEXT DEFAULT 'active',
                last_heartbeat_timestamp TEXT NOT NULL,
                agent_endpoint TEXT,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                updated_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
        """)
        
        # Signals table (queryable from central registry)
        cursor.execute("""
            CREATE TABLE signals (
                signal_id TEXT PRIMARY KEY,
                intersection_id TEXT NOT NULL,
                direction TEXT NOT NULL,
                current_phase TEXT DEFAULT 'red',
                phase_remaining_seconds INTEGER DEFAULT 0,
                traffic_density TEXT DEFAULT 'medium',
                hardware_status TEXT DEFAULT 'operational',
                last_updated TEXT DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (intersection_id) REFERENCES intersections(intersection_id)
            )
        """)
        
        # Ambulance rides table (central registry)
        cursor.execute("""
            CREATE TABLE ambulance_rides (
                ride_id TEXT PRIMARY KEY,
                ambulance_id TEXT NOT NULL,
                source_lat REAL NOT NULL,
                source_lon REAL NOT NULL,
                destination_lat REAL NOT NULL,
                destination_lon REAL NOT NULL,
                intersection_list TEXT NOT NULL,  -- JSON array
                current_intersection_index INTEGER DEFAULT 0,
                upcoming_intersection TEXT,
                ambulance_lane_signal TEXT,
                upcoming_intersection_plan TEXT,  -- JSON
                last_location_lat REAL,
                last_location_lon REAL,
                last_location_timestamp TEXT,
                last_eta_seconds INTEGER,
                status TEXT DEFAULT 'active',
                priority TEXT DEFAULT 'high',
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                completed_at TEXT
            )
        """)
        
        # Ride events table (audit log)
        cursor.execute("""
            CREATE TABLE ride_events (
                event_id INTEGER PRIMARY KEY AUTOINCREMENT,
                ride_id TEXT NOT NULL,
                event_type TEXT NOT NULL,
                intersection_id TEXT,
                event_data TEXT,  -- JSON
                timestamp TEXT DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (ride_id) REFERENCES ambulance_rides(ride_id)
            )
        """)
        
        # Create indexes
        cursor.execute("CREATE INDEX idx_intersections_status ON intersections(status)")
        cursor.execute("CREATE INDEX idx_signals_intersection ON signals(intersection_id)")
        cursor.execute("CREATE INDEX idx_rides_status ON ambulance_rides(status)")
        cursor.execute("CREATE INDEX idx_rides_ambulance ON ambulance_rides(ambulance_id, status)")
        cursor.execute("CREATE INDEX idx_events_ride ON ride_events(ride_id)")
        cursor.execute("CREATE INDEX idx_events_type ON ride_events(event_type)")
        
        self.connection.commit()
    
    def _insert_sample_bangalore_data(self):
        """Insert realistic Bangalore intersection and signal data"""
        cursor = self.connection.cursor()
        
        # Real Bangalore intersections with accurate coordinates
        bangalore_intersections = [
            # Major intersections in Bangalore
            ("SILK_BOARD", 12.9173, 77.6220, 4, "Silk Board Junction"),
            ("ELECTRONIC_CITY", 12.8456, 77.6603, 3, "Electronic City Main"),
            ("KORAMANGALA", 12.9351, 77.6245, 4, "Koramangala 5th Block"),
            ("INDIRANAGAR", 12.9784, 77.6408, 4, "Indiranagar 100ft Road"),
            ("WHITEFIELD", 12.9698, 77.7500, 3, "Whitefield Main Road"),
            ("BANASHANKARI", 12.9249, 77.5751, 4, "Banashankari 3rd Stage"),
            ("MARATHAHALLI", 12.9591, 77.6974, 4, "Marathahalli Bridge"),
            ("HSR_LAYOUT", 12.9082, 77.6476, 3, "HSR Layout 27th Main"),
            ("JP_NAGAR", 12.9096, 77.5853, 4, "JP Nagar 4th Phase"),
            ("JAYANAGAR", 12.9246, 77.5837, 4, "Jayanagar 4th Block"),
            ("BTM_LAYOUT", 12.9165, 77.6101, 3, "BTM Layout 2nd Stage"),
            ("RICHMOND_CIRCLE", 12.9591, 77.5857, 4, "Richmond Circle"),
            ("CUNNINGHAM_ROAD", 12.9762, 77.5993, 3, "Cunningham Road Junction"),
            ("BRIGADE_ROAD", 12.9716, 77.6099, 2, "Brigade Road Cross"),
            ("COMMERCIAL_ST", 12.9833, 77.6097, 3, "Commercial Street Junction"),
            ("SHIVAJINAGAR", 12.9833, 77.6011, 4, "Shivajinagar Bus Stand"),
            ("MALLESHWARAM", 13.0067, 77.5667, 4, "Malleshwaram 18th Cross"),
            ("RAJAJINAGAR", 12.9991, 77.5554, 3, "Rajajinagar 3rd Block"),
            ("VIJAYANAGAR", 12.9634, 77.5331, 4, "Vijayanagar Metro"),
            ("YESHWANTPUR", 13.0284, 77.5544, 3, "Yeshwantpur Junction")
        ]
        
        # Insert intersections
        for int_id, lat, lon, signal_count, description in bangalore_intersections:
            cursor.execute("""
                INSERT INTO intersections 
                (intersection_id, latitude, longitude, signal_count, status, 
                 last_heartbeat_timestamp, agent_endpoint, created_at)
                VALUES (?, ?, ?, ?, 'active', ?, ?, ?)
            """, (
                int_id, lat, lon, signal_count,
                datetime.now().isoformat(),
                f"http://intersection-{int_id.lower()}.local:8080",
                datetime.now().isoformat()
            ))
        
        # Insert signals for each intersection
        directions = ["North", "South", "East", "West"]
        traffic_densities = ["low", "medium", "high"]
        phases = ["red", "green", "yellow"]
        
        for int_id, lat, lon, signal_count, description in bangalore_intersections:
            for i in range(signal_count):
                signal_id = f"{int_id}_{i+1}"
                direction = directions[i % len(directions)]
                
                # Assign realistic traffic densities based on intersection
                if int_id in ["SILK_BOARD", "ELECTRONIC_CITY", "MARATHAHALLI"]:
                    density = "high"  # Always congested
                elif int_id in ["BRIGADE_ROAD", "COMMERCIAL_ST"]:
                    density = "medium"  # Moderate traffic
                else:
                    density = traffic_densities[i % len(traffic_densities)]
                
                # Current phase - mostly red, some green
                current_phase = "green" if i == 0 else "red"
                remaining = 30 if current_phase == "green" else 0
                
                cursor.execute("""
                    INSERT INTO signals 
                    (signal_id, intersection_id, direction, current_phase, 
                     phase_remaining_seconds, traffic_density, hardware_status, last_updated)
                    VALUES (?, ?, ?, ?, ?, ?, 'operational', ?)
                """, (
                    signal_id, int_id, direction, current_phase, 
                    remaining, density, datetime.now().isoformat()
                ))
        
        self.connection.commit()
        
        # Print summary
        cursor.execute("SELECT COUNT(*) FROM intersections")
        intersection_count = cursor.fetchone()[0]
        cursor.execute("SELECT COUNT(*) FROM signals")
        signal_count = cursor.fetchone()[0]
        
        print(f"Database initialized with {intersection_count} Bangalore intersections and {signal_count} signals")
    
    @contextmanager
    def get_cursor(self):
        """Thread-safe cursor context manager"""
        with self.lock:
            cursor = self.connection.cursor()
            try:
                yield cursor
                self.connection.commit()
            except Exception:
                self.connection.rollback()
                raise
            finally:
                cursor.close()
    
    # Intersection operations
    def get_intersection(self, intersection_id: str) -> Optional[Dict]:
        """Get intersection by ID"""
        with self.get_cursor() as cursor:
            cursor.execute("""
                SELECT intersection_id, latitude, longitude, signal_count, status,
                       last_heartbeat_timestamp, agent_endpoint, created_at, updated_at
                FROM intersections WHERE intersection_id = ?
            """, (intersection_id,))
            
            row = cursor.fetchone()
            if row:
                return {
                    "intersection_id": row[0],
                    "latitude": row[1],
                    "longitude": row[2],
                    "signal_count": row[3],
                    "status": row[4],
                    "last_heartbeat_timestamp": row[5],
                    "agent_endpoint": row[6],
                    "created_at": row[7],
                    "updated_at": row[8]
                }
        return None
    
    def get_all_intersections(self, status: str = None) -> List[Dict]:
        """Get all intersections, optionally filtered by status"""
        with self.get_cursor() as cursor:
            if status:
                cursor.execute("""
                    SELECT intersection_id, latitude, longitude, signal_count, status,
                           last_heartbeat_timestamp, agent_endpoint, created_at, updated_at
                    FROM intersections WHERE status = ?
                """, (status,))
            else:
                cursor.execute("""
                    SELECT intersection_id, latitude, longitude, signal_count, status,
                           last_heartbeat_timestamp, agent_endpoint, created_at, updated_at
                    FROM intersections
                """)
            
            return [
                {
                    "intersection_id": row[0],
                    "latitude": row[1], 
                    "longitude": row[2],
                    "signal_count": row[3],
                    "status": row[4],
                    "last_heartbeat_timestamp": row[5],
                    "agent_endpoint": row[6],
                    "created_at": row[7],
                    "updated_at": row[8]
                }
                for row in cursor.fetchall()
            ]
    
    def update_intersection_heartbeat(self, intersection_id: str, status: str = "active"):
        """Update intersection heartbeat timestamp"""
        with self.get_cursor() as cursor:
            cursor.execute("""
                UPDATE intersections 
                SET last_heartbeat_timestamp = ?, status = ?, updated_at = ?
                WHERE intersection_id = ?
            """, (datetime.now().isoformat(), status, datetime.now().isoformat(), intersection_id))
    
    # Signal operations
    def get_intersection_signals(self, intersection_id: str) -> List[Dict]:
        """Get all signals for an intersection"""
        with self.get_cursor() as cursor:
            cursor.execute("""
                SELECT signal_id, intersection_id, direction, current_phase,
                       phase_remaining_seconds, traffic_density, hardware_status, last_updated
                FROM signals WHERE intersection_id = ?
            """, (intersection_id,))
            
            return [
                {
                    "signal_id": row[0],
                    "intersection_id": row[1],
                    "direction": row[2],
                    "current_phase": row[3],
                    "phase_remaining_seconds": row[4],
                    "traffic_density": row[5],
                    "hardware_status": row[6],
                    "last_updated": row[7]
                }
                for row in cursor.fetchall()
            ]
    
    def update_signal_state(self, signal_id: str, phase: str, remaining_seconds: int):
        """Update signal state"""
        with self.get_cursor() as cursor:
            cursor.execute("""
                UPDATE signals 
                SET current_phase = ?, phase_remaining_seconds = ?, last_updated = ?
                WHERE signal_id = ?
            """, (phase, remaining_seconds, datetime.now().isoformat(), signal_id))
    
    def update_signal_traffic_density(self, signal_id: str, density: str):
        """Update signal traffic density"""
        with self.get_cursor() as cursor:
            cursor.execute("""
                UPDATE signals 
                SET traffic_density = ?, last_updated = ?
                WHERE signal_id = ?
            """, (density, datetime.now().isoformat(), signal_id))
    
    # Ambulance ride operations
    def create_ambulance_ride(self, ride: AmbulanceRide) -> bool:
        """Create new ambulance ride"""
        try:
            with self.get_cursor() as cursor:
                cursor.execute("""
                    INSERT INTO ambulance_rides
                    (ride_id, ambulance_id, source_lat, source_lon, destination_lat, destination_lon,
                     intersection_list, current_intersection_index, upcoming_intersection,
                     ambulance_lane_signal, upcoming_intersection_plan, last_location_lat,
                     last_location_lon, last_location_timestamp, last_eta_seconds,
                     status, priority, created_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """, (
                    ride.ride_id, ride.ambulance_id,
                    ride.source_location.latitude, ride.source_location.longitude,
                    ride.destination_location.latitude, ride.destination_location.longitude,
                    json.dumps(ride.intersection_list), ride.current_intersection_index,
                    ride.upcoming_intersection, ride.ambulance_lane_signal,
                    json.dumps(ride.upcoming_intersection_plan.to_dict()) if ride.upcoming_intersection_plan else None,
                    ride.last_location.latitude if ride.last_location else None,
                    ride.last_location.longitude if ride.last_location else None,
                    ride.last_location_timestamp.isoformat() if ride.last_location_timestamp else None,
                    ride.last_eta_seconds, ride.status.value, ride.priority.value,
                    ride.created_at.isoformat()
                ))
            return True
        except Exception as e:
            print(f"Error creating ambulance ride: {e}")
            return False
    
    def get_ambulance_ride(self, ride_id: str) -> Optional[Dict]:
        """Get ambulance ride by ID"""
        with self.get_cursor() as cursor:
            cursor.execute("""
                SELECT * FROM ambulance_rides WHERE ride_id = ?
            """, (ride_id,))
            
            row = cursor.fetchone()
            if row:
                return {
                    "ride_id": row[0],
                    "ambulance_id": row[1],
                    "source_lat": row[2],
                    "source_lon": row[3],
                    "destination_lat": row[4],
                    "destination_lon": row[5],
                    "intersection_list": json.loads(row[6]),
                    "current_intersection_index": row[7],
                    "upcoming_intersection": row[8],
                    "ambulance_lane_signal": row[9],
                    "upcoming_intersection_plan": json.loads(row[10]) if row[10] else None,
                    "last_location_lat": row[11],
                    "last_location_lon": row[12],
                    "last_location_timestamp": row[13],
                    "last_eta_seconds": row[14],
                    "status": row[15],
                    "priority": row[16],
                    "created_at": row[17],
                    "completed_at": row[18]
                }
        return None
    
    def get_active_rides(self) -> List[Dict]:
        """Get all active ambulance rides"""
        with self.get_cursor() as cursor:
            cursor.execute("""
                SELECT * FROM ambulance_rides WHERE status = 'active'
            """)
            
            return [
                {
                    "ride_id": row[0],
                    "ambulance_id": row[1],
                    "source_lat": row[2],
                    "source_lon": row[3],
                    "destination_lat": row[4],
                    "destination_lon": row[5],
                    "intersection_list": json.loads(row[6]),
                    "current_intersection_index": row[7],
                    "upcoming_intersection": row[8],
                    "ambulance_lane_signal": row[9],
                    "upcoming_intersection_plan": json.loads(row[10]) if row[10] else None,
                    "last_location_lat": row[11],
                    "last_location_lon": row[12],
                    "last_location_timestamp": row[13],
                    "last_eta_seconds": row[14],
                    "status": row[15],
                    "priority": row[16],
                    "created_at": row[17],
                    "completed_at": row[18]
                }
                for row in cursor.fetchall()
            ]
    
    def update_ambulance_location(self, ride_id: str, location: Location, 
                                eta_seconds: int = None, upcoming_intersection: str = None):
        """Update ambulance location and ETA"""
        with self.get_cursor() as cursor:
            cursor.execute("""
                UPDATE ambulance_rides 
                SET last_location_lat = ?, last_location_lon = ?, 
                    last_location_timestamp = ?, last_eta_seconds = ?,
                    upcoming_intersection = ?
                WHERE ride_id = ?
            """, (
                location.latitude, location.longitude,
                datetime.now().isoformat(), eta_seconds,
                upcoming_intersection, ride_id
            ))
    
    def update_ride_status(self, ride_id: str, status: str):
        """Update ride status"""
        with self.get_cursor() as cursor:
            completed_at = datetime.now().isoformat() if status == "completed" else None
            cursor.execute("""
                UPDATE ambulance_rides 
                SET status = ?, completed_at = ?
                WHERE ride_id = ?
            """, (status, completed_at, ride_id))
    
    def update_preemption_plan(self, ride_id: str, plan: Dict):
        """Update preemption plan for a ride"""
        with self.get_cursor() as cursor:
            cursor.execute("""
                UPDATE ambulance_rides 
                SET upcoming_intersection_plan = ?
                WHERE ride_id = ?
            """, (json.dumps(plan), ride_id))
    
    # Event logging
    def log_ride_event(self, ride_id: str, event_type: str, 
                      intersection_id: str = None, event_data: Dict = None):
        """Log a ride event"""
        with self.get_cursor() as cursor:
            cursor.execute("""
                INSERT INTO ride_events 
                (ride_id, event_type, intersection_id, event_data, timestamp)
                VALUES (?, ?, ?, ?, ?)
            """, (
                ride_id, event_type, intersection_id,
                json.dumps(event_data) if event_data else None,
                datetime.now().isoformat()
            ))
    
    def get_ride_events(self, ride_id: str = None) -> List[Dict]:
        """Get ride events, optionally for a specific ride"""
        with self.get_cursor() as cursor:
            if ride_id:
                cursor.execute("""
                    SELECT event_id, ride_id, event_type, intersection_id, event_data, timestamp
                    FROM ride_events WHERE ride_id = ?
                    ORDER BY timestamp
                """, (ride_id,))
            else:
                cursor.execute("""
                    SELECT event_id, ride_id, event_type, intersection_id, event_data, timestamp
                    FROM ride_events
                    ORDER BY timestamp DESC
                    LIMIT 100
                """)
            
            return [
                {
                    "event_id": row[0],
                    "ride_id": row[1],
                    "event_type": row[2],
                    "intersection_id": row[3],
                    "event_data": json.loads(row[4]) if row[4] else None,
                    "timestamp": row[5]
                }
                for row in cursor.fetchall()
            ]
    
    def get_database_summary(self) -> Dict:
        """Get summary of database contents"""
        with self.get_cursor() as cursor:
            cursor.execute("SELECT COUNT(*) FROM intersections")
            intersection_count = cursor.fetchone()[0]
            
            cursor.execute("SELECT COUNT(*) FROM signals")
            signal_count = cursor.fetchone()[0]
            
            cursor.execute("SELECT COUNT(*) FROM ambulance_rides")
            total_rides = cursor.fetchone()[0]
            
            cursor.execute("SELECT COUNT(*) FROM ambulance_rides WHERE status = 'active'")
            active_rides = cursor.fetchone()[0]
            
            cursor.execute("SELECT COUNT(*) FROM ride_events")
            event_count = cursor.fetchone()[0]
            
            cursor.execute("SELECT COUNT(*) FROM intersections WHERE status = 'active'")
            active_intersections = cursor.fetchone()[0]
            
            return {
                "intersections": {
                    "total": intersection_count,
                    "active": active_intersections
                },
                "signals": signal_count,
                "rides": {
                    "total": total_rides,
                    "active": active_rides
                },
                "events": event_count
            }


# Global database instance
_db_instance = None
_db_lock = threading.Lock()


def get_database() -> InMemoryDatabase:
    """Get singleton database instance"""
    global _db_instance
    if _db_instance is None:
        with _db_lock:
            if _db_instance is None:
                _db_instance = InMemoryDatabase()
    return _db_instance