import requests
import logging
from typing import Dict, Optional, List
import json

logger = logging.getLogger(__name__)

class MetaAPI:
    """Utility class for Meta WhatsApp Business API operations"""
    
    def __init__(self, access_token: str, phone_number_id: str):
        self.access_token = access_token
        self.phone_number_id = phone_number_id
        self.base_url = f"https://graph.facebook.com/v18.0/{phone_number_id}"
        
    def send_text_message(self, to_number: str, message: str) -> Optional[Dict]:
        """Send a text message"""
        return self._send_message({
            'messaging_product': 'whatsapp',
            'to': to_number,
            'type': 'text',
            'text': {'body': message}
        })
    
    def send_template_message(self, to_number: str, template_name: str, language_code: str = "en_US", components: List = None) -> Optional[Dict]:
        """Send a template message"""
        payload = {
            'messaging_product': 'whatsapp',
            'to': to_number,
            'type': 'template',
            'template': {
                'name': template_name,
                'language': {
                    'code': language_code
                }
            }
        }
        
        if components:
            payload['template']['components'] = components
            
        return self._send_message(payload)
    
    def send_interactive_message(self, to_number: str, header_text: str, body_text: str, buttons: List[Dict]) -> Optional[Dict]:
        """Send an interactive message with buttons"""
        payload = {
            'messaging_product': 'whatsapp',
            'to': to_number,
            'type': 'interactive',
            'interactive': {
                'type': 'button',
                'header': {
                    'type': 'text',
                    'text': header_text
                },
                'body': {
                    'text': body_text
                },
                'action': {
                    'buttons': buttons
                }
            }
        }
        
        return self._send_message(payload)
    
    def send_list_message(self, to_number: str, header_text: str, body_text: str, sections: List[Dict]) -> Optional[Dict]:
        """Send a list message"""
        payload = {
            'messaging_product': 'whatsapp',
            'to': to_number,
            'type': 'interactive',
            'interactive': {
                'type': 'list',
                'header': {
                    'type': 'text',
                    'text': header_text
                },
                'body': {
                    'text': body_text
                },
                'action': {
                    'button': 'Choose an option',
                    'sections': sections
                }
            }
        }
        
        return self._send_message(payload)
    
    def mark_message_as_read(self, message_id: str) -> Optional[Dict]:
        """Mark a message as read"""
        payload = {
            'messaging_product': 'whatsapp',
            'status': 'read',
            'message_id': message_id
        }
        
        return self._send_message(payload)
    
    def get_media_url(self, media_id: str) -> Optional[str]:
        """Get media URL from media ID"""
        try:
            url = f"{self.base_url}/media/{media_id}"
            headers = {'Authorization': f'Bearer {self.access_token}'}
            
            response = requests.get(url, headers=headers)
            response.raise_for_status()
            
            data = response.json()
            return data.get('url')
            
        except requests.exceptions.RequestException as e:
            logger.error(f"Error getting media URL: {str(e)}")
            return None
    
    def download_media(self, media_id: str, file_path: str) -> bool:
        """Download media file"""
        try:
            media_url = self.get_media_url(media_id)
            if not media_url:
                return False
            
            headers = {'Authorization': f'Bearer {self.access_token}'}
            response = requests.get(media_url, headers=headers)
            response.raise_for_status()
            
            with open(file_path, 'wb') as f:
                f.write(response.content)
            
            logger.info(f"Media downloaded to {file_path}")
            return True
            
        except Exception as e:
            logger.error(f"Error downloading media: {str(e)}")
            return False
    
    def _send_message(self, payload: Dict) -> Optional[Dict]:
        """Internal method to send messages"""
        try:
            headers = {
                'Authorization': f'Bearer {self.access_token}',
                'Content-Type': 'application/json'
            }
            
            url = f"{self.base_url}/messages"
            response = requests.post(url, headers=headers, json=payload)
            response.raise_for_status()
            
            result = response.json()
            logger.info(f"Message sent successfully: {result.get('messages', [{}])[0].get('id', 'unknown')}")
            return result
            
        except requests.exceptions.RequestException as e:
            logger.error(f"Error sending message: {str(e)}")
            if hasattr(e, 'response') and e.response is not None:
                logger.error(f"Response content: {e.response.text}")
            return None
    
    def get_phone_number_info(self) -> Optional[Dict]:
        """Get information about the phone number"""
        try:
            url = f"{self.base_url}"
            headers = {'Authorization': f'Bearer {self.access_token}'}
            
            response = requests.get(url, headers=headers)
            response.raise_for_status()
            
            return response.json()
            
        except requests.exceptions.RequestException as e:
            logger.error(f"Error getting phone number info: {str(e)}")
            return None 