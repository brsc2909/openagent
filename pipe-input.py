#!/usr/bin/env python3

import os
import signal
import sys
import time
import requests
import json

# Configuration
PIPE_PATH = '/tmp/code_input'
API_PORT = 8000
API_URL = f'http://localhost:{API_PORT}/tui/append-prompt'

def send_to_api(text):
    """Send text to the opencode API"""
    try:
        response = requests.post(
            API_URL,
            headers={'Content-Type': 'application/json'},
            json={'text': text.strip()},
            timeout=5
        )
        
        if response.ok:
            print(f"✓ Sent to API: \"{text.strip()}\"")
        else:
            print(f"✗ API error: {response.status_code} {response.reason}")
    except Exception as error:
        print(f"✗ Failed to send to API: {error}")

def start_listening():
    """Start listening to the named pipe"""
    print(f"🎧 Listening to pipe: {PIPE_PATH}")
    print(f"📡 API endpoint: {API_URL}")
    print("Waiting for input...\n")
    
    buffer = ""
    
    try:
        while True:
            try:
                # Open pipe for reading (blocks until writer connects)
                with open(PIPE_PATH, 'r') as pipe:
                    while True:
                        # Read data from pipe
                        chunk = pipe.read(1024)
                        if not chunk:
                            # End of file, pipe was closed
                            print("📪 Pipe closed, restarting listener...")
                            time.sleep(1)
                            break
                        
                        # Add chunk to buffer
                        buffer += chunk
                        
                        # Process complete lines
                        lines = buffer.split('\n')
                        buffer = lines.pop()  # Keep last incomplete line
                        
                        for line in lines:
                            # Clean line and remove null bytes
                            cleaned = line.strip().replace('\x00', '')
                            if cleaned:
                                print(f"📥 Received: \"{cleaned}\"")
                                send_to_api(cleaned)
                                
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
    print("🚀 Starting pipe listener...")
    start_listening()