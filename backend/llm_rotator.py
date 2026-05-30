import os
from dotenv import load_dotenv
from langchain_groq import ChatGroq

load_dotenv()

class SelfHealingLLM:
    def __init__(self, model_name="meta-llama/llama-4-scout-17b-16e-instruct"):
        self.model_name = model_name
        self.keys = [
            os.getenv(f"GROQ_API_KEY_{i}") for i in range(1, 4) if os.getenv(f"GROQ_API_KEY_{i}")
        ]
        self.current_index = 0

    def get_llm(self):
        """Returns the current LangChain ChatGroq instance."""
        if not self.keys:
            raise ValueError("No Groq API keys found in .env")
        return ChatGroq(
            temperature=0.3, 
            groq_api_key=self.keys[self.current_index], 
            model_name=self.model_name
        )

    def heal_and_rotate(self):
        """Self-Healing Protocol: Rotates API key upon failure."""
        print(f"Self-Healing: Groq key {self.current_index + 1} failed. Rotating...")
        self.current_index = (self.current_index + 1) % len(self.keys)
        return self.get_llm()

llm_manager = SelfHealingLLM()