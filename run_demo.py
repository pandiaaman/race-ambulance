#!/usr/bin/env python3

# Add the current directory to Python path for imports
import sys
import os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

# Import and run the demo
from demo import main

if __name__ == "__main__":
    main()