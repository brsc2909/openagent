#!/usr/bin/env python3

import os
import signal
import sys
import time
from embedding_parser import EmbeddingStreamParser, DEFAULT_CONFIG, EventType

# Configuration
PIPE_PATH = '/tmp/code_input'

def start_listening():
    """Start listening to the named pipe with embedding-based parser"""
    print(f"🎧 Listening to pipe: {PIPE_PATH}")
    print(f"📡 API endpoint: {DEFAULT_CONFIG['api']['base_url']}/tui/append-prompt")
    print("🎯 Activation phrases:", ', '.join(DEFAULT_CONFIG['activation']['activation_phrases']))
    print(f"🤖 Using model: {DEFAULT_CONFIG['activation']['model_name']}")
    print(f"📊 Similarity threshold: {DEFAULT_CONFIG['activation']['similarity_threshold']}")
    print("Waiting for input...\n")
    
    # Initialize the embedding parser
    parser = EmbeddingStreamParser(DEFAULT_CONFIG)
    
    try:
        while True:
            try:
                # Open pipe for reading (blocks until writer connects)
                with open(PIPE_PATH, 'r') as pipe:
                    print("📡 Connected to pipe, reading lines...")
                    
                    for line in pipe:
                        # Strip newline and whitespace
                        line = line.strip()
                        
                        # Skip empty lines and lines that are just whitespace/quotes
                        if not line or len(line) <= 2 or line in ['"', "'", '""', "''", '"""', "'''"]:
                            continue
                            
                        # Process line through the embedding parser
                        event = parser.process_line(line)
                        
                        # Log events for debugging
                        if event.event_type == EventType.ACTIVATION:
                            # Already logged in parser
                            pass
                        elif event.event_type == EventType.TEXT_CHUNK:
                            # Already logged in parser
                            pass
                        elif event.event_type == EventType.COMPLETION:
                            # Already logged in parser
                            pass
                        # NOISE events are ignored
                    
                    # Pipe was closed
                    print("📪 Pipe closed, restarting listener...")
                    time.sleep(1)
                                
            except FileNotFoundError:
                print(f"✗ Named pipe not found: {PIPE_PATH}")
                print(f"Create it with: mkfifo {PIPE_PATH}")
                sys.exit(1)
            except Exception as error:
                print(f"✗ Failed to read from pipe: {error}")
                time.sleep(1)
                
    except KeyboardInterrupt:
        print("\n👋 Shutting down pipe listener...")
        sys.exit(0)

def signal_handler(signum, frame):
    """Handle shutdown signals"""
    print("\n👋 Shutting down pipe listener...")
    sys.exit(0)

if __name__ == "__main__":
    # Register signal handlers
    signal.signal(signal.SIGINT, signal_handler)
    signal.signal(signal.SIGTERM, signal_handler)
    
    # Start the listener
    print("🚀 Starting embedding-based pipe listener...")
    start_listening()