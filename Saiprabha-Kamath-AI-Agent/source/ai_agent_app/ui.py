from typing import Dict, Any
from .api import API


class UserInterface:
    """Simple command-line user interface"""
    
    def __init__(self):
        self.api = API()
    
    def run(self):
        """Run the user interface"""
        print("Welcome to the Autonomous AI Agent!")
        print("Available commands:")
        print("- check calendar")
        print("- create event")
        print("- draft email")
        print("- send email")
        print("- quit")
        
        while True:
            command = input("\nEnter command: ").strip()
            
            if command.lower() == "quit":
                print("Goodbye!")
                break
            
            result = self.api.handle_request(command)
            print(f"\nResponse: {result}")
