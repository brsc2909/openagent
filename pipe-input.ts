#!/usr/bin/env bun

import { open } from 'fs/promises';
import { createInterface } from 'readline';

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

  try {
    // Open the named pipe for reading
    const fileHandle = await open(PIPE_PATH, 'r');
    const stream = fileHandle.createReadStream();

    // Create readline interface to handle line-by-line input
    const rl = createInterface({
      input: stream,
      crlfDelay: Infinity
    });

    // Handle each line of input
    rl.on('line', async (line) => {
      if (line.trim()) {
        console.log(`📥 Received: "${line}"`);
        await sendToAPI(line);
      }
    });

    // Handle stream errors
    stream.on('error', (error) => {
      console.error(`Stream error: ${error.message}`);
      fileHandle.close();
    });

    // Handle when the pipe is closed
    rl.on('close', () => {
      console.log('📪 Pipe closed, restarting listener...');
      fileHandle.close();
      // Restart after a short delay
      setTimeout(startListening, 1000);
    });

  } catch (error) {
    if (error.code === 'ENOENT') {
      console.error(`✗ Named pipe not found: ${PIPE_PATH}`);
      console.log(`Create it with: mkfifo ${PIPE_PATH}`);
    } else {
      console.error(`Failed to start listening: ${error.message}`);
    }
    process.exit(1);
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
