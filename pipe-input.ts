#!/usr/bin/env bun

import { open, read } from 'fs/promises';
import { Buffer } from 'buffer';

// Configuration
const PIPE_PATH = '/tmp/code_input';
const API_PORT = 8000; // Change this to your actual port
const API_URL = `http://localhost:${API_PORT}/tui/append-prompt`;

// Function to send text to API
async function sendToAPI(text) {
  try {
    const response = await fetch(API_URL, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
      },
      body: JSON.stringify({ text: text.trim() }),
    });

    if (response.ok) {
      console.log(`✓ Sent to API: "${text.trim()}"`);
    } else {
      console.error(`✗ API error: ${response.status} ${response.statusText}`);
    }
  } catch (error) {
    console.error(`✗ Failed to send to API: ${error.message}`);
  }
}

// Function to start listening to the pipe
async function startListening() {
  console.log(`🎧 Listening to pipe: ${PIPE_PATH}`);
  console.log(`📡 API endpoint: ${API_URL}`);
  console.log('Waiting for input...\n');

  let fileHandle;
  let buffer = '';

  try {
    // Open the named pipe for reading
    fileHandle = await open(PIPE_PATH, 'r');
    
    while (true) {
      try {
        // Read data from the pipe
        const readBuffer = Buffer.alloc(1024);
        const { bytesRead } = await read(fileHandle.fd, readBuffer, 0, 1024, null);
        
        if (bytesRead === 0) {
          // End of file, pipe was closed
          console.log('📪 Pipe closed, restarting listener...');
          await fileHandle.close();
          setTimeout(startListening, 1000);
          return;
        }

        // Convert buffer to string and add to our buffer
        const chunk = readBuffer.subarray(0, bytesRead).toString('utf8');
        buffer += chunk;

        // Process complete lines
        const lines = buffer.split('\n');
        buffer = lines.pop() || ''; // Keep the last incomplete line in buffer

        for (const line of lines) {
          const trimmed = line.trim().replace(/\0/g, ''); // Remove null bytes
          if (trimmed && trimmed.length > 0) {
            console.log(`📥 Received: "${trimmed}"`);
            await sendToAPI(trimmed);
          }
        }
      } catch (readError) {
        if (readError.code === 'EAGAIN' || readError.code === 'EWOULDBLOCK') {
          // No data available, continue
          await new Promise(resolve => setTimeout(resolve, 100));
          continue;
        }
        throw readError;
      }
    }

  } catch (error) {
    if (fileHandle) {
      await fileHandle.close();
    }
    
    if (error.code === 'ENOENT') {
      console.error(`✗ Named pipe not found: ${PIPE_PATH}`);
      console.log(`Create it with: mkfifo ${PIPE_PATH}`);
      process.exit(1);
    } else {
      console.error(`✗ Failed to read from pipe: ${error.message}`);
      // Restart after a short delay
      setTimeout(startListening, 1000);
    }
  }
}

// Handle graceful shutdown
process.on('SIGINT', () => {
  console.log('\n👋 Shutting down pipe listener...');
  process.exit(0);
});

process.on('SIGTERM', () => {
  console.log('\n👋 Shutting down pipe listener...');
  process.exit(0);
});

// Start the listener
console.log('🚀 Starting pipe listener...');
startListening();
