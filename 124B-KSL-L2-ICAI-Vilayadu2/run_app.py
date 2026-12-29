"""Start the Funds Utilisation Certificate desktop app:  python run_app.py"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from fuc_app.ui import main

if __name__ == "__main__":
    main()
