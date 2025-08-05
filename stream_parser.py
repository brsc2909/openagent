#!/usr/bin/env python3

from enum import Enum
from dataclasses import dataclass
from typing import Optional, Dict, Any
import re
import time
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


class ANSIProcessor:
    """Processes ANSI escape sequences to handle whisper's real-time corrections"""
    
    def __init__(self):
        self.current_line = ""
        self.cursor_pos = 0
        self.last_meaningful_line = ""
    
    def process_chunk(self, chunk: str) -> Optional[str]:
        """Process a chunk with ANSI codes and return final line if complete"""
        print(f"🔍 ANSI processor received: {repr(chunk)}")
        
        i = 0
        result = None
        
        while i < len(chunk):
            char = chunk[i]
            
            # Check for ANSI escape sequence
            if char == '\x1B' and i + 1 < len(chunk) and chunk[i + 1] == '[':
                # Find the end of the ANSI sequence
                j = i + 2
                while j < len(chunk) and chunk[j] not in 'ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz':
                    j += 1
                
                if j < len(chunk):
                    # Process the ANSI command
                    command = chunk[i:j+1]
                    print(f"🎨 ANSI command: {repr(command)}")
                    if '[2K' in command or '[K' in command:  # Erase line
                        print(f"🧹 Erasing line, was: {repr(self.current_line)}")
                        # Save meaningful content before erasing
                        if self.current_line.strip() and not self.current_line.strip().startswith('[BLANK_AUDIO]'):
                            # Don't overwrite a better saved line with a worse one
                            if not self.last_meaningful_line or len(self.current_line.strip()) > len(self.last_meaningful_line.strip()):
                                self.last_meaningful_line = self.current_line
                                print(f"💾 Saved meaningful line: {repr(self.last_meaningful_line)}")
                            else:
                                print(f"💾 Keeping existing saved line: {repr(self.last_meaningful_line)} (current: {repr(self.current_line)})")
                        self.current_line = ""
                        self.cursor_pos = 0
                    elif '[1A' in command:  # Move cursor up (ignore for now)
                        print(f"⬆️ Cursor up (ignored)")
                        pass
                    # Add more ANSI commands as needed
                    
                    i = j + 1
                else:
                    i += 1
            elif char == '\n':
                # Line complete, return it
                result = self.current_line
                print(f"✅ Line complete: {repr(result)}")
                
                # If the completed line is empty/meaningless but we have a saved meaningful line, use that
                if (not result.strip() or result.strip().startswith('[BLANK_AUDIO]')) and self.last_meaningful_line:
                    result = self.last_meaningful_line
                    saved_line = self.last_meaningful_line
                    self.last_meaningful_line = ""  # Clear it after using
                    print(f"🔄 Using saved meaningful line: {repr(saved_line)}")
                    print(f"🔄 Result is now: {repr(result)}")
                
                self.current_line = ""
                self.cursor_pos = 0
                i += 1
            elif char == '\r':
                # Carriage return - move cursor to beginning
                print(f"↩️ Carriage return")
                self.cursor_pos = 0
                i += 1
            else:
                # Regular character - add to current line
                if self.cursor_pos >= len(self.current_line):
                    self.current_line += char
                else:
                    # Overwrite character at cursor position
                    line_list = list(self.current_line)
                    if self.cursor_pos < len(line_list):
                        line_list[self.cursor_pos] = char
                    else:
                        line_list.append(char)
                    self.current_line = ''.join(line_list)
                
                self.cursor_pos += 1
                i += 1
        
        print(f"📝 Current line after processing: {repr(self.current_line)}")
        if result is not None:
            print(f"🚀 ANSI processor returning: {repr(result)}")
        return result


class TextCleaner:
    """Filters and cleans whisper output text"""

    def __init__(self, config: Dict[str, Any]):
        self.noise_patterns = [
            r"\[BLANK_AUDIO\]",
            r"\([^)]+\)",  # (keyboard clicking), (sighs), etc.
            r"whisper_\w+:",
            r"init:",
            r"main:",
            r"ggml_\w+:",
        ]
        self.noise_patterns.extend(config.get("custom_noise_patterns", []))
        self.compiled_patterns = [
            re.compile(pattern, re.IGNORECASE) for pattern in self.noise_patterns
        ]

    def clean(self, text: str) -> Optional[str]:
        """Clean text and return None if it's just noise"""
        if not text:
            print(f"🧹 TextCleaner: empty input")
            return None

        print(f"🧹 TextCleaner input: {repr(text)}")

        # Strip whitespace
        cleaned = text.strip()
        
        # Check for whisper formatting artifacts
        if not cleaned:
            print(f"🧹 TextCleaner: empty after strip")
            return None
        if cleaned in ['"', "'", '""', "''", '"""', "'''", '          "', '"          ']:
            print(f"🧹 TextCleaner: filtered quote artifact")
            return None
        if re.match(r'^[\s"\']*$', cleaned):  # Only quotes and whitespace
            print(f"🧹 TextCleaner: filtered quotes/whitespace only")
            return None
        if len(cleaned) <= 3 and all(c in ' "\'\t\n' for c in cleaned):
            print(f"🧹 TextCleaner: filtered short whitespace")
            return None

        # Remove noise patterns
        for pattern in self.compiled_patterns:
            before = cleaned
            cleaned = pattern.sub("", cleaned)
            if before != cleaned:
                print(f"🧹 TextCleaner: pattern {pattern.pattern} removed text")

        # Clean whitespace and null bytes
        cleaned = cleaned.strip().replace("\x00", "")
        
        # Remove surrounding quotes if they wrap the entire text
        if len(cleaned) >= 2:
            if (cleaned.startswith('"') and cleaned.endswith('"')) or \
               (cleaned.startswith("'") and cleaned.endswith("'")):
                print(f"🧹 TextCleaner: removing surrounding quotes")
                cleaned = cleaned[1:-1].strip()

        # Return None if nothing meaningful remains
        if not cleaned or len(cleaned) < 2:
            print(f"🧹 TextCleaner: final result too short: {repr(cleaned)}")
            return None

        print(f"🧹 TextCleaner output: {repr(cleaned)}")
        return cleaned


class ActivationDetector:
    """Detects activation phrases in text"""

    def __init__(self, config: Dict[str, Any]):
        self.activation_phrases = config.get(
            "activation_phrases", ["hey computer", "hey code"]
        )
        self.case_sensitive = config.get("case_sensitive", False)
        self.partial_match = config.get("partial_match", True)

    def detect(self, text: str) -> Optional[str]:
        """Returns the matched activation phrase if found"""
        if not text:
            print(f"🎯 Activation check: empty text")
            return None

        # Strip whitespace and normalize for matching
        search_text = text.strip()
        if not self.case_sensitive:
            search_text = search_text.lower()

        # Remove punctuation for better matching
        import string
        search_text_clean = search_text.translate(str.maketrans('', '', string.punctuation))

        print(f"🎯 Activation check: {repr(text)} → {repr(search_text)} → {repr(search_text_clean)}")

        for phrase in self.activation_phrases:
            search_phrase = phrase if self.case_sensitive else phrase.lower()
            print(f"🎯 Checking phrase: {repr(search_phrase)} in {repr(search_text_clean)}")

            if self.partial_match:
                if search_phrase in search_text_clean:
                    print(f"🎯 MATCH FOUND: {repr(phrase)}")
                    return phrase
            else:
                if search_text_clean == search_phrase:
                    print(f"🎯 EXACT MATCH FOUND: {repr(phrase)}")
                    return phrase

        print(f"🎯 No activation phrase found")
        return None


class CompletionDetector:
    """Detects end of speech/completion"""

    def __init__(self, config: Dict[str, Any]):
        self.silence_threshold = config.get("silence_threshold", 3)
        self.timeout_seconds = config.get("timeout_seconds", 10.0)
        self.end_phrases = config.get(
            "end_phrases", ["that's all", "end command", "execute"]
        )

        self.silence_count = 0
        self.last_speech_time = None

    def check_completion(self, text: Optional[str]) -> bool:
        """Check if speech has completed"""
        current_time = time.time()

        # Check for explicit end phrases
        if text and any(phrase.lower() in text.lower() for phrase in self.end_phrases):
            self.reset()
            return True

        # Track silence - be more aggressive about detecting silence
        if text is None:  # No meaningful text (noise/blank)
            self.silence_count += 1
            print(f"🔇 Silence count: {self.silence_count}/{self.silence_threshold}")
        else:
            if self.silence_count > 0:
                print(f"🎤 Speech resumed, resetting silence count")
            self.silence_count = 0
            self.last_speech_time = current_time

        # Check silence threshold - reduced from 3 to 2 for faster completion
        if self.silence_count >= self.silence_threshold:
            print(f"🔇 Silence threshold reached ({self.silence_count})")
            self.reset()
            return True

        # Check timeout
        if (
            self.last_speech_time
            and current_time - self.last_speech_time > self.timeout_seconds
        ):
            print(f"⏰ Timeout reached ({current_time - self.last_speech_time:.1f}s)")
            self.reset()
            return True

        return False

    def reset(self):
        """Reset completion detector state"""
        self.silence_count = 0
        self.last_speech_time = None


class APIHandler:
    """Handles communication with opencode API using the official SDK"""

    def __init__(self, config: Dict[str, Any]):
        self.client = Opencode(
            base_url=config.get("base_url", "http://localhost:8000"),
            timeout=config.get("timeout", 5.0),
        )

    def send_activation(self, activation_phrase: str = None) -> bool:
        """Send activation signal (optional)"""
        # For now, we don't send the activation phrase itself
        # Could be used for logging or special activation handling
        return True

    def append_text(self, text: str) -> bool:
        """Append text to opencode session"""
        try:
            self.client.tui.append_prompt(text=text)
            print(f'📡 Sent: "{text}"')
            return True

        except Exception as error:
            print(f"✗ Failed to send to API: {error}")
            return False

    def send_completion(self) -> bool:
        """Send completion signal (e.g., execute command)"""
        # Send newline to execute the command
        return self.append_text("\n")


class StreamingSessionParser:
    """Main orchestrator for streaming voice parsing"""

    def __init__(self, config: Dict[str, Any]):
        self.config = config
        self.state = SessionState.IDLE
        self.cooldown_until = 0

        # Initialize components
        self.text_cleaner = TextCleaner(config.get("cleaning", {}))
        self.activation_detector = ActivationDetector(config.get("activation", {}))
        self.completion_detector = CompletionDetector(config.get("completion", {}))
        self.api_handler = APIHandler(config.get("api", {}))

    def process_line(self, raw_line: str) -> ParseEvent:
        """Process a single line from whisper stream"""
        current_time = time.time()

        # Check cooldown
        if current_time < self.cooldown_until:
            return ParseEvent(EventType.NOISE)

        # Clean the text
        cleaned_text = self.text_cleaner.clean(raw_line)
        
        # Debug output for problematic lines
        if self.config.get("debug", False):
            if raw_line.strip() and not cleaned_text:
                print(f"🧹 Filtered noise: {repr(raw_line.strip())}")
            elif cleaned_text:
                print(f"✨ Cleaned: {repr(raw_line.strip())} → {repr(cleaned_text)}")

        if self.state == SessionState.IDLE:
            return self._handle_idle_state(cleaned_text)

        elif self.state == SessionState.STREAMING:
            return self._handle_streaming_state(cleaned_text)

        return ParseEvent(EventType.NOISE)

    def _handle_idle_state(self, text: Optional[str]) -> ParseEvent:
        """Handle text when in IDLE state"""
        if not text:
            return ParseEvent(EventType.NOISE)

        # Check for activation
        activation_phrase = self.activation_detector.detect(text)
        if activation_phrase:
            self.state = SessionState.STREAMING
            self.completion_detector.reset()
            self.api_handler.send_activation(activation_phrase)

            print(f'🎯 Activated with: "{activation_phrase}"')
            print("🎧 Now streaming...")

            # Optionally send the text after activation phrase
            remaining_text = self._extract_post_activation_text(text, activation_phrase)
            if remaining_text:
                self.api_handler.append_text(remaining_text)
                return ParseEvent(EventType.TEXT_CHUNK, remaining_text)

            return ParseEvent(EventType.ACTIVATION, activation_phrase)

        return ParseEvent(EventType.NOISE)

    def _handle_streaming_state(self, text: Optional[str]) -> ParseEvent:
        """Handle text when in STREAMING state"""
        # Check for completion first
        if self.completion_detector.check_completion(text):
            self.state = SessionState.COOLDOWN
            self.cooldown_until = time.time() + self.config.get("cooldown_seconds", 2.0)

            self.api_handler.send_completion()
            print("✅ Session completed")

            # Reset to idle after cooldown
            self.state = SessionState.IDLE

            return ParseEvent(EventType.COMPLETION)

        # Stream meaningful text
        if text:
            self.api_handler.append_text(text)
            return ParseEvent(EventType.TEXT_CHUNK, text)

        return ParseEvent(EventType.NOISE)

    def _extract_post_activation_text(
        self, text: str, activation_phrase: str
    ) -> Optional[str]:
        """Extract text that comes after the activation phrase"""
        if not self.config.get("stream_post_activation", True):
            return None

        # Find activation phrase and get text after it
        lower_text = text.lower()
        lower_phrase = activation_phrase.lower()

        phrase_index = lower_text.find(lower_phrase)
        if phrase_index >= 0:
            post_text = text[phrase_index + len(activation_phrase) :].strip()
            if post_text and len(post_text) > 1:
                return post_text

        return None


# Default configuration
DEFAULT_CONFIG = {
    "cleaning": {"custom_noise_patterns": []},
    "activation": {
        "activation_phrases": ["hey computer", "hey code", "okay code"],
        "case_sensitive": False,
        "partial_match": True,
    },
    "completion": {
        "silence_threshold": 2,  # Reduced from 3 to 2 for faster completion
        "timeout_seconds": 5.0,  # Reduced from 8 to 5 seconds
        "end_phrases": ["that's all", "end command", "execute", "done"],
    },
    "api": {"base_url": "http://localhost:8000", "timeout": 5.0},
    "cooldown_seconds": 2.0,
    "stream_post_activation": True,
    "debug": False,  # Set to True for debug output
}
