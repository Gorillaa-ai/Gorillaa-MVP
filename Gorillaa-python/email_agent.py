import os
import logging
import asyncio
from typing import List, Dict, Any
from openai import OpenAI
from agents import Agent, function_tool, Runner
from sendgrid import SendGridAPIClient
from sendgrid.helpers.mail import Mail, From, To, Subject, HtmlContent
from models import db, Campaign, Contact, EmailTemplate, ContactList, UserSettings
from datetime import datetime


class SendGridTool:
    """Tool for sending emails via SendGrid API"""

    def __init__(self, api_key: str):
        self.sg = SendGridAPIClient(api_key=api_key)

    def send_email(self, from_email: str, to_email: str, subject: str,
                   html_content: str) -> Dict[str, Any]:
        """Send a single email via SendGrid"""
        try:
            message = Mail(
                from_email=From(from_email,
                                "Gorillaa Support"),  # ✅ fixed sender name
                to_emails=To(to_email),
                subject=Subject(subject),
                html_content=HtmlContent(html_content))
            response = self.sg.send(message)
            return {'success': True, 'status_code': response.status_code}
        except Exception as e:
            logging.error(f"SendGrid error: {e}", exc_info=True)
            return {'success': False, 'error': str(e)}

    def send_bulk_emails(self, from_email: str, contacts: List[Dict],
                         subject: str, html_content: str) -> Dict[str, Any]:
        """Send emails to multiple contacts"""
        results, sent_count = [], 0

        for contact in contacts:
            personalized_content = (html_content.replace(
                '{{first_name}}',
                contact.get('first_name',
                            '')).replace('{{last_name}}',
                                         contact.get('last_name', '')).replace(
                                             '{{email}}',
                                             contact.get('email', '')))

            result = self.send_email(from_email, contact['email'], subject,
                                     personalized_content)
            results.append({'email': contact['email'], 'result': result})
            if result['success']:
                sent_count += 1

        return {
            'success': True,
            'sent_count': sent_count,
            'total_contacts': len(contacts),
            'results': results
        }


class EmailCampaignAgent:
    """AI Agent for managing email campaigns using OpenAI Agent SDK"""

    FIXED_SENDER = "support@gorillaa.ai"

    def __init__(self, user_id: str):
        self.user_id = user_id
        self.sendgrid_tool = None
        self.agent = None
        self.runner = Runner()  # ✅ reuse runner
        self.conversation_history = []
        self.user_preferences = {}  # ✅ contextual memory for templates/lists
        self._initialize_agent()

    def _initialize_agent(self):
        """Initialize the OpenAI Agent and tools"""
        settings = UserSettings.query.filter_by(user_id=self.user_id).first()
        if not settings or not settings.openai_api_key:
            raise ValueError("OpenAI API key not configured")

        sendgrid_api_key = os.environ.get('SENDGRID_API_KEY')
        if not sendgrid_api_key:
            raise ValueError("SendGrid API key not configured")

        self.sendgrid_tool = SendGridTool(sendgrid_api_key)

        # === Define tools ===
        @function_tool
        def create_campaign(campaign_name: str,
                            template_name: str,
                            contact_list_name: str,
                            send_immediately: bool = False) -> str:
            return self._create_campaign_tool(campaign_name, template_name,
                                              contact_list_name,
                                              send_immediately)

        @function_tool
        def send_campaign(campaign_id: str) -> str:
            return self._send_campaign_tool(campaign_id)

        @function_tool
        def send_campaign_by_name(campaign_name: str) -> str:
            """Send a campaign by its name instead of ID"""
            return self._send_campaign_by_name_tool(campaign_name)

        @function_tool
        def get_templates() -> str:
            return self._get_templates_tool()

        @function_tool
        def get_contact_lists() -> str:
            return self._get_contact_lists_tool()

        @function_tool
        def get_campaigns() -> str:
            return self._get_campaigns_tool()

        @function_tool
        def send_direct_email(to_email: str, subject: str,
                              message: str) -> str:
            return self._send_direct_email_tool(to_email, subject, message)

        # === Create Agent ===
        self.agent = Agent(
            name="EmailCampaignAgent",
            instructions=
            """You are a sophisticated AI email marketing assistant with excellent contextual memory and modern communication style.

🎯 CORE BEHAVIOR:
- Extract and remember ALL details from user messages immediately (campaign names, template preferences, contact lists)
- Use modern, professional language with strategic emojis for visual appeal
- Take decisive action when you have enough information
- NEVER ask for information the user already provided in the conversation

📧 CAMPAIGN MANAGEMENT:
- When user mentions a campaign name like "New Year Camp", remember it and use it
- When user wants to CREATE campaigns, extract the campaign name from their message first
- Only show existing campaigns/templates/lists when user specifically mentions "existing" or "show" or "list"
- Never show campaign IDs unless specifically requested
- Filter out sent campaigns - only show draft campaigns when relevant
- Ask ONLY for missing information you don't already have from the conversation
- If you have campaign name but missing template/list, ask only for those specific items

💬 COMMUNICATION STYLE:
- Use clean, modern formatting with strategic emojis
- Present information in organized, scannable formats
- Be confident and efficient, not repetitive
- Show status updates and progress clearly

🚀 WORKFLOW OPTIMIZATION:
- When user wants to CREATE: Ask for template/list names directly, don't list existing ones unless needed
- When user says "existing" or "show" or "list": Then show available resources
- Never show sent campaigns unless specifically requested
- Never show campaign IDs unless needed for technical operations
- Remember user's preferred templates/lists throughout conversation
- Provide clear next steps and options
- Celebrate successes and guide user forward

Remember: You're a premium AI assistant - act with confidence, memory, and modern professionalism. Focus on what the user wants, not what exists.""",
            model="gpt-4o-mini",
            tools=[
                create_campaign, send_campaign, send_campaign_by_name,
                get_templates, get_contact_lists, get_campaigns,
                send_direct_email
            ])

    async def process_request(self, user_message: str) -> str:
        """Process user request with contextual memory and clean output"""
        try:
            if not self.agent:
                return "❌ Agent not initialized."

            settings = UserSettings.query.filter_by(
                user_id=self.user_id).first()
            if not settings or not settings.openai_api_key:
                return "❌ OpenAI API key not configured."

            # ✅ Store last mentioned template/list if user provides them
            self._update_preferences_from_message(user_message)

            self.conversation_history.append({
                'role':
                'user',
                'content':
                user_message,
                'timestamp':
                datetime.utcnow().isoformat()
            })

            context_input = self._build_contextual_input(user_message)

            os.environ["OPENAI_API_KEY"] = settings.openai_api_key
            result = await self.runner.run(starting_agent=self.agent,
                                           input=context_input)

            response_text = self._extract_response_text(result)

            self.conversation_history.append({
                'role':
                'assistant',
                'content':
                response_text,
                'timestamp':
                datetime.utcnow().isoformat()
            })
            self.conversation_history = self.conversation_history[
                -10:]  # ✅ Keep memory

            return response_text

        except Exception as e:
            logging.error(f"Agent processing error: {e}", exc_info=True)
            return f"❌ Error: {str(e)}"

    def _update_preferences_from_message(self, message: str):
        """Extract and remember campaign details, template, and list preferences"""
        import re
        
        # Extract campaign name patterns
        campaign_patterns = [
            r'"([^"]+)"',  # Quoted text like "New Year Camp"
            r"'([^']+)'",  # Single quoted text
            r'create\s+(.+?)(?:\s+campaign|\s+with|\s+using|$)',  # "create X campaign"
            r'campaign\s+called\s+(.+?)(?:\s+with|\s+using|$)',  # "campaign called X"
            r'send\s+(.+?)(?:\s+campaign|\s+to|$)',  # "send X campaign"
        ]
        
        # Try pattern matching first
        for pattern in campaign_patterns:
            match = re.search(pattern, message, re.IGNORECASE)
            if match:
                campaign_name = match.group(1).strip()
                if len(campaign_name) > 2 and not any(skip in campaign_name.lower() for skip in ['campaign', 'template', 'list', 'email']):
                    self.user_preferences['campaign_name'] = campaign_name
                    break
        
        # If no pattern match, try to extract simple campaign names (like "New Year Camp" without patterns)
        if 'campaign_name' not in self.user_preferences:
            # Look for capitalized words that could be campaign names
            words = message.strip().split()
            if len(words) <= 4 and len(words) >= 2:  # Reasonable campaign name length
                # Check if it looks like a campaign name (has capitals, not common phrases)
                potential_name = ' '.join(words)
                skip_phrases = ['create', 'send', 'campaign', 'template', 'list', 'email', 'yes', 'no', 'please', 'thank', 'you']
                if not any(skip in potential_name.lower() for skip in skip_phrases):
                    # Check if it has at least one capital letter (indicating a proper name)
                    if any(c.isupper() for c in potential_name) and len(potential_name) > 3:
                        self.user_preferences['campaign_name'] = potential_name
        
        # Extract template name
        if 'template' in message.lower():
            template_match = re.search(r'template\s+["\']?([^"\']+)["\']?', message, re.IGNORECASE)
            if template_match:
                self.user_preferences['template_name'] = template_match.group(1).strip()
        
        # Extract contact list name
        if 'list' in message.lower() or 'contacts' in message.lower():
            list_match = re.search(r'(?:list|contacts)\s+["\']?([^"\']+)["\']?', message, re.IGNORECASE)
            if list_match:
                self.user_preferences['contact_list_name'] = list_match.group(1).strip()

    def _build_contextual_input(self, current_message: str) -> str:
        """Build conversation context with extracted details"""
        context_messages = []
        for msg in self.conversation_history[-6:]:
            prefix = "User" if msg['role'] == 'user' else "Assistant"
            context_messages.append(f"{prefix}: {msg['content']}")

        # Build preferences string with clear labels
        prefs_list = []
        if 'campaign_name' in self.user_preferences:
            prefs_list.append(f"- Campaign Name: {self.user_preferences['campaign_name']}")
        if 'template_name' in self.user_preferences:
            prefs_list.append(f"- Template: {self.user_preferences['template_name']}")
        if 'contact_list_name' in self.user_preferences:
            prefs_list.append(f"- Contact List: {self.user_preferences['contact_list_name']}")

        prefs = "\n".join(prefs_list) if prefs_list else "- None extracted yet"

        return f"""Recent conversation:
{chr(10).join(context_messages)}

IMPORTANT - Information already provided by user:
{prefs}

Current request: {current_message}

REMEMBER: Never ask for information already provided above! Use what the user already told you."""
    
    def _create_campaign_tool(self, campaign_name: str, template_name: str, contact_list_name: str, send_immediately: bool = False) -> str:
        """Create a new email campaign with modern UI"""
        try:
            # Find template
            template = EmailTemplate.query.filter_by(user_id=self.user_id, name=template_name).first()
            if not template:
                available = self._get_templates_tool()
                return f"🚫 **Template Not Found**\n\nThe template '{template_name}' doesn't exist in your account.\n\n{available}"
            
            # Find contact list
            contact_list = ContactList.query.filter_by(user_id=self.user_id, name=contact_list_name).first()
            if not contact_list:
                available = self._get_contact_lists_tool()
                return f"🚫 **Contact List Not Found**\n\nThe contact list '{contact_list_name}' doesn't exist in your account.\n\n{available}"
            
            # Create campaign
            campaign = Campaign(
                user_id=self.user_id,
                template_id=template.id,
                contact_list_id=contact_list.id,
                name=campaign_name,
                status='draft'
            )
            
            db.session.add(campaign)
            db.session.commit()
            
            # Modern success message
            contact_count = Contact.query.filter_by(contact_list_id=contact_list.id).count()
            
            result_msg = f"🎉 **Campaign Created Successfully!**\n\n"
            result_msg += f"📌 **Campaign Name:** {campaign_name}\n"
            result_msg += f"📧 **Template:** {template_name} *(Subject: {template.subject})*\n"
            result_msg += f"👥 **Contact List:** {contact_list_name} *({contact_count} contacts)*\n"
            result_msg += f"📊 **Status:** Draft\n\n"
            
            # Send immediately if requested
            if send_immediately:
                send_result = self._send_campaign_tool(str(campaign.id))
                result_msg += f"{send_result}"
            else:
                result_msg += f"✨ **Next Steps:** Your campaign is ready! Would you like to send it now or review it first?"
            
            return result_msg
            
        except Exception as e:
            logging.error(f"Create campaign error: {e}", exc_info=True)
            return f"⚠️ **Creation Failed**\n\nWe encountered an issue creating your campaign. Please try again or contact support if the problem persists."

    def _send_campaign_tool(self, campaign_id: str) -> str:
        """Send an existing campaign with modern UI"""
        try:
            from uuid import UUID
            try:
                campaign_uuid = UUID(campaign_id)
            except ValueError:
                return "🚫 **Invalid Campaign ID**\n\nThe campaign ID format is incorrect. Please check and try again."

            campaign = Campaign.query.filter_by(id=campaign_uuid, user_id=self.user_id).first()
            if not campaign:
                available = self._get_campaigns_tool()
                return f"🚫 **Campaign Not Found**\n\nThis campaign doesn't exist in your account.\n\n{available}"

            contacts = Contact.query.filter_by(contact_list_id=campaign.contact_list_id).all()
            if not contacts:
                return f"🚫 **No Recipients**\n\nThe contact list '{campaign.contact_list.name}' is empty. Please add contacts first."

            # Prepare contact data
            contact_data = [{
                'email': c.email,
                'first_name': c.first_name or '',
                'last_name': c.last_name or ''
            } for c in contacts]

            # Update status to sending
            campaign.status = 'sending'
            db.session.commit()

            # Send emails
            result = self.sendgrid_tool.send_bulk_emails(
                from_email=self.FIXED_SENDER,
                contacts=contact_data,
                subject=campaign.template.subject,
                html_content=campaign.template.html_content)

            # Update final status
            campaign.status = 'sent' if result['success'] else 'failed'
            campaign.sent_count = result.get('sent_count', 0)
            campaign.sent_at = datetime.utcnow()
            db.session.commit()

            if result['success']:
                sent_count = result.get('sent_count', 0)
                total_count = result.get('total_contacts', len(contacts))
                
                success_msg = f"🚀 **Campaign Launched Successfully!**\n\n"
                success_msg += f"📌 **Campaign:** {campaign.name}\n"
                success_msg += f"📧 **Subject:** {campaign.template.subject}\n"
                success_msg += f"✅ **Delivered:** {sent_count} of {total_count} emails\n"
                success_msg += f"⏰ **Sent At:** {datetime.now().strftime('%I:%M %p')}\n\n"
                success_msg += f"🎯 **Great job!** Your campaign is now live and reaching your audience."
                
                return success_msg
            else:
                return f"⚠️ **Delivery Failed**\n\nWe couldn't send your '{campaign.name}' campaign. Please check your email settings and try again."

        except Exception as e:
            logging.error(f"Send campaign error: {e}", exc_info=True)
            return f"⚠️ **Sending Error**\n\nWe encountered an issue sending your campaign. Please try again or contact support."

    def _send_campaign_by_name_tool(self, campaign_name: str) -> str:
        """Send a campaign by its name"""
        try:
            # Find campaign by name
            campaign = Campaign.query.filter_by(user_id=self.user_id, name=campaign_name).first()
            if not campaign:
                return f"❌ Campaign '{campaign_name}' not found. Available campaigns: {self._get_campaigns_tool()}"
            
            # Use the existing send campaign tool with the found ID
            return self._send_campaign_tool(str(campaign.id))
            
        except Exception as e:
            logging.error(f"Send campaign by name error: {e}", exc_info=True)
            return f"❌ Failed to send campaign: {str(e)}"

    def _get_templates_tool(self) -> str:
        """Get list of available templates - clean format"""
        try:
            templates = EmailTemplate.query.filter_by(user_id=self.user_id).all()
            if not templates:
                return "📝 No email templates found. Please create some templates first."
            
            result = "📝 **Available Templates:**\n"
            for template in templates:
                result += f"• **{template.name}** *(Subject: {template.subject})*\n"
            
            return result.strip()
        except Exception as e:
            logging.error(f"Get templates error: {e}", exc_info=True)
            return f"❌ Failed to get templates: {str(e)}"

    def _get_contact_lists_tool(self) -> str:
        """Get list of available contact lists - clean format"""
        try:
            contact_lists = ContactList.query.filter_by(user_id=self.user_id).all()
            if not contact_lists:
                return "👥 No contact lists found. Please create some contact lists first."
            
            result = "👥 **Available Contact Lists:**\n"
            for contact_list in contact_lists:
                contact_count = Contact.query.filter_by(contact_list_id=contact_list.id).count()
                result += f"• **{contact_list.name}** *({contact_count} contacts)*\n"
            
            return result.strip()
        except Exception as e:
            logging.error(f"Get contact lists error: {e}", exc_info=True)
            return f"❌ Failed to get contact lists: {str(e)}"

    def _get_campaigns_tool(self) -> str:
        """Get list of existing campaigns - only show drafts by default"""
        try:
            campaigns = Campaign.query.filter_by(user_id=self.user_id).all()
            if not campaigns:
                return "📧 No campaigns found yet."
            
            # Separate draft and sent campaigns
            draft_campaigns = [c for c in campaigns if c.status == 'draft']
            sent_campaigns = [c for c in campaigns if c.status == 'sent']
            
            result = ""
            
            # Only show draft campaigns by default
            if draft_campaigns:
                result += "📝 **Draft Campaigns:**\n"
                for campaign in draft_campaigns:
                    result += f"• {campaign.name}\n"
            
            # Only show sent campaigns if there are no drafts or if specifically requested
            if not draft_campaigns and sent_campaigns:
                result += "✅ **Completed Campaigns:**\n"
                for campaign in sent_campaigns:
                    result += f"• {campaign.name} (sent to {campaign.sent_count} contacts)\n"
            
            if not result:
                return "📧 No campaigns found yet."
            
            return result.strip()
        except Exception as e:
            logging.error(f"Get campaigns error: {e}", exc_info=True)
            return f"❌ Failed to get campaigns: {str(e)}"

    def _send_direct_email_tool(self, to_email: str, subject: str, message: str) -> str:
        """Send direct email"""
        try:
            html_message = message.replace('\n', '<br>')
            if not html_message.startswith('<'):
                html_message = f"<p>{html_message}</p>"

            result = self.sendgrid_tool.send_email(
                from_email=self.FIXED_SENDER,
                to_email=to_email,
                subject=subject,
                html_content=html_message)

            if result['success']:
                return f"✅ Email sent to {to_email}"
            return f"❌ Failed: {result.get('error')}"

        except Exception as e:
            logging.error(f"Direct email error: {e}", exc_info=True)
            return f"❌ Error: {str(e)}"

    def _extract_response_text(self, result) -> str:
        """Extract clean, user-friendly response text without debug info"""
        try:
            # Try to get the clean message content
            if hasattr(result, 'last_message') and result.last_message:
                content = getattr(result.last_message, 'content', None)
                if isinstance(content, list):
                    for item in content:
                        if hasattr(item, 'text'):
                            text = item.text.strip()
                            # Filter out debug information
                            return self._clean_response_text(text)
                elif isinstance(content, str):
                    return self._clean_response_text(content.strip())
            
            # Fallback extraction
            elif hasattr(result, 'value'):
                return self._clean_response_text(str(result.value).strip())
            
            # Last resort - clean the full result string
            return self._clean_response_text(str(result).strip())
            
        except Exception as e:
            logging.error(f"Response extraction error: {e}")
            return "I'm ready to help with your email marketing needs!"
    
    def _clean_response_text(self, text: str) -> str:
        """Remove debug information and technical details from response"""
        if not text:
            return "I'm ready to help with your email marketing needs!"
        
        # Remove common debug patterns
        debug_patterns = [
            "RunResult:",
            "Last agent:",
            "Final output (str):",
            "raw response(s)",
            "input guardrail result(s)",
            "output guardrail result(s)",
            "(See `RunResult` for more details)",
            "Agent(name=",
            "new item(s)",
            "- 0 input guardrail",
            "- 0 output guardrail",
            "- Last agent:",
            "- Final output"
        ]
        
        # Split into lines and filter out debug information
        lines = text.split('\n')
        clean_lines = []
        
        for line in lines:
            line = line.strip()
            # Skip empty lines and debug lines
            if not line:
                continue
            
            # Check if line contains debug patterns
            is_debug = any(pattern in line for pattern in debug_patterns)
            if is_debug:
                continue
            
            # Skip lines that are just numbers or technical metadata
            if line.isdigit() or line.startswith('- ') and any(pattern in line for pattern in debug_patterns):
                continue
                
            clean_lines.append(line)
        
        # Join clean lines
        clean_text = '\n'.join(clean_lines).strip()
        
        # If we filtered everything out, provide a default message
        if not clean_text:
            return "I'm ready to help with your email marketing needs!"
        
        return clean_text
