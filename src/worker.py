import os
import json
import time
import redis

from src.agent import get_agent
from src.database import init_db
from waha import send_message

REDIS_URL = os.getenv("REDIS_URL", "redis://redis:6379/0")
QUEUE_KEY = "queue:incoming"

# DB init
init_db()

rdb = redis.Redis.from_url(REDIS_URL, decode_responses=True)

# Cache de agentes por cliente (mantém a memória da conversa para cada número)
active_agents = {}

def get_or_create_agent(sender_id: str):
    if sender_id not in active_agents:
        print(f"🧠 Criando novo cérebro de IA para o cliente: {sender_id}", flush=True)
        active_agents[sender_id] = get_agent()
    return active_agents[sender_id]

def already_processed(message_id: str) -> bool:
    """Evita que o bot responda a mesma mensagem duas vezes."""
    if not message_id:
        return False
    key = "processed:message_ids"
    added = rdb.sadd(key, message_id)
    return added == 0

def main():
    print("⚙️ Worker de IA iniciado. Aguardando mensagens...", flush=True)

    while True:
        try:
            # Fica aguardando novas mensagens na fila do Redis
            item = rdb.blpop(QUEUE_KEY, timeout=30)
            if not item:
                continue

            _, raw_job = item
            job = json.loads(raw_job)

            sender = job.get("sender")
            text = job.get("text", "")
            message_id = job.get("message_id")

            if not sender or not text:
                continue

            if already_processed(message_id):
                print(f"🔁 Ignorado (mensagem duplicada): {message_id}", flush=True)
                continue

            print(f"\n👤 Cliente ({sender}) disse: {text}", flush=True)

            # 1. Puxa a IA com o histórico desse cliente específico
            agent = get_or_create_agent(sender)

            # 2. Envia o texto para a IA e aguarda a resposta
            print("⏳ IA pensando...", flush=True)
            response = agent.chat(text)
            reply_text = str(response)

            print(f"🤖 IA respondeu: {reply_text}", flush=True)

            # 3. Envia a resposta de volta para o WhatsApp
            send_message(chat_id=sender, text=reply_text)
            print("✅ Resposta enviada com sucesso!", flush=True)

        except Exception as e:
            print(f"❌ Erro no worker: {e}", flush=True)
            time.sleep(2)

if __name__ == "__main__":
    main()