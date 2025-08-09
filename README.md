# WhatsApp AI Chatbot

A powerful WhatsApp chatbot built with the official Meta Business API and OpenAI integration. This bot provides intelligent, context-aware responses to user messages through WhatsApp.

## Features

- 🤖 **AI-Powered Responses**: Uses OpenAI GPT models for intelligent conversations
- 💬 **Conversation Context**: Maintains conversation history for better responses
- 🔄 **Special Commands**: Built-in commands for bot management
- 📱 **WhatsApp Integration**: Official Meta Business API integration
- 🛡️ **Security**: Webhook verification and secure API key management
- 📊 **Logging**: Comprehensive logging for monitoring and debugging
- 🚀 **Scalable**: Ready for cloud deployment

## Prerequisites

Before setting up the bot, you'll need:

1. **Meta Developer Account**: [Create one here](https://developers.facebook.com/)
2. **WhatsApp Business App**: Set up in Meta Developer Portal
3. **OpenAI API Key**: [Get one here](https://platform.openai.com/api-keys)
4. **Python 3.8+**: For running the application
5. **Ngrok** (for local testing): [Download here](https://ngrok.com/)

## Setup Instructions

### 1. Clone and Install Dependencies

```bash
git clone <your-repo-url>
cd whatsapp-ai-chatbot
pip install -r requirements.txt
```

### 2. Configure Environment Variables

Copy the example environment file and configure your settings:

```bash
cp env.example .env
```

Edit `.env` with your actual values:

```env
# Meta WhatsApp Business API Configuration
META_ACCESS_TOKEN=your_meta_access_token_here
META_PHONE_NUMBER_ID=your_phone_number_id_here
META_BUSINESS_ACCOUNT_ID=your_business_account_id_here
META_VERIFY_TOKEN=your_custom_verify_token_here

# OpenAI Configuration
OPENAI_API_KEY=your_openai_api_key_here
OPENAI_MODEL=gpt-3.5-turbo

# Flask Configuration
FLASK_SECRET_KEY=your_flask_secret_key_here
FLASK_ENV=development
```

### 3. Meta Business API Setup

#### Step 1: Create WhatsApp Business App
1. Go to [Meta Developer Portal](https://developers.facebook.com/)
2. Create a new app or use existing one
3. Add "WhatsApp" product to your app
4. Navigate to WhatsApp > Getting Started

#### Step 2: Get Test Number
1. In WhatsApp settings, click "Add phone number"
2. Choose "Add test number"
3. Note down the **Phone Number ID** and **Business Account ID**

#### Step 3: Generate Access Token
1. Go to System Users or App Tokens
2. Generate a permanent access token
3. Copy the token to your `.env` file

### 4. Local Testing with Ngrok

```bash
# Start the Flask application
python app.py

# In another terminal, start ngrok
ngrok http 5000
```

Copy the ngrok URL (e.g., `https://abc123.ngrok.io`) and use it as your webhook URL.

### 5. Configure Webhook

1. Go to your WhatsApp app in Meta Developer Portal
2. Navigate to WhatsApp > Configuration
3. Set Webhook URL: `https://your-ngrok-url.ngrok.io/webhook`
4. Set Verify Token: Use the same value as `META_VERIFY_TOKEN` in your `.env`
5. Subscribe to `messages` and `message_deliveries` events

## Usage

### Starting the Bot

```bash
python app.py
```

### Testing the Bot

1. Send a message to your WhatsApp test number
2. The bot will respond with AI-generated content
3. Use special commands:
   - `/help` - Show available commands
   - `/clear` - Clear conversation history
   - `/status` - Check bot status

### API Endpoints

- `GET /` - Home page with setup instructions
- `GET /health` - Health check endpoint
- `GET /webhook` - Webhook verification
- `POST /webhook` - Message processing

## Deployment

### Option 1: Heroku

1. Create a `Procfile`:
```
web: gunicorn app:app
```

2. Deploy to Heroku:
```bash
heroku create your-app-name
heroku config:set META_ACCESS_TOKEN=your_token
heroku config:set META_PHONE_NUMBER_ID=your_phone_id
heroku config:set META_VERIFY_TOKEN=your_verify_token
heroku config:set OPENAI_API_KEY=your_openai_key
git push heroku main
```

### Option 2: AWS EC2

1. Launch an EC2 instance
2. Install Python and dependencies
3. Use PM2 or systemd to run the application
4. Configure nginx as reverse proxy
5. Set up SSL certificate

### Option 3: Google Cloud Run

1. Create a `Dockerfile`:
```dockerfile
FROM python:3.9-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install -r requirements.txt
COPY . .
EXPOSE 8080
CMD ["gunicorn", "--bind", "0.0.0.0:8080", "app:app"]
```

2. Deploy to Cloud Run:
```bash
gcloud builds submit --tag gcr.io/PROJECT_ID/whatsapp-bot
gcloud run deploy --image gcr.io/PROJECT_ID/whatsapp-bot --platform managed
```

## Configuration Options

### Environment Variables

| Variable | Description | Default |
|----------|-------------|---------|
| `META_ACCESS_TOKEN` | Meta API access token | Required |
| `META_PHONE_NUMBER_ID` | WhatsApp phone number ID | Required |
| `META_VERIFY_TOKEN` | Webhook verification token | Required |
| `OPENAI_API_KEY` | OpenAI API key | Required |
| `OPENAI_MODEL` | OpenAI model to use | gpt-3.5-turbo |
| `MAX_CONTEXT_LENGTH` | Max conversation context | 10 |
| `MAX_TOKENS` | Max tokens per response | 500 |
| `TEMPERATURE` | AI response creativity | 0.7 |

### Customization

#### Modifying AI Behavior

Edit the system prompt in `utils/ai_handler.py`:

```python
system_prompt = f"""You are a helpful WhatsApp AI assistant. You should:
1. Be friendly and conversational
2. Keep responses concise but informative
3. Help users with their questions and requests
4. Use emojis occasionally to make responses more engaging
5. If you don't know something, be honest about it
"""
```

#### Adding New Commands

Extend the `handle_special_commands` method in `utils/ai_handler.py`:

```python
elif message_lower in ['/custom', 'custom']:
    return "Your custom response here!"
```

## Troubleshooting

### Common Issues

#### 1. Webhook Verification Fails
- Ensure `META_VERIFY_TOKEN` matches in both `.env` and Meta Developer Portal
- Check that webhook URL is accessible (use ngrok for local testing)

#### 2. Messages Not Received
- Verify webhook is subscribed to correct events
- Check server logs for errors
- Ensure phone number is in test mode

#### 3. AI Responses Not Working
- Verify OpenAI API key is valid
- Check API quota and billing
- Review error logs for specific issues

#### 4. Deployment Issues
- Ensure all environment variables are set
- Check port configuration (use 8080 for Cloud Run)
- Verify SSL certificate for production

### Logs

The application logs to console by default. For production, consider:

```python
import logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler('whatsapp_bot.log'),
        logging.StreamHandler()
    ]
)
```

## Security Considerations

1. **API Keys**: Never commit API keys to version control
2. **Webhook Security**: Use HTTPS in production
3. **Rate Limiting**: Implement rate limiting for production use
4. **Input Validation**: Validate all incoming messages
5. **Error Handling**: Don't expose sensitive information in error messages

## Contributing

1. Fork the repository
2. Create a feature branch
3. Make your changes
4. Add tests if applicable
5. Submit a pull request

## License

This project is licensed under the MIT License - see the LICENSE file for details.

## Support

For issues and questions:
1. Check the troubleshooting section
2. Review Meta's [WhatsApp Business API documentation](https://developers.facebook.com/docs/whatsapp)
3. Check OpenAI's [API documentation](https://platform.openai.com/docs)

## Roadmap

- [ ] Database integration for conversation history
- [ ] Multi-language support
- [ ] Media message handling
- [ ] Analytics dashboard
- [ ] Template message support
- [ ] User authentication
- [ ] Admin panel 