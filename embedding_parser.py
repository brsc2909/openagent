#!/usr/bin/env python3

import re
import time
from typing import Optional, List, Dict, Any
from dataclasses import dataclass
from enum import Enum
from collections import deque
import numpy as np

try:
    from sentence_transformers import SentenceTransformer
    import torch
except ImportError:
    print("Please install: pip install sentence-transformers torch")
    exit(1)

from opencode_ai import Opencode


class SessionState(Enum):
    IDLE = "idle"
    STREAMING = "streaming"
    COOLDOWN = "cooldown"


class EventType(Enum):
    ACTIVATION = "activation"
    TEXT_CHUNK = "text_chunk"
    COMPLETION = "completion"
    NOISE = "noise"


@dataclass
class ParseEvent:
    event_type: EventType
    text: Optional[str] = None
    metadata: Optional[Dict[str, Any]] = None


class EmbeddingActivationDetector:
    """Uses semantic embeddings to detect activation phrases"""
    
    def __init__(self, config: Dict[str, Any]):
        self.model_name = config.get("model_name", "sentence-transformers/all-MiniLM-L6-v2")
        self.threshold = config.get("similarity_threshold", 0.7)
        self.activation_phrases = config.get("activation_phrases", ["hey computer", "hey code", "okay code"])
        
        print(f"🤖 Loading embedding model: {self.model_name}")
        self.model = SentenceTransformer(self.model_name)
        
        # Pre-compute embeddings for activation phrases
        self.activation_embeddings = self.model.encode(self.activation_phrases)
        print(f"🎯 Activation phrases encoded: {self.activation_phrases}")
        
    def detect(self, text: str) -> Optional[str]:
        """Returns the matched activation phrase if found using embeddings"""
        if not text or len(text.strip()) < 3:
            return None
            
        # Clean text
        cleaned = re.sub(r'[^\w\s]', ' ', text.lower().strip())
        cleaned = re.sub(r'\s+', ' ', cleaned)
        
        if len(cleaned) < 3:
            return None
            
        # Get embedding for input text
        try:
            text_embedding = self.model.encode([cleaned])
            
            # Calculate similarities with activation phrases
            similarities = np.dot(self.activation_embeddings, text_embedding.T).flatten()
            
            # Find best match
            best_idx = np.argmax(similarities)
            best_score = similarities[best_idx]
            
            # Only log if we're close to matching
            if best_score >= self.threshold - 0.1:
                print(f"🎯 Embedding check: '{cleaned}' → best match: '{self.activation_phrases[best_idx]}' (score: {best_score:.3f})")
            
            if best_score >= self.threshold:
                return self.activation_phrases[best_idx]
                
        except Exception as e:
            print(f"🎯 Embedding error: {e}")
            
        return None


class SimpleTextCleaner:
    """Simple text cleaner for completed lines"""
    
    def __init__(self, config: Dict[str, Any]):
        self.min_chars = config.get("min_chars", 3)
        
    def clean(self, text: str) -> Optional[str]:
        """Clean a completed line of text"""
        if not text:
            return None
            
        # Remove ANSI escape sequences
        ansi_escape = re.compile(r'\x1B(?:[@-Z\\-_]|\[[0-?]*[ -/]*[@-~])')
        cleaned = ansi_escape.sub('', text)
        
        # Basic cleaning
        cleaned = cleaned.strip()
        
        # Filter noise - be more aggressive
        if not cleaned:
            return None
        if cleaned.startswith('[BLANK_AUDIO]'):
            return None
        if cleaned.startswith('[Start speaking]'):
            return None
        if re.match(r'^[\s"\']*$', cleaned):
            return None
        if len(cleaned) <= self.min_chars:
            return None
            
        # Remove noise tokens like (sighs), (keyboard clicking), etc.
        noise_pattern = re.compile(r'\([^)]*\)', re.IGNORECASE)
        cleaned = noise_pattern.sub('', cleaned).strip()
        
        # Remove surrounding quotes
        if len(cleaned) >= 2:
            if (cleaned.startswith('"') and cleaned.endswith('"')) or \
               (cleaned.startswith("'") and cleaned.endswith("'")):
                cleaned = cleaned[1:-1].strip()
        
        # Final check after noise removal
        if not cleaned or len(cleaned) <= self.min_chars:
            return None
                
        return cleaned


class CompletionDetector:
    """Detects end of speech using silence and timeout"""
    
    def __init__(self, config: Dict[str, Any]):
        self.silence_threshold = config.get("silence_threshold", 3)
        self.timeout_seconds = config.get("timeout_seconds", 5.0)
        self.end_phrases = config.get("end_phrases", ["that's all", "done", "execute"])
        
        self.silence_count = 0
        self.last_speech_time = None
        
    def check_completion(self, text: Optional[str]) -> bool:
        """Check if speech has completed"""
        current_time = time.time()
        
        # Check for explicit end phrases
        if text:
            text_lower = text.lower()
            if any(phrase in text_lower for phrase in self.end_phrases):
                self.reset()
                return True
                
        # Track silence
        if not text or len(text.strip()) < 3:
            self.silence_count += 1
        else:
            self.silence_count = 0
            self.last_speech_time = current_time
            
        # Check silence threshold
        if self.silence_count >= self.silence_threshold:
            self.reset()
            return True
            
        # Check timeout
        if (self.last_speech_time and 
            current_time - self.last_speech_time > self.timeout_seconds):
            self.reset()
            return True
            
        return False
    
    def reset(self):
        """Reset completion detector state"""
        self.silence_count = 0
        self.last_speech_time = None


class APIHandler:
    """Handles communication with opencode API"""
    
    def __init__(self, config: Dict[str, Any]):
        self.client = Opencode(
            base_url=config.get("base_url", "http://localhost:8000"),
            timeout=config.get("timeout", 5.0),
        )
        self.accumulated_text = ""
        
    def append_text(self, text: str) -> bool:
        """Append text to accumulated buffer"""
        if text:
            self.accumulated_text += text + " "
            return True
        return False
        
    def send_accumulated(self) -> bool:
        """Send accumulated text to opencode"""
        if self.accumulated_text.strip():
            try:
                self.client.tui.append_prompt(text=self.accumulated_text.strip())
                print(f'📡 Sent to opencode: "{self.accumulated_text.strip()}"')
                self.accumulated_text = ""
                return True
            except Exception as error:
                print(f"✗ Failed to send to API: {error}")
                return False
        return True
        
    def send_completion(self) -> bool:
        """Send completion signal (execute command)"""
        # First send any accumulated text
        if not self.send_accumulated():
            return False
        # Then send newline to execute
        try:
            self.client.tui.append_prompt(text="\n")
            print("📡 Sent completion signal")
            return True
        except Exception as error:
            print(f"✗ Failed to send completion: {error}")
            return False


class EmbeddingStreamParser:
    """Main parser using embedding-based activation detection"""
    
    def __init__(self, config: Dict[str, Any]):
        self.config = config
        self.state = SessionState.IDLE
        self.cooldown_until = 0
        
        # Initialize components
        self.text_cleaner = SimpleTextCleaner(config.get("cleaning", {}))
        self.activation_detector = EmbeddingActivationDetector(config.get("activation", {}))
        self.completion_detector = CompletionDetector(config.get("completion", {}))
        self.api_handler = APIHandler(config.get("api", {}))
        
    def process_line(self, raw_line: str) -> ParseEvent:
        """Process a single completed line from whisper stream"""
        current_time = time.time()
        
        # Check cooldown
        if current_time < self.cooldown_until:
            return ParseEvent(EventType.NOISE)
        
        # Clean the line
        cleaned_text = self.text_cleaner.clean(raw_line)
        
        if self.state == SessionState.IDLE:
            return self._handle_idle_state(cleaned_text)
        elif self.state == SessionState.STREAMING:
            return self._handle_streaming_state(cleaned_text)
            
        return ParseEvent(EventType.NOISE)
    
    def _handle_idle_state(self, cleaned_text: Optional[str]) -> ParseEvent:
        """Handle text when in IDLE state"""
        if not cleaned_text:
            return ParseEvent(EventType.NOISE)
        
        # Check for activation using embeddings
        activation_phrase = self.activation_detector.detect(cleaned_text)
        if activation_phrase:
            self.state = SessionState.STREAMING
            self.completion_detector.reset()
            
            print(f'🎯 Activated with: "{activation_phrase}"')
            print("🎧 Now streaming...")
            
            # Extract any text after the activation phrase and send it
            remaining_text = self._extract_post_activation_text(cleaned_text, activation_phrase)
            if remaining_text:
                self.api_handler.append_text(remaining_text)
            
            return ParseEvent(EventType.ACTIVATION, activation_phrase)
            
        return ParseEvent(EventType.NOISE)
    
    def _handle_streaming_state(self, cleaned_text: Optional[str]) -> ParseEvent:
        """Handle text when in STREAMING state"""
        # Check for completion first
        if self.completion_detector.check_completion(cleaned_text):
            self.state = SessionState.COOLDOWN
            self.cooldown_until = time.time() + self.config.get("cooldown_seconds", 2.0)
            
            self.api_handler.send_completion()
            print("✅ Session completed")
            
            # Reset to idle after cooldown
            self.state = SessionState.IDLE
            
            return ParseEvent(EventType.COMPLETION)
            
        # Accumulate meaningful text (but skip if it contains activation phrases)
        if cleaned_text:
            # Don't re-add text that contains activation phrases
            text_lower = cleaned_text.lower()
            activation_phrases = self.config.get("activation", {}).get("activation_phrases", [])
            contains_activation = any(phrase.lower() in text_lower for phrase in activation_phrases)
            
            if not contains_activation:
                self.api_handler.append_text(cleaned_text)
                return ParseEvent(EventType.TEXT_CHUNK, cleaned_text)
            
        return ParseEvent(EventType.NOISE)
    
    def _extract_post_activation_text(self, text: str, activation_phrase: str) -> Optional[str]:
        """Extract text that comes after the activation phrase"""
        if not self.config.get("stream_post_activation", True):
            return None
            
        # Look for the activation phrase and get text after it
        text_lower = text.lower()
        phrase_lower = activation_phrase.lower()
        
        # Try to find the phrase in the text
        idx = text_lower.find(phrase_lower)
        if idx >= 0:
            post_text = text[idx + len(activation_phrase):].strip()
            # Remove common separators and punctuation at the start
            post_text = re.sub(r'^[,.\s]+', '', post_text)
            
            # Only return if there's meaningful content after the activation phrase
            if post_text and len(post_text) > 3:
                return post_text
                
        return None


# Default configuration
DEFAULT_CONFIG = {
    "cleaning": {
        "min_chars": 3,
    },
    "activation": {
        "model_name": "sentence-transformers/all-MiniLM-L6-v2",
        "similarity_threshold": 0.65,
        "activation_phrases": ["hey computer", "hey code", "okay code", "computer help"],
    },
    "completion": {
        "silence_threshold": 3,
        "timeout_seconds": 5.0,
        "end_phrases": ["that's all", "done", "execute", "send it"],
    },
    "api": {
        "base_url": "http://localhost:8000",
        "timeout": 5.0,
    },
    "cooldown_seconds": 2.0,
    "stream_post_activation": True,
}