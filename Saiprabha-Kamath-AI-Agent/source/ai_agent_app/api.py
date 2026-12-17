from typing import Dict, Any
from .ai_engine import AIEngine


class API:
    """API layer that exposes the AI agent functionality"""
    
    def __init__(self):
        self.ai_engine = AIEngine()
    
    def handle_request(self, request: str) -> Dict[str, Any]:
        """Handle API request"""
        return self.ai_engine.process_request(request)
