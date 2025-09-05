# AI Marketing Platform

## Overview

The AI Marketing Platform is a web-based email marketing application that leverages AI agents to automate campaign management, contact list operations, and reporting. Built with Flask and SQLAlchemy, the platform integrates with SendGrid for email delivery and uses Google's ADK (AI Development Kit) with Gemini for intelligent automation. The application features a multi-agent architecture where specialized AI agents handle different aspects of marketing operations through natural language interactions.

## User Preferences

Preferred communication style: Simple, everyday language.

## System Architecture

### Backend Architecture
- **Framework**: Flask web framework with SQLAlchemy ORM for database operations
- **Database**: PostgreSQL with UUID primary keys and JSONB support for flexible data storage
- **AI Framework**: Google ADK with Gemini model for natural language processing and task delegation
- **Multi-Agent System**: Specialized agents for campaigns, contacts, and reporting that communicate through a master coordinator

### Agent Architecture
- **Master Agent**: Central coordinator that analyzes user intent and delegates tasks to specialized sub-agents
- **Campaign Agent**: Handles email campaign creation, scheduling, sending, and template management
- **Contact Agent**: Manages contact lists, individual contacts, and bulk import operations
- **Reporting Agent**: Generates analytics, performance reports, and dashboard metrics
- **Agent Tools**: Shared utilities for database operations, email sending, and system interactions

### Database Design
- **User Management**: UUID-based user accounts with encrypted password storage and session management
- **Settings**: Per-user configuration for API keys, timezone preferences, and service provider settings
- **Contact System**: Hierarchical structure with contact lists containing individual contacts with custom data fields
- **Email Templates**: Reusable email templates associated with user accounts
- **Campaign System**: Email campaigns with scheduling and tracking capabilities

### Frontend Architecture
- **Template Engine**: Jinja2 templating with Bootstrap for responsive UI components
- **Real-time Chat**: AJAX-based chat interface for natural language interaction with AI agents
- **Dashboard**: Live metrics and campaign management interface with automatic refresh capabilities
- **Authentication**: Session-based authentication with login/registration forms

### Security & Configuration
- **Environment Variables**: Secure storage of API keys and database connections
- **Proxy Support**: ProxyFix middleware for deployment behind reverse proxies
- **Database Connection**: Connection pooling with automatic reconnection and health checks
- **Logging**: Comprehensive debug logging for troubleshooting and monitoring

## External Dependencies

### AI Services
- **Google ADK (Gemini)**: Primary AI model provider for natural language processing and task execution
- **Alternative AI Providers**: Configurable support for different AI model providers through user settings

### Email Services
- **SendGrid**: Email delivery service for campaign sending and transactional emails
- **SendGrid API**: RESTful API integration for email sending, template management, and delivery tracking

### Database
- **PostgreSQL**: Primary database with advanced features like UUID types and JSONB for flexible data storage
- **SQLAlchemy**: ORM for database operations with declarative base and automatic table creation

### Frontend Libraries
- **Bootstrap**: UI framework for responsive design and component styling
- **Feather Icons**: Icon library for consistent visual elements
- **Vanilla JavaScript**: Client-side functionality without heavy framework dependencies

### Development Tools
- **Flask-SQLAlchemy**: Database integration extension for Flask
- **Werkzeug**: WSGI utilities including password hashing and proxy middleware
- **Python UUID**: Unique identifier generation for database records
- **Pytz**: Timezone handling for user preferences and scheduling