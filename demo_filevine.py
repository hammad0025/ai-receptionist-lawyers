#!/usr/bin/env python3
"""
FileVine Integration Demo Script
Shows how to test the FileVine integration with the AI receptionist
"""

import asyncio
import os
from dotenv import load_dotenv
from filevine_integration import FileVineIntegration

# Load environment variables
load_dotenv()

async def demo_filevine_integration():
    """Demo the FileVine integration functionality"""
    
    # Check if FileVine API token is configured
    api_token = os.getenv("FILEVINE_API_TOKEN")
    base_url = os.getenv("FILEVINE_BASE_URL", "https://api.filevineapp.com")
    user_id = os.getenv("FILEVINE_USER_ID")
    org_id = os.getenv("FILEVINE_ORG_ID")
    
    if not api_token:
        print("❌ FILEVINE_API_TOKEN not found in environment variables")
        print("Please add your FileVine API token to the .env file")
        return
    
    print("🚀 Starting FileVine Integration Demo")
    print("=" * 50)
    
    # Initialize FileVine integration
    filevine = FileVineIntegration(api_token, base_url, user_id, org_id)
    
    # Demo 1: New Client Intake
    print("\n📋 Demo 1: New Client Intake")
    print("-" * 30)
    
    new_client_data = {
        "caller_name": "John Smith",
        "caller_phone": "+1-555-123-4567",
        "caller_email": "john.smith@email.com",
        "case_type": "personal_injury",
        "description": "Car accident on Highway 101, rear-ended by truck",
        "urgency": "high"
    }
    
    print(f"Processing new client: {new_client_data['caller_name']}")
    result = await filevine.process_new_lead(new_client_data)
    
    if result:
        print(f"✅ Successfully created FileVine project:")
        print(f"   Project ID: {result.get('project_id')}")
        print(f"   Project Name: {result.get('project_name')}")
        print(f"   FileVine URL: {result.get('filevine_url')}")
        
        project_id = result.get('project_id')
        
        # Demo 2: Case Status Inquiry
        print(f"\n📊 Demo 2: Case Status Inquiry")
        print("-" * 30)
        
        status_response = await filevine.handle_case_inquiry(project_id, "What's the status of my case?")
        print(f"Case Status Response: {status_response}")
        
        # Demo 3: Update Case Status
        print(f"\n📝 Demo 3: Update Case Status")
        print("-" * 30)
        
        update_success = await filevine.update_case_status(
            project_id, 
            "In Review", 
            "Client intake completed via AI receptionist"
        )
        
        if update_success:
            print("✅ Case status updated successfully")
        else:
            print("❌ Failed to update case status")
        
        # Demo 4: Schedule Appointment
        print(f"\n📅 Demo 4: Schedule Appointment")
        print("-" * 30)
        
        appointment_data = {
            "title": "Initial Consultation - John Smith",
            "start_time": "2024-01-15T10:00:00Z",
            "end_time": "2024-01-15T11:00:00Z",
            "description": "Initial consultation for personal injury case",
            "attendees": ["john.smith@email.com", "attorney@lawfirm.com"]
        }
        
        appointment_success = await filevine.schedule_appointment(project_id, appointment_data)
        
        if appointment_success:
            print("✅ Appointment scheduled successfully")
        else:
            print("❌ Failed to schedule appointment")
    
    else:
        print("❌ Failed to create FileVine project")
        print("Check your API token and FileVine configuration")
    
    print("\n🎉 Demo completed!")
    print("\nTo use this with your AI receptionist:")
    print("1. Add your FileVine API token to the .env file")
    print("2. Restart the AI receptionist server")
    print("3. The system will automatically create FileVine projects for new clients")

if __name__ == "__main__":
    asyncio.run(demo_filevine_integration())
