import asyncio
import json
import websockets
from typing import Dict, Any
import logging

# Test client for the AI Receptionist
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

class AIReceptionistTester:
    def __init__(self, server_url: str = "ws://localhost:8000"):
        self.server_url = server_url
        self.test_scenarios = [
            {
                "name": "New Client Inquiry",
                "messages": [
                    "Hi, I need help with a divorce case",
                    "I'm John Smith, my number is 555-1234",
                    "When can I speak to a family law attorney?",
                    "Yes, next Tuesday at 2 PM works for me"
                ]
            },
            {
                "name": "Emergency Legal Matter",
                "messages": [
                    "I need urgent help! I was just arrested",
                    "I need a criminal defense attorney immediately",
                    "Can someone call me back within an hour?",
                    "My name is Sarah Johnson, 555-5678"
                ]
            },
            {
                "name": "General Information Request",
                "messages": [
                    "What are your office hours?",
                    "Do you handle personal injury cases?",
                    "What's your address?",
                    "Thank you, that's all I needed"
                ]
            }
        ]
    
    async def test_websocket_connection(self, call_sid: str = "test_call_123"):
        """Test WebSocket connection to the AI receptionist"""
        uri = f"{self.server_url}/stream/{call_sid}"
        
        try:
            async with websockets.connect(uri) as websocket:
                logger.info(f"✅ Connected to WebSocket: {uri}")
                
                # Test each scenario
                for scenario in self.test_scenarios:
                    logger.info(f"\n🧪 Testing scenario: {scenario['name']}")
                    
                    for message in scenario['messages']:
                        # Simulate sending audio data (in real app, this would be actual audio)
                        test_audio_data = f"TEST_AUDIO:{message}".encode()
                        
                        await websocket.send(test_audio_data)
                        logger.info(f"📤 Sent: {message}")
                        
                        # Wait for response
                        try:
                            response = await asyncio.wait_for(websocket.recv(), timeout=10.0)
                            logger.info(f"📥 Received: {response}")
                        except asyncio.TimeoutError:
                            logger.warning("⏰ Timeout waiting for response")
                        
                        # Small delay between messages
                        await asyncio.sleep(1)
                
                logger.info("\n✅ All test scenarios completed!")
                
        except websockets.exceptions.ConnectionRefused:
            logger.error("❌ Could not connect to WebSocket. Is the server running?")
        except Exception as e:
            logger.error(f"❌ Error during testing: {e}")
    
    async def test_health_endpoint(self):
        """Test the health check endpoint"""
        import httpx
        
        try:
            async with httpx.AsyncClient() as client:
                response = await client.get(f"{self.server_url.replace('ws://', 'http://')}/health")
                
                if response.status_code == 200:
                    data = response.json()
                    logger.info("✅ Health check passed!")
                    logger.info(f"📊 Active sessions: {data.get('active_sessions', 0)}")
                    logger.info(f"🔧 Services status: {data.get('services', {})}")
                else:
                    logger.error(f"❌ Health check failed: {response.status_code}")
                    
        except Exception as e:
            logger.error(f"❌ Health check error: {e}")

async def main():
    """Main test function"""
    tester = AIReceptionistTester()
    
    print("🤖 AI Receptionist Tester")
    print("=" * 50)
    
    # Test health endpoint first
    print("\n1. Testing health endpoint...")
    await tester.test_health_endpoint()
    
    # Test WebSocket connection
    print("\n2. Testing WebSocket connection...")
    await tester.test_websocket_connection()
    
    print("\n🎉 Testing complete!")

if __name__ == "__main__":
    asyncio.run(main())
