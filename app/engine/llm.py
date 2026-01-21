"""
File: engine/llm.py
Role: Optional AI Validator
---------------------------
1. Validates 'BUY/SELL' signals from Math Engine.
2. Acts as a "Risk Manager" (Can Reject/HOLD).
3. Strictly OPTIONAL. If OpenAI is down/missing, returns "Approval: True" (Pass-Through).
* Note: Does NOT generate text explanations. Does NOT create trades.
"""
import os
import json
from typing import Optional, Dict, Any
from app.schemas import AnalysisResponse, SignalType
from dotenv import load_dotenv

load_dotenv()

try:
    from openai import OpenAI, AsyncOpenAI
except ImportError:
    OpenAI = None
    AsyncOpenAI = None

class AIAdvisor:
    """
    ROLE 1: AI Advisor (Market Expert)
    ----------------------------------
    Persona: 25+ Years Institutional Trader.
    Role: Provides high-level market judgment and risk adjustments.
    Authority: Advisory. Can suggest confidence adjustments (-0.10 to +0.10).
    """
    def __init__(self):
        self.api_key = os.environ.get("OPENAI_API_KEY")
        self.client = None
        if self.api_key and AsyncOpenAI:
            self.client = AsyncOpenAI(api_key=self.api_key)

    def is_available(self) -> bool:
        return self.client is not None

    async def validate_signal(self, current_analysis: AnalysisResponse, pattern: Optional[Any] = None) -> dict:
        """
        Validates the Math Engine's signal.
        Returns strict JSON Decision: { final_signal, final_confidence, approval, reasoning }
        """
        fallback_response = {
            "final_signal": "HOLD",
            "final_confidence": 0.0,
            "approval": False,
            "reasoning": "AI validation unavailable. Holding for safety."
        }

        if not self.is_available():
            return fallback_response

        # Context Setup
        pat_name = pattern.meta.name if pattern else "No Pattern"
        pat_dir = pattern.meta.direction.value if pattern else "Neutral"
        
        # Geometry Summary (Safe)
        geo_summary = "None"
        if pattern and pattern.geometry:
            g = pattern.geometry
            if g.lines: geo_summary = f"{len(g.lines)} Key Levels Detected"
            elif g.points: geo_summary = f"Cluster of {len(g.points)} Points"

        system_prompt = (
            "You are the FINAL DECISION AUTHORITY for this trading system. "
            "Your job is to VALIDATE the Math Engine's proposed signal. "
            "STRICT RULES:\n"
            "1. DO NOT invent new patterns or price levels.\n"
            "2. DO NOT contradict the pattern direction unless rejecting it.\n"
            "3. IF logic is weak or inconsistent -> REJECT (Signal = HOLD).\n"
            "4. IF geometry is strong -> APPROVE (Signal = BUY/SELL).\n"
            "5. You have full authority to override the Math Engine."
        )

        if not current_analysis.signals:
             return fallback_response
             
        main_sig = current_analysis.signals[0]

        user_prompt = (
            f"Math Engine Proposal:\n"
            f"Pattern: {pat_name} ({pat_dir})\n"
            f"Proposed Signal: {main_sig.type.value}\n"
            f"Confidence: {main_sig.confidence:.2f}\n"
            f"Geometry: {geo_summary}\n\n"
            "TASK: Validate this setup.\n"
            "- Is this a logical trade?\n"
            "OUTPUT JSON MUST MATCH:\n"
            "{\n"
            '  "final_signal": "BUY" | "SELL" | "HOLD",\n'
            '  "final_confidence": float (0.0 to 1.0),\n'
            '  "approval": true | false,\n'
            '  "reasoning": "Short, strict verdict (Max 15 words)."\n'
            "}"
        )

        try:
            response = await self.client.chat.completions.create(
                model="gpt-4o",
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt}
                ],
                response_format={"type": "json_object"},
                temperature=0.0 # Deterministic
            )
            
            content = response.choices[0].message.content
            if not content: return fallback_response
            
            return json.loads(content)

        except Exception as e:
            print(f"✗ AIAdvisor Error: {e}")
            return fallback_response


class AIAdvisor:
    """
    ROLE 1: AI Advisor (Market Expert) - OPTIONAL VALIDATOR
    -------------------------------------------------------
    Usage:
    - Validates Math Engine signals.
    - If API Key missing/fails -> Returns 'Neutral/Approved' (Does not block).
    """
    def __init__(self):
        self.api_key = os.environ.get("OPENAI_API_KEY")
        self.client = None
        # Strict Optional check
        if self.api_key and AsyncOpenAI:
            try:
                self.client = AsyncOpenAI(api_key=self.api_key)
            except:
                self.client = None

    def is_available(self) -> bool:
        return self.client is not None

    async def validate_signal(self, current_analysis: AnalysisResponse, pattern: Optional[Any] = None) -> dict:
        """
        Validates the Math Engine's signal.
        Fallback: Returns APPROVAL (Pass-through) with EMPTY texts.
        """
        # Default Fallback: APPROVE the math signal (Don't block operation)
        fallback_response = {
            "final_signal": current_analysis.signals[0].type.value if current_analysis.signals else "HOLD",
            "final_confidence": current_analysis.signals[0].confidence if current_analysis.signals else 0.0,
            "approval": True,
            "reasoning": "", # Empty on fallback
            "action_hint": "" # Empty on fallback
        }

        if not self.is_available() or not current_analysis.signals:
            return fallback_response

        main_sig = current_analysis.signals[0]
        pat_name = pattern.meta.name if pattern else "No Pattern"
        
        user_prompt = (
             f"Math Engine: {main_sig.type.value} | Pattern: {pat_name} | Conf: {main_sig.confidence:.2f}\n"
             "TASK: Validate this trade. Return JSON. Fields:\n"
             "- final_signal: BUY/SELL/HOLD (You can Veto to HOLD, never create trade)\n"
             "- final_confidence: 0.0-1.0\n"
             "- approval: true/false\n"
             "- reasoning: 'Simple English, 1 short sentence, NO jargon. Why?'\n"
             "- action_hint: 'Simple English, 1 short phrase. What to do?'\n"
             "Example reasoning: 'Price broke the ceiling with strong power.'\n"
             "Example action_hint: 'Wait for a pullback.'"
        )

        try:
             response = await self.client.chat.completions.create(
                model="gpt-4o",
                messages=[
                    {"role": "system", "content": "You are a helpful Trading Assistant. Speak like a human, not a robot."},
                    {"role": "user", "content": user_prompt}
                ],
                response_format={"type": "json_object"},
                temperature=0.0
            )
             content = response.choices[0].message.content
             if not content: return fallback_response
             
             data = json.loads(content)
             # Safety: Ensure defaults if AI omits fields
             return {
                 "final_signal": data.get("final_signal", "HOLD"),
                 "final_confidence": float(data.get("final_confidence", 0.0)),
                 "approval": data.get("approval", False),
                 "reasoning": data.get("reasoning", ""),
                 "action_hint": data.get("action_hint", "")
             }
        except Exception as e:
            print(f"[AI Advisor] Validation Failed: {e}")
            return fallback_response

# AIReasoningWriter REMOVED (Strict No-Text Rule)


class LLMReasoner:
    """
    LEGACY COMPATIBILITY LAYER
    --------------------------
    Required by app.engine.signal_engine.
    Intentionally disabled/empty to prevent internal LLM usage.
    """
    def __init__(self):
        self.client = None # Disabled by default
        
    def is_available(self) -> bool:
        return False

    def analyze(self, safe_analysis: AnalysisResponse) -> AnalysisResponse:
        # Pass-through (No Action)
        return safe_analysis
