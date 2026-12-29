# vigia-promocoes

Lê canais públicos do Telegram a cada ~10 minutos e avisa quando uma busca armada aparece abaixo do teto.

- Buscas e canais: `buscas.json` (`"ativa": false` desarma).
- Secrets: `TELEGRAM_TOKEN` e `TELEGRAM_CHAT_ID`. Opcionais, para o WhatsApp: `WHATSAPP_PHONE` e `CALLMEBOT_APIKEY`.
- Actions > Vigia de promoções > Run workflow: modos `vigiar`, `chat-id` e `teste`.
