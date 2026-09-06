"""
providers.py — AI provider adapters
Supports: Gemini, OpenAI (ChatGPT), Anthropic (Claude)
"""

import requests
from manager import PLUGINS_DIR


# ═══════════════════════════════════════════════════════════════
#  GEMINI PROVIDER
# ═══════════════════════════════════════════════════════════════

class GeminiProvider:
    NAME = "gemini"

    def __init__(self, api_key, model, system_prompt):
        from google import genai
        self.client        = genai.Client(api_key=api_key)
        self.model         = model
        self.system_prompt = system_prompt
        self._agent        = None

    def init_agent(self, api_key, model, system_prompt,
                   confirm_cb, minimize_cb, speech_cb):
        from skills.agent_tools import HorowaAgent
        self._agent = HorowaAgent(
            api_key=api_key,
            model_name=model,
            system_prompt=system_prompt,
            confirm_callback=confirm_cb,
            minimize_callback=minimize_cb,
            speech_callback=speech_cb,
            gemini_client=self.client
        )

    def chat(self, query):
        if self._agent:
            self._agent.model_name = self.model
            return self._agent.run(query)
        resp = self.client.models.generate_content(
            model=self.model,
            contents=f"{self.system_prompt}\n\nUser: {query}"
        )
        return resp.text

    def clear_memory(self):
        if self._agent: 
            self._agent.clear_memory()

    @staticmethod
    def fetch_models(api_key):
        try:
            from google import genai
            c = genai.Client(api_key=api_key)
            models = []
            for m in c.models.list():
                actions = getattr(m, "supported_actions", None) or \
                          getattr(m, "supported_generation_methods", [])
                if "generateContent" in actions:
                    name = m.name.replace("models/", "")
                    models.append(name)
            return sorted(models) if models else [
                "gemini-2.5-flash-lite", "gemini-2.5-flash", "gemini-2.5-pro"
            ]
        except Exception as e:
            print(f"[GEMINI MODELS] {e}")
            return ["gemini-2.5-flash-lite", "gemini-2.5-flash", "gemini-2.5-pro"]


# ═══════════════════════════════════════════════════════════════
#  OPENAI PROVIDER
# ═══════════════════════════════════════════════════════════════

class OpenAIProvider:
    NAME = "openai"

    def __init__(self, api_key, model, system_prompt):
        self.api_key       = api_key
        self.model         = model
        self.system_prompt = system_prompt
        self._history      = []

    def chat(self, query):
        self._history.append({"role": "user", "content": query})
        messages = [{"role": "system", "content": self.system_prompt}] + self._history
        try:
            resp = requests.post(
                "https://api.openai.com/v1/chat/completions",
                headers={
                    "Authorization": f"Bearer {self.api_key}",
                    "Content-Type": "application/json"
                },
                json={"model": self.model, "messages": messages},
                timeout=60
            )
            resp.raise_for_status()
            text = resp.json()["choices"][0]["message"]["content"]
            self._history.append({"role": "assistant", "content": text})
            if len(self._history) > 40:
                self._history = self._history[-40:]
            return text
        except Exception as e:
            return f"OpenAI error: {e}"

    def clear_memory(self):
        self._history = []

    @staticmethod
    def fetch_models(api_key):
        try:
            resp = requests.get(
                "https://api.openai.com/v1/models",
                headers={"Authorization": f"Bearer {api_key}"},
                timeout=8
            )
            resp.raise_for_status()
            ids = [m["id"] for m in resp.json()["data"]
                   if "gpt" in m["id"].lower()]
            return sorted(ids, reverse=True)
        except Exception as e:
            print(f"[OPENAI MODELS] {e}")
            return ["gpt-4o", "gpt-4o-mini", "gpt-4-turbo", "gpt-3.5-turbo"]


# ═══════════════════════════════════════════════════════════════
#  ANTHROPIC PROVIDER
# ═══════════════════════════════════════════════════════════════

class AnthropicProvider:
    NAME = "anthropic"

    def __init__(self, api_key, model, system_prompt):
        self.api_key       = api_key
        self.model         = model
        self.system_prompt = system_prompt
        self._history      = []

    def chat(self, query):
        self._history.append({"role": "user", "content": query})
        if len(self._history) > 40:
            self._history = self._history[-40:]
        try:
            resp = requests.post(
                "https://api.anthropic.com/v1/messages",
                headers={
                    "x-api-key":         self.api_key,
                    "anthropic-version":  "2023-06-01",
                    "content-type":       "application/json"
                },
                json={
                    "model":      self.model,
                    "max_tokens": 2048,
                    "system":     self.system_prompt,
                    "messages":   self._history
                },
                timeout=60
            )
            resp.raise_for_status()
            text = resp.json()["content"][0]["text"]
            self._history.append({"role": "assistant", "content": text})
            return text
        except Exception as e:
            return f"Anthropic error: {e}"

    def clear_memory(self):
        self._history = []

    @staticmethod
    def fetch_models(api_key):
        try:
            resp = requests.get(
                "https://api.anthropic.com/v1/models",
                headers={
                    "x-api-key":        api_key,
                    "anthropic-version": "2023-06-01"
                },
                timeout=8
            )
            resp.raise_for_status()
            return [m["id"] for m in resp.json().get("data", [])]
        except Exception as e:
            print(f"[ANTHROPIC MODELS] {e}")
            return [
                "claude-sonnet-4-5", "claude-opus-4-5",
                "claude-3-5-sonnet-20241022", "claude-3-5-haiku-20241022"
            ]


# ═══════════════════════════════════════════════════════════════
#  PROVIDER MAP
# ═══════════════════════════════════════════════════════════════

PROVIDER_MAP = {
    "gemini":    GeminiProvider,
    "openai":    OpenAIProvider,
    "anthropic": AnthropicProvider,
}