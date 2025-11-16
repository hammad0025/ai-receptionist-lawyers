"""
FileVine Integration Module for AI Receptionist
Handles client intake, case management, and calendar integration
"""

import httpx
import json
from typing import Dict, List, Optional, Any
from datetime import datetime
import logging

logger = logging.getLogger(__name__)

class FileVineClient:
    """FileVine API client for AI receptionist integration"""
    
    def __init__(self, api_token: str, base_url: str = "https://api.filevineapp.com", user_id: str = None, org_id: str = None):
        self.api_token = api_token
        self.base_url = base_url
        self.user_id = user_id
        self.org_id = org_id
        self.jwt_token = None
        self.headers = {
            "Content-Type": "application/json",
            "Accept": "application/json",
            "x-fv-application": "AI Receptionist",
            "x-fv-clientip": "127.0.0.1"
        }
        
        # Add required FileVine headers if available
        if user_id:
            self.headers["x-fv-userid"] = str(user_id)
        if org_id:
            self.headers["x-fv-orgid"] = str(org_id)
        
        # Add session ID (required by FileVine)
        self.headers["x-fv-sessionid"] = "ai-receptionist-session"
    
    async def get_jwt_token(self) -> Optional[str]:
        """Get JWT token from FileVine using API key"""
        try:
            # Try different authentication endpoints
            auth_endpoints = [
                f"{self.base_url}/fv-app/v2/auth/token",
                f"{self.base_url}/fv-app/v2/auth/login",
                f"https://injurytrialattorneys.api.filevineapp.com/fv-app/v2/auth/token",
                f"https://injurytrialattorneys.api.filevineapp.com/fv-app/v2/auth/login"
            ]
            
            for endpoint in auth_endpoints:
                auth_headers = {
                    "Content-Type": "application/json",
                    "Accept": "application/json",
                    "x-fv-apikey": self.api_token,
                    "x-fv-userid": str(self.user_id) if self.user_id else "13077",
                    "x-fv-orgid": str(self.org_id) if self.org_id else "663",
                    "x-fv-sessionid": "ai-receptionist-session"
                }
                
                print(f"DEBUG: Trying auth endpoint: {endpoint}")
                
                async with httpx.AsyncClient() as client:
                    response = await client.post(
                        endpoint,
                        headers=auth_headers,
                        json={"apiKey": self.api_token},
                        timeout=30.0
                    )
                    
                    print(f"DEBUG: Auth response: {response.status_code} - {response.text}")
                    
                    if response.status_code == 200:
                        data = response.json()
                        self.jwt_token = data.get("token") or data.get("access_token")
                        if self.jwt_token:
                            logger.info("Successfully obtained JWT token from FileVine")
                            return self.jwt_token
                    
            logger.error("Failed to get JWT token from any endpoint")
            return None
                    
        except Exception as e:
            logger.error(f"Error getting JWT token: {str(e)}")
            return None
    
    async def create_client_intake(self, client_data: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """
        Create a new client intake/project in FileVine
        
        Args:
            client_data: Dictionary containing client information
                - name: Client name
                - phone: Phone number
                - email: Email address
                - case_type: Type of legal case
                - description: Case description
                - urgency: Urgency level (low, medium, high)
        
        Returns:
            FileVine project data or None if failed
        """
        try:
            # Get JWT token if we don't have one
            if not self.jwt_token:
                jwt_token = await self.get_jwt_token()
                if not jwt_token:
                    logger.error("Failed to obtain JWT token from FileVine")
                    return None
                self.headers["Authorization"] = f"Bearer {jwt_token}"
            # Map case types to FileVine project types
            case_type_mapping = {
                "personal_injury": "Personal Injury",
                "family_law": "Family Law",
                "criminal_defense": "Criminal Defense",
                "business_law": "Business Law",
                "real_estate": "Real Estate",
                "employment": "Employment Law",
                "other": "General Legal"
            }
            
            project_data = {
                "projectTypeId": self._get_project_type_id(case_type_mapping.get(client_data.get("case_type", "other"))),
                "name": f"{client_data.get('name', 'Unknown')} - {client_data.get('case_type', 'Legal Matter')}",
                "description": client_data.get("description", "AI Receptionist Intake"),
                "clientName": client_data.get("name", ""),
                "clientPhone": client_data.get("phone", ""),
                "clientEmail": client_data.get("email", ""),
                "urgency": client_data.get("urgency", "medium"),
                "intakeDate": datetime.now().isoformat(),
                "source": "AI Receptionist",
                "status": "New Intake"
            }
            
            # Use the organization-specific FileVine API endpoint
            api_url = f"https://injurytrialattorneys.api.filevineapp.com/fv-app/v2/projects"
            
            # Debug: Print headers being sent
            print(f"DEBUG: Headers being sent: {self.headers}")
            print(f"DEBUG: Request URL: {api_url}")
            print(f"DEBUG: Project data: {project_data}")
            
            async with httpx.AsyncClient() as client:
                response = await client.post(
                    api_url,
                    headers=self.headers,
                    json=project_data,
                    timeout=30.0
                )
                
                if response.status_code == 201:
                    logger.info(f"Successfully created FileVine project for {client_data.get('name')}")
                    return response.json()
                else:
                    logger.error(f"Failed to create FileVine project: {response.status_code} - {response.text}")
                    return None
                    
        except Exception as e:
            logger.error(f"Error creating FileVine client intake: {str(e)}")
            return None
    
    async def update_case_status(self, project_id: str, status: str, notes: str = "") -> bool:
        """
        Update case status in FileVine
        
        Args:
            project_id: FileVine project ID
            status: New status
            notes: Optional notes about the update
        
        Returns:
            True if successful, False otherwise
        """
        try:
            update_data = {
                "status": status,
                "notes": notes,
                "lastUpdated": datetime.now().isoformat()
            }
            
            async with httpx.AsyncClient() as client:
                response = await client.patch(
                    f"{self.base_url}/projects/{project_id}",
                    headers=self.headers,
                    json=update_data,
                    timeout=30.0
                )
                
                if response.status_code == 200:
                    logger.info(f"Successfully updated FileVine project {project_id} status to {status}")
                    return True
                else:
                    logger.error(f"Failed to update FileVine project: {response.status_code} - {response.text}")
                    return False
                    
        except Exception as e:
            logger.error(f"Error updating FileVine case status: {str(e)}")
            return False
    
    async def schedule_appointment(self, project_id: str, appointment_data: Dict[str, Any]) -> bool:
        """
        Schedule an appointment in FileVine calendar
        
        Args:
            project_id: FileVine project ID
            appointment_data: Dictionary containing appointment details
                - title: Appointment title
                - start_time: Start datetime
                - end_time: End datetime
                - description: Appointment description
                - attendees: List of attendee emails
        
        Returns:
            True if successful, False otherwise
        """
        try:
            calendar_data = {
                "projectId": project_id,
                "title": appointment_data.get("title", "Client Meeting"),
                "startTime": appointment_data.get("start_time"),
                "endTime": appointment_data.get("end_time"),
                "description": appointment_data.get("description", ""),
                "attendees": appointment_data.get("attendees", []),
                "createdBy": "AI Receptionist"
            }
            
            async with httpx.AsyncClient() as client:
                response = await client.post(
                    f"{self.base_url}/calendar/events",
                    headers=self.headers,
                    json=calendar_data,
                    timeout=30.0
                )
                
                if response.status_code == 201:
                    logger.info(f"Successfully scheduled appointment for project {project_id}")
                    return True
                else:
                    logger.error(f"Failed to schedule appointment: {response.status_code} - {response.text}")
                    return False
                    
        except Exception as e:
            logger.error(f"Error scheduling FileVine appointment: {str(e)}")
            return False
    
    async def get_case_status(self, project_id: str) -> Optional[Dict[str, Any]]:
        """
        Get current case status from FileVine
        
        Args:
            project_id: FileVine project ID
        
        Returns:
            Case status data or None if failed
        """
        try:
            async with httpx.AsyncClient() as client:
                response = await client.get(
                    f"{self.base_url}/projects/{project_id}",
                    headers=self.headers,
                    timeout=30.0
                )
                
                if response.status_code == 200:
                    return response.json()
                else:
                    logger.error(f"Failed to get FileVine project: {response.status_code} - {response.text}")
                    return None
                    
        except Exception as e:
            logger.error(f"Error getting FileVine case status: {str(e)}")
            return None
    
    def _get_project_type_id(self, case_type: str) -> str:
        """
        Map case type to FileVine project type ID
        This would need to be configured based on the firm's FileVine setup
        """
        # These are example IDs - would need to be configured per firm
        project_type_mapping = {
            "Personal Injury": "proj_type_001",
            "Family Law": "proj_type_002", 
            "Criminal Defense": "proj_type_003",
            "Business Law": "proj_type_004",
            "Real Estate": "proj_type_005",
            "Employment Law": "proj_type_006",
            "General Legal": "proj_type_007"
        }
        
        return project_type_mapping.get(case_type, "proj_type_007")

class FileVineIntegration:
    """Main integration class for AI receptionist with FileVine"""
    
    def __init__(self, api_token: str, base_url: str = "https://api.filevine.io/v2", user_id: str = None, org_id: str = None):
        self.client = FileVineClient(api_token, base_url, user_id, org_id)
    
    async def process_new_lead(self, call_data: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """
        Process a new lead from AI receptionist call
        
        Args:
            call_data: Dictionary containing call information
                - caller_name: Name from caller
                - caller_phone: Phone number
                - case_type: Type of case discussed
                - description: Case description
                - urgency: Urgency level
        
        Returns:
            FileVine project data or None if failed
        """
        try:
            # Extract client information from call
            client_data = {
                "name": call_data.get("caller_name", "Unknown"),
                "phone": call_data.get("caller_phone", ""),
                "email": call_data.get("caller_email", ""),
                "case_type": call_data.get("case_type", "other"),
                "description": call_data.get("description", "AI Receptionist Intake"),
                "urgency": call_data.get("urgency", "medium")
            }
            
            # Create client intake in FileVine
            project = await self.client.create_client_intake(client_data)
            
            if project:
                logger.info(f"Successfully processed new lead: {client_data['name']}")
                return {
                    "project_id": project.get("id"),
                    "project_name": project.get("name"),
                    "status": "created",
                    "filevine_url": f"https://app.filevine.io/projects/{project.get('id')}"
                }
            else:
                logger.error("Failed to create FileVine project for new lead")
                return None
                
        except Exception as e:
            logger.error(f"Error processing new lead: {str(e)}")
            return None
    
    async def handle_case_inquiry(self, project_id: str, inquiry: str) -> str:
        """
        Handle case status inquiry from existing client
        
        Args:
            project_id: FileVine project ID
            inquiry: Client's inquiry about their case
        
        Returns:
            Response message for the client
        """
        try:
            # Get current case status
            case_data = await self.client.get_case_status(project_id)
            
            if case_data:
                status = case_data.get("status", "Unknown")
                last_update = case_data.get("lastUpdated", "Unknown")
                
                response = f"Your case status is currently: {status}. "
                response += f"Last updated: {last_update}. "
                response += "Would you like to schedule a consultation to discuss this further?"
                
                return response
            else:
                return "I'm sorry, I couldn't retrieve your case information at this time. Please contact our office directly for assistance."
                
        except Exception as e:
            logger.error(f"Error handling case inquiry: {str(e)}")
            return "I'm sorry, I'm having trouble accessing your case information. Please contact our office directly."
    
    async def schedule_consultation(self, project_id: str, preferred_times: List[str]) -> str:
        """
        Schedule a consultation for existing client
        
        Args:
            project_id: FileVine project ID
            preferred_times: List of preferred appointment times
        
        Returns:
            Confirmation message
        """
        try:
            # This would integrate with calendar system
            # For now, return a confirmation message
            return f"I've noted your preferred times: {', '.join(preferred_times)}. Our office will contact you to confirm your consultation appointment."
            
        except Exception as e:
            logger.error(f"Error scheduling consultation: {str(e)}")
            return "I'm sorry, I'm having trouble scheduling your consultation. Please contact our office directly."
